"""Checks 2 and 3 on LiDAR terrain (Addendum 3, Amendment 4). Post hoc, labelled as such.

As extent_checks.py, except:
  - ground: MDT02 2 m block-averaged to a 5 m grid (Amendment 4), aligned with the 20 m GFM grid (4 x 4 cells);
  - water levels from the MDT02 sections (geom_<site>_mdt02.npz), central settings;
  - the 5 m wet map is scored against GFM / T100 on GFM's own 20 m grid: a 20 m cell is wet when at
    least half of its 16 cells are wet (aggregation rule chosen here, stated in research.md).
GFM masks, the T100 raster and the pass flow are the cached ones from extent_checks.py (no Earth Engine).
Output: data/processed/hydraulics/check_extent_gfm_mdt02.csv, check_extent_t100_mdt02.csv, extent_<site>_mdt02.npz
Run with .venv-model/bin/python from the repo root.
"""
import glob
import sys

import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.warp import reproject
from scipy import ndimage

sys.path.insert(0, "src/hydraulics")
from extent_checks import CENTRAL, grid, model_ws, scores  # noqa: E402
from run import build_sections  # noqa: E402

import shapely  # noqa: E402

OUT = "data/processed/hydraulics"
F = 4  # 5 m cells per 20 m cell, per axis
R5 = 5.0
NAMES = {"N05": "badajoz", "N06": "villagonzalo", "N10": "ribadesella"}


def dem5(sid, bounds, w, h):
    minx, _, _, maxy = bounds
    out = np.full((h * F, w * F), np.nan, dtype="float32")
    with rasterio.open(f"data/raw/mdt02/{NAMES[sid]}_25830.tif") as r:
        reproject(r.read(1), out, src_transform=r.transform, src_crs=r.crs, dst_transform=from_origin(minx, maxy, R5, R5),
                  dst_crs="EPSG:25830", src_nodata=np.nan, dst_nodata=np.nan, resampling=Resampling.average)
    return out.astype(float)


def stations5(g, bounds, w, h):
    i0 = int(np.argmin(np.abs(g["offs"])))
    cx, cy = g["X"][:, i0], g["Y"][:, i0]
    line = shapely.LineString(np.c_[cx, cy])
    s_sec = np.r_[0, np.cumsum(np.hypot(np.diff(cx), np.diff(cy)))]
    minx, _, _, maxy = bounds
    xs = minx + (np.arange(w * F) + 0.5) * R5
    ys = maxy - (np.arange(h * F) + 0.5) * R5
    s = np.empty((h * F, w * F))
    d = np.empty((h * F, w * F))
    for i, y in enumerate(ys):  # row by row (memory)
        pts = shapely.points(xs, np.full_like(xs, y))
        s[i] = shapely.line_locate_point(line, pts)
        d[i] = shapely.distance(line, pts)
    dom = (d <= 1500) & (s > 0) & (s < s_sec[-1])
    return s, d, s_sec, dom


def wet5(ws_sec, s, d, s_sec, dom, dem):
    wl = np.interp(s, s_sec, ws_sec)
    wet = dom & (wl > dem)
    lab, _ = ndimage.label(wet, structure=np.ones((3, 3)))
    seed = np.unique(lab[wet & (d <= R5 * 1.5)])
    return np.isin(lab, seed[seed > 0])


def to20(m):
    h, w = m.shape[0] // F, m.shape[1] // F
    return m.reshape(h, F, w, F).mean(axis=(1, 3)) >= 0.5


