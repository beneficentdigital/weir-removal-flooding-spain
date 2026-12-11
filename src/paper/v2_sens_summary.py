"""Sensitivity summary for the v2 solver runs (post hoc): rise next to the weir (headwater section) at the 2-year flood
and at the largest modelled flow, central and range over the 19 settings; and every run on the common scale
(dh/P against h0/P) for the general-curve figure. Inputs: data/processed/hydraulics_v2/sens/<tag>/run_<site>.npz.
Output: exports/paper_v2/sensitivity.csv, sensitivity_points.csv
Usage: .venv-model/bin/python src/paper/v2_sens_summary.py
"""
import glob
import os

import numpy as np
import pandas as pd

SITES = {"N06": ("Villagonzalo", 258.2), "N10": ("Ribadesella", 161.4)}
PS = (0.5, 1.0, 1.5, 2.0, 2.5)
pts, rows = [], []
for d in sorted(glob.glob("data/processed/hydraulics_v2/sens/*")):
    tag = os.path.basename(d)
    for sid, (name, q2) in SITES.items():
        f = f"{d}/run_{sid}.npz"
        if not os.path.exists(f):
            continue
        z = np.load(f)
        pos, zb, Q = z["pos"], z["zb"], z["flows"]
        kw = int(np.argmin(np.abs(pos)))
        for P in PS:
            dh = z[f"P{P}"] - z["none"]
            h0 = z["none"][:, kw] - zb[kw]
            for i, q in enumerate(Q):
                pts.append(dict(setting=tag, site=name, P=P, Q=q, rise=dh[i, kw], h0=h0[i],
                                min_dh_reach=float(np.nanmin(dh[i]))))
pts = pd.DataFrame(pts)
pts.to_csv("exports/paper_v2/sensitivity_points.csv", index=False)
CEN = "C1.575_n0.04_0.045"
for (name, P), g in pts.groupby(["site", "P"]):
    q2 = dict(SITES.values())[name]
    for lab, qsel in (("2-year flood", lambda Q: np.argmin(np.abs(np.log(Q / q2)))), ("largest modelled", np.argmax)):
        vals = {}
        for tag, gg in g.groupby("setting"):
            gg = gg.sort_values("Q")
            vals[tag] = float(np.interp(np.log(q2), np.log(gg.Q), gg.rise)) if lab == "2-year flood" else gg.rise.iloc[-1]
        rows.append(dict(site=name, P=P, flow=lab, central=vals.get(CEN), lo=min(vals.values()), hi=max(vals.values()),
                         n_settings=len(vals)))
out = pd.DataFrame(rows)
out.to_csv("exports/paper_v2/sensitivity.csv", index=False)
print(out.round(2).to_string(index=False))
print("lowest with-minus-without anywhere on the reach, all settings, at or above the 2-year flood:")
for name, q2 in SITES.values():
    g = pts[(pts.site == name) & (pts.Q >= q2 * 0.95)]
    print(f"  {name}: {g.min_dh_reach.min():.3f} m; share of runs x flows below -0.05 m: {(g.min_dh_reach < -0.05).mean():.3f}")
