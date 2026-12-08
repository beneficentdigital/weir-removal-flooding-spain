"""Cross sections for the with/without-weir model (analysis-plan.md, Addendum 3).

Per site:
  - centreline from OSM waterway=river ways (Amendment 3, 2026-11-28; was HydroRIVERS), oriented downstream; weir at s_w
  - FABDEM v1.2 (30 m, buildings/forest removed) and WorldCover 2020 built-up on a 30 m EPSG:25830 grid
  - cross sections every 100 m from s_w - 8 km to s_w + 8 km, perpendicular, +-1.5 km, 30 m sample spacing
  - channel centre = lowest sample within 30 m of the centreline (Amendment 3; was 150 m)
  - channel width B = median width of OSM river-area polygons (natural=water+water=river, waterway=riverbank)
    on the downstream sections; fallback JRC occurrence >= 50 %
  - town flag per section: centreline point within 500 m of built-up patches >= 1 ha (as Z3 in Addendum 2)
Output: data/processed/hydraulics/geom_<site>.npz + geom.csv
"""
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict

import ee
import geopandas as gpd
import numpy as np
import pandas as pd
from scipy import ndimage
from shapely.geometry import LineString, Point, Polygon, MultiPolygon
from shapely.ops import linemerge, polygonize, unary_union

ee.Initialize(project=os.environ["EE_PROJECT"])
OUT = "data/processed/hydraulics"
RAW = "data/raw/osm_rivers"
os.makedirs(OUT, exist_ok=True)
os.makedirs(RAW, exist_ok=True)
RES, SPACING, HALF, DS, REACH = 30, 100, 1500, 30, 8000
SNAP = 30
PRIMARY = ["N04", "N05", "N06", "N07", "N10"]

sites = pd.read_csv("data/processed/picked_sites_v2.csv").set_index("site_id")
riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_spain_bbox.gpkg").to_crs(25830)
R = riv.set_index("HYRIV_ID")
ups = defaultdict(list)
for hid, nd in R.NEXT_DOWN.items():
    if nd:
        ups[nd].append(hid)
fab = ee.ImageCollection("projects/sat-io/open-datasets/FABDEM").mosaic()
built20 = ee.ImageCollection("ESA/WorldCover/v100").first().eq(50)
gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence")


def chain(start, direction, km):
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


START_OVERRIDE = {"N04": 20570355}  # Manlleu: ENRR gives river GURRI; the DRE point is 200 m from the Ter, 433 m from the Gurri


def centreline(pt, sid=None):
    near = riv[riv.distance(pt) < 1000].copy()
    near["d"] = near.distance(pt)
    snap = near.sort_values("d").iloc[0]
    big = near[near.d < 400]
    start = int(snap.HYRIV_ID)
    if sid in START_OVERRIDE:
        start = START_OVERRIDE[sid]
    elif big.UPLAND_SKM.max() >= 5 * snap.UPLAND_SKM:
        start = int(big.loc[big.UPLAND_SKM.idxmax(), "HYRIV_ID"])
    segs = chain(start, "up", 10)[::-1] + chain(start, "down", 10)[1:]
    coords = []
    for s in segs:
        g = R.at[s, "geometry"]
        c = list(g.coords) if g.geom_type == "LineString" else [p for q in g.geoms for p in q.coords]
        if coords and Point(c[-1]).distance(Point(coords[-1])) < Point(c[0]).distance(Point(coords[-1])):
            c = c[::-1]
        coords += c
    return LineString(coords), float(R.at[start, "UPLAND_SKM"])


def overpass(q, f):
    if not os.path.exists(f):
        for k, ep in enumerate(["https://overpass-api.de/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
                                "https://overpass.kumi.systems/api/interpreter"] * 3):
            try:
                req = urllib.request.Request(ep, urllib.parse.urlencode({"data": q}).encode(), {"User-Agent": "research-script/1.0"})
                json.dump(json.load(urllib.request.urlopen(req, timeout=180)), open(f, "w"))
                break
            except Exception as e:
                print(f"  overpass {ep} failed ({e}); retrying", flush=True)
                time.sleep(30 + 30 * k)
    return json.load(open(f))


