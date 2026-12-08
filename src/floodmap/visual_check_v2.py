"""Clearer visual-check panels (same events and same flood rule as visual_check.py).

Per event, three 1200 px panels over the site's measured stretch:
  aerial  : IGN PNOA aerial photo with the measured stretch outlined (yellow)
  change  : radar change composite, R = dry reference, G = B = flood date, both smoothed
            (land that turned to water shows red/pink, unchanged land stays grey)
  outline : flood-date radar in grey (water shows dark) with our flood mask traced as lines:
            bold red around counted patches, thin pink outside the stretch (not counted)
Display only: the analysis is unchanged.
Output: reports/visual_check_v2/<site>_<when>_{aerial,change,outline}.jpg + index.json
"""
import io
import json
import os
import urllib.request

import ee
import geopandas as gpd
import pandas as pd
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ee.Initialize(project=os.environ["EE_PROJECT"])
OUT = "reports/visual_check_v2"
os.makedirs(OUT, exist_ok=True)
W = 1200
idx_v1 = json.load(open("reports/visual_check/index.json"))
sites = pd.read_csv("data/processed/picked_sites_v2.csv").set_index("site_id")
reach = gpd.read_file("data/processed/spain_reaches.gpkg").to_crs(4326)

s1 = (ee.ImageCollection("COPERNICUS/S1_GRD").filter(ee.Filter.eq("instrumentMode", "IW"))
      .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV")).select("VV"))
gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
hand = ee.Image("MERIT/Hydro/v1_0_1").select("hnd")
slope = ee.Terrain.slope(ee.Image("NASA/NASADEM_HGT/001").select("elevation"))
built = ee.ImageCollection("ESA/WorldCover/v200").first().eq(50)
eligible = gsw.lt(80).And(hand.lt(10)).And(slope.lt(5)).And(built.Not())


def fetch(url):
    return Image.open(io.BytesIO(urllib.request.urlopen(url, timeout=180).read()))


def pnoa(b, w, h):
    minx, miny, maxx, maxy = b
    url = ("https://www.ign.es/wms-inspire/pnoa-ma?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=OI.OrthoimageCoverage"
           f"&STYLES=&CRS=EPSG:4326&BBOX={miny},{minx},{maxy},{maxx}&WIDTH={w}&HEIGHT={h}&FORMAT=image/jpeg")
    return fetch(url).convert("RGB")


def draw_outline(img, geom, b):
    minx, miny, maxx, maxy = b
    d = ImageDraw.Draw(img)
    polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    for p in polys:
        pts = [((x - minx) / (maxx - minx) * img.width, (maxy - y) / (maxy - miny) * img.height) for x, y in p.exterior.coords]
        d.line(pts + [pts[0]], fill=(255, 212, 0), width=4)
    return img


def edge_ring(m, width):
    """Pixels just outside a binary mask, `width` px thick (drawn as a line around each flooded patch)."""
    return ImageChops.subtract(m.filter(ImageFilter.MaxFilter(2 * width + 1)), m)


index = []
for e in idx_v1:
    files = {k: f"{e['site_id']}_{e['when']}_{k}.jpg" for k in ("aerial", "change", "outline")}
    todo = [k for k, fn in files.items() if not os.path.exists(f"{OUT}/{fn}")]  # resume / rebuild deleted panels
    index.append({**{k: v for k, v in e.items() if k != "files"}, "files": files})
    if not todo:
        continue
    s = sites.loc[e["site_id"]]
    geom = reach[reach.removal_id == s.removal_id].union_all()
    minx, miny, maxx, maxy = geom.buffer(0.003).bounds
    b = (minx, miny, maxx, maxy)
    h = int(W * (maxy - miny) / ((maxx - minx) * 0.74))  # rough aspect at ~42N
    region = ee.Geometry.Rectangle([minx, miny, maxx, maxy], "EPSG:4326", False)
    inside = ee.Image(0).paint(ee.FeatureCollection([ee.Feature(ee.Geometry(geom.__geo_interface__))]), 1)

    d, pk = ee.Date(e["image_date"]), ee.Date(e["peak_date"])
    ic = s1.filterBounds(region).filterDate(d, d.advance(1, "day"))
    img = ic.mosaic()
    orbit = ee.Image(ic.first()).get("relativeOrbitNumber_start")
    ref = s1.filterBounds(region).filterDate(pk.advance(-75, "day"), pk.advance(-15, "day")).filter(
        ee.Filter.eq("relativeOrbitNumber_start", orbit))
    ref = ee.Algorithms.If(ref.size().gt(0), ref.median(),
                           s1.filterBounds(region).filterDate(pk.advance(-150, "day"), pk.advance(-10, "day"))
                           .filter(ee.Filter.eq("relativeOrbitNumber_start", orbit)).median())
    ref = ee.Image(ref)
    vv = img.focal_median(30, "circle", "meters")
    mask = vv.lt(-15).And(vv.subtract(ref).lt(-3)).And(eligible)
    params = {"dimensions": f"{W}x{h}", "region": region, "format": "png"}

    out = {}
    if "aerial" in todo:
        out["aerial"] = pnoa(b, W, h)
    if "change" in todo:
        change = ee.Image.cat(ref.focal_mean(40, "circle", "meters"), vv.focal_mean(40, "circle", "meters"),
                              vv.focal_mean(40, "circle", "meters")).visualize(min=-22, max=-3)
        out["change"] = fetch(change.getThumbURL(params)).convert("RGB").resize((W, h))
    if "outline" in todo:
        # Flood-date radar in grey (water = dark), with our mask traced as lines so the water stays visible
        radar = fetch(vv.unmask(-30).visualize(min=-25, max=-2).getThumbURL(params)).convert("L").resize((W, h))
        def binary(m):
            g = fetch(m.unmask(0).visualize(min=0, max=1).getThumbURL(params)).convert("L").resize((W, h), Image.NEAREST)
            return g.point(lambda v: 255 if v > 127 else 0)
        m_in, m_out = binary(mask.And(inside)), binary(mask.And(inside.Not()))
        im = Image.merge("RGB", (radar, radar, radar))
        im.paste((255, 150, 170), mask=edge_ring(m_out, 1))  # outside the stretch: thin pink, not counted
        im.paste((255, 30, 30), mask=edge_ring(m_in, 2))     # counted: bold red
        out["outline"] = im

    for k, im in out.items():
        draw_outline(im, geom, b).save(f"{OUT}/{files[k]}", quality=85)
    print(e["site_id"], e["when"], "rebuilt", todo, flush=True)
json.dump(index, open(f"{OUT}/index.json", "w"), indent=1)
