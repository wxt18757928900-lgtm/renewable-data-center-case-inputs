"""Optional independent preprocessing checks against the released input files."""
import argparse
from pathlib import Path

import config as cfg
import numpy as np
import pandas as pd

from prepare import LOCAL, N, NOISE, PROCESSED, load_slots


def elia(directory):
    """Aggregate national quarter-hour observations before capacity normalization."""
    datasets = []
    for code in ("ods031", "ods032"):
        years = []
        for year in (2022, 2023, 2024):
            frame = pd.read_csv(directory / f"{code}_{year}_UTC.csv", sep=";")
            if "resolutioncode" in frame:
                frame = frame[frame.resolutioncode == "PT15M"]
            frame["datetime"] = pd.to_datetime(frame["datetime"], utc=True)
            cols = ["measured", "monitoredcapacity"]
            if code == "ods031":
                group = frame.groupby("datetime")
                if not group.size().eq(5).all():
                    raise ValueError("Need the five Belgian wind groups per timestamp")
                # Negative regional measurements enter the sum before clipping.
                result = group[cols].sum(min_count=5)
            else:
                result = frame[frame.region == "Belgium"].set_index("datetime")[cols]
            years.append(result.sort_index())
        data = pd.concat(years)
        if not data.index.is_unique:
            raise ValueError("Duplicate national measurements")
        ix = pd.date_range("2022-01-02 23:00", periods=N, freq="15min", tz="UTC")
        cap = data.monitoredcapacity.ffill().loc[ix]
        power = data.measured.loc[ix].copy()
        if code == "ods032":
            missing = power.index[power.isna()].tz_convert("Europe/Brussels")
            if not ((missing.hour == 23) & (missing.minute == 45)).all():
                raise ValueError("Unexpected PV gap")
            power = power.fillna(0)
        if not (cap > 0).all() or not np.isfinite(power).all():
            raise ValueError("Invalid renewable observations")
        datasets.append(np.clip((power / cap).to_numpy(), 0, 1))
    parental = np.column_stack(datasets) * [20., 10.]
    output = np.column_stack((parental * cfg.SCALE["D"], parental / [20., 10.]))
    names = ["wind_MW", "pv_MW", "wind_cf", "pv_cf"]
    return pd.DataFrame(output, columns=names)