def osm_centreline(sid, lon, lat, river_name, reach_m=10000):
    """Amendment 3: centreline from OSM waterway=river ways (drawn in flow direction), joined on shared nodes."""
    d = overpass(f'[out:json][timeout:120];way["waterway"="river"](around:{reach_m + 1000},{lat},{lon});out geom tags;',
                 f"{RAW}/centre_{sid}.json")
    ways = []
    for el in d["elements"]:
        if el["type"] != "way" or len(el.get("geometry", [])) < 2:
            continue
        ll = [(round(p["lon"], 7), round(p["lat"], 7)) for p in el["geometry"]]
        xy = list(gpd.GeoSeries([LineString(ll)], crs=4326).to_crs(25830).iloc[0].coords)
        ways.append({"name": el.get("tags", {}).get("name", ""), "ll": ll, "xy": xy})
    node_ways = defaultdict(list)  # node -> [(way index, position in way)]
    for i, w in enumerate(ways):
        for j, n in enumerate(w["ll"]):
            node_ways[n].append((i, j))
    pt = gpd.GeoSeries([Point(lon, lat)], crs=4326).to_crs(25830).iloc[0]
    key = river_name.lower()
    named = [i for i, w in enumerate(ways) if key in w["name"].lower()]
    cand = named or range(len(ways))
    start = min(cand, key=lambda i: LineString(ways[i]["xy"]).distance(pt))

    # downstream: from the end of the current way, continue on the way leaving that node (any name)
    # distance counted from the weir, not from the start of the first way
    down, cur_i, cur_j, dist, seen = [], start, 0, -LineString(ways[start]["xy"]).project(pt), {start}
    while dist < reach_m:
        w = ways[cur_i]
        seg = w["xy"][cur_j:]
        down += seg if not down else seg[1:]
        dist += LineString(seg).length if len(seg) > 1 else 0
        end = w["ll"][-1]
        nxt = [(i, j) for i, j in node_ways[end] if i not in seen and j < len(ways[i]["ll"]) - 1]
        if not nxt:
            break
        same = [x for x in nxt if ways[x[0]]["name"] == w["name"]]
        cur_i, cur_j = (same or nxt)[0]
        seen.add(cur_i)

    # upstream: ways ending at the start node of the current chain, same name, longest chain
    def up_chain(i, depth=0):
        w = ways[i]
        best = []
        if depth < 60:
            for k, j in node_ways[w["ll"][0]]:
                if k != i and j == len(ways[k]["ll"]) - 1 and key in ways[k]["name"].lower():  # same river (name variants)
                    c = up_chain(k, depth + 1)
                    if sum(LineString(ways[m]["xy"]).length for m in c) > sum(LineString(ways[m]["xy"]).length for m in best):
                        best = c
        return best + [i]

    ups = up_chain(start)[:-1]
    coords = []
    for i in ups:
        coords += ways[i]["xy"] if not coords else ways[i]["xy"][1:]
    coords += down if not coords else down[1:]
    line = LineString(coords)
    s_w = line.project(pt)
    if sid == "N04":  # Manlleu: weir at the Gurri-Ter confluence = downstream end of the Gurri chain
        s_w = line.project(Point(ways[start]["xy"][-1]))
    return line, s_w, ways[start]["name"]


def ee_grid(img, bounds, band_type="float"):
    minx, miny, maxx, maxy = bounds
    w, h = int((maxx - minx) / RES), int((maxy - miny) / RES)
    rect = ee.Geometry.Rectangle([minx, miny, maxx, maxy], ee.Projection("EPSG:25830"), False)
    im = img.clip(rect).rename("b")
    im = im.toFloat() if band_type == "float" else im.toUint8()
    url = im.getDownloadURL({"crs": "EPSG:25830", "crsTransform": [RES, 0, minx, 0, -RES, maxy],
                             "dimensions": f"{w}x{h}", "format": "NPY"})
    for k in range(4):
        try:
            return np.load(io.BytesIO(urllib.request.urlopen(url, timeout=300).read()))["b"].astype(float)
        except Exception:
            if k == 3:
                raise
            time.sleep(10)


