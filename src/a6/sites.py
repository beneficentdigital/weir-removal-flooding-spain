"""Addendum 6 (frozen 2026-12-03): sites, impact zones and control reaches, by the plan's rules.

Per ENRR removal (demolition 2016-2021, height > 0; n = 180):
  1. Centreline: OSM waterway=river|stream|canal ways within 50 m of the weir point; highest class first
     (river > stream > canal), then nearest (Addendum 5 Amendment 2 rule, adopted by Addendum 6). Joined on
     shared nodes, oriented as drawn (OSM ways run downstream), same-name preference at confluences
     (same code as src/lidar/corridor.py), traced 10 km up and 6 km down. None within 50 m -> excluded.
  2. Bed slope (as src/floodmap/gfm_zones.py, Addendum 2): MERIT elevation, minimum within 200 m of the
     weir and of the point 5 km upstream (or the traced end if shorter). L = height / slope, clipped to
     [1 km, traced upstream length].
  3. Zones (Addendum 2): pixels (20 m, EPSG:25830) within 1 km of the centreline; position along the river =
     nearest point on the centreline. Z1 = from L upstream to the weir, Z2 = first 1 km downstream.
  4. Site catchment = MERIT Hydro upstream area, maximum within 100 m of the snapped point.
     Site floodplain for the control rule = eligible floodplain within 1 km of the centreline 5 km up and
     down (a 10 km reach, as the controls).
  5. Controls (main plan): HydroRIVERS segment 10-40 km from the site, catchment 0.5-2x, reach = 5 km down
     + 5 km up the main branch buffered 1 km (as src/floodmap/control_reaches.py), no DRE/ENRR removal
     within 10 km of the reach's river, eligible floodplain 0.5-2x the site's; the 2 closest in catchment
     area, at least 10 km apart. Not implemented: same-river reaches 40-60 km away along the network
     (only straight-line 10-40 km candidates are searched), which can only give fewer candidates.
Eligible floodplain (main plan): HAND < 10 m, slope < 5 deg, JRC occurrence < 80 %, not WorldCover built-up.

Usage: python src/a6/sites.py [CODIGO ...]      (no args = all 180)
Writes data/processed/a6/sites.csv and data/processed/a6/geoms.gpkg (EPSG:4326; parts Z1, Z2, C1, C2,
reach, centreline). Small files only; OSM responses cached gzipped in data/raw/osm/a6/.
"""
import gzip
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
import shapely
from affine import Affine
from rasterio.features import rasterize, shapes
from shapely.geometry import LineString, Point, shape
from shapely.ops import substring, unary_union

ee.Initialize(project=os.environ["EE_PROJECT"])
ee.data.setDeadline(180000)
CRS, RES = 25830, 20
UP, DOWN, SNAP, BUF = 10000, 6000, 50, 1000
RANK = {"river": 0, "stream": 1, "canal": 2}
RAW, OUT = "data/raw/osm/a6", "data/processed/a6"
EPS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
       "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]

merit = ee.Image("MERIT/Hydro/v1_0_1")
gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater").select("occurrence").unmask(0)
slope_img = ee.Terrain.slope(ee.Image("NASA/NASADEM_HGT/001").select("elevation"))
built = ee.ImageCollection("ESA/WorldCover/v200").first().eq(50)
ELIG = gsw.lt(80).And(merit.select("hnd").lt(10)).And(slope_img.lt(5)).And(built.Not()).rename("e")


def enrr_sites():
    g = gpd.read_file("data/raw/enrr/220311_Azudes_demolidos.shp").to_crs(CRS)
    y = pd.to_numeric(g.DEMOLICI__, errors="coerce")
    s = g[(y >= 2016) & (y <= 2021) & (g.ALTURA__M_ > 0)].copy()
    s["year"] = y[s.index].astype(int)
    return s


def all_removals():
    dre = pd.read_csv("data/processed/dre_removals_spain.csv")
    a = gpd.GeoSeries(gpd.points_from_xy(dre.lon, dre.lat), crs=4326).to_crs(CRS)
    e = gpd.read_file("data/raw/enrr/220311_Azudes_demolidos.shp").to_crs(CRS).geometry
    return gpd.GeoSeries(pd.concat([a, e], ignore_index=True), crs=CRS)


