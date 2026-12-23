"""Verify the release, export thermal scenarios or assemble price-inclusive inputs locally."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

import config as cfg

ROOT = Path(__file__).resolve().parent
PROCESSED = ROOT / "inputs" / "processed"
NOISE = ROOT / "inputs" / "thermal" / "noise.npz"
LOCAL = ROOT / "local"
N = cfg.PERIOD_DAYS["buffer"][1] * cfg.SLOTS_PER_DAY


def load_slots(path):
    df = pd.read_csv(path, float_precision="round_trip")
    if not np.array_equal(df.pop("slot"), np.arange(N)):
        raise ValueError(f"Expected one ordered row per slot in {path.name}")
    if not np.isfinite(df.to_numpy()).all() or (df.to_numpy() < 0).any():
        raise ValueError(f"Invalid values in {path.name}")
    return df


def matrices(price):
    """Construct the six-window case and the pooled inputs for forecasting."""
    wind = load_slots(PROCESSED / "renewables.csv.gz")
    work = load_slots(PROCESSED / "workload.csv.gz")
    cf = wind[["wind_cf", "pv_cf"]].to_numpy()
    if (cf > 1).any():
        raise ValueError("Capacity factor above one")
    renewable_base = cf * [20.0, 10.0]
    renewable = wind[["wind_MW", "pv_MW"]].to_numpy()
    np.testing.assert_array_equal(renewable, renewable_base * cfg.SCALE["D"])
    amounts = work[[f"work_{h}h_DC_h" for h in cfg.WINDOWS]].to_numpy()
    # Pair adjacent sizes at integer core-second precision before normalization.
    denom = 158976 * 48 * 900
    core_seconds = np.rint(amounts * 4 * denom).astype(np.int64)
    np.testing.assert_array_equal(core_seconds / denom * .25, amounts)
    pooled_u = core_seconds.reshape(N, 3, 2).sum(axis=2) / denom
    flexible = pooled_u.sum(axis=1)
    interactive = work["interactive_u"].to_numpy()
    if (interactive + flexible > 1 + 1e-13).any():
        raise ValueError("Occupancy exceeds the site's CPU capacity")
    total_base = renewable_base.sum(axis=1)
    primary = np.column_stack((price, renewable, interactive, flexible,
                               total_base * cfg.SCALE["D"], amounts))
    parent = np.column_stack((price, renewable_base, interactive, flexible,
                              total_base, .25 * pooled_u))
    return np.ascontiguousarray(primary), np.ascontiguousarray(parent)


def thermal_scenarios():
    """Use the same annual residual path for every disturbance experiment."""
    with np.load(NOISE, allow_pickle=False) as data:
        x = data[str(cfg.SEED)]
        mu, sigma = data["mu"].item(), data["sigma"].item()
        if len(x) != cfg.END - cfg.TEST:
            raise ValueError("Wrong test length")
        offsets = data[f"{cfg.SEED}_idx"][:, None] + np.arange(96)
        np.testing.assert_array_equal(data["test"][offsets].ravel(), x)
    t = np.arange(len(x))
    ramp = t / (len(x) - 1)
    result = {"slot": cfg.TEST + t, "baseline": x}
    for key, (mode, strength) in cfg.THERMAL_CASES.items():
        s = strength
        if mode == "random":
            result[key] = mu + (1 + .5 * s) * (x - mu)
        elif mode == "seasonal":
            result[key] = x - s * sigma * np.cos(2 * np.pi * t / len(x))
        elif mode == "progressive":
            result[key] = mu + (1 + .5 * s * ramp) * (x - mu) + s * ramp * sigma
        else:
            raise ValueError(mode)
    return pd.DataFrame(result)


def verify():
    for row in (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = row.split("  ", 1)
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Checksum mismatch: {name}")
    # Only test the non-price columns here. No placeholder prices are written.
    x, _ = matrices(np.full(N, np.nan))
    paths = thermal_scenarios()
    names = pd.read_csv(ROOT / "config/thermal_scenarios.csv").scenario.tolist()
    if paths.columns[1:].tolist() != names or not np.isfinite(paths.to_numpy()).all():
        raise ValueError("Thermal scenarios differ from the configuration")
    print(f"Files verified. {len(x):,} input slots, {len(paths):,} test slots, "
          f"{len(names) - 1} stress cases plus the baseline.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=["check", "thermal", "assemble"])
    args = parser.parse_args()
    if args.task == "check":
        verify()
        return
    LOCAL.mkdir(exist_ok=True)
    if args.task == "thermal":
        thermal_scenarios().to_csv(LOCAL / "thermal_annual.csv.gz", index=False,
                                   float_format="%.17g", lineterminator="\n")
        print("Wrote local/thermal_annual.csv.gz")
        return
    if not (LOCAL / "nyiso_15min.csv").is_file():
        parser.error("Run nyiso.py first to create local/nyiso_15min.csv.")
    price = load_slots(LOCAL / "nyiso_15min.csv")["price_USD_MWh"].to_numpy()
    primary, parent = matrices(price)
    np.save(LOCAL / "D_observed.npy", primary, allow_pickle=False)
    np.save(LOCAL / "observed.npy", parent, allow_pickle=False)
    print("Wrote local/D_observed.npy and local/observed.npy")
    print(f"Test rows: [{cfg.TEST}, {cfg.END}). All prices stay local.")


if __name__ == "__main__":
    main()
