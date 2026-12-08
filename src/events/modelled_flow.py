"""Fetch GloFAS v4 daily discharge (via Open-Meteo Flood API) and validate it against ROEA gauges.

Usage: python src/events/modelled_flow.py
- Caches one JSON per gauge in data/raw/glofas/ (resumable; delete a file to refetch).
- For each gauge linked to a removal, compares GloFAS with measured daily flow over the overlap
  (1984 to Sept 2022):
    mean_ratio       GloFAS mean / gauge mean (>2 or <0.5 suggests the 5 km cell sits on another river)
    amax_spearman    rank correlation of annual maxima (does it get big vs small years right?)
    event_hit_rate   share of measured >=5-yr floods where GloFAS also shows a >=5-yr flood within 3 days
Output: data/processed/glofas_validation.csv
"""
import json
import os
import time

import numpy as np
import pandas as pd
import requests
from scipy.stats import genextreme, spearmanr

CACHE = "data/raw/glofas"
URL = "https://flood-api.open-meteo.com/v1/flood"
START, END = "1984-01-01", pd.Timestamp.today().strftime("%Y-%m-%d")
os.makedirs(CACHE, exist_ok=True)


def fetch(key, lat, lon):
    path = f"{CACHE}/{key}.json"
    if os.path.exists(path):
        return path
    for attempt in range(2):
        r = requests.get(URL, params={"latitude": lat, "longitude": lon, "daily": "river_discharge",
                                      "start_date": START, "end_date": END}, timeout=60)
        if r.status_code == 200:
            with open(path, "w") as f:
                f.write(r.text)
            time.sleep(3)  # stay well under the free-tier rate limit
            return path
        time.sleep(30 * (attempt + 1))
    raise RuntimeError(f"{key}: HTTP {r.status_code}")


def load(path):
    d = json.load(open(path))["daily"]
    return pd.Series(d["river_discharge"], index=pd.to_datetime(d["time"]), dtype=float)


def annual_max(s):
    wy = s.index.year + (s.index.month >= 10)
    return s.groupby(wy).max()


def main():
    gauges = pd.read_csv("data/processed/gauges.csv")
    linked = pd.read_csv("data/processed/removal_gauge.csv").indroea.unique()
    g = gauges[gauges.indroea.isin(linked)]
    for r in g.itertuples():
        try:
            fetch(f"gauge_{r.indroea}", r.lat, r.lon)
        except RuntimeError as e:  # hourly limit hit: validate what is cached, rerun later to fill in
            print("stopped fetching:", e)
            break

    q = pd.read_csv("data/raw/roea/DUERO/afliq.csv", sep=";", usecols=["indroea", "fecha", "caudal"])
    q["fecha"] = pd.to_datetime(q.fecha, format="%d/%m/%Y")
    ev = pd.read_csv("data/processed/gauge_events.csv", parse_dates=["peak_date"])

    rows = []
    for r in g.itertuples():
        if not os.path.exists(f"{CACHE}/gauge_{r.indroea}.json"):
            continue
        mod = load(f"{CACHE}/gauge_{r.indroea}.json")
        obs = q[q.indroea == r.indroea].set_index("fecha").caudal.dropna()
        both = pd.concat([obs.rename("obs"), mod.rename("mod")], axis=1).dropna()
        if len(both) < 365 * 10:
            continue
        am = pd.concat([annual_max(both.obs), annual_max(both["mod"])], axis=1).dropna()
        rho = spearmanr(am.iloc[:, 0], am.iloc[:, 1]).statistic
        # GloFAS's own 5-yr threshold, from its own annual maxima (full record)
        c, loc, sc = genextreme.fit(annual_max(mod.dropna()).values)
        mq5 = genextreme.ppf(0.8, c, loc, sc)
        big = ev[(ev.indroea == r.indroea) & (ev.return_period_yr >= 5) & (ev.peak_date >= both.index.min())]
        hits = sum(mod.loc[d - pd.Timedelta(days=3): d + pd.Timedelta(days=3)].max() >= mq5 for d in big.peak_date)
        rows.append({"indroea": r.indroea, "gauge": r.lugar, "upland_km2": r.UPLAND_SKM, "overlap_years": round(len(both) / 365, 1),
                     "mean_ratio": round(both["mod"].mean() / both.obs.mean(), 2), "amax_spearman": round(rho, 2),
                     "n_obs_5yr_events": len(big), "event_hit_rate": round(hits / len(big), 2) if len(big) else np.nan,
                     "glofas_q5": round(mq5, 1)})
    out = pd.DataFrame(rows).sort_values("upland_km2")
    out.to_csv("data/processed/glofas_validation.csv", index=False)
    out["size"] = pd.cut(out.upland_km2, [0, 300, 1000, 1e6], labels=["<300 km2", "300-1000", ">1000"])
    print(out.groupby("size", observed=True)[["amax_spearman", "event_hit_rate", "mean_ratio"]].median().round(2))
    print("gauges validated:", len(out))


if __name__ == "__main__":
    main()
