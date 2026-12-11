"""Calibration test at Villagonzalo (N06) with the v2 model on LiDAR (post hoc; v1: src/paper/calibration_test.py).

Bring the no-weir model into line with the observed GFM flood extent of 14 Feb 2026 (after the removal) by raising the
flow (x1 to x4 the GloFAS flow of that day) or the roughness, then compute the weir's effect under each setting.
Geometry: the central v2 sections (src/hydraulics/run_v2.py: LiDAR banks, D1 cut, levees); only n and Q change.
Wet map and scores exactly as the LiDAR extent check (src/hydraulics/extent_checks_mdt02.py): water levels mapped onto
MDT02 block-averaged to 5 m, scored on GFM's 20 m grid (a 20 m cell is wet when >= half of its 16 cells are wet),
reference water excluded.
Output: exports/paper_v2/calibration.csv
Usage: .venv-model/bin/python src/paper/v2_calibration.py
"""
import os
import sys
import tempfile

import numpy as np
import pandas as pd

sys.path.insert(0, "src/hydraulics")
import run_v2  # noqa: E402
from step import Section, profile  # noqa: E402

RES = 20.0


def grid(g):  # as src/hydraulics/extent_checks.py (which imports Earth Engine at load; not needed here)
    x, y = g["X"], g["Y"]
    minx, maxx = np.floor(x.min() / RES) * RES - RES, np.ceil(x.max() / RES) * RES + RES
    miny, maxy = np.floor(y.min() / RES) * RES - RES, np.ceil(y.max() / RES) * RES + RES
    return (minx, miny, maxx, maxy), int((maxx - minx) / RES), int((maxy - miny) / RES)


def scores(mod, obs, ev):  # as src/hydraulics/extent_checks.py
    m, o = mod & ev, obs & ev
    tp, fp, fn = (m & o).sum(), (m & ~o).sum(), (~m & o).sum()
    return dict(iou=tp / (tp + fp + fn) if tp + fp + fn else np.nan, hit_rate=tp / (tp + fn) if tp + fn else np.nan,
                false_alarm=fp / (tp + fp) if tp + fp else np.nan, obs_km2=o.sum() * RES * RES / 1e6,
                mod_km2=m.sum() * RES * RES / 1e6)

# copied from src/hydraulics/extent_checks_mdt02.py (that module imports Earth Engine at load)
import rasterio  # noqa: E402
import shapely  # noqa: E402
from rasterio.enums import Resampling  # noqa: E402
from rasterio.transform import from_origin  # noqa: E402
from rasterio.warp import reproject  # noqa: E402
from scipy import ndimage  # noqa: E402

F, R5 = 4, 5.0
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


SID, ACQ, Q_EVENT = "N06", "20260214T182638", 679.77
H = "data/processed/hydraulics"
OUT = "exports/paper_v2"

# build the central geometry without touching the central outputs or the HEC-RAS folders
run_v2.write_project = lambda *a, **k: list(range(10000))
run_v2.OUT = tempfile.mkdtemp()
_to_csv = pd.DataFrame.to_csv
pd.DataFrame.to_csv = lambda self, path=None, *a, **k: None if str(path).startswith("hecras/") else _to_csv(self, path, *a, **k)
res = run_v2.site(SID)
pd.DataFrame.to_csv = _to_csv
secs_d, zb, S_d, kw, pos = res["secs_d"], res["zb"], res["S_d"], res["kw"], res["pos"]

g0 = dict(np.load(f"{H}/geom_{SID}.npz"))  # FABDEM geometry defines the 20 m GFM grid, as in the extent checks
bounds, w, h = grid(g0)
g = dict(np.load(f"{H}/geom_{SID}_mdt02.npz"))
ext = dict(np.load(f"{H}/extent_{SID}.npz"))
dem = dem5(SID, bounds, w, h)
s, d, s_sec, dom = stations5(g, bounds, w, h)
dom &= ~np.isnan(dem)
z = np.load(f"{H}/gfm_{SID}_{ACQ}.npz")
flood, excl, refw = z["flood"], z["excl"], z["refw"]
ev = ext["dom"] & ((flood == 0) | (flood == 1)) & ~excl


def secs_with(nch, nfp):
    return [Section(q["y"], q["z"], q["yl"], q["yr"], nfp, nch, nfp, connected="levee") for q in secs_d]


def weir(P, sd):
    return [dict(k=kw, crest=zb[kw] + P, C=run_v2.C, submergence="fhwa", layout="v2",
                 span=run_v2.weir_span(sd[kw], zb[kw] + P))]


settings = [("flow", k, 0.040, 0.045) for k in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0)]
settings += [("roughness", 1.0, nch, nfp) for nch, nfp in ((0.05, 0.07), (0.06, 0.10), (0.07, 0.12), (0.08, 0.15))]
settings += [("both", 2.0, 0.05, 0.07), ("both", 2.0, 0.06, 0.10)]
rows = []
for kind, k, nch, nfp in settings:
    secs = secs_with(nch, nfp)
    Q = Q_EVENT * k
    base, _ = profile(secs, Q, S_d, v2=True)
    wet = to20(wet5(base, s, d, s_sec, dom, dem))
    sc = scores(wet & ~refw, flood == 1, ev & ~refw)
    r = dict(kind=kind, flow_factor=k, Q=round(Q, 1), nch=nch, nfp=nfp, iou=sc["iou"], hit_rate=sc["hit_rate"],
             mod_km2=sc["mod_km2"], obs_km2=sc["obs_km2"], depth_at_weir=base[kw] - zb[kw])
    for P in (1.0, 2.0, 2.5):
        ws, _ = profile(secs, Q, S_d, weir=weir(P, secs_d), v2=True)
        dh = ws - base
        up = dh[: kw + 1][::-1]
        below = np.nonzero(up < 0.05)[0]
        r[f"rise_P{P}"] = dh[kw]
        r[f"reach_P{P}_m"] = below[0] * 100.0 if len(below) else kw * 100.0
    rows.append(r)
    print({k_: (round(v, 3) if isinstance(v, float) else v) for k_, v in r.items()}, flush=True)
os.makedirs(OUT, exist_ok=True)
pd.DataFrame(rows).to_csv(f"{OUT}/calibration.csv", index=False)
