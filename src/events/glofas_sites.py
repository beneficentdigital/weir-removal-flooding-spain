"""GloFAS v4 daily discharge at each picked site, choosing the right 5 km cell (Open-Meteo Flood API).

Cell choice: probe a 3x3 block of GloFAS cells (0.05 deg) around the site for one year and keep the
cell whose mean flow is closest (in log terms) to HydroRIVERS' long-term mean flow for the site's
river segment. Then fetch START..today for that cell. One consistent flow source before and after
removal is what the flood-vs-flow curves need.

Rate limits: long requests count as many calls. On HTTP 429 the script waits (up to ~70 min) and
resumes. Cache: data/raw/glofas/site_<site_id>_*.json
Output: data/processed/glofas_sites.csv (site_id, date, q_m3s), data/processed/glofas_cells.csv
"""
import json
import os
import time

import geopandas as gpd
import numpy as np
import pandas as pd
import requests

URL = "https://flood-api.open-meteo.com/v1/flood"
START = "2010-01-01"
CACHE = "data/raw/glofas"
os.makedirs(CACHE, exist_ok=True)


def get(path, lat, lon, start, end):
    if os.path.exists(path):
        return json.load(open(path))
    waited = 0
    while True:
        r = requests.get(URL, params={"latitude": lat, "longitude": lon, "daily": "river_discharge",
                                      "start_date": start, "end_date": end, "cell_selection": "nearest"}, timeout=90)
        if r.status_code == 200:
            open(path, "w").write(r.text)
            time.sleep(2)
            return r.json()
        if r.status_code == 429 and waited < 4200:
            print("rate limited; waiting 5 min", flush=True)
            time.sleep(300)
            waited += 300
            continue
        raise RuntimeError(f"{path}: HTTP {r.status_code} {r.text[:120]}")


sites = pd.read_csv("data/processed/picked_sites_v2.csv")
riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_spain_bbox.gpkg").to_crs(25830)
pts = gpd.GeoDataFrame(sites, geometry=gpd.points_from_xy(sites.lon, sites.lat), crs=4326).to_crs(25830)

cells, series = [], []
end = pd.Timestamp.today().strftime("%Y-%m-%d")
for s in pts.itertuples():
    near = riv[riv.intersects(s.geometry.buffer(400))]
    seg = near.loc[near.UPLAND_SKM.idxmax()]
    target = seg.DIS_AV_CMS
    best = None
    for dy in (-0.05, 0, 0.05):
        for dx in (-0.05, 0, 0.05):
            la, lo = round(s.lat + dy, 3), round(s.lon + dx, 3)
            d = get(f"{CACHE}/site_{s.site_id}_probe_{la}_{lo}.json", la, lo, "2019-01-01", "2019-12-31")
            q = np.array([v for v in d["daily"]["river_discharge"] if v is not None])
            m = q.mean() if len(q) else np.nan
            err = abs(np.log((m + 0.01) / (target + 0.01))) if np.isfinite(m) else np.inf
            if best is None or err < best[0]:
                best = (err, la, lo, m, d["latitude"], d["longitude"])
    err, la, lo, m, glat, glon = best
    cells.append({"site_id": s.site_id, "site_town": s.site_town, "hydrorivers_mean_m3s": round(target, 2),
                  "glofas_2019_mean_m3s": round(m, 2), "ratio": round((m + .01) / (target + .01), 2),
                  "cell_lat": glat, "cell_lon": glon})
    d = get(f"{CACHE}/site_{s.site_id}_full.json", la, lo, START, end)
    series.append(pd.DataFrame({"site_id": s.site_id, "date": d["daily"]["time"], "q_m3s": d["daily"]["river_discharge"]}))
    print(s.site_id, s.site_town, "cell ratio", cells[-1]["ratio"], flush=True)

pd.DataFrame(cells).to_csv("data/processed/glofas_cells.csv", index=False)
pd.concat(series).to_csv("data/processed/glofas_sites.csv", index=False)
print("done")
