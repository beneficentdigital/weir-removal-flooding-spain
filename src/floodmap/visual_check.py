"""Thumbnails for the visual check of flood masks (analysis-plan.md, addendum 1).

For each primary site: the largest-flow 'before' and 'after' events that have an image.
Panels: (1) reference (dry) VV, (2) flood-date VV, (3) flood-date VV with our mask in red,
the reach outline in yellow and built-up land in grey.
Output: reports/visual_check/<site>_<when>_{ref,flood,mask}.png + index.json
"""
import json
import os
import urllib.error
import urllib.request

import ee
import geopandas as gpd
import pandas as pd

ee.Initialize(project=os.environ["EE_PROJECT"])
OUT = "reports/visual_check"
os.makedirs(OUT, exist_ok=True)
PRIMARY = ["N07", "N10", "N04", "N05", "N06"]

curves = pd.read_csv("data/processed/s1_curves.csv")
sites = pd.read_csv("data/processed/picked_sites_v2.csv").set_index("site_id")
reach = gpd.read_file("data/processed/spain_reaches.gpkg").to_crs(4326)

s1 = (ee.ImageCollection("COPERNICUS/S1_GRD").filter(ee.Filter.eq("instrumentMode", "IW"))
      .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV")).select("VV"))
gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
hand = ee.Image("MERIT/Hydro/v1_0_1").select("hnd")
slope = ee.Terrain.slope(ee.Image("NASA/NASADEM_HGT/001").select("elevation"))
built = ee.ImageCollection("ESA/WorldCover/v200").first().eq(50)
eligible = gsw.lt(80).And(hand.lt(10)).And(slope.lt(5)).And(built.Not())

index = []
for sid in PRIMARY:
    s = sites.loc[sid]
    g = reach[reach.removal_id == s.removal_id]
    geom = g.union_all()
    region = ee.Geometry(gpd.GeoSeries([geom.envelope.buffer(0.005)], crs=4326).iloc[0].__geo_interface__)
    outline = ee.Image().paint(ee.FeatureCollection([ee.Feature(ee.Geometry(geom.__geo_interface__))]), 1, 2)
    c = curves[(curves.site_id == sid) & curves.image_date.notna() & (curves.ref_scenes > 0)]
    for when in ("before", "after"):
        cc = c[c.period == when]
        if cc.empty:
            continue
        e = cc.loc[cc.peak_q_m3s.idxmax()]
        d, pk = ee.Date(str(e.image_date)), ee.Date(str(e.peak_date))
        ic = s1.filterBounds(region).filterDate(d, d.advance(1, "day"))
        img = ic.mosaic()
        orbit = ee.Image(ic.first()).get("relativeOrbitNumber_start")
        ref = s1.filterBounds(region).filterDate(pk.advance(-75, "day"), pk.advance(-15, "day")).filter(
            ee.Filter.eq("relativeOrbitNumber_start", orbit))
        if ref.size().getInfo() == 0:
            ref = s1.filterBounds(region).filterDate(pk.advance(-150, "day"), pk.advance(-10, "day")).filter(
                ee.Filter.eq("relativeOrbitNumber_start", orbit))
        ref = ref.median()
        vv = img.focal_median(30, "circle", "meters")
        mask = vv.lt(-15).And(vv.subtract(ref).lt(-3)).And(eligible).selfMask()
        grey = {"min": -25, "max": 0, "dimensions": 640, "region": region, "format": "png"}
        panels = {
            "ref": ref.visualize(min=-25, max=0),
            "flood": img.visualize(min=-25, max=0),
            "mask": (img.visualize(min=-25, max=0, palette=["000000", "ffffff"])
                     .blend(built.selfMask().visualize(palette=["9a9a9a"], opacity=0.5))
                     .blend(mask.visualize(palette=["e8382f"]))
                     .blend(outline.visualize(palette=["ffd400"]))),
        }
        files = {}
        for k, im in panels.items():
            url = im.getThumbURL({"dimensions": 640, "region": region, "format": "png"})
            fn = f"{OUT}/{sid}_{when}_{k}.png"
            try:
                urllib.request.urlretrieve(url, fn)
                files[k] = os.path.basename(fn)
            except urllib.error.HTTPError as err:
                print(sid, when, k, "thumb failed:", err.read()[:200], flush=True)
        index.append({"site_id": sid, "site": s.site_town, "removal_year": int(s.year), "when": when,
                      "peak_date": e.peak_date, "image_date": e.image_date, "lag_days": int(e.lag_days),
                      "peak_q_m3s": float(e.peak_q_m3s),
                      "flooded_ha": float((e.upstream_flooded_ha if pd.notna(e.upstream_flooded_ha) else 0)
                                          + (e.downstream_flooded_ha if pd.notna(e.downstream_flooded_ha) else 0)),
                      "files": files})
        print(sid, when, e.peak_date, "ok", flush=True)
json.dump(index, open(f"{OUT}/index.json", "w"), indent=1)