def overpass(q, f):
    if not os.path.exists(f):
        for k, ep in enumerate(EPS * 3):
            try:
                req = urllib.request.Request(ep, urllib.parse.urlencode({"data": q}).encode(), {"User-Agent": "research-script/1.0"})
                data = urllib.request.urlopen(req, timeout=300).read()
                json.loads(data)
                with gzip.open(f, "wb") as fh:
                    fh.write(data)
                break
            except Exception as e:
                print(f"  overpass {ep} failed ({str(e)[:80]}); retrying", flush=True)
                time.sleep(10 + 20 * k)
    with gzip.open(f, "rb") as fh:
        return json.load(fh)


def to_ll(geom):
    return gpd.GeoSeries([geom], crs=CRS).to_crs(4326).iloc[0]


def ee_geom(geom):
    return ee.Geometry(to_ll(geom).__geo_interface__)


def centreline(code, pt):
    lon, lat = to_ll(pt).coords[0]
    d = overpass(f'[out:json][timeout:240];way["waterway"~"^(river|stream|canal)$"](around:{UP + 500},{lat},{lon});out geom tags;',
                 f"{RAW}/{code}.json.gz")
    ways = []
    for el in d["elements"]:
        if el["type"] != "way" or len(el.get("geometry", [])) < 2:
            continue
        ll = [(round(p["lon"], 7), round(p["lat"], 7)) for p in el["geometry"]]
        ways.append({"id": el["id"], "name": el.get("tags", {}).get("name", ""), "type": el["tags"]["waterway"], "ll": ll})
    if not ways:
        return {"status": "excluded: no OSM waterway within 50 m"}
    xy = gpd.GeoSeries([LineString(w["ll"]) for w in ways], crs=4326).to_crs(CRS)
    for w, g in zip(ways, xy):
        w["xy"], w["len"] = list(g.coords), g.length
    dist = xy.distance(pt).values
    near = [i for i in range(len(ways)) if dist[i] <= SNAP]
    if not near:
        return {"status": f"excluded: nearest OSM waterway {dist.min():.0f} m away (> {SNAP} m)"}
    start = min(near, key=lambda i: (RANK[ways[i]["type"]], dist[i]))
    node = defaultdict(list)
    for i, w in enumerate(ways):
        for j, n in enumerate(w["ll"]):
            node[n].append((i, j))
    name = ways[start]["name"]
    chain_dn, cur, seen = [], start, {start}
    while True:
        nxt = [i for i, j in node[ways[cur]["ll"][-1]] if i not in seen and j == 0]
        if not nxt:
            break
        same = [i for i in nxt if ways[i]["name"] == name and name]
        cur = (same or nxt)[0]
        seen.add(cur)
        chain_dn.append(cur)
        if sum(ways[i]["len"] for i in chain_dn) > DOWN + 500:
            break
    sys.setrecursionlimit(5000)

    def up(i, depth=0, used=frozenset()):
        cands = [k for k, j in node[ways[i]["ll"][0]] if k != i and k not in used and j == len(ways[k]["ll"]) - 1]
        if depth > 400 or not cands:
            return []
        same = [k for k in cands if ways[k]["name"] == name and name]
        best, blen = [], -1
        for k in (same or cands):
            c = up(k, depth + 1, used | {i}) + [k]
            cl = sum(ways[m]["len"] for m in c)
            if cl > blen:
                best, blen = c, cl
            if cl > UP + 500:
                break
        return best

    order = up(start) + [start] + chain_dn
    coords = []
    for i in order:
        coords += ways[i]["xy"] if not coords else ways[i]["xy"][1:]
    line = LineString(coords)
    s_w = line.project(pt)
    s0, s1 = max(0.0, s_w - UP), min(line.length, s_w + DOWN)
    line = substring(line, s0, s1)
    return {"status": "ok", "line": line, "s_w": s_w - s0, "snap_m": round(float(dist[start]), 1), "ways_within_50m": len(near),
            "way_name": name, "way_type": ways[start]["type"]}


