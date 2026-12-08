"""Flight dates of PNOA LiDAR point clouds (.laz), from the points' GPS times.

PNOA LAZ use Adjusted Standard GPS Time (global encoding bit 0 set): t = GPS seconds - 1e9.
GPS epoch 1980-01-06; GPS-UTC offset 18 s since 2017 (negligible at day resolution).
Prints, per file: header creation date, and the days with points (with point counts).

usage: python laz_dates.py FILE.laz [...]
"""
import sys
from datetime import datetime, timedelta

import laspy
import numpy as np

EPOCH = datetime(1980, 1, 6)


def flight_days(f):
    """{date: point count} from the points' GPS times, or None when only GPS week time is stored."""
    with laspy.open(f) as r:
        h = r.header
        days = {}
        for pts in r.chunk_iterator(2_000_000):
            raw = np.asarray(pts.gps_time)
            # Some PNOA files (written by Global Mapper) leave the encoding flag unset although the
            # values are adjusted standard GPS time. Week seconds never exceed 604,800, so judge by value.
            adjusted = bool(h.global_encoding.gps_time_type) or raw.max() > 604_800
            # Values above 1e9 are already full GPS seconds (seen in some PNOA tiles); else adjusted (-1e9).
            t = raw if raw.min() > 1e9 else raw + 1e9
            if not adjusted:
                return None
            d = (t // 86400).astype(np.int64)
            u, c = np.unique(d, return_counts=True)
            for k, n in zip(u, c):
                days[k] = days.get(k, 0) + n
    return {(EPOCH + timedelta(days=int(k))).date(): int(n) for k, n in sorted(days.items())}


if __name__ == "__main__":
    for f in sys.argv[1:]:
        with laspy.open(f) as r:
            h = r.header
        days = flight_days(f)
        if days is None:
            print(f"{f}: GPS week time only, cannot date")
            continue
        out = ", ".join(f"{k} ({n:,} pts)" for k, n in days.items())
        print(f"{f.split('/')[-1]}: header date {h.creation_date}; points {h.point_count:,}; flown {out}")
