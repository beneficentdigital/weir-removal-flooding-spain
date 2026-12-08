"""Spain-wide backwater reach estimate (post hoc).

For the ENRR weirs removed 2016-2021 with a recorded height P and a measured bed slope S (data/processed/a6/sites.csv,
slope from MERIT Hydro over 5 km upstream), L0 = P / S. The upper estimate is 3.2 * L0, the largest ratio of modelled
reach (rise > 0.05 m, central runs, any flow) to L0 at the two model sites (see exports/paper/all_runs.csv).
Output: exports/paper/spain_reach.csv and a printed summary.
Usage (repo root): python3 src/paper/spain_reach.py   (after collect_runs.py)
"""
import numpy as np
import pandas as pd

runs = pd.read_csv("exports/paper/all_runs.csv")
c = runs[(runs["mode"] == "V") & (runs.C == 1.575) & (runs.nch == 0.04) & (runs.nfp == 0.045)].copy()
c["L0"] = c.P / c.S
ratio = c.groupby(["site", "P"]).apply(lambda g: g.reach.max() / g.L0.iloc[0])
print("max reach / L0 by site and height:\n", ratio.round(2))
UPPER = float(ratio.max())

s = pd.read_csv("data/processed/a6/sites.csv")
k = s[(s.height_m > 0) & (s.bed_slope > 0)].copy()
k["L0_m"] = k.height_m / k.bed_slope
k["upper_m"] = k.L0_m * UPPER
k[["code", "name", "river", "dh", "height_m", "year", "bed_slope", "L0_m", "upper_m"]].to_csv("exports/paper/spain_reach.csv", index=False)
print(f"n = {len(k)} (of {len(s)}); upper factor = {UPPER:.2f}")
print("median L0 (m):", round(k.L0_m.median()))
for t in (500, 1000, 3000):
    print(f"under {t} m: typical {np.mean(k.L0_m <= t) * 100:.0f} %, upper {np.mean(k.upper_m <= t) * 100:.0f} %")
print("height <= 2 m:", int((k.height_m <= 2).sum()), "; median slope:", round(k.bed_slope.median(), 4))
