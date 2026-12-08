"""Link each picked site (v2) to a measured ROEA gauge on the same flow path, and save its daily flow.

Gauge must be on the site's river within MAX_PATH_KM (up- or downstream) with catchment ratio 0.5-2.
ROEA data ends Sept 2022; it is used to check GloFAS at each site, not as the curve's x-axis.
Output: data/processed/site_gauge_v2.csv, data/processed/site_gauge_daily.csv
"""
import glob
from collections import defaultdict

import geopandas as gpd
import numpy as np
import pandas as pd

MAX_PATH_KM = 60


def dms(v):
    s = -1 if v < 0 else 1
    v = abs(int(v))
    return s * (v // 10000 + (v // 100 % 100) / 60 + (v % 100) / 3600)


st = []
for f in glob.glob("data/raw/roea/*/estaf.csv"):
    e = pd.read_csv(f, sep=";", encoding="latin-1")
    e["basin"] = f.split("/")[-2]
    st.append(e[["indroea", "lugar", "longwgs84", "latwgs84", "basin"]])
st = pd.concat(st).dropna(subset=["longwgs84", "latwgs84"])
st["lon"], st["lat"] = st.longwgs84.map(dms), st.latwgs84.map(dms)
st["lugar"] = st.lugar.str.strip()
st = gpd.GeoDataFrame(st, geometry=gpd.points_from_xy(st.lon, st.lat), crs=4326).to_crs(25830)

riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_spain_bbox.gpkg").to_crs(25830)
st = gpd.sjoin_nearest(st, riv[["HYRIV_ID", "UPLAND_SKM", "geometry"]], max_distance=1000).drop(columns="index_right")
R = riv.set_index("HYRIV_ID")
nd, ln = R.NEXT_DOWN.to_dict(), R.LENGTH_KM.to_dict()


def down(h):
    out, km = {}, 0.0
    while h and h in nd and km <= MAX_PATH_KM:
        out[h] = km
        km += ln[h]
        h = nd[h]
    return out


sites = pd.read_csv("data/processed/picked_sites_v2.csv")
pts = gpd.GeoDataFrame(sites, geometry=gpd.points_from_xy(sites.lon, sites.lat), crs=4326).to_crs(25830)
gpaths = {r.indroea: down(int(r.HYRIV_ID)) for r in st.itertuples()}
links = []
for s in pts.itertuples():
    near = riv[riv.intersects(s.geometry.buffer(400))]
    seg = near.loc[near.UPLAND_SKM.idxmax()]
    sp = down(int(seg.HYRIV_ID))
    best = None
    for g in st.itertuples():
        if int(g.HYRIV_ID) in sp:
            km, side = sp[int(g.HYRIV_ID)], "downstream"
        elif int(seg.HYRIV_ID) in gpaths[g.indroea]:
            km, side = gpaths[g.indroea][int(seg.HYRIV_ID)], "upstream"
        else:
            continue
        ratio = g.UPLAND_SKM / seg.UPLAND_SKM
        if 0.5 <= ratio <= 2:
            score = abs(np.log(ratio)) + km / 50
            if best is None or score < best[0]:
                best = (score, g, km, side, ratio)
    if best:
        _, g, km, side, ratio = best
        links.append({"site_id": s.site_id, "site_town": s.site_town, "indroea": g.indroea, "gauge": g.lugar,
                      "basin": g.basin, "gauge_side": side, "river_km": round(km, 1), "area_ratio": round(ratio, 2)})
    else:
        links.append({"site_id": s.site_id, "site_town": s.site_town})
links = pd.DataFrame(links)
links.to_csv("data/processed/site_gauge_v2.csv", index=False)
print(links.to_string(index=False))

daily = []
for l in links.dropna(subset=["indroea"]).itertuples():
    q = pd.read_csv(f"data/raw/roea/{l.basin}/afliq.csv", sep=";", usecols=["indroea", "fecha", "caudal"])
    q = q[q.indroea == l.indroea]
    q["date"] = pd.to_datetime(q.fecha, format="%d/%m/%Y")
    daily.append(pd.DataFrame({"site_id": l.site_id, "date": q.date, "gauge_q_m3s": q.caudal}))
pd.concat(daily).to_csv("data/processed/site_gauge_daily.csv", index=False)