def zones(line, s_w, L):
    region = substring(line, max(0, s_w - L), min(line.length, s_w + 1000)).buffer(BUF + 2 * RES)
    minx, miny, maxx, maxy = region.bounds
    minx, miny = np.floor(minx / RES) * RES, np.floor(miny / RES) * RES
    maxx, maxy = np.ceil(maxx / RES) * RES, np.ceil(maxy / RES) * RES
    w, h = int((maxx - minx) / RES), int((maxy - miny) / RES)
    T = Affine(RES, 0, minx, 0, -RES, maxy)
    jj, ii = np.mgrid[0:h, 0:w]
    pts = shapely.points(minx + (ii.ravel() + 0.5) * RES, maxy - (jj.ravel() + 0.5) * RES)
    d = shapely.distance(line, pts)
    pos = shapely.line_locate_point(line, pts) - s_w
    z = np.zeros(h * w, np.uint8)
    z[(d <= BUF) & (pos >= 0) & (pos < 1000)] = 2
    z[(d <= BUF) & (pos < 0) & (pos >= -L)] = 1
    z = z.reshape(h, w)
    out = {}
    for k, nm in ((1, "Z1"), (2, "Z2")):
        polys = [shape(g) for g, v in shapes(z, mask=z == k, transform=T) if v == k]
        out[nm] = unary_union(polys)
    return out


def reach_geom(start, R, ups):
    segs, km, cur = [], 0.0, start
    while cur in R.index and km < 5:
        segs.append(cur); km += R.at[cur, "LENGTH_KM"]; cur = R.at[cur, "NEXT_DOWN"]
    km, cur = 0.0, start
    while km < 5:
        c = [u for u in ups.get(cur, []) if u in R.index]
        if not c:
            break
        cur = max(c, key=lambda u: R.at[u, "UPLAND_SKM"]); segs.append(cur); km += R.at[cur, "LENGTH_KM"]
    segs = list(dict.fromkeys(segs))
    return R.loc[segs].geometry.union_all()


def eligible_ha(geoms):
    fc = ee.FeatureCollection([ee.Feature(ee_geom(g), {"i": i}) for i, g in enumerate(geoms)])
    r = ELIG.multiply(ee.Image.pixelArea().divide(1e4)).reduceRegions(fc, ee.Reducer.sum(), 20, ee.Projection(f"EPSG:{CRS}"))
    v = dict(zip(r.aggregate_array("i").getInfo(), r.aggregate_array("sum").getInfo()))
    return [v.get(i) or 0.0 for i in range(len(geoms))]