def fugaku(directory):
    """Integrate allocated core-seconds over the interval preceding each release."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    first = pd.Timestamp("2021-03-03 00:00").value // 10**9 - 900
    steps = np.zeros((7, N + 1), dtype=np.int64)
    partial = np.zeros_like(steps)
    for month in pd.period_range("2021-03", "2024-04", freq="M"):
        name = month.strftime("%y_%m")
        path = directory / (name + ".parquet")
        if not path.exists():
            path = directory / (name + ".occupancy.parquet")
        # Only these three non-identifying fields are needed.
        table = pq.read_table(path, columns=["cnumat", "sdt", "edt"])
        cores = table["cnumat"].to_numpy().astype(np.int64)
        if (cores <= 0).any() or (cores % 48).any():
            raise ValueError(f"Unexpected core count in {name}")
        tier = np.searchsorted(cfg.NODE_CUTS, cores // 48, side="left")
        # Parse source clock readings as JST, with the same wall-clock origin.
        for col, sign in (("sdt", 1), ("edt", -1)):
            time = pc.strptime(table[col], format="%Y-%m-%d %H:%M:%S+09", unit="s")
            seconds = time.cast(pa.int64()).to_numpy() - first
            idx, offset = np.divmod(np.clip(seconds, 0, N * 900), 900)
            np.add.at(steps, (tier, idx), sign * cores)
            np.add.at(partial, (tier, idx), -sign * cores * offset)
    utilization = (steps.cumsum(axis=1) * 900 + partial)[:, :N].T / (158976 * 48 * 900)
    frame = pd.DataFrame({"interactive_u": utilization[:, 0]})
    for i, h in enumerate(cfg.WINDOWS, 1):
        frame[f"work_{h}h_DC_h"] = utilization[:, i] * .25
    return frame


def thermal():
    """Estimate the rack regression, resample continuous 96-slot blocks, build errors."""
    data = pd.read_csv(NOISE.with_name("rack_15min.csv.gz"), parse_dates=["time_local"],
                       float_precision="round_trip").set_index("time_local")
    design = data[["outlet_start_C", "it_kW", "inlet_mean_C"]].to_numpy()
    design = np.column_stack((design, np.ones(len(data))))
    end = data.outlet_end_C.to_numpy()
    fit = data.index < "2023-01-01"
    theta = np.linalg.lstsq(design[fit], end[fit], rcond=None)[0]
    eps = pd.Series(end - design @ theta, index=data.index)
    sections = {"train": eps.loc["2023-01-01":"2023-01-14"],
                "cal": eps.loc["2023-01-15":"2023-01-21"],
                "dev": eps.loc["2023-01-22":"2023-01-31"],
                "test": eps.loc["2023-02"]}
    a = {}
    for key, part in sections.items():
        a[key] = part.to_numpy()
        stamps = part.index.to_numpy()
        continuous = stamps[95:] - stamps[:-95] == np.timedelta64(95 * 15, "m")
        a[key + "_starts"] = np.flatnonzero(continuous)
    a["mu"] = a["train"].mean()
    a["sigma"] = a["train"].std(ddof=0)

    def sample(pool, days, seed, path_key, idx_key):
        starts = np.random.default_rng(seed).choice(a[pool + "_starts"], days)
        a[path_key] = a[pool][starts[:, None] + np.arange(96)].ravel()
        a[idx_key] = starts

    sample("cal", 60, 739018, "cal_path", "cal_selected")
    sample("dev", 152, 739019, "dev_path", "dev_selected")
    for seed in range(cfg.SEED, cfg.SEED + 3):
        sample("test", 365, seed, str(seed), f"{seed}_idx")
    windows = np.lib.stride_tricks.sliding_window_view(a["train"], 96)
    errors = windows[a["train_starts"]].copy()
    for h in range(1, 96):
        errors[:, h] += cfg.PHYSICS["thermal_inertia"] * errors[:, h - 1]
    a["errors"] = errors
    return a


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--elia", type=Path, help="six historical Belgian CSV exports")
    cli.add_argument("--fdata", type=Path, help="monthly Fugaku Parquet files")
    cli.add_argument("--thermal", action="store_true", help="use the released rack aggregates")
    args = cli.parse_args()
    if not any(vars(args).values()):
        cli.error("Choose --elia DIR, --fdata DIR and/or --thermal")
    destination = LOCAL / "rebuilt"
    destination.mkdir(parents=True, exist_ok=True)
    for directory, function, name in ((args.elia, elia, "renewables.csv.gz"),
                                      (args.fdata, fugaku, "workload.csv.gz")):
        if not directory:
            continue
        frame = function(directory)
        reference = load_slots(PROCESSED / name)
        np.testing.assert_allclose(frame[reference.columns].to_numpy(), reference.to_numpy(),
                                   rtol=0, atol=1e-12)
        frame.to_csv(destination / name, index_label="slot", float_format="%.17g",
                     lineterminator="\n")
        print(f"{name}: {len(frame):,} rows match the release")
    if args.thermal:
        produced = thermal()
        with np.load(NOISE, allow_pickle=False) as reference:
            if set(produced) != set(reference.files):
                raise ValueError("The thermal archive has different fields")
            for key, value in produced.items():
                # Linear algebra libraries can differ slightly in a least-squares fit.
                np.testing.assert_allclose(value, reference[key], atol=1e-9, rtol=0, err_msg=key)
        np.savez(destination / "noise.npz", **produced)
        print(f"noise.npz: {len(produced)} arrays match the release")


if __name__ == "__main__":
    main()
