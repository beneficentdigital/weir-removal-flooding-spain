"""Zones for the GFM flood-frequency analysis (analysis-plan.md, Addendum 2 + freeze note).

Per site, on a 20 m EPSG:25830 grid over the existing 5 km reach polygons:
  1 = Z1 backwater (weir -> L upstream, L = height / bed slope, >= 1 km, capped at the reach)
  2 = Z2 downstream (first 1 km below the weir)
  3 = Z3 town edge (within 500 m of WorldCover-2020 built-up patches >= 1 ha)
  4 = Z4 rest of the reach
Overlap order Z1 > Z2 > Z3 > Z4 (amended 2026-11-26, see plan). Position along the river = nearest point on the HydroRIVERS
main-stem centreline (traced 8 km up and down from the weir).
Per control reach, the whole reach polygon is one zone (5 = control).
Each grid also stores the main plan's eligible floodplain (HAND<10, slope<5, GSW<80, not built-up).
Output: data/processed/gfm/zones_<area>.npz and data/processed/gfm/zones.csv
Run with HEIGHT_M=1.0 / 2.0 for the sensitivity runs (files get a suffix).
"""
import io
import os
import sys
import urllib.request
from collections import defaultdict

import ee
import geopandas as gpd
import numpy as np
import pandas as pd
from rasterio.features import rasterize
from scipy import ndimage
from shapely.geometry import LineString, Point
from shapely.ops import substring

ee.Initialize(project=os.environ["EE_PROJECT"])
RES = 20
DEFAULT_H = float(os.environ.get("HEIGHT_M", 1.5))
SUFFIX = "" if "HEIGHT_M" not in os.environ else f"_h{DEFAULT_H:g}"
KNOWN_H = {"N04": 2.5, "N11": 0.9}  # ENRR heights
OUT = "data/processed/gfm"
os.makedirs(OUT, exist_ok=True)

sites = pd.read_csv("data/processed/picked_sites_v2.csv")
reach = gpd.read_file("data/processed/spain_reaches.gpkg")
ctrl = gpd.read_file("data/processed/control_reaches.gpkg")
riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_spain_bbox.gpkg").to_crs(25830)
R = riv.set_index("HYRIV_ID")
ups = defaultdict(list)
for hid, nd in R.NEXT_DOWN.items():
    if nd:
        ups[nd].append(hid)

hand = ee.Image("MERIT/Hydro/v1_0_1").select("hnd")
elv = ee.Image("MERIT/Hydro/v1_0_1").select("elv")
slope = ee.Terrain.slope(ee.Image("NASA/NASADEM_HGT/001").select("elevation"))
gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
built21 = ee.ImageCollection("ESA/WorldCover/v200").first().eq(50)
built20 = ee.ImageCollection("ESA/WorldCover/v100").first().eq(50)
eligible = gsw.lt(80).And(hand.lt(10)).And(slope.lt(5)).And(built21.Not())


def grid(geom):
    minx, miny, maxx, maxy = geom.buffer(100).bounds
    minx, miny = np.floor(minx / RES) * RES, np.floor(miny / RES) * RES
    maxx, maxy = np.ceil(maxx / RES) * RES, np.ceil(maxy / RES) * RES
    return (minx, miny, maxx, maxy), int((maxx - minx) / RES), int((maxy - miny) / RES)


def ee_array(img, bounds, w, h):
    minx, miny, maxx, maxy = bounds
    rect = ee.Geometry.Rectangle([minx, miny, maxx, maxy], ee.Projection("EPSG:25830"), False)
    url = img.clip(rect).rename("b").toUint8().getDownloadURL({"crs": "EPSG:25830", "crsTransform": [RES, 0, minx, 0, -RES, maxy],
                                                     "dimensions": f"{w}x{h}", "format": "NPY"})
    a = np.load(io.BytesIO(urllib.request.urlopen(url, timeout=300).read()))
    return a["b"].astype(np.uint8)


def chain(start, direction, km=8.0):
    out, d, cur = [], 0.0, start
    while cur in R.index and d < km:
        out.append(cur)
        d += R.at[cur, "LENGTH_KM"]
        if direction == "down":
            cur = R.at[cur, "NEXT_DOWN"]
        else:
            c = [u for u in ups.get(cur, []) if u in R.index]
            cur = max(c, key=lambda u: R.at[u, "UPLAND_SKM"]) if c else None
    return out


def centreline(pt):
    """Main-stem line oriented downstream, through the weir's segment (same snap rule as spain_screen.py)."""
    near = riv[riv.distance(pt) < 1000].copy()
    near["d"] = near.distance(pt)
    snap = near.sort_values("d").iloc[0]
    big = near[near.d < 400]
    start = int(big.loc[big.UPLAND_SKM.idxmax(), "HYRIV_ID"]) if big.UPLAND_SKM.max() >= 5 * snap.UPLAND_SKM else int(snap.HYRIV_ID)
    segs = chain(start, "up")[::-1] + chain(start, "down")[1:]
    coords = []
    for s in segs:
        c = list(R.at[s, "geometry"].coords) if R.at[s, "geometry"].geom_type == "LineString" else \
            [p for g in R.at[s, "geometry"].geoms for p in g.coords]
        if coords and Point(c[-1]).distance(Point(coords[-1])) < Point(c[0]).distance(Point(coords[-1])):
            c = c[::-1]  # make each segment run downstream
        coords += c
    return LineString(coords)