def main(only):
    os.makedirs(RAW, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    S = enrr_sites()
    if only:
        S = S[S.CODIGO.astype(str).isin(only)]
    riv = gpd.read_file("data/raw/hydrorivers/hydrorivers_spain_bbox.gpkg").to_crs(CRS)
    R = riv.set_index("HYRIV_ID")
    ups = defaultdict(list)
    for hid, nd in R.NEXT_DOWN.items():
        if nd:
            ups[nd].append(hid)
    rem = all_removals()
    rem_sidx = rem.sindex
    rows, geo = [], []
    for s in S.itertuples():
        try:
            site(s, R, ups, rem_sidx, rows, geo)
        except Exception as ex:
            print(s.CODIGO, "ERROR", str(ex)[:200], flush=True)
            rows.append({"code": str(s.CODIGO), "name": s.NOMBRE, "height_m": s.ALTURA__M_, "year": s.year, "status": f"error: {str(ex)[:120]}"})
        if len(rows) % 10 == 0:
            save(rows, geo, only)
    save(rows, geo, only)


def save(rows, geo, only):
    tag = os.environ.get("A6_TAG") or ("" if not only else "_" + "_".join(only) if len(only) <= 8 else "_subset")
    pd.DataFrame(rows).to_csv(f"{OUT}/sites{tag}.csv", index=False)
    if geo:
        gpd.GeoDataFrame(geo, crs=CRS).to_crs(4326).to_file(f"{OUT}/geoms{tag}.gpkg", driver="GPKG")


def site(s, R, ups, rem_sidx, rows, geo):
    riv = R.reset_index()
    if True:
        code = str(s.CODIGO)
        rec = {"code": code, "name": s.NOMBRE, "river": s.CAUCE, "dh": s.DH, "height_m": s.ALTURA__M_, "year": s.year,
               "x": s.geometry.x, "y": s.geometry.y}
        c = centreline(code, s.geometry)
        rec["status"] = c["status"]
        if c["status"] != "ok":
            rows.append(rec); print(code, c["status"], flush=True); return
        line, s_w = c["line"], c["s_w"]
        rec.update({k: c[k] for k in ("snap_m", "ways_within_50m", "way_name", "way_type")})
        # reported check, not a rule: does the register's river name appear in the snapped OSM way's name?
        import unicodedata
        norm = lambda t: unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
        words = [w for w in norm(s.CAUCE).replace("(", " ").replace(")", " ").split() if len(w) > 3 and w not in ("arroyo", "riera", "barranco", "erreka", "regato")]
        rec["name_match"] = any(w in norm(c["way_name"]) for w in words) if words else None
        up_len, dn_len = s_w, line.length - s_w
        snap_pt = line.interpolate(s_w)
        s_up = max(0.0, s_w - 5000)
        fc = ee.FeatureCollection([ee.Feature(ee_geom(line.interpolate(v).buffer(200)), {"k": k}) for k, v in (("w", s_w), ("u", s_up))]
                                  + [ee.Feature(ee_geom(snap_pt.buffer(100)), {"k": "a"})])
        r = merit.select(["elv", "upa"]).reduceRegions(fc, ee.Reducer.min().combine(ee.Reducer.max(), sharedInputs=True), 90).getInfo()
        v = {f["properties"]["k"]: f["properties"] for f in r["features"]}
        slope = (v["u"]["elv_min"] - v["w"]["elv_min"]) / (s_w - s_up) if s_w - s_up > 0 else np.nan
        L = float(np.clip(s.ALTURA__M_ / slope, 1000, up_len)) if slope and slope > 0 else float(max(min(up_len, UP), 0))
        upa = v["a"]["upa_max"]
        rec.update({"traced_up_m": round(up_len), "traced_down_m": round(dn_len), "bed_slope": round(slope, 5) if slope == slope else None,
                    "L_m": round(L), "catchment_km2": round(upa, 1)})
        z = zones(line, s_w, L)
        site_reach = substring(line, max(0, s_w - 5000), min(line.length, s_w + 5000)).buffer(BUF)
        e = eligible_ha([z["Z1"], z["Z2"], site_reach])
        rec.update({"Z1_floodplain_ha": round(e[0], 1), "Z2_floodplain_ha": round(e[1], 1), "reach_floodplain_ha": round(e[2], 1)})
        for nm, g in (("Z1", z["Z1"]), ("Z2", z["Z2"]), ("reach", site_reach), ("centreline", line)):
            geo.append({"code": code, "part": nm, "geometry": g})
        # controls
        d = riv.distance(s.geometry)
        cand = riv[(d >= 10000) & (d <= 40000) & riv.UPLAND_SKM.between(0.5 * upa, 2 * upa)].copy()
        cand["area_gap"] = np.abs(np.log(cand.UPLAND_SKM / upa))
        cand = cand.sort_values("area_gap")
        rec["control_candidates"] = len(cand)
        # candidates passing the removal rule, in catchment-gap order (one per HydroRIVERS reach start; up to 40),
        # then floodplain for all of them in one Earth Engine call, then pick greedily (2, >= 10 km apart)
        pool, seen_pts = [], []
        for cnd in cand.itertuples():
            if len(pool) >= 40:
                break
            pt_c = cnd.geometry.centroid
            if any(pt_c.distance(q) < 1000 for q in seen_pts):  # adjacent segments give near-identical reaches
                continue
            rl = reach_geom(cnd.HYRIV_ID, R, ups)
            if len(rem_sidx.query(rl.buffer(10000), predicate="intersects")):
                continue
            seen_pts.append(pt_c)
            pool.append({"hyriv": cnd.HYRIV_ID, "upa": cnd.UPLAND_SKM, "pt": pt_c, "geom": rl.buffer(BUF),
                         "dist_km": round(d[cnd.Index] / 1000, 1)})
        rec["control_pool"] = len(pool)
        kept = []
        for p, ha in zip(pool, eligible_ha([p["geom"] for p in pool]) if pool else []):
            if len(kept) < 2 and 0.5 * e[2] <= ha <= 2 * e[2] and not any(p["pt"].distance(k["pt"]) < 10000 for k in kept):
                kept.append({**p, "ha": ha})
        for n, k in enumerate(kept, 1):
            rec.update({f"C{n}_hyriv": k["hyriv"], f"C{n}_catchment_km2": round(k["upa"], 1), f"C{n}_floodplain_ha": round(k["ha"], 1),
                        f"C{n}_dist_km": k["dist_km"]})
            geo.append({"code": code, "part": f"C{n}", "geometry": k["geom"]})
        rec["n_controls"] = len(kept)
        rows.append(rec)
        print({k: rec.get(k) for k in ("code", "name", "height_m", "way_name", "way_type", "snap_m", "L_m", "catchment_km2",
                                       "Z1_floodplain_ha", "Z2_floodplain_ha", "reach_floodplain_ha", "control_candidates", "n_controls")}, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
