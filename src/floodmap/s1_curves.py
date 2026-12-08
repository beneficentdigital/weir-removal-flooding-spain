"""Sentinel-1 flooded area for every flow peak at each picked site (v2), for flood-vs-flow curves.

Events: GloFAS daily peaks at the site above its 95th-percentile daily flow, declustered (>= 10 days
apart), from Oct 2014 (Sentinel-1 start) to now. Flow on the x-axis is GloFAS throughout, so before
and after removal use the same source.

Per event: first S1 IW VV scene 0..LAG_MAX days after the peak; reference = median of same-orbit scenes
15-75 days before (widened to 10-150 if empty). Flooded = VV < -15 dB AND drop > 3 dB vs reference,
not permanent water (JRC GSW < 80), HAND < 10 m, slope < 5 deg, not built-up (WorldCover 50).
Measured in the 5 km upstream and downstream reach buffers (1 km either side).

Usage: python src/floodmap/s1_curves.py [site_id ...]
Cache/output: data/processed/s1_curves/<site_id>.csv (resumable per site); combined s1_curves.csv
"""
import os
import sys

import ee
import geopandas as gpd
import pandas as pd

PROJECT = os.environ["EE_PROJECT"]
LAG_MAX = 4
OUT = "data/processed/s1_curves"
os.makedirs(OUT, exist_ok=True)
ee.Initialize(project=PROJECT)

sites = pd.read_csv("data/processed/picked_sites_v2.csv")
if len(sys.argv) > 1:
    sites = sites[sites.site_id.isin(sys.argv[1:])]
flow = pd.read_csv("data/processed/glofas_sites.csv", parse_dates=["date"])
reach = gpd.read_file("data/processed/spain_reaches.gpkg").to_crs(4326)

s1 = (ee.ImageCollection("COPERNICUS/S1_GRD").filter(ee.Filter.eq("instrumentMode", "IW"))
      .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV")).select("VV"))
gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
hand = ee.Image("MERIT/Hydro/v1_0_1").select("hnd")
slope = ee.Terrain.slope(ee.Image("NASA/NASADEM_HGT/001").select("elevation"))
built = ee.ImageCollection("ESA/WorldCover/v200").first().eq(50)
eligible = gsw.lt(80).And(hand.lt(10)).And(slope.lt(5)).And(built.Not())
area = ee.Image.pixelArea().divide(1e4)


def events_for(site_id):
    q = flow[flow.site_id == site_id].set_index("date").q_m3s.dropna().sort_index()
    thr = q.quantile(0.95)
    cand = q[(q >= thr) & (q.index >= "2014-10-03")].sort_values(ascending=False)
    picked = []
    for d in cand.index:
        if all(abs((d - p).days) >= 10 for p in picked):
            picked.append(d)
    return sorted(picked), q, thr


def measure(fc, day):
    d = ee.Date(day.strftime("%Y-%m-%d"))
    bounds = fc.geometry()
    post = s1.filterBounds(bounds).filterDate(d, d.advance(LAG_MAX + 1, "day")).sort("system:time_start")
    info = post.aggregate_array("system:time_start").getInfo()
    if not info:
        return None
    img = ee.Image(post.first())
    orbit = img.get("relativeOrbitNumber_start")
    ref_ic, n_ref = None, 0
    for lo, hi in ((-75, -15), (-150, -10)):
        ic = s1.filterBounds(bounds).filterDate(d.advance(lo, "day"), d.advance(hi, "day")).filter(
            ee.Filter.eq("relativeOrbitNumber_start", orbit))
        n_ref = ic.size().getInfo()
        if n_ref:
            ref_ic = ic
            break
    img_date = pd.Timestamp(info[0], unit="ms").date()
    if ref_ic is None:
        return {"image_date": img_date, "ref_scenes": 0}
    vv = img.focal_median(30, "circle", "meters")
    flooded = vv.lt(-15).And(vv.subtract(ref_ic.median()).lt(-3)).And(eligible)
    stats = ee.Image.cat(flooded.multiply(area).rename("flooded_ha"), eligible.multiply(area).rename("eligible_ha"),
                         vv.mask().multiply(area).rename("imaged_ha"))
    red = stats.reduceRegions(fc, ee.Reducer.sum(), 10, tileScale=4).getInfo()
    out = {"image_date": img_date, "ref_scenes": n_ref}
    for f in red["features"]:
        p = f["properties"]
        for k in ("flooded_ha", "eligible_ha", "imaged_ha"):
            out[f"{p['direction']}_{k}"] = round(p.get(k, 0) or 0, 1)
    return out


for s in sites.itertuples():
    path = f"{OUT}/{s.site_id}.csv"
    if os.path.exists(path):
        print(s.site_id, "cached")
        continue
    g = reach[reach.removal_id == s.removal_id]
    fc = ee.FeatureCollection([ee.Feature(ee.Geometry(r.geometry.__geo_interface__), {"direction": r.direction})
                               for r in g.itertuples()])
    evs, q, thr = events_for(s.site_id)
    rows = []
    for day in evs:
        m = measure(fc, day)
        row = {"site_id": s.site_id, "site_town": s.site_town, "removal_year": int(s.year), "peak_date": day.date(),
               "peak_q_m3s": round(q.loc[day], 1), "q95_m3s": round(thr, 1)}
        row.update(m or {"image_date": None})
        rows.append(row)
    df = pd.DataFrame(rows)
    df["lag_days"] = (pd.to_datetime(df.image_date) - pd.to_datetime(df.peak_date)).dt.days
    df["period"] = pd.cut(pd.to_datetime(df.peak_date).dt.year, [0, s.year - 1, s.year, 3000],
                          labels=["before", "removal_year", "after"])
    df.to_csv(path, index=False)
    print(s.site_id, s.site_town, f"{len(df)} peaks, {df.image_date.notna().sum()} with an image", flush=True)

frames = [pd.read_csv(f"{OUT}/{x}") for x in sorted(os.listdir(OUT)) if x.endswith(".csv")]
pd.concat(frames).to_csv("data/processed/s1_curves.csv", index=False)
