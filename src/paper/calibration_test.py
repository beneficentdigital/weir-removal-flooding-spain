"""Calibration bracket at Villagonzalo (N06): make the no-weir model match the observed GFM flood extent
(14 Feb 2026, after the removal) by raising flow or roughness, then compute the weir's effect under each setting.
Run from the repo root: python3 src/paper/calibration_test.py  (writes exports/paper/calibration_test.csv)
Grid, station and wet-map logic copied from src/hydraulics/extent_checks.py (Addendum 3, check 2)."""
import sys, numpy as np, pandas as pd, shapely
from scipy import ndimage
sys.path.insert(0, "src/hydraulics")
from run import build_sections  # noqa: E402
from step import profile  # noqa: E402

OUT, RES, SID = "data/processed/hydraulics", 20, "N06"
ACQ, Q_EVENT = "20260214T182638", 679.77


def grid(g):
    x, y = g["X"], g["Y"]
    minx, maxx = np.floor(x.min() / RES) * RES - RES, np.ceil(x.max() / RES) * RES + RES
    miny, maxy = np.floor(y.min() / RES) * RES - RES, np.ceil(y.max() / RES) * RES + RES
    return (minx, miny, maxx, maxy), int((maxx - minx) / RES), int((maxy - miny) / RES)


def stations(g, bounds, w, h):
    i0 = int(np.argmin(np.abs(g["offs"])))
    cx, cy = g["X"][:, i0], g["Y"][:, i0]
    line = shapely.LineString(np.c_[cx, cy])
    s_sec = np.r_[0, np.cumsum(np.hypot(np.diff(cx), np.diff(cy)))]
    minx, _, _, maxy = bounds
    X, Y = np.meshgrid(minx + (np.arange(w) + 0.5) * RES, maxy - (np.arange(h) + 0.5) * RES)
    pts = shapely.points(X.ravel(), Y.ravel())
    s = shapely.line_locate_point(line, pts).reshape(h, w)
    d = shapely.distance(line, pts).reshape(h, w)
    return s, d, s_sec, (d <= 1500) & (s > 0) & (s < s_sec[-1])


def wet_map(ws, s, d, s_sec, dom, dem):
    wl = np.interp(s, s_sec, ws)
    wet = dom & (wl > dem)
    lab, _ = ndimage.label(wet, structure=np.ones((3, 3)))
    seed = np.unique(lab[wet & (d <= RES * 1.5)])
    return np.isin(lab, seed[seed > 0])


g = dict(np.load(f"{OUT}/geom_{SID}.npz"))
bounds, w, h = grid(g)
dem = np.load(f"{OUT}/dem20_{SID}.npy")
s, d, s_sec, dom = stations(g, bounds, w, h)
z = np.load(f"{OUT}/gfm_{SID}_{ACQ}.npz")
flood, excl, refw = z["flood"], z["excl"], z["refw"]
ev = dom & ((flood == 0) | (flood == 1)) & ~excl & ~refw
obs = (flood == 1) & ev
zb, B, S = g["_zb"], float(g["_B"]), float(g["_S_down"])
kw = int(np.argmin(np.abs(g["pos"])))
pos = g["pos"]

rows = []
settings = [("flow", k, 0.040, 0.045) for k in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0)]
settings += [("roughness", 1.0, nch, nfp) for nch, nfp in ((0.05, 0.07), (0.06, 0.10), (0.07, 0.12), (0.08, 0.15))]
settings += [("both", 2.0, 0.05, 0.07), ("both", 2.0, 0.06, 0.10)]
for kind, k, nch, nfp in settings:
    secs, _ = build_sections(g, zb, B, nch, nfp)
    Q = Q_EVENT * k
    base, _ = profile(secs, Q, S)
    wet = wet_map(base, s, d, s_sec, dom, dem) & ev
    tp, fp, fn = (wet & obs).sum(), (wet & ~obs).sum(), (~wet & obs).sum()
    r = dict(kind=kind, flow_factor=k, Q=round(Q, 1), nch=nch, nfp=nfp, iou=tp / (tp + fp + fn),
             hit_rate=tp / (tp + fn), mod_km2=wet.sum() * RES * RES / 1e6, obs_km2=obs.sum() * RES * RES / 1e6,
             depth_at_weir=base[kw] - zb[kw])
    for P in (1.0, 2.0, 2.5):
        ws, _ = profile(secs, Q, S, weir=dict(k=kw, crest=zb[kw] + P, C=1.575, submergence=True))
        dh = ws - base
        up = dh[: kw + 1][::-1]
        below = np.nonzero(up < 0.05)[0]
        r[f"rise_P{P}"] = dh[kw]
        r[f"reach_P{P}_m"] = below[0] * 100.0 if len(below) else kw * 100.0
    rows.append(r)
    print({k_: (round(v, 3) if isinstance(v, float) else v) for k_, v in r.items()}, flush=True)
pd.DataFrame(rows).to_csv("exports/paper/calibration_test.csv", index=False)
