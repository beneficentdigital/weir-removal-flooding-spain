"""Per-weir reach estimate for the site map: exports/paper_v2/spain_reach.csv -> site/src/data/reach.json.
L0 = height / bed slope (median 92 m, as in the working paper); upper = 2.9 x L0 (largest modelled ratio, paper v2). Rounded for display.
Usage (repo root): python3 src/story/build_reach.py
"""
import json
import pandas as pd

d = pd.read_csv("exports/paper_v2/spain_reach.csv")
r10 = lambda v: int(round(v / 10.0) * 10) if v < 1000 else int(round(v / 100.0) * 100)
out = {f"E{c}": [max(10, r10(a)), max(10, r10(b))] for c, a, b in zip(d.code, d.L0_m, d.upper_m)}
json.dump(out, open("site/src/data/reach.json", "w"), separators=(",", ":"))
print(len(out), "weirs")
