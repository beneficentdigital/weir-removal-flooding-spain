"""Sensitivity runs with the v2 solver (Addendum 7), the same parameter grid as the v1 paper (post hoc for v2).

Weir coefficient C 1.44 or 1.71, channel Manning n 0.030 / 0.040 / 0.050, floodplain n 0.035 / 0.045 / 0.070:
18 combinations, plus the central setting (C 1.575, 0.040, 0.045), each over P 0.5-2.5 m and the 25 flows. FHWA
submergence (v2). Each combination rebuilds its own geometry (bed lowering and section cut depend on n), exactly as
src/hydraulics/run_v2.py does for the central run. HEC-RAS is not rerun for these: the v2 solver passed check H.
Output: data/processed/hydraulics_v2/sens/<tag>/run_<site>.npz (+ structures/sections CSVs). No HEC-RAS files.
Usage: .venv-model/bin/python src/paper/v2_sensitivity.py N06 N10
"""
import itertools
import os
import sys

import pandas as pd

sys.path.insert(0, "src/hydraulics")
import run_v2  # noqa: E402

SITES = sys.argv[1:] or ["N06", "N10"]
BASE = "data/processed/hydraulics_v2/sens"
COMBOS = [(1.575, 0.040, 0.045)] + list(itertools.product([1.44, 1.71], [0.030, 0.040, 0.050], [0.035, 0.045, 0.070]))

run_v2.write_project = lambda *a, **k: list(range(10000))  # no HEC-RAS projects for sensitivity runs
_to_csv = pd.DataFrame.to_csv


def to_csv(self, path=None, *a, **k):
    if isinstance(path, str) and path.startswith("hecras/"):
        return None  # ours.csv for HEC-RAS comparison: not written for sensitivity runs
    return _to_csv(self, path, *a, **k)


pd.DataFrame.to_csv = to_csv
for C, nch, nfp in COMBOS:
    tag = f"C{C}_n{nch}_{nfp}"
    run_v2.C, run_v2.NCH, run_v2.NFP = C, nch, nfp
    run_v2.OUT = f"{BASE}/{tag}"
    os.makedirs(run_v2.OUT, exist_ok=True)
    for sid in SITES:
        if os.path.exists(f"{run_v2.OUT}/run_{sid}.npz"):
            continue
        print(tag, end=" ", flush=True)
        run_v2.site(sid)
