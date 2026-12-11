"""Check H, step 0: the synthetic compound reach of test S3 written as a HEC-RAS project, plus our own v2 answers.

Output: hecras/synthetic/ (HEC-RAS project, run on GitHub's Windows runner) and hecras/synthetic/ours.csv
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "src/hydraulics")
sys.path.insert(0, "src/hydraulics/tests")
import step as st  # noqa: E402
import test_synthetic as t  # noqa: E402
from hecras_io import write_project  # noqa: E402

OUT = "hecras/synthetic"
S, P, C, K = 0.001, 1.5, 1.575, 20
FLOWS = [2.0, 10.0, 30.0, 60.0, 100.0, 200.0, 400.0, 800.0]

secs, beds = t.reach(t.compound(), S=S)
shape = t.compound()
raw = [shape(b) for b in beds]
crest = beds[K] + P
y, z, yl, yr = map(np.asarray, raw[K][:4])
cz = np.where((y >= yl) & (y <= yr), np.maximum(z, crest), z)
rs = write_project(OUT, "synth", [dict(y=r[0], z=r[1], yl=r[2], yr=r[3], n=r[4:7]) for r in raw], 100.0, FLOWS, S,
                   weir=dict(k=K, crest_y=y, crest_z=cz, coef=C, dist=45.0, width=10.0), title="synthetic S3")

rows = []
for Q in FLOWS:
    base, _ = st.profile(secs, Q, S, v2=True)
    ws, info = st.profile(secs, Q, S, weir=dict(k=K, crest=crest, C=C, submergence="fhwa", layout="v2"), v2=True)
    for k in range(len(secs)):
        rows.append(dict(Q=Q, k=k, rs=rs[k], ws_noweir=base[k], ws_weir=ws[k], mode=info[k] if k == K else ""))
pd.DataFrame(rows).to_csv(f"{OUT}/ours.csv", index=False)
print(sorted(os.listdir(OUT)))
