"""Cross sections on CNIG MDT02 LiDAR terrain (Addendum 3, Amendment 4).

Same section lines as the FABDEM geometry (geom_<site>.npz: same centreline, chainage, weir position,
town flag and channel width B). Changes, per Amendment 4:
  - ground from MDT02 (2 m, 2nd coverage 2015-21, before every removal) instead of FABDEM 30 m;
  - samples every 10 m instead of 30 m along each section, still +-1.5 km, bilinear on the 2 m grid;
  - channel centre: still the lowest sample within 30 m of the OSM line.
Deviation recorded in research.md: Amendment 4 named the 3rd coverage (2023/2024); only the 2nd coverage
exists as MDT02, and it predates every removal, so the weir is in it as the amendment intended.

Input:  data/raw/mdt02/<site>_25830.tif (from mdt02_crop.py), data/processed/hydraulics/geom_<id>.npz
Output: data/processed/hydraulics/geom_<id>_mdt02.npz
Run with .venv-model/bin/python from the repo root.
"""
import sys

import numpy as np
import rasterio
from scipy import ndimage

OUT = "data/processed/hydraulics"
SITES = {"N05": "badajoz", "N06": "villagonzalo", "N10": "ribadesella"}
DS, HALF, SNAP = 10.0, 1500.0, 30.0


def build(sid):
    g = dict(np.load(f"{OUT}/geom_{sid}.npz"))
    X, Y, offs0 = g["X"], g["Y"], g["offs"]
    i0 = int(np.argmin(np.abs(offs0)))
    px, py = X[:, i0], Y[:, i0]                                   # centreline point of each section
    nx = (X[:, -1] - X[:, 0]) / (offs0[-1] - offs0[0])            # unit normal (left of flow positive)
    ny = (Y[:, -1] - Y[:, 0]) / (offs0[-1] - offs0[0])
    offs = np.arange(-HALF, HALF + DS / 2, DS)
    Xn = px[:, None] + offs[None, :] * nx[:, None]
    Yn = py[:, None] + offs[None, :] * ny[:, None]

    with rasterio.open(f"data/raw/mdt02/{SITES[sid]}_25830.tif") as r:
        dem = r.read(1).astype(float)
        t = r.transform
    cols = (Xn - t.c) / t.a - 0.5
    rows = (Yn - t.f) / t.e - 0.5
    nan = np.isnan(dem)
    Z = ndimage.map_coordinates(np.where(nan, 0, dem), [rows, cols], order=1, mode="nearest")
    bad = ndimage.map_coordinates(nan.astype(float), [rows, cols], order=1, mode="nearest") > 0
    if bad.any():
        raise SystemExit(f"{sid}: {bad.sum()} samples without MDT02 data")

    near = np.abs(offs) <= SNAP
    cen = np.nonzero(near)[0][np.argmin(Z[:, near], axis=1)]
    np.savez_compressed(f"{OUT}/geom_{sid}_mdt02.npz", Z=Z, X=Xn, Y=Yn, cen=cen, offs=offs, pos=g["pos"],
                        town=g["town"], B=g["B"], W=g["W"])
    # compare the channel-centre profile with FABDEM's
    zc_new = Z[np.arange(len(Z)), cen]
    zc_old = g["Z"][np.arange(len(g["Z"])), g["cen"]]
    print(f"{sid}: {Z.shape[0]} sections x {Z.shape[1]} samples; centre elevation MDT02 - FABDEM: "
          f"median {np.median(zc_new - zc_old):+.2f} m, IQR {np.percentile(zc_new - zc_old, 25):+.2f}..{np.percentile(zc_new - zc_old, 75):+.2f}")


if __name__ == "__main__":
    for s in sys.argv[1:] or SITES:
        build(s)