def main(sites):
    marks = pd.read_csv(f"{OUT}/flow_markers.csv")
    rows2, rows3 = [], []
    for sid in sites:
        g0 = dict(np.load(f"{OUT}/geom_{sid}.npz"))           # FABDEM geometry: defines the 20 m GFM grid
        bounds, w, h = grid(g0)
        g = dict(np.load(f"{OUT}/geom_{sid}_mdt02.npz"))
        ext = dict(np.load(f"{OUT}/extent_{sid}.npz"))
        dem = dem5(sid, bounds, w, h)
        s, d, s_sec, dom = stations5(g, bounds, w, h)
        dom &= ~np.isnan(dem)
        dom20 = ext["dom"]
        secs, _ = build_sections(g, g["_zb"], float(g["_B"]), CENTRAL["nch"], CENTRAL["nfp"])
        maps = {}
        gf = glob.glob(f"{OUT}/gfm_{sid}_*.npz")
        if gf:
            acq = gf[0].split("_")[-1][:-4]
            o = pd.read_csv(f"data/processed/gfm/obs_primary/{sid}.csv")
            q = float(o[o.acq == acq].q_m3s.iloc[0])
            z = np.load(gf[0])
            flood, excl, refw = z["flood"], z["excl"], z["refw"]
            ev = dom20 & ((flood == 0) | (flood == 1)) & ~excl
            wet = to20(wet5(model_ws(secs, g, q, None), s, d, s_sec, dom, dem))
            prim = scores(wet & ~refw, flood == 1, ev & ~refw)
            withref = scores(wet, (flood == 1) | refw, ev)
            old = pd.read_csv(f"{OUT}/check_extent_gfm.csv").set_index("site_id").loc[sid]
            rows2.append({"site_id": sid, "acq": acq, "Q_glofas": q, "terrain": "MDT02 (5 m)",
                          **{k: round(v, 3) for k, v in prim.items()}, "iou_incl_ref_water": round(withref["iou"], 3),
                          "iou_fabdem": old.iou, "hit_rate_fabdem": old.hit_rate, "false_alarm_fabdem": old.false_alarm,
                          "mod_km2_fabdem": old.mod_km2})
            maps["wet_gfm"] = wet
            flows = pd.read_csv(f"{OUT}/flows.csv").query("site_id == @sid").Q.values
            diag = []
            for qq in flows[flows >= 50]:
                wq = to20(wet5(model_ws(secs, g, qq, None), s, d, s_sec, dom, dem))
                diag.append((round(qq), round(scores(wq & ~refw, flood == 1, ev & ~refw)["iou"], 3)))
            print(sid, "IoU over the sweep (diagnostic, not used):", diag, flush=True)
            rows2[-1]["sweep_best_Q"], rows2[-1]["sweep_best_iou"] = max(diag, key=lambda t: t[1])
        tm = ext.get("t100")
        if tm is not None:
            qmax = pd.read_csv(f"{OUT}/flows.csv").query("site_id == @sid").Q.max()
            for r_ in marks[marks.site_id == sid].itertuples():
                q = r_.Q100
                if not (q == q) or q > qmax:
                    continue
                for P in [None, 0.5, 1.0, 2.0, 2.5]:
                    wet = to20(wet5(model_ws(secs, g, q, P), s, d, s_sec, dom, dem))
                    maps[f"wet_q100_{r_.source.split()[0]}_{P}"] = wet
                    rows3.append({"site_id": sid, "flow": f"Q100 {r_.source}", "Q": round(q, 1), "P": P, "terrain": "MDT02",
                                  "t100_km2_in_domain": round(tm.sum() * 400 / 1e6, 3), "mod_km2": round(wet.sum() * 400 / 1e6, 3),
                                  "t100_share_inside_model": round((tm & wet).sum() / tm.sum(), 3) if tm.any() else None,
                                  "model_share_inside_t100": round((tm & wet).sum() / wet.sum(), 3) if wet.any() else None})
        np.savez_compressed(f"{OUT}/extent_{sid}_mdt02.npz", bounds=np.array(bounds), **maps)
        print(sid, "done", flush=True)
    pd.set_option("display.width", 250)
    r2, r3 = pd.DataFrame(rows2), pd.DataFrame(rows3)
    r2.to_csv(f"{OUT}/check_extent_gfm_mdt02.csv", index=False)
    r3.to_csv(f"{OUT}/check_extent_t100_mdt02.csv", index=False)
    print(r2.to_string(index=False))
    print(r3.to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1:] or ["N05", "N06", "N10"])
