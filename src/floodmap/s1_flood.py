"""Sentinel-1 flood extent for each storm in the matched pairs (Google Earth Engine).

For a storm peaking on day D at a site:
  flood image  = first S1 GRD (IW, VV) scene over the site from D to D+FLOOD_DAYS
  reference    = median of same-orbit scenes from D-75 to D-15 (dry-ish baseline before the storm)
  flooded      = VV_flood < -15 dB  AND  VV_flood - VV_ref < -3 dB
                 AND not permanent water (JRC GSW occurrence < 80)
                 AND HAND < 10 m (MERIT Hydro) AND slope < 5 deg
Built-up land (ESA WorldCover class 50) is excluded and reported separately as context:
radar cannot see water between buildings (double bounce), so we measure the open floodplain.

AOI per site = the 5 km upstream and downstream reach buffers (1 km either side).
Reports flooded hectares upstream / downstream, the image date and its lag from the peak.

Usage: python src/floodmap/s1_flood.py [site_id ...]
Output: data/processed/s1_flood_by_storm.csv
"""
import os
import sys

import ee
import geopandas as gpd
import pandas as pd

PROJECT = os.environ["EE_PROJECT"]
FLOOD_DAYS = 6
ee.Initialize(project=PROJECT)

sites = pd.read_csv("data/processed/picked_sites.csv")
if len(sys.argv) > 1:
    sites = sites[sites.site_id.isin(sys.argv[1:])]
pairs = pd.read_csv("data/processed/storm_pairs.csv", parse_dates=["before_date", "after_date"])
reach = gpd.read_file("data/processed/removal_reaches.gpkg").to_crs(4326)

s1 = (ee.ImageCollection("COPERNICUS/S1_GRD")
      .filter(ee.Filter.eq("instrumentMode", "IW"))
      .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
      .select("VV"))
gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
hand = ee.Image("MERIT/Hydro/v1_0_1").select("hnd")
slope = ee.Terrain.slope(ee.Image("NASA/NASADEM_HGT/001").select("elevation"))
built = ee.ImageCollection("ESA/WorldCover/v200").first().eq(50)
eligible = gsw.lt(80).And(hand.lt(10)).And(slope.lt(5))


def flood_for(aoi, day):
    d = ee.Date(day.strftime("%Y-%m-%d"))
    post = s1.filterBounds(aoi).filterDate(d, d.advance(FLOOD_DAYS, "day")).sort("system:time_start")
    if post.size().getInfo() == 0:
        return None
    img = ee.Image(post.first())
    orbit = img.get("relativeOrbitNumber_start")
    ref_ic = None
    for lo, hi in ((-75, -15), (-150, -10)):  # widen if the same orbit has no earlier passes
        ic = (s1.filterBounds(aoi).filterDate(d.advance(lo, "day"), d.advance(hi, "day"))
              .filter(ee.Filter.eq("relativeOrbitNumber_start", orbit)))
        n_ref = ic.size().getInfo()
        if n_ref:
            ref_ic = ic
            break
    if ref_ic is None:
        return {"image_date": ee.Date(img.get("system:time_start")).format("YYYY-MM-dd").getInfo(), "ref_scenes": 0}
    ref = ref_ic.median()
    vv = img.focal_median(30, "circle", "meters")  # light speckle filter
    flooded = vv.lt(-15).And(vv.subtract(ref).lt(-3)).And(eligible)
    area = ee.Image.pixelArea().divide(1e4)
    stats = ee.Image.cat(flooded.And(built.Not()).multiply(area).rename("open_ha"),
                         eligible.And(built.Not()).multiply(area).rename("eligible_ha"),
                         built.multiply(area).rename("built_ha"))
    out = stats.reduceRegion(ee.Reducer.sum(), aoi, 10, maxPixels=1e9).getInfo()
    out["image_date"] = ee.Date(img.get("system:time_start")).format("YYYY-MM-dd").getInfo()
    out["ref_scenes"] = n_ref
    return out


rows = []
for st in sites.itertuples():
    rid = st.removal_ids.split()[0]
    p = pairs[pairs.site_id == st.site_id]
    if p.empty:
        print(st.site_id, "no storm pairs")
        continue
    for direction in ("upstream", "downstream"):
        g = reach[(reach.removal_id == rid) & (reach.direction == direction)]
        if g.empty:
            continue
        aoi = ee.Geometry(g.geometry.iloc[0].__geo_interface__)
        for pr in p.itertuples():
            for when, day in (("before", pr.before_date), ("after", pr.after_date)):
                if day < pd.Timestamp("2014-10-03"):
                    continue
                r = flood_for(aoi, day)
                rows.append({"site_id": st.site_id, "town": st.town, "direction": direction, "pair_after": pr.after_date.date(),
                             "when": when, "storm_peak": day.date(),
                             **({k: (round(v, 1) if isinstance(v, float) else v) for k, v in r.items()} if r else {"image_date": None})})
                print(st.site_id, direction, when, day.date(), "->", rows[-1].get("image_date"), rows[-1].get("open_ha"))

out = pd.DataFrame(rows)
if not out.empty:
    out["lag_days"] = (pd.to_datetime(out.image_date) - pd.to_datetime(out.storm_peak)).dt.days
out.to_csv("data/processed/s1_flood_by_storm.csv", index=False)
