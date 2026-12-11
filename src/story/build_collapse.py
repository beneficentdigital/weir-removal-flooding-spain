"""Common-scale curves for the site's 'why' explainer (paper v2 Fig. 4, HEC-RAS central settings only):
x = flow depth at the weir without it / weir height (h0/P), y = how much lower the water is without the weir / P.
exports/paper_v2/rise_by_flow.csv -> site/src/data/collapse.json. Usage (repo root): python3 src/story/build_collapse.py
"""
import json
import pandas as pd

d = pd.read_csv("exports/paper_v2/rise_by_flow.csv")
out = []
for (site, P), g in d.groupby(["site", "P"]):
    g = g.sort_values("Q")
    pts = [[round(h0 / P, 4), round(max(r, 0.0) / P, 4)] for h0, r in zip(g.h0_hecras, g.rise_hecras_energy) if h0 > 0]
    out.append({"site": site, "P": float(P), "pts": pts})
print("min central rise at the weir (m):", round(d.rise_hecras_energy.min(), 4))
json.dump(out, open("site/src/data/collapse.json", "w"), separators=(",", ":"))
print(len(out), "curves")
