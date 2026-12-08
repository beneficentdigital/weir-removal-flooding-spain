"""Checks 2 and 3 of Addendum 3 (analysis-plan.md): modelled flood extent vs GFM and vs SNCZI T100.

Mapping a 1D profile onto the ground (as HEC-RAS RAS Mapper does for 1D results):
  - 20 m grid (the GFM grid) over the model corridor, EPSG:25830; FABDEM v1.2 resampled bilinear to it
  - each cell gets a station along the line through the section centres (offset 0) and its distance from it;
    cells more than 1.5 km off (the section half-length) or beyond the end sections are outside the domain
  - water level per cell = linear interpolation of the section water levels by station
  - wet where water level > ground, kept only if connected (8-neighbour) to the river line
Check 2: GFM pass with the most detected water among the primary passes (Addendum 2 obs, flow > Q95),
  Badajoz and Villagonzalo. Re-read over the whole domain. Valid = flood 0/1, not exclusion_mask.
  Primary IoU: reference (normal) water excluded from both maps, i.e. the GFM flood extent as defined.
  Also: IoU with reference water counted as water in GFM, hit rate, false-alarm ratio.
  Model at the pass's flow (GloFAS on the pass date, as in Addendum 2), central settings. Both passes are
  after the 2023 removals, so the no-weir model is the comparator. Not tuned: IoU over the sweep is
  printed only as a diagnostic of flow uncertainty.
Check 3: modelled extent at each source's Q100 (where inside the sweep) vs T100 population-risk polygons
  in the domain: share of T100 area inside the modelled extent (overlap only; the layer is not a full extent).
  No weir and P = 0.5, 1.0 (the T100 maps predate the removals).
Output: data/processed/hydraulics/check_extent_gfm.csv, check_extent_t100.csv, extent_<site>.npz (maps)
Usage: python3 src/hydraulics/extent_checks.py
"""
import io
import json
import os
import sys
import time
import urllib.request
import datetime as dt

import ee
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from rasterio import features
from rasterio.transform import from_origin
from scipy import ndimage

sys.path.insert(0, "src/hydraulics")
sys.path.insert(0, "src")
from run import build_sections  # noqa: E402
from step import profile  # noqa: E402
from floodmap import gfm  # noqa: E402

OUT = "data/processed/hydraulics"
RES = 20
CENTRAL = dict(C=1.575, nch=0.040, nfp=0.045, subm=True)
GFM_SITES = ["N05", "N06"]
T100_SITES = ["N05", "N06", "N10"]


def grid(g):
    x, y = g["X"], g["Y"]
    minx, maxx = np.floor(x.min() / RES) * RES - RES, np.ceil(x.max() / RES) * RES + RES
    miny, maxy = np.floor(y.min() / RES) * RES - RES, np.ceil(y.max() / RES) * RES + RES
    w, h = int((maxx - minx) / RES), int((maxy - miny) / RES)
    return (minx, miny, maxx, maxy), w, h


def dem20(sid, bounds, w, h):
    f = f"{OUT}/dem20_{sid}.npy"
    if os.path.exists(f):
        return np.load(f)
    ee.Initialize(project=os.environ["EE_PROJECT"])
    # a mosaic has no native projection; without this, resample() interpolates at the 1-degree default scale
    native = ee.Projection("EPSG:4326").atScale(30.922080775909325)  # FABDEM: 1 arc-second
    fab = ee.ImageCollection("projects/sat-io/open-datasets/FABDEM").mosaic().setDefaultProjection(native).resample("bilinear")
    minx, miny, maxx, maxy = bounds
    rect = ee.Geometry.Rectangle([minx, miny, maxx, maxy], ee.Projection("EPSG:25830"), False)
    tiles = []
    step = 800  # rows per request (download size limit)
    for r0 in range(0, h, step):
        hh = min(step, h - r0)
        top = maxy - r0 * RES
        url = fab.clip(rect).rename("b").toFloat().getDownloadURL(
            {"crs": "EPSG:25830", "crsTransform": [RES, 0, minx, 0, -RES, top], "dimensions": f"{w}x{hh}", "format": "NPY"})
        for k in range(4):
            try:
                tiles.append(np.load(io.BytesIO(urllib.request.urlopen(url, timeout=300).read()))["b"].astype(float))
                break
            except Exception:
                if k == 3:
                    raise
                time.sleep(10)
    d = np.vstack(tiles)
    np.save(f, d)
    return d


