"""Addendum 5 Amendment 1: crop corridor for one removal, and the CNIG tiles it needs.

Rule (frozen 2026-12-03):
  - centreline: OSM waterway=river|stream|canal way within 50 m of the weir point (Amendment 2 draft: highest
    class river > stream > canal first, then nearest; was nearest), joined on
    shared nodes and oriented as drawn (OSM ways run downstream). No way within 50 m -> excluded.
  - kept: all points within +-150 m of the centreline, 2,000 m upstream to 500 m downstream.
  - stable-ground band (class 2 only): 150-400 m either side, 0-1,000 m upstream.

Joining at confluences (not fixed by the amendment; same choice as src/hydraulics/geometry.py, Addendum 3
Amendment 3): upstream, prefer a way with the same name; among those, the one whose chain reaches
furthest. Downstream, prefer the same name.

Usage: python src/lidar/corridor.py <idx> [<idx> ...]   (idx from data/processed/lidar/pairs_screen.csv)
Writes data/processed/lidar/corridors/<idx>.geojson (corridor, band, centreline, weir; EPSG:4326)
and data/processed/lidar/corridors/<idx>_tiles.csv (CNIG files intersecting corridor or band).
No downloads of point clouds.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict

import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString, Point, mapping
from shapely.ops import substring

sys.path.insert(0, os.path.dirname(__file__))
from cnig import campaign, search  # noqa: E402

UP, DOWN, HALF, BAND, BAND_UP, SNAP = 2000, 500, 150, 400, 1000, 50
RANK = {"river": 0, "stream": 1, "canal": 2}
RAW = "data/raw/osm/lidar_corridors"
OUT = "data/processed/lidar/corridors"
EPS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
       "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]


def overpass(q, f):
    if not os.path.exists(f):
        for k, ep in enumerate(EPS * 3):
            try:
                req = urllib.request.Request(ep, urllib.parse.urlencode({"data": q}).encode(), {"User-Agent": "research-script/1.0"})
                json.dump(json.load(urllib.request.urlopen(req, timeout=180)), open(f, "w"))
                break
            except Exception as e:
                print(f"  overpass {ep} failed ({e}); retrying", flush=True)
                time.sleep(10 + 20 * k)
    return json.load(open(f))


def utm_epsg(lon):
    return 25800 + int((lon + 180) // 6) + 1  # ETRS89 / UTM zone (29, 30 or 31 in Spain)


def corridor(idx, lon, lat):
    os.makedirs(RAW, exist_ok=True)
    d = overpass(f'[out:json][timeout:120];way["waterway"~"^(river|stream|canal)$"](around:{UP + 1500},{lat},{lon});out geom tags;',
                 f"{RAW}/{idx}.json")
    crs = utm_epsg(lon)
    ways = []
    for el in d["elements"]:
        if el["type"] != "way" or len(el.get("geometry", [])) < 2:
            continue
        ll = [(round(p["lon"], 7), round(p["lat"], 7)) for p in el["geometry"]]
        xy = list(gpd.GeoSeries([LineString(ll)], crs=4326).to_crs(crs).iloc[0].coords)
        t = el.get("tags", {})
        ways.append({"id": el["id"], "name": t.get("name", ""), "type": t.get("waterway"), "ll": ll, "xy": xy,
                     "len": LineString(xy).length})
    pt = gpd.GeoSeries([Point(lon, lat)], crs=4326).to_crs(crs).iloc[0]
    if not ways:
        return {"status": "excluded: no OSM waterway within 50 m"}
    dist = [LineString(w["xy"]).distance(pt) for w in ways]
    near = [i for i in range(len(ways)) if dist[i] <= SNAP]
    if not near:
        return {"status": f"excluded: nearest OSM waterway {min(dist):.0f} m away (> {SNAP} m)"}
    # Amendment 2 (draft): of the ways within 50 m, take the highest class (river > stream > canal), then the nearest
    start = min(near, key=lambda i: (RANK[ways[i]["type"]], dist[i]))
    snap = dist[start]
    n_near = len(near)
    node = defaultdict(list)
    for i, w in enumerate(ways):
        for j, n in enumerate(w["ll"]):
            node[n].append((i, j))
    name = ways[start]["name"]

    # downstream from the start way's end
    chain_dn, cur, seen = [], start, {start}
    while True:
        end = ways[cur]["ll"][-1]
        nxt = [i for i, j in node[end] if i not in seen and j == 0]
        if not nxt:
            break
        same = [i for i in nxt if ways[i]["name"] == name and name]
        cur = (same or nxt)[0]
        seen.add(cur)
        chain_dn.append(cur)
        if sum(ways[i]["len"] for i in chain_dn) > DOWN + 500:
            break

    # upstream from the start way's start: same name first, then the chain reaching furthest
    def up(i, depth=0, used=frozenset()):
        cands = [k for k, j in node[ways[i]["ll"][0]] if k != i and k not in used and j == len(ways[k]["ll"]) - 1]
        if depth > 80 or not cands:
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
    keep = substring(line, s0, s1).buffer(HALF, cap_style=2)
    bline = substring(line, max(0.0, s_w - BAND_UP), s_w)
    band = bline.buffer(BAND, cap_style=2).difference(line.buffer(HALF))
    to_ll = lambda g: gpd.GeoSeries([g], crs=crs).to_crs(4326).iloc[0]
    return {"status": "ok", "crs": crs, "snap_m": round(snap, 1), "ways_within_50m": n_near, "way_name": name, "way_type": ways[start]["type"],
            "up_m": round(s_w - s0), "down_m": round(s1 - s_w), "osm_ways": [ways[i]["id"] for i in order],
            "corridor": to_ll(keep), "band": to_ll(band), "centreline": to_ll(substring(line, s0, s1)), "weir": Point(lon, lat),
            "area_km2": round(keep.area / 1e6, 3), "band_km2": round(band.area / 1e6, 3)}


def main(ids):
    os.makedirs(OUT, exist_ok=True)
    scr = pd.read_csv("data/processed/lidar/pairs_screen.csv").set_index("idx")
    for idx in ids:
        r = scr.loc[idx]
        c = corridor(idx, r.lon, r.lat)
        print(idx, r["name"], c["status"], {k: c[k] for k in ("way_name", "way_type", "snap_m", "up_m", "down_m", "area_km2", "band_km2") if k in c})
        meta = {k: v for k, v in c.items() if k not in ("corridor", "band", "centreline", "weir")}
        if c["status"] != "ok":
            json.dump({"idx": int(idx), **meta}, open(f"{OUT}/{idx}.json", "w"), indent=1)
            continue
        feats = [{"type": "Feature", "properties": {"part": k}, "geometry": mapping(c[k])} for k in ("corridor", "band", "centreline", "weir")]
        json.dump({"type": "FeatureCollection", "properties": {"idx": int(idx), "name": r["name"], **meta}, "features": feats},
                  open(f"{OUT}/{idx}.geojson", "w"))
        area = c["corridor"].union(c["band"]).buffer(0.0003).simplify(0.0002)  # ~30 m pad, then simplified for the query
        rows = []
        for s in ("LIDAR", "LIDA2", "LIDA3"):
            res = search(s, mapping(area))
            time.sleep(1)
            for fname, listed in res or []:
                rows.append({"serie": s, "file": fname, "campaign": campaign(fname), "listed": listed.strip()})
        pd.DataFrame(rows).to_csv(f"{OUT}/{idx}_tiles.csv", index=False)
        for s, g in pd.DataFrame(rows).groupby("serie"):
            print("  ", s, g.campaign.value_counts().to_dict(), list(g.file))


if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:]])
