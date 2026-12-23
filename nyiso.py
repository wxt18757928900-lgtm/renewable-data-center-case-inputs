"""Fetch P-24A on request, then prepare the price column in a local directory."""
import argparse
import shutil
import time
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np
import pandas as pd

BASE = "https://mis.nyiso.com/public/csv/realtime/"
LOCAL = Path(__file__).resolve().parent / "local"
FILES = tuple(f"{y}{m:02d}01realtime_zone_csv.zip"
              for y in range(2022, 2025) for m in range(1, 13))


def download(folder):
    """Download missing official monthly ZIPs sequentially. Keep inputs local."""
    folder.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        target = folder / name
        if target.is_file():
            continue
        temp = target.with_suffix(".zip.part")
        print("Retrieving", name, flush=True)
        with urlopen(BASE + name, timeout=90) as response, temp.open("wb") as out:
            shutil.copyfileobj(response, out)
        with ZipFile(temp) as z:
            if not any(f.endswith("realtime_zone.csv") for f in z.namelist()):
                raise ValueError(f"Unexpected archive: {name}")
        temp.replace(target)
        time.sleep(1)


def aggregate(folder):
    """Return 105,024 NYC LBMPs, weighted by actual interval duration."""
    missing = [name for name in FILES if not (folder / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing {len(missing)} P-24A files, first: {missing[0]}")
    rows = []
    for name in FILES:
        with ZipFile(folder / name) as archive:
            for member in sorted(archive.namelist()):
                if not member.endswith("realtime_zone.csv"):
                    continue
                # Preserve original row order across the fall clock change.
                with archive.open(member) as daily:
                    rows.extend(line for line in daily if b",61761," in line)
    frame = pd.read_csv(BytesIO(b"".join(rows)), header=None, usecols=[0, 1, 2, 3])
    if not (frame[1].eq("N.Y.C.") & frame[2].eq(61761)).all():
        raise ValueError("Expected only New York City (PTID 61761)")
    stamps = pd.DatetimeIndex(pd.to_datetime(frame[0], format="%m/%d/%Y %H:%M:%S"))
    utc = stamps.tz_localize("America/New_York", ambiguous="infer").tz_convert("UTC")
    price = frame[3].to_numpy(dtype=float)
    if not np.isfinite(price).all() or not utc.is_unique or not utc.is_monotonic_increasing:
        raise ValueError("Invalid or unordered NYC data")

    # P-24A timestamps mark interval ends. The case grid uses fixed UTC-05.
    edges = pd.date_range("2022-01-01 05:00", "2025-01-01 05:00", freq="15min", tz="UTC")
    ends = np.r_[edges[0].value, utc.as_unit("ns").asi8]
    stops = edges.as_unit("ns").asi8
    if not (ends[0] < ends[1] and ends[-1] == stops[-1]):
        raise ValueError("Unexpected source time coverage")
    cuts = np.searchsorted(ends, stops)
    if not np.array_equal(ends[cuts], stops):
        raise ValueError("A required quarter-hour boundary is missing")
    seconds = np.diff(ends) // 1_000_000_000
    if not np.all(np.add.reduceat(seconds, cuts[:-1]) == 900):
        raise ValueError("Incomplete quarter-hour")
    weighted = np.add.reduceat(price * seconds, cuts[:-1]) / 900
    # Keep January 3, 2022 onward. Apply the nonnegative floor after aggregation.
    return np.maximum(0.0, weighted[2 * 96:])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", type=Path, default=LOCAL / "nyiso",
                        help="directory containing all 36 original monthly ZIPs")
    parser.add_argument("--download", action="store_true",
                        help="retrieve missing ZIPs directly from NYISO before processing")
    parser.add_argument("--urls", action="store_true", help="only list the official URLs")
    args = parser.parse_args()
    if args.urls:
        for name in FILES:
            print(BASE + name)
        return
    if args.download:
        download(args.archives)
    price = aggregate(args.archives)
    LOCAL.mkdir(exist_ok=True)
    pd.DataFrame({"slot": np.arange(len(price)), "price_USD_MWh": price}).to_csv(
        LOCAL / "nyiso_15min.csv", index=False, float_format="%.17g", lineterminator="\n")
    print(f"Prepared {len(price):,} local price observations in local/nyiso_15min.csv")


if __name__ == "__main__":
    main()