def stations(g, bounds, w, h):
    i0 = int(np.argmin(np.abs(g["offs"])))
    cx, cy = g["X"][:, i0], g["Y"][:, i0]
    line = shapely.LineString(np.c_[cx, cy])
    s_sec = np.r_[0, np.cumsum(np.hypot(np.diff(cx), np.diff(cy)))]
    minx, _, _, maxy = bounds
    xs = minx + (np.arange(w) + 0.5) * RES
    ys = maxy - (np.arange(h) + 0.5) * RES
    X, Y = np.meshgrid(xs, ys)
    pts = shapely.points(X.ravel(), Y.ravel())
    s = shapely.line_locate_point(line, pts).reshape(h, w)
    d = shapely.distance(line, pts).reshape(h, w)
    dom = (d <= 1500) & (s > 0) & (s < s_sec[-1])
    return s, d, s_sec, dom, line


def wet_map(ws_sec, s, d, s_sec, dom, dem):
    wl = np.interp(s, s_sec, ws_sec)
    wet = dom & (wl > dem)
    lab, _ = ndimage.label(wet, structure=np.ones((3, 3)))
    seed = np.unique(lab[wet & (d <= RES * 1.5)])
    return np.isin(lab, seed[seed > 0])


def model_ws(secs, g, Q, P):
    zb = g["_zb"]
    kw = int(np.argmin(np.abs(g["pos"])))
    weir = None if P is None else dict(k=kw, crest=zb[kw] + P, C=CENTRAL["C"], submergence=CENTRAL["subm"])
    ws, _ = profile(secs, Q, float(g["_S_down"]), weir=weir)
    return ws


def gfm_pass(sid, acq, bounds, w, h):
    f = f"{OUT}/gfm_{sid}_{acq}.npz"
    if os.path.exists(f):
        z = np.load(f)
        return z["flood"], z["excl"], z["refw"]
    import pyproj
    T = pyproj.Transformer.from_crs(25830, 4326, always_xy=True)
    lon, lat = T.transform([bounds[0], bounds[2], bounds[0], bounds[2]], [bounds[1], bounds[1], bounds[3], bounds[3]])
    t = dt.datetime.strptime(acq, "%Y%m%dT%H%M%S").replace(tzinfo=dt.timezone.utc)
    items = gfm.search_bbox((min(lon), min(lat), max(lon), max(lat)), t.date().isoformat(), t.date().isoformat())
    its = [i for i in items if abs((dt.datetime.fromisoformat(i["properties"]["datetime"].replace("Z", "+00:00")) - t).total_seconds()) <= 120]
    print(f"  {sid} {acq}: {len(its)} GFM items", flush=True)
    flood, excl, refw = gfm.mosaic(its, bounds, w, h, crs="EPSG:25830")
    np.savez_compressed(f, flood=flood, excl=excl, refw=refw)
    return flood, excl, refw


def scores(mod, obs, ev):
    m, o = mod & ev, obs & ev
    tp, fp, fn = (m & o).sum(), (m & ~o).sum(), (~m & o).sum()
    return dict(iou=tp / (tp + fp + fn) if tp + fp + fn else np.nan, hit_rate=tp / (tp + fn) if tp + fn else np.nan,
                false_alarm=fp / (tp + fp) if tp + fp else np.nan, obs_km2=o.sum() * RES * RES / 1e6, mod_km2=m.sum() * RES * RES / 1e6)