def osm_river_polys(bounds):
    """OSM river-area polygons in the bbox (EPSG:25830 bounds), cached."""
    f = f"{RAW}/{'_'.join(str(int(b)) for b in bounds)}.json"
    if not os.path.exists(f):
        b4 = gpd.GeoSeries([Point(bounds[0], bounds[1]), Point(bounds[2], bounds[3])], crs=25830).to_crs(4326)
        s, w, n, e = b4.iloc[0].y, b4.iloc[0].x, b4.iloc[1].y, b4.iloc[1].x
        q = (f'[out:json][timeout:120];(way["natural"="water"]["water"="river"]({s},{w},{n},{e});'
             f'relation["natural"="water"]["water"="river"]({s},{w},{n},{e});'
             f'way["waterway"="riverbank"]({s},{w},{n},{e});relation["waterway"="riverbank"]({s},{w},{n},{e}););out geom;')
        data = None
        for k, ep in enumerate(["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"] * 3):
            try:
                req = urllib.request.Request(ep, urllib.parse.urlencode({"data": q}).encode(), {"User-Agent": "research-script/1.0"})
                data = json.load(urllib.request.urlopen(req, timeout=180))
                break
            except Exception as e:
                print(f"  overpass {ep} failed ({e}); retrying", flush=True)
                time.sleep(15 * (k + 1))
        if data is None:
            return None
        json.dump(data, open(f, "w"))
    d = json.load(open(f))
    polys = []
    for el in d["elements"]:
        if el["type"] == "way" and "geometry" in el and len(el["geometry"]) >= 4:
            c = [(p["lon"], p["lat"]) for p in el["geometry"]]
            if c[0] == c[-1]:  # only closed ways are areas
                polys.append(Polygon(c))
        elif el["type"] == "relation":
            # multipolygon members are open line pieces: merge them into rings before making polygons
            outer = [LineString([(p["lon"], p["lat"]) for p in m["geometry"]]) for m in el.get("members", [])
                     if m.get("role") == "outer" and len(m.get("geometry", [])) >= 2]
            inner = [LineString([(p["lon"], p["lat"]) for p in m["geometry"]]) for m in el.get("members", [])
                     if m.get("role") == "inner" and len(m.get("geometry", [])) >= 2]
            o = unary_union(list(polygonize(unary_union(outer)))) if outer else None
            if o is not None and not o.is_empty:
                if inner:
                    o = o.difference(unary_union(list(polygonize(unary_union(inner)))))
                polys.append(o)
    if not polys:
        return None
    g = gpd.GeoSeries([p.buffer(0) for p in polys], crs=4326).to_crs(25830)
    return unary_union(list(g))