def bed_slope(line, s_w):
    s_up = max(0.0, s_w - 5000)
    pts = [line.interpolate(s) for s in (s_up, s_w)]
    fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point(*gpd.GeoSeries([p], crs=25830).to_crs(4326).iloc[0].coords[0]).buffer(200))
                               for p in pts])
    z = elv.reduceRegions(fc, ee.Reducer.min(), 90).aggregate_array("min").getInfo()
    return (z[0] - z[1]) / (s_w - s_up), s_w - s_up


rows = []
only = sys.argv[1:]
for s in sites.itertuples():
    if only and s.site_id not in only:
        continue
    area = reach[reach.removal_id == s.removal_id].union_all()
    bounds, w, h = grid(area)
    minx, miny, maxx, maxy = bounds
    tr = (RES, 0, minx, 0, -RES, maxy)
    from affine import Affine
    T = Affine(*tr)
    inside = rasterize([(area, 1)], (h, w), transform=T, dtype=np.uint8).astype(bool)
    pt = gpd.GeoSeries([Point(s.lon, s.lat)], crs=4326).to_crs(25830).iloc[0]
    line = centreline(pt)
    s_w = line.project(pt)
    H = KNOWN_H.get(s.site_id, DEFAULT_H)
    slp, up_len = bed_slope(line, s_w)
    L = H / slp if slp > 0 else np.inf
    L = float(np.clip(L, 1000, up_len))
    # along-river position of every pixel centre in the study area
    jj, ii = np.nonzero(inside)
    xs, ys = minx + (ii + 0.5) * RES, maxy - (jj + 0.5) * RES
    pos = np.array([line.project(Point(x, y)) for x, y in zip(xs, ys)]) - s_w
    zone = np.zeros((h, w), np.uint8)
    z = np.full(len(pos), 4, np.uint8)
    b20 = ee_array(built20, bounds, w, h).astype(bool)
    lab, n = ndimage.label(b20)
    sizes = ndimage.sum(b20, lab, range(1, n + 1)) * RES * RES / 1e4
    keep = np.isin(lab, np.nonzero(sizes >= 1)[0] + 1)
    dist = ndimage.distance_transform_edt(~keep) * RES if keep.any() else np.full((h, w), np.inf)
    z[dist[jj, ii] <= 500] = 3
    z[(pos >= 0) & (pos < 1000)] = 2
    z[(pos < 0) & (pos >= -L)] = 1
    zone[jj, ii] = z
    town = np.zeros((h, w), bool)
    town[jj, ii] = dist[jj, ii] <= 500
    elig = ee_array(eligible, bounds, w, h).astype(bool)
    np.savez_compressed(f"{OUT}/zones_{s.site_id}{SUFFIX}.npz", zone=zone, eligible=elig, transform=np.array(tr), shape=(h, w))
    rec = {"area": s.site_id, "site_id": s.site_id, "site": s.site_town, "height_m": H, "height_known": s.site_id in KNOWN_H,
           "bed_slope": round(slp, 5), "L_m": round(L), "upstream_line_m": round(up_len)}
    for k, name in ((1, "Z1"), (2, "Z2"), (3, "Z3"), (4, "Z4")):
        rec[f"{name}_floodplain_ha"] = round(((zone == k) & elig).sum() * RES * RES / 1e4, 1)
        if k in (1, 2):
            n = ((zone == k) & elig).sum()
            rec[f"{name}_town_share"] = round(((zone == k) & elig & town).sum() / n, 2) if n else None
    rows.append(rec)
    print(rec, flush=True)
    if SUFFIX:
        continue
    for c in ctrl[ctrl.site_id == s.site_id].itertuples():
        bounds, w, h = grid(c.geometry)
        tr = (RES, 0, bounds[0], 0, -RES, bounds[3])
        zone = rasterize([(c.geometry, 5)], (h, w), transform=Affine(*tr), dtype=np.uint8)
        elig = ee_array(eligible, bounds, w, h).astype(bool)
        aid = f"{s.site_id}_C{c.control_n}"
        np.savez_compressed(f"{OUT}/zones_{aid}.npz", zone=zone, eligible=elig, transform=np.array(tr), shape=(h, w))
        rec = {"area": aid, "site_id": s.site_id, "site": s.site_town, "control_floodplain_ha": round(((zone == 5) & elig).sum() * 0.04, 1)}
        rows.append(rec)
        print(rec, flush=True)

pd.DataFrame(rows).to_csv(f"{OUT}/zones{SUFFIX}.csv", index=False)
