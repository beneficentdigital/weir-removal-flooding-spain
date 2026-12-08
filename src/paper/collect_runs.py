"""Collect every model run (central and sensitivity) into one table for the paper (post hoc).

For each site, weir height and parameter combination, and each of the 25 flows, records the rise next to the weir
(first section upstream), the no-weir flow depth there, the reach over which the weir raises the water by more than
0.05 m, the upstream bed slope, and the largest and smallest with-minus-without difference anywhere on the reach.
Inputs: data/processed/hydraulics/run_<site>.npz (from src/hydraulics/run.py).
Output: exports/paper/all_runs.csv
Usage (repo root): python3 src/paper/collect_runs.py
"""
import re

import numpy as np
import pandas as pd

H = "data/processed/hydraulics/"
SITES = {"N06": ("Villagonzalo", 258.2), "N10": ("Ribadesella", 161.4)}  # 2-year flood, GloFAS v4
rows = []
for sid, (name, q2) in SITES.items():
    z = np.load(H + f"run_{sid}.npz")
    pos, zb, Q = z["pos"], z["zb"], z["flows"]
    iw = np.where(pos < 0)[0]
    iw = iw[np.argmax(pos[iw])]  # first section upstream of the weir
    u = (pos <= -500) & (pos >= -8000)
    S = -np.polyfit(pos[u], zb[u], 1)[0]
    for k in z.files:
        m = re.match(r"P([\d.]+)_C([\d.]+)_n([\d.]+)_([\d.]+)_(V|free)", k)
        if not m:
            continue
        P, C, nch, nfp, mode = float(m[1]), float(m[2]), float(m[3]), float(m[4]), m[5]
        base = z[f"none_n{m[3]}_{m[4]}"]
        d = z[k] - base
        up_pos = pos[pos <= 0]
        for qi, q in enumerate(Q):
            up = d[qi][pos <= 0]
            reach = -up_pos[up > 0.05].min() if (up > 0.05).any() else 0.0
            rows.append(dict(site=name, P=P, C=C, nch=nch, nfp=nfp, mode=mode, Q=q, q2=q2, rise=d[qi][iw],
                             h0=base[qi][iw] - zb[iw], reach=reach, S=S,
                             maxrise_all=np.nanmax(d[qi]), minrise_all=np.nanmin(d[qi])))
pd.DataFrame(rows).to_csv("exports/paper/all_runs.csv", index=False)
print(len(rows), "rows")
