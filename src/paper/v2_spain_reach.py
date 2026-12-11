"""Spain-wide backwater reach estimate with the v2 / HEC-RAS results (post hoc; v1: src/paper/spain_reach.py).

For the ENRR weirs removed 2016-2021 with a recorded height P and a measured bed slope S (v1 list exports/paper/spain_reach.csv, from data/processed/a6/sites.csv,
MERIT Hydro over 5 km upstream): L0 = P / S. The upper estimate is F x L0, F = the largest ratio of modelled reach
(rise > 0.05 m without a break from the weir, HEC-RAS with the weir as a cross-section, any flow) to L0 at the two model sites, S the upstream bed
slope of the model reach (exports/paper_v2/slopes.csv). Also the ratio at the 2-year flood.
Output: exports/paper_v2/spain_reach.csv, spain_reach_factor.csv; printed summary.
Usage: .venv-model/bin/python src/paper/v2_spain_reach.py   (after v2_study.py)
"""
import numpy as np
import pandas as pd

D = "exports/paper_v2"
rch = pd.read_csv(f"{D}/reach_by_flow.csv").merge(pd.read_csv(f"{D}/slopes.csv"), on="site")
rch["L0"] = rch.P / rch.S_up
q2 = {"Villagonzalo": 258.2, "Ribadesella": 161.4}
rows = []
for (site, P), g in rch.groupby(["site", "P"]):
    L0 = g.L0.iloc[0]
    g2 = g.iloc[[int(np.argmin(np.abs(np.log(g.Q / q2[site]))))]]
    rows.append(dict(site=site, P=P, L0_m=L0, max_reach_m=g.reach_contig_hecras_energy.max(),
                     ratio_max=g.reach_contig_hecras_energy.max() / L0, ratio_2yr=float(g2.reach_contig_hecras_energy.iloc[0]) / L0))
fac = pd.DataFrame(rows)
fac.to_csv(f"{D}/spain_reach_factor.csv", index=False)
print(fac.round(2).to_string(index=False))
UPPER = float(fac.ratio_max.max())

# the 161 weirs with height and slope, as listed by v1 (exports/paper/spain_reach.csv, from data/processed/a6/sites.csv)
s = pd.read_csv("exports/paper/spain_reach.csv")
k = s[(s.height_m > 0) & (s.bed_slope > 0)].copy()
k["L0_m"] = k.height_m / k.bed_slope
k["upper_m"] = k.L0_m * UPPER
k[["code", "name", "river", "dh", "height_m", "year", "bed_slope", "L0_m", "upper_m"]].to_csv(f"{D}/spain_reach.csv",
                                                                                                index=False)
print(f"n = {len(k)} (of {len(s)}); upper factor = {UPPER:.2f}")
print("median L0 (m):", round(k.L0_m.median()), "; median upper (m):", round(k.upper_m.median()))
for t in (500, 1000, 3000):
    print(f"under {t} m: typical {np.mean(k.L0_m <= t) * 100:.0f} %, upper {np.mean(k.upper_m <= t) * 100:.0f} %")
