"""Summarise the with/without-weir runs by the Addendum 3 reading rules.

Per site and weir height P, at the lowest Q2 among the flow sources (log-interpolated on the sweep):
  central value (C = midpoint 1.575, n_ch 0.040, n_fp 0.045, Villemonte) and the range over the
  sensitivity set (C, n_ch, n_fp, submergence) for that P; across all P as well.
Check 1: elevation-model water-surface step across the weir (mean centre elevation 0-500 m upstream minus
  0-500 m downstream) vs the modelled step at the median daily flow (ws at the weir section minus ws one
  section downstream), with the weir minus without.
Output: data/processed/hydraulics/results.csv, check_weir_step.csv
        (with --terrain mdt02: results_mdt02.csv, check_weir_step_mdt02.csv; Amendment 4 sites only)
"""
import sys

import numpy as np
import pandas as pd

OUT = "data/processed/hydraulics"
SITES = {"N04": "Manlleu", "N05": "Badajoz", "N06": "Villagonzalo", "N07": "La Bañeza", "N10": "Ribadesella"}
CENTRAL_C = 1.575
NEG = 0.05
TAG = "_" + sys.argv[2] if sys.argv[1:2] == ["--terrain"] and sys.argv[2] != "fabdem" else ""
if TAG:
    SITES = {k: v for k, v in SITES.items() if k in ("N05", "N06", "N10")}


def at_q(df, q, col):
    """log-Q interpolation of a column on the sweep, per combination."""
    keys = ["P", "C", "nch", "nfp", "subm"]
    out = []
    for k, g in df.groupby(keys, dropna=False):
        g = g.sort_values("Q")
        out.append(dict(zip(keys, k), **{col: float(np.interp(np.log(q), np.log(g.Q), g[col]))}))
    return pd.DataFrame(out)


marks = pd.read_csv(f"{OUT}/flow_markers.csv")
rows, checks = [], []
for sid, name in SITES.items():
    df = pd.read_csv(f"{OUT}/summary_{sid}{TAG}.csv")
    q2 = marks[marks.site_id == sid].Q2.min()
    a = at_q(df, q2, "dh_weir").merge(at_q(df, q2, "dh_town_max")).merge(at_q(df, q2, "reach_m"))
    reg = a[np.isclose(a.C, 1.44) | np.isclose(a.C, 1.71)]
    for P, g in a.groupby("P"):
        c = g[np.isclose(g.C, CENTRAL_C) & np.isclose(g.nch, 0.04) & np.isclose(g.nfp, 0.045) & (g.subm == True)].iloc[0]  # noqa: E712
        s = reg[reg.P == P]
        sv = s[s.subm == True]  # noqa: E712
        sf = s[s.subm == False]  # noqa: E712
        rows.append({"site_id": sid, "site": name, "Q2_lowest": q2, "P": P,
                     "dh_weir_central": c.dh_weir, "dh_weir_min": s.dh_weir.min(), "dh_weir_max": s.dh_weir.max(),
                     "dh_town_central": c.dh_town_max, "dh_town_min": s.dh_town_max.min(), "dh_town_max": s.dh_town_max.max(),
                     "dh_town_max_free": sf.dh_town_max.max(), "dh_town_max_villemonte": sv.dh_town_max.max(),
                     "reach_central_m": c.reach_m, "reach_min_m": s.reach_m.min(), "reach_max_m": s.reach_m.max(),
                     "town_negligible_all": bool((s.dh_town_max < NEG).all()) if s.dh_town_max.notna().any() else None})
    # check 1
    g = np.load(f"{OUT}/geom_{sid}{TAG}.npz")
    r = np.load(f"{OUT}/run_{sid}{TAG}.npz")
    pos = g["pos"]
    zc = g["Z"][np.arange(len(pos)), g["cen"]]
    kw = int(np.argmin(np.abs(pos)))
    dem_step = zc[(pos < 0) & (pos >= -500)].mean() - zc[(pos > 0) & (pos <= 500)].mean()
    for key in r.files:
        if not key.startswith("P") or "C1.575" not in key:
            continue
        ws = r[key]
        step_w = ws[0, kw] - ws[0, kw + 1]
        checks.append({"site_id": sid, "P": float(key.split("_")[0][1:]), "dem_step_m": round(dem_step, 2),
                       "model_step_median_flow_m": round(step_w, 2)})

res = pd.DataFrame(rows)
res.to_csv(f"{OUT}/results{TAG}.csv", index=False)
ch = pd.DataFrame(checks).drop_duplicates(["site_id", "P"])
ch.to_csv(f"{OUT}/check_weir_step{TAG}.csv", index=False)
pd.set_option("display.width", 250)
print(res.round(3).to_string(index=False))
print(ch.pivot(index="site_id", columns="P", values="model_step_median_flow_m").assign(dem_step=ch.groupby("site_id").dem_step_m.first()))
