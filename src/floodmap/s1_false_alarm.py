"""False-alarm control: run the same Sentinel-1 water rule on dry land that floods cannot reach.

For every event/image in s1_curves.csv, apply the identical rule (VV < -15 dB, drop > 3 dB vs the
same-orbit reference, slope < 5 deg, not built-up, not permanent water) but on land 15-60 m above
the nearest drainage (MERIT HAND) within 6 km of the site. Anything flagged there is not river
flooding: wet soil, irrigation, rice, ploughing, sensor or orbit effects. If this false-alarm rate rises
after removal, the apparent "more flooding after" is an artefact, not the removal.

Output: data/processed/s1_false_alarm.csv (site_id, peak_date, image_date, dry_flagged_pct)
"""
import os
import ee
import pandas as pd

ee.Initialize(project=os.environ["EE_PROJECT"])
ev = pd.read_csv("data/processed/s1_curves.csv")
ev = ev[ev.image_date.notna() & (ev.ref_scenes > 0)]
sites = pd.read_csv("data/processed/picked_sites_v2.csv").set_index("site_id")

s1 = (ee.ImageCollection("COPERNICUS/S1_GRD").filter(ee.Filter.eq("instrumentMode", "IW"))
      .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV")).select("VV"))
gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
hand = ee.Image("MERIT/Hydro/v1_0_1").select("hnd")
slope = ee.Terrain.slope(ee.Image("NASA/NASADEM_HGT/001").select("elevation"))
built = ee.ImageCollection("ESA/WorldCover/v200").first().eq(50)
dry = gsw.lt(5).And(hand.gt(15)).And(hand.lt(60)).And(slope.lt(5)).And(built.Not())

rows = []
for e in ev.itertuples():
    s = sites.loc[e.site_id]
    aoi = ee.Geometry.Point([s.lon, s.lat]).buffer(6000)
    d = ee.Date(str(e.image_date))
    img = ee.Image(s1.filterBounds(aoi).filterDate(d, d.advance(1, "day")).first())
    orbit = img.get("relativeOrbitNumber_start")
    pk = ee.Date(str(e.peak_date))
    ref = None
    for lo, hi in ((-75, -15), (-150, -10)):
        ic = s1.filterBounds(aoi).filterDate(pk.advance(lo, "day"), pk.advance(hi, "day")).filter(
            ee.Filter.eq("relativeOrbitNumber_start", orbit))
        if ic.size().getInfo():
            ref = ic.median()
            break
    if ref is None:
        continue
    vv = img.focal_median(30, "circle", "meters")
    flag = vv.lt(-15).And(vv.subtract(ref).lt(-3)).And(dry)
    r = ee.Image.cat(flag.rename("f"), dry.rename("d")).reduceRegion(ee.Reducer.sum(), aoi, 20, maxPixels=1e9).getInfo()
    rows.append({"site_id": e.site_id, "site_town": e.site_town, "period": e.period, "peak_date": e.peak_date,
                 "image_date": e.image_date, "dry_flagged_pct": round(100 * (r["f"] or 0) / max(r["d"] or 1, 1), 3)})
    if len(rows) % 25 == 0:
        print(len(rows), "done", flush=True)
pd.DataFrame(rows).to_csv("data/processed/s1_false_alarm.csv", index=False)
print("done", len(rows))
