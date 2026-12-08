"""Validate our Sentinel-1 flood rule against Copernicus EMS delineation maps (step A).

For each downloaded EMS DEL product (data/raw/ems/*.zip): read the observed flood polygons
(observedEventA) and the image footprint, get the EMS image time from the EMS API, find the
Sentinel-1 scene nearest in time (within +-1 day) over the footprint, apply the identical rule used
in the study, and compare on the same land the study measures (HAND < 10 m, slope < 5 deg, not
built-up, not permanent water), clipped to footprint and AOI.
Metrics: precision (our flood that EMS also maps), recall (EMS flood that we also map), IoU.
Output: data/processed/ems_validation.csv
"""
import glob
import json
import os
import urllib.request
import zipfile

import ee
import geopandas as gpd
import pandas as pd

ee.Initialize(project=os.environ["EE_PROJECT"])
API = "https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/?code={}"
times = {}
for code in ("EMSR794", "EMSR861"):
    d = json.load(urllib.request.urlopen(API.format(code), timeout=60))["results"][0]
    for a in d["aois"]:
        for p in a["products"]:
            if p["downloadPath"] and p["images"]:
                times[os.path.basename(p["downloadPath"])] = (p["images"][0]["acquisitionTime"], p["images"][0]["sensorName"], a["name"])

s1 = (ee.ImageCollection("COPERNICUS/S1_GRD").filter(ee.Filter.eq("instrumentMode", "IW"))
      .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV")).select("VV"))
gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
hand = ee.Image("MERIT/Hydro/v1_0_1").select("hnd")
slope = ee.Terrain.slope(ee.Image("NASA/NASADEM_HGT/001").select("elevation"))
built = ee.ImageCollection("ESA/WorldCover/v200").first().eq(50)
eligible = gsw.lt(80).And(hand.lt(10)).And(slope.lt(5)).And(built.Not())
area = ee.Image.pixelArea().divide(1e4)


def layer(z, key):
    names = [n for n in z.namelist() if key in n and n.endswith(".json")]
    if not names:
        return None
    g = gpd.read_file(z.open(names[0]))
    return g.to_crs(4326) if g.crs else g.set_crs(4326)


rows = []
for path in sorted(glob.glob("data/raw/ems/*.zip")):
    fn = os.path.basename(path)
    if fn not in times:
        continue
    t, sensor, aoi_name = times[fn]
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        print(fn, "bad zip"); continue
    flood = layer(z, "observedEventA")
    foot = layer(z, "imageFootprintA")
    aoi = layer(z, "areaOfInterestA")
    if flood is None or flood.empty or foot is None:
        print(fn, "no flood layer"); continue
    region_geom = foot.union_all()
    if aoi is not None and not aoi.empty:
        region_geom = region_geom.intersection(aoi.union_all())
    region = ee.Geometry(gpd.GeoSeries([region_geom.simplify(0.0005)], crs=4326).iloc[0].__geo_interface__)
    fl = flood.copy()
    fl["geometry"] = fl.geometry.simplify(0.0001)
    fl = fl[~fl.geometry.is_empty]
    ems_fc = ee.FeatureCollection(json.loads(fl[["geometry"]].to_json()))
    ems_img = ee.Image(0).paint(ems_fc, 1).clip(region).selfMask().unmask(0)

    d = ee.Date(t[:19])
    ic = s1.filterBounds(region).filterDate(d.advance(-1, "day"), d.advance(1, "day"))
    if ic.size().getInfo() == 0:
        rows.append({"product": fn, "aoi": aoi_name, "ems_sensor": sensor, "ems_time": t, "s1_scene": None}); continue
    # nearest scene in time
    ic = ic.map(lambda im: im.set("dt", ee.Number(im.get("system:time_start")).subtract(d.millis()).abs())).sort("dt")
    img = ee.Image(ic.first())
    orbit = img.get("relativeOrbitNumber_start")
    ref = s1.filterBounds(region).filterDate(d.advance(-75, "day"), d.advance(-15, "day")).filter(
        ee.Filter.eq("relativeOrbitNumber_start", orbit))
    if ref.size().getInfo() == 0:
        rows.append({"product": fn, "aoi": aoi_name, "ems_sensor": sensor, "ems_time": t, "s1_scene": "no reference"}); continue
    vv = img.focal_median(30, "circle", "meters")
    ours = vv.lt(-15).And(vv.subtract(ref.median()).lt(-3)).And(eligible)
    theirs = ems_img.And(eligible)
    st = ee.Image.cat(ours.And(theirs).multiply(area).rename("tp"), ours.And(theirs.Not()).multiply(area).rename("fp"),
                      ours.Not().And(theirs).multiply(area).rename("fn"))
    r = st.reduceRegion(ee.Reducer.sum(), region, 10, maxPixels=1e10, tileScale=4).getInfo()
    tp, fp, fn_ = r["tp"] or 0, r["fp"] or 0, r["fn"] or 0
    s1_time = ee.Date(img.get("system:time_start")).format("YYYY-MM-dd HH:mm").getInfo()
    rows.append({"product": fn, "aoi": aoi_name, "ems_sensor": sensor, "ems_time": t, "s1_scene": s1_time,
                 "tp_ha": round(tp, 1), "fp_ha": round(fp, 1), "fn_ha": round(fn_, 1),
                 "precision": round(tp / (tp + fp), 2) if tp + fp else None,
                 "recall": round(tp / (tp + fn_), 2) if tp + fn_ else None,
                 "iou": round(tp / (tp + fp + fn_), 2) if tp + fp + fn_ else None})
    print(fn, aoi_name, sensor, t[:16], "->", s1_time, rows[-1].get("precision"), rows[-1].get("recall"), flush=True)

pd.DataFrame(rows).to_csv("data/processed/ems_validation.csv", index=False)
