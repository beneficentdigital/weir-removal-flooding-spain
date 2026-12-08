"""Extra water held upstream of a weir in a flood (post hoc).

For each site, flood and weir height: the difference in wetted cross-section area with and without the weir,
summed over the reach upstream (100 m sections), central settings; also expressed as minutes of the flood flow.
Flows: GloFAS v4 2-, 10- and 100-year flows.
Output: exports/paper/storage.csv
Usage (repo root): python3 src/paper/storage.py
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "src/hydraulics")
from run import build_sections  # noqa: E402
from step import profile  # noqa: E402

OUT = "data/processed/hydraulics"
SITES = [("N06", "Villagonzalo", [("2-year", 258.2), ("10-year", 568.4), ("100-year", 1098.8)]),
         ("N10", "Ribadesella", [("2-year", 161.4), ("10-year", 228.7), ("100-year", 268.1)])]
rows = []
for sid, name, floods in SITES:
    g = dict(np.load(f"{OUT}/geom_{sid}.npz"))
    zb, B, S = g["_zb"], float(g["_B"]), float(g["_S_down"])
    secs, _ = build_sections(g, zb, B, 0.04, 0.045)
    kw = int(np.argmin(np.abs(g["pos"])))
    for lab, Q in floods:
        base, _ = profile(secs, Q, S)
        for P in (1.0, 2.5):
            ws, _ = profile(secs, Q, S, weir=dict(k=kw, crest=zb[kw] + P, C=1.575, submergence=True))
            vol = sum(max(secs[k].props(ws[k])[0].sum() - secs[k].props(base[k])[0].sum(), 0) * 100 for k in range(kw + 1))
            rows.append(dict(site=name, flood=lab, Q=Q, P=P, rise=ws[kw] - base[kw], extra_volume_m3=vol, minutes=vol / Q / 60))
df = pd.DataFrame(rows)
df.to_csv("exports/paper/storage.csv", index=False)
print(df.round(2).to_string())
