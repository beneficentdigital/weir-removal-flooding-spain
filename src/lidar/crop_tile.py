"""Addendum 5 Amendment 1: crop each downloaded LiDAR tile to the site corridor, check, log, then delete it.

For each source tile:
  1. log file name, size, SHA-256, point count, CRS, point format and flight days (GPS times);
  2. keep ALL points (all classes) inside the corridor (+-150 m, 2,000 m up to 500 m down), and
     class-2 points inside the stable-ground band (150-400 m either side, 0-1,000 m up);
  3. write <out>/<idx>/<survey>/<tile>_corridor.laz and <tile>_band.laz (same point format, scales, offsets,
     VLRs as the source; empty parts are not written);
  4. re-open each written file and check its point count equals the count selected from the source;
  5. only if every check passed AND --delete is given, delete the source tile.
No heights are compared here.

usage: .venv-model/bin/python src/lidar/crop_tile.py <idx> <before|after> [--delete] TILE.laz [...]
Log: data/processed/lidar/tile_log.csv (one row per source tile; appended).
"""
import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import datetime

import geopandas as gpd
import laspy
import numpy as np
import shapely
from shapely.geometry import shape

sys.path.insert(0, os.path.dirname(__file__))
from laz_dates import flight_days  # noqa: E402

CORR = "data/processed/lidar/corridors"
OUT = "data/processed/lidar/crops"
LOG = "data/processed/lidar/tile_log.csv"
COLS = ["logged", "idx", "survey", "file", "bytes", "sha256", "points", "epsg", "point_format", "flight_days",
        "kept_corridor", "kept_band", "check", "deleted"]


def sha256(f):
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def tile_epsg(header, name):
    try:
        crs = header.parse_crs()
        if crs is not None and crs.to_epsg():
            return crs.to_epsg()
    except Exception:
        pass
    for z in ("29", "30", "31"):  # PNOA names carry the zone, e.g. _H29_
        if f"_H{z}_" in name or f"-H{z}-" in name:
            return int("258" + z)
    return None


def crop(idx, survey, src, delete):
    g = json.load(open(f"{CORR}/{idx}.geojson"))
    parts = {f["properties"]["part"]: shape(f["geometry"]) for f in g["features"]}
    name = os.path.basename(src)
    row = {"logged": datetime.now().isoformat(timespec="seconds"), "idx": idx, "survey": survey, "file": name,
           "bytes": os.path.getsize(src), "sha256": sha256(src), "deleted": False}
    with laspy.open(src) as r:
        h = r.header
        epsg = tile_epsg(h, name) or g["properties"]["crs"]
        row.update(points=h.point_count, epsg=epsg, point_format=h.point_format.id)
    days = flight_days(src)
    row["flight_days"] = "GPS week time only" if days is None else "; ".join(f"{k} {n}" for k, n in days.items())

    to = lambda geom: gpd.GeoSeries([geom], crs=4326).to_crs(epsg).iloc[0]
    corr, band = to(parts["corridor"]), to(parts["band"])
    shapely.prepare(corr)
    shapely.prepare(band)
    odir = f"{OUT}/{idx}/{survey}"
    os.makedirs(odir, exist_ok=True)
    stem = os.path.splitext(name)[0]
    paths = {"corridor": f"{odir}/{stem}_corridor.laz", "band": f"{odir}/{stem}_band.laz"}
    kept = {"corridor": 0, "band": 0}
    writers = {}
    with laspy.open(src) as r:
        for pts in r.chunk_iterator(2_000_000):
            x, y = np.asarray(pts.x), np.asarray(pts.y)
            sel = {"corridor": shapely.contains_xy(corr, x, y),
                   "band": shapely.contains_xy(band, x, y) & (np.asarray(pts.classification) == 2)}
            for k, m in sel.items():
                n = int(m.sum())
                if not n:
                    continue
                if k not in writers:
                    writers[k] = laspy.open(paths[k], mode="w", header=laspy.LasHeader(point_format=h.point_format, version=h.version))
                    wh = writers[k].header
                    wh.scales, wh.offsets = h.scales, h.offsets
                    wh.vlrs = h.vlrs
                    wh.global_encoding = h.global_encoding
                writers[k].write_points(pts[m])
                kept[k] += n
    for w in writers.values():
        w.close()
    ok = True
    for k, p in paths.items():
        if kept[k]:
            with laspy.open(p) as rr:
                ok &= rr.header.point_count == kept[k]
        elif os.path.exists(p):
            ok = False
    row.update(kept_corridor=kept["corridor"], kept_band=kept["band"], check="ok" if ok else "FAILED")
    if ok and delete:
        os.remove(src)
        row["deleted"] = True
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="") as f:
        w = csv.DictWriter(f, COLS)
        if new:
            w.writeheader()
        w.writerow(row)
    print(f"{name}: {row['points']:,} pts, EPSG {epsg}, flown {row['flight_days']}; kept corridor {kept['corridor']:,}, "
          f"band(class 2) {kept['band']:,}; check {row['check']}; deleted {row['deleted']}")
    return ok


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("idx", type=int)
    a.add_argument("survey", choices=["before", "after"])
    a.add_argument("--delete", action="store_true")
    a.add_argument("tiles", nargs="+")
    o = a.parse_args()
    bad = [t for t in o.tiles if not crop(o.idx, o.survey, t, o.delete)]
    sys.exit(1 if bad else 0)
