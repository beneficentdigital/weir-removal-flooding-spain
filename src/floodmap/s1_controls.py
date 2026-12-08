"""Measure the same Sentinel-1 events on each site's control reaches (analysis-plan.md).

For every site event that has an image in s1_curves.csv: same scene date and orbit, same reference
window rule, same water rule. Per control reach: flooded_ha, eligible_ha, and a dry-land false-alarm %
from land 15-60 m above drainage within 6 km of the control reach.
Resumable per site: data/processed/s1_controls/<site_id>.csv; combined s1_controls.csv
"""
import os

import ee
import geopandas as gpd
import pandas as pd

ee.Initialize(project=os.environ["EE_PROJECT"])
OUT = "data/processed/s1_controls"
os.makedirs(OUT, exist_ok=True)
ev = pd.read_csv("data/processed/s1_curves.csv")
ev = ev[ev.image_date.notna() & (ev.ref_scenes > 0)]
ctrl = gpd.read_file("data/processed/control_reaches.gpkg").to_crs(4326)

s1 = (ee.ImageCollection("COPERNICUS/S1_GRD").filter(ee.Filter.eq("instrumentMode", "IW"))
      .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV")).select("VV"))
gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
hand = ee.Image("MERIT/Hydro/v1_0_1").select("hnd")
slope = ee.Terrain.slope(ee.Image("NASA/NASADEM_HGT/001").select("elevation"))
built = ee.ImageCollection("ESA/WorldCover/v200").first().eq(50)
eligible = gsw.lt(80).And(hand.lt(10)).And(slope.lt(5)).And(built.Not())
dry = gsw.lt(5).And(hand.gt(15)).And(hand.lt(60)).And(slope.lt(5)).And(built.Not())
area = ee.Image.pixelArea().divide(1e4)

PRIMARY = ["N07", "N10", "N04", "N05", "N06"]  # radar-measurable sites first (analysis-plan.md)
order = PRIMARY + [x for x in sorted(ev.site_id.unique()) if x not in PRIMARY]
for site_id in order:
    evs = ev[ev.site_id == site_id]
    path = f"{OUT}/{site_id}.csv"
    c = ctrl[ctrl.site_id == site_id]
    if os.path.exists(path) or c.empty:
        continue
    reach_fc = ee.FeatureCollection([ee.Feature(ee.Geometry(r.geometry.__geo_interface__), {"control_n": int(r.control_n)})
                                     for r in c.itertuples()])
    dry_fc = ee.FeatureCollection([ee.Feature(ee.Geometry(r.geometry.__geo_interface__)).buffer(5000).set("control_n", int(r.control_n))
                                   for r in c.itertuples()])
    bounds = dry_fc.geometry()
    rows = []
    for e in evs.itertuples():
        d, pk = ee.Date(str(e.image_date)), ee.Date(str(e.peak_date))
        ic = s1.filterBounds(bounds).filterDate(d, d.advance(1, "day"))
        if ic.size().getInfo() == 0:
            continue
        img = ic.mosaic()
        orbit = ee.Image(ic.first()).get("relativeOrbitNumber_start")
        ref = None
        for lo, hi in ((-75, -15), (-150, -10)):
            r = s1.filterBounds(bounds).filterDate(pk.advance(lo, "day"), pk.advance(hi, "day")).filter(
                ee.Filter.eq("relativeOrbitNumber_start", orbit))
            if r.size().getInfo():
                ref = r.median()
                break
        if ref is None:
            continue
        vv = img.focal_median(30, "circle", "meters")
        water = vv.lt(-15).And(vv.subtract(ref).lt(-3))
        a = ee.Image.cat(water.And(eligible).multiply(area).rename("flooded_ha"), eligible.multiply(area).rename("eligible_ha"))
        b = ee.Image.cat(water.And(dry).rename("f"), dry.rename("d"))
        ra = a.reduceRegions(reach_fc, ee.Reducer.sum(), 10, tileScale=4).getInfo()["features"]
        rb = b.reduceRegions(dry_fc, ee.Reducer.sum(), 20, tileScale=4).getInfo()["features"]
        fa = {f["properties"]["control_n"]: 100 * (f["properties"].get("f") or 0) / max(f["properties"].get("d") or 1, 1) for f in rb}
        for f in ra:
            p = f["properties"]
            rows.append({"site_id": site_id, "control_n": p["control_n"], "peak_date": e.peak_date, "image_date": e.image_date,
                         "peak_q_m3s": e.peak_q_m3s, "period": e.period, "flooded_ha": round(p.get("flooded_ha") or 0, 1),
                         "eligible_ha": round(p.get("eligible_ha") or 0, 1), "dry_flagged_pct": round(fa.get(p["control_n"], float("nan")), 3)})
        print(site_id, e.peak_date, "ok", flush=True)
    pd.DataFrame(rows).to_csv(path, index=False)
    print(site_id, len(rows), "control measurements", flush=True)

frames = [pd.read_csv(f"{OUT}/{x}") for x in sorted(os.listdir(OUT)) if x.endswith(".csv")]
pd.concat(frames).to_csv("data/processed/s1_controls.csv", index=False)
print("done")