def build(sid):
    s = sites.loc[sid]
    pt = gpd.GeoSeries([Point(s.lon, s.lat)], crs=4326).to_crs(25830).iloc[0]
    _, upland = centreline(pt, sid)  # HydroRIVERS: catchment area only
    rname = s.river if isinstance(s.river, str) and s.river else s.site_river
    line, s_w, osm_name = osm_centreline(sid, s.lon, s.lat, rname)  # Amendment 3
    s0, s1 = max(0.0, s_w - REACH), min(line.length, s_w + REACH)
    corridor = LineString([line.interpolate(x).coords[0] for x in np.arange(s0, s1, 50)]).buffer(HALF + 200)
    minx, miny, maxx, maxy = corridor.bounds
    bounds = (np.floor(minx / RES) * RES, np.floor(miny / RES) * RES, np.ceil(maxx / RES) * RES, np.ceil(maxy / RES) * RES)
    dem = ee_grid(fab, bounds)
    b20 = ee_grid(built20, bounds, "u8").astype(bool)
    occ = ee_grid(gsw.unmask(0), bounds)
    lab, n = ndimage.label(b20)
    sizes = ndimage.sum(b20, lab, range(1, n + 1)) * RES * RES / 1e4
    keep = np.isin(lab, np.nonzero(sizes >= 1)[0] + 1)
    dist_town = ndimage.distance_transform_edt(~keep) * RES if keep.any() else np.full(dem.shape, np.inf)

    def sample(arr, xs, ys, order=1):
        cols = (xs - bounds[0]) / RES - 0.5
        rows = (bounds[3] - ys) / RES - 0.5
        return ndimage.map_coordinates(arr, [rows, cols], order=order, mode="nearest")

    offs = np.arange(-HALF, HALF + DS, DS, dtype=float)
    secs = np.arange(s0 + 50, s1 - 50, SPACING)
    Z, X, Y, cen, town, occ_s = [], [], [], [], [], []
    for x in secs:
        p, a, b = line.interpolate(x), line.interpolate(x - 50), line.interpolate(x + 50)
        tx, ty = b.x - a.x, b.y - a.y
        nrm = np.hypot(tx, ty)
        nx, ny = -ty / nrm, tx / nrm  # left of flow direction is positive
        xs, ys = p.x + offs * nx, p.y + offs * ny
        z = sample(dem, xs, ys)
        near = np.abs(offs) <= SNAP  # Amendment 3: 30 m (was 150 m)
        ic = np.nonzero(near)[0][np.argmin(z[near])]
        Z.append(z), X.append(xs), Y.append(ys), cen.append(ic)
        town.append(bool(sample(dist_town, np.array([p.x]), np.array([p.y]), order=0)[0] <= 500))
        occ_s.append(sample(occ, xs, ys, order=0))
    Z, X, Y, cen, occ_s = map(np.array, (Z, X, Y, cen, occ_s))
    pos = secs - s_w  # negative = upstream of the weir

    # channel width: OSM river polygons on downstream sections, else JRC occurrence >= 50 %
    polys = osm_river_polys(bounds)
    W = np.full(len(secs), np.nan)
    for k in range(len(secs)):
        if polys is None:
            break
        tr = LineString([(X[k, 0], Y[k, 0]), (X[k, -1], Y[k, -1])]).intersection(polys)
        c = Point(X[k, cen[k]], Y[k, cen[k]])
        parts = [tr] if tr.geom_type == "LineString" else list(getattr(tr, "geoms", []))
        hit = [g.length for g in parts if g.length > 0 and g.distance(c) < 60]
        if hit:
            W[k] = max(hit)
    widths, src = list(W[(pos > 200) & (pos <= 3000) & ~np.isnan(W)]), "OSM"  # 0.2-3 km downstream
    if len(widths) < 10:
        src = "JRC occurrence>=50%"
        widths = [((occ_s[k] >= 50) & (np.abs(offs - offs[cen[k]]) <= 300)).sum() * DS for k in np.nonzero((pos > 200) & (pos <= 3000))[0]]
        widths = [w for w in widths if w > 0]
    B = float(np.median(widths)) if widths else np.nan  # nan -> must be measured from PNOA aerial photos
    np.savez_compressed(f"{OUT}/geom_{sid}.npz", Z=Z, X=X, Y=Y, cen=cen, offs=offs, pos=pos, town=np.array(town), B=B, W=W)
    rec = {"site_id": sid, "site": s.site_town, "upland_km2": round(upland, 1), "n_sections": len(secs),
           "upstream_km": round(-pos.min() / 1000, 1), "downstream_km": round(pos.max() / 1000, 1),
           "B_m": round(B, 1) if B == B else None, "B_source": src if B == B else "none: measure from PNOA", "B_n": len(widths), "town_sections": int(np.sum(town)),
           "town_sections_upstream": int(np.sum(np.array(town) & (pos < 0))), "centreline": f"OSM: {osm_name}"}
    print(rec, flush=True)
    return rec


if __name__ == "__main__":
    ids = sys.argv[1:] or PRIMARY
    rows = [build(s) for s in ids]
    f = f"{OUT}/geom.csv"
    old = pd.read_csv(f) if os.path.exists(f) else pd.DataFrame()
    pd.concat([old[~old.site_id.isin(ids)] if len(old) else old, pd.DataFrame(rows)]).to_csv(f, index=False)
