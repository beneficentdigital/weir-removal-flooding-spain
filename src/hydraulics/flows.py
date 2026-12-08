"""Flow sweep and flood-flow markers per site (analysis-plan.md, Addendum 3 and its 2026-11-26 amendment).

Sweep: 25 flows log-spaced from the median daily flow to twice the largest daily flow in any source.
  The median daily flow is the lower of the available sources' medians (so the low-flow end is covered).
Markers: Q2, Q10, Q100 from a GEV fit to water-year (Oct-Sep) annual maxima of daily mean flow, per source:
  - GloFAS v4 (Open-Meteo); requested from 1984 but values start in July 1997, so water years 1998 on
  - gauge (ROEA), record length stated; scaled to the site by catchment area where the gauge is not at it
  plus the largest recorded daily flow per source.
Manlleu (N04): the GloFAS cell is on the Ter below the Gurri confluence (HydroRIVERS 1413.3 km2);
  flows are scaled to the Gurri (246.3 km2) by catchment area, as registered.
Output: data/processed/hydraulics/flows.csv (sweep), flow_markers.csv
"""
import json

import numpy as np
import pandas as pd
from scipy.stats import genextreme

OUT = "data/processed/hydraulics"
PRIMARY = ["N04", "N05", "N06", "N07", "N10"]
GLOFAS_SCALE = {"N04": 246.3 / 1413.3}


def water_year_max(q):
    wy = q.index.year + (q.index.month >= 10)
    g = q.groupby(wy)
    n = g.count()
    return g.max()[n >= 330]  # complete water years only


def gev_q(amax, T):
    c, loc, scale = genextreme.fit(amax.values)
    return {f"Q{t}": float(genextreme.ppf(1 - 1 / t, c, loc, scale)) for t in T}


def main():
    links = pd.read_csv("data/processed/site_gauge_v2.csv").set_index("site_id")
    gd = pd.read_csv("data/processed/site_gauge_daily.csv", parse_dates=["date"])
    sweep, marks = [], []
    for sid in PRIMARY:
        src = {}
        d = json.load(open(f"data/raw/glofas_long/{sid}.json"))["daily"]
        q = pd.Series(d["river_discharge"], index=pd.to_datetime(d["time"])).dropna() * GLOFAS_SCALE.get(sid, 1.0)
        src[f"GloFAS {q.index.min().year}-{q.index.max().year}"] = q
        g = gd[gd.site_id == sid].set_index("date").gauge_q_m3s.dropna()
        if len(g):
            ratio = links.loc[sid, "area_ratio"]  # gauge area / site area
            gq = g / ratio
            src[f"gauge {links.loc[sid, 'gauge']} {g.index.min().year}-{g.index.max().year}"] = gq
        qmed = min(float(s.median()) for s in src.values())
        qmax = max(float(s.max()) for s in src.values())
        flows = np.geomspace(qmed, 2 * qmax, 25)
        sweep += [{"site_id": sid, "i": i, "Q": round(f, 3)} for i, f in enumerate(flows)]
        for name, s in src.items():
            am = water_year_max(s)
            row = {"site_id": sid, "source": name, "years": len(am), "median_daily": round(float(s.median()), 2),
                   "max_daily": round(float(s.max()), 1)}
            if len(am) >= 5:
                row.update({k: round(v, 1) for k, v in gev_q(am, [2, 10, 100]).items()})
            marks.append(row)
    pd.DataFrame(sweep).to_csv(f"{OUT}/flows.csv", index=False)
    m = pd.DataFrame(marks)
    m.to_csv(f"{OUT}/flow_markers.csv", index=False)
    print(m.to_string(index=False))


if __name__ == "__main__":
    main()
