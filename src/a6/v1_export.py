"""Amendment 3, V1 step 2: our flood map for each selected pass (data/processed/a6/v1/selection.csv), exported as a
Earth Engine batch task so its cost (batch_eecu_usage_seconds) is measured.
Same classifier and parameters as the A6 counts (passes.site_fc_stacked): tuw_bayes, one harmonic fit for the pass's
orbit over 2015-2020, region = the site's 4 zones buffered 100 m, 20 m EPSG:25830 grid.
Bands: cls (0/1/255), elig (A6 eligible floodplain 0/1), zone (1 Z1, 2 Z2, 3 C1, 4 C2, 0 outside), sigma0 (dB).
Usage: python3 src/a6/v1_export.py submit CODE [...] | fetch CODE [...] | cost
"""
import os
import sys

import ee
import geopandas as gpd
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from a6.passes import FIT, PROJ, zone_fc  # noqa: E402
from a6.sites import ELIG  # noqa: E402
from floodmap import tuw_bayes as tb  # noqa: E402

OUT = "data/processed/a6/v1"
ZID = {"Z1": 1, "Z2": 2, "C1": 3, "C2": 4}


def image(code, day, orbit, geoms):
    zs = zone_fc(code, geoms)
    zfc = ee.FeatureCollection([ee.Feature(g, {"zone": z, "zid": ZID[z]}) for z, g in zs])
    region = zfc.geometry(1).buffer(100, 1)
    par = tb.params(region, orbit, *FIT, PROJ)
    dc = tb.s1(region, day, ee.Date(day).advance(1, "day")).filter(ee.Filter.eq("relativeOrbitNumber_start", orbit))
    first = ee.Image(dc.first())
    img = dc.mosaic().setDefaultProjection(first.select("VV").projection()).set("system:time_start", first.get("system:time_start"))
    c = tb.classify(img, par, PROJ, region)
    zone = zfc.reduceToImage(["zid"], ee.Reducer.first()).unmask(0).rename("zone").reproject(PROJ)
    # unmask BEFORE reproject: the reverse returns an empty band (found 2026-12-07)
    out = ee.Image.cat([c.select("cls"), ELIG.unmask(0).reproject(PROJ).rename("elig"), zone, c.select("sigma0")])
    return out.toFloat().clip(region), region


def submit(code, geoms, sel):
    r = sel.loc[code]
    im, region = image(code, r.date, int(r.orbit), geoms)
    t = ee.batch.Export.image.toDrive(image=im, description=f"a6v1_{code}", folder="a6_passes", fileNamePrefix=f"a6v1_{code}",
                                      region=region.bounds(1, "EPSG:25830"), crs="EPSG:25830", scale=tb.SCALE, maxPixels=1e9)
    t.start()
    print(code, r.date, "orbit", r.orbit, "task", t.id, flush=True)


def fetch(code):
    import google.auth.transport.requests as gr
    sess = gr.AuthorizedSession(ee.data._get_state().credentials if hasattr(ee.data, "_get_state") else ee.data._credentials)
    q = f"name contains 'a6v1_{code}' and trashed = false"
    files = sess.get("https://www.googleapis.com/drive/v3/files", params={"q": q, "fields": "files(id,name,modifiedTime)"}, timeout=120).json()["files"]
    if not files:
        print(code, "not in Drive yet"); return
    for f in files:  # large images may be split into several tiles
        b = sess.get(f"https://www.googleapis.com/drive/v3/files/{f['id']}", params={"alt": "media"}, timeout=600)
        b.raise_for_status()
        open(f"{OUT}/{f['name']}", "wb").write(b.content)
        print(code, "fetched", f["name"], len(b.content), "bytes")


def cost():
    for t in ee.data.getTaskList():
        if t["description"].startswith("a6v1_"):
            print(t["description"], t["state"], round(t.get("batch_eecu_usage_seconds", 0) / 3600, 2), "EECU-h", t.get("error_message", ""))


if __name__ == "__main__":
    ee.Initialize(project=os.environ["EE_PROJECT"])
    ee.data.setDeadline(240000)
    mode, codes = sys.argv[1], sys.argv[2:]
    if mode == "submit":
        geoms = gpd.read_file("data/processed/a6/geoms.gpkg")
        geoms["code"] = geoms.code.astype(str)
        sel = pd.read_csv(f"{OUT}/selection.csv", dtype={"code": str}).set_index("code")
        for c in codes:
            submit(c, geoms, sel)
    elif mode == "fetch":
        for c in codes:
            fetch(c)
    elif mode == "cost":
        cost()