def main():
    marks = pd.read_csv(f"{OUT}/flow_markers.csv")
    t100 = gpd.read_file("data/raw/t100/riesgo_poblacion_t100_pb_simpl.gpkg")
    rows2, rows3 = [], []
    for sid in sorted(set(GFM_SITES) | set(T100_SITES)):
        g = dict(np.load(f"{OUT}/geom_{sid}.npz"))
        bounds, w, h = grid(g)
        dem = dem20(sid, bounds, w, h)
        s, d, s_sec, dom, line = stations(g, bounds, w, h)
        secs, _ = build_sections(g, g["_zb"], float(g["_B"]), CENTRAL["nch"], CENTRAL["nfp"])
        maps = {"dom": dom, "dem": dem}
        if sid in GFM_SITES:
            o = pd.read_csv(f"data/processed/gfm/obs_primary/{sid}.csv")
            a = o.groupby(["acq", "q_m3s"]).flooded_px.sum().reset_index().sort_values("flooded_px", ascending=False).iloc[0]
            acq, q = a.acq, float(a.q_m3s)
            flood, excl, refw = gfm_pass(sid, acq, bounds, w, h)
            ev = dom & ((flood == 0) | (flood == 1)) & ~excl
            ws = model_ws(secs, g, q, None)
            wet = wet_map(ws, s, d, s_sec, dom, dem)
            prim = scores(wet & ~refw, flood == 1, ev & ~refw)
            withref = scores(wet, (flood == 1) | refw, ev)
            rows2.append({"site_id": sid, "acq": acq, "Q_glofas": q, "model": "no weir, central", "valid_share": ev.sum() / dom.sum(),
                          **{f"{k}": round(v, 3) for k, v in prim.items()}, "iou_incl_ref_water": round(withref["iou"], 3)})
            maps.update(gfm_flood=flood, gfm_excl=excl, gfm_refw=refw, wet_gfm=wet)
            flows = pd.read_csv(f"{OUT}/flows.csv").query("site_id == @sid").Q.values
            diag = []
            for qq in flows[flows >= 50]:
                wq = wet_map(model_ws(secs, g, qq, None), s, d, s_sec, dom, dem)
                diag.append((round(qq), round(scores(wq & ~refw, flood == 1, ev & ~refw)["iou"], 3)))
            print(sid, "IoU over the sweep (diagnostic, not used):", diag, flush=True)
            rows2[-1]["sweep_best_Q"], rows2[-1]["sweep_best_iou"] = max(diag, key=lambda t: t[1])
        if sid in T100_SITES:
            tp = t100[t100.intersects(shapely.box(*bounds))]
            minx, miny, maxx, maxy = bounds
            tr = from_origin(minx, maxy, RES, RES)
            tm = features.rasterize(((geom, 1) for geom in tp.geometry), out_shape=(h, w), transform=tr, dtype="uint8").astype(bool) if len(tp) else np.zeros((h, w), bool)
            tm &= dom
            maps["t100"] = tm
            qmax = pd.read_csv(f"{OUT}/flows.csv").query("site_id == @sid").Q.max()
            for r_ in marks[marks.site_id == sid].itertuples():
                q = r_.Q100
                if not (q == q) or q > qmax:
                    rows3.append({"site_id": sid, "flow": f"Q100 {r_.source}", "Q": q, "note": "not estimable: Q100 missing or above the sweep"})
                    continue
                for P in [None, 0.5, 1.0]:
                    wet = wet_map(model_ws(secs, g, q, P), s, d, s_sec, dom, dem)
                    maps[f"wet_q100_{r_.source.split()[0]}_{P}"] = wet
                    rows3.append({"site_id": sid, "flow": f"Q100 {r_.source}", "Q": round(q, 1), "P": P,
                                  "t100_km2_in_domain": round(tm.sum() * RES * RES / 1e6, 3),
                                  "mod_km2": round(wet.sum() * RES * RES / 1e6, 3),
                                  "t100_share_inside_model": round((tm & wet).sum() / tm.sum(), 3) if tm.any() else None,
                                  "model_share_inside_t100": round((tm & wet).sum() / wet.sum(), 3) if wet.any() else None})
        np.savez_compressed(f"{OUT}/extent_{sid}.npz", bounds=np.array(bounds), **{k: v for k, v in maps.items()})
        print(sid, "done", flush=True)
    pd.set_option("display.width", 250)
    r2, r3 = pd.DataFrame(rows2), pd.DataFrame(rows3)
    r2.to_csv(f"{OUT}/check_extent_gfm.csv", index=False)
    r3.to_csv(f"{OUT}/check_extent_t100.csv", index=False)
    print(r2.to_string(index=False))
    print(r3.to_string(index=False))


if __name__ == "__main__":
    main()
