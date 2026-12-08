"""Crop CNIG MDT02 (2 m LiDAR ground model, 2nd coverage) tiles to each model domain (Addendum 3, Amendment 4).

Input:  data/raw/mdt02/<site>/MDT02-ETRS89-HU{29,30}-<sheet>-<q>-COB2.tif  (as downloaded from CNIG)
Output: data/raw/mdt02/<site>_25830.tif  float32, EPSG:25830, 2 m, domain bounds + 500 m, nodata NaN,
        bilinear where reprojected from zone 29.
Also prints coverage: share of the domain box with valid data (a missing tile shows up here).

Run with .venv-model/bin/python. Tiles are only deleted by hand, after the coverage check passes.
"""
import glob
import sys

import numpy as np
import rasterio
from rasterio.merge import merge
from rasterio.warp import Resampling, reproject
from rasterio.transform import from_origin

SITES = {"badajoz": "N05", "villagonzalo": "N06", "ribadesella": "N10"}
PAD, RES = 500.0, 2.0
ROOT = "data/raw/mdt02"

for site in (sys.argv[1:] or SITES):
    g = np.load(f"data/processed/hydraulics/geom_{SITES[site]}.npz")
    x0, x1 = g["X"].min() - PAD, g["X"].max() + PAD
    y0, y1 = g["Y"].min() - PAD, g["Y"].max() + PAD
    x0, y0 = np.floor(x0 / RES) * RES, np.floor(y0 / RES) * RES
    w, h = int(np.ceil((x1 - x0) / RES)), int(np.ceil((y1 - y0) / RES))
    dst_t = from_origin(x0, y0 + h * RES, RES, RES)
    out = np.full((h, w), np.nan, dtype="float32")

    tiles = sorted(glob.glob(f"{ROOT}/{site}/*.tif"))
    srcs = [rasterio.open(t) for t in tiles]
    by_crs = {}
    for s in srcs:
        by_crs.setdefault(s.crs.to_epsg(), []).append(s)
    for epsg, group in by_crs.items():
        mosaic, mt = merge(group, nodata=group[0].nodata)
        m = mosaic[0].astype("float32")
        m[m == group[0].nodata] = np.nan
        tmp = np.full((h, w), np.nan, dtype="float32")
        reproject(m, tmp, src_transform=mt, src_crs=f"EPSG:{epsg}", dst_transform=dst_t,
                  dst_crs="EPSG:25830", src_nodata=np.nan, dst_nodata=np.nan,
                  resampling=Resampling.nearest if epsg == 25830 else Resampling.bilinear)
        fill = np.isnan(out) & ~np.isnan(tmp)
        out[fill] = tmp[fill]
    for s in srcs:
        s.close()

    # coverage inside the section footprint (not just the padded box)
    rows = ((y0 + h * RES - g["Y"]) / RES).astype(int).clip(0, h - 1)
    cols = ((g["X"] - x0) / RES).astype(int).clip(0, w - 1)
    cov = np.mean(~np.isnan(out[rows, cols]))
    print(f"{site}: {len(tiles)} tiles {[t.split('-')[3] + '-' + t.split('-')[4] for t in tiles]}, "
          f"grid {w}x{h}, section samples with data {cov:.1%}, "
          f"z {np.nanmin(out):.1f}..{np.nanmax(out):.1f} m")
    with rasterio.open(f"{ROOT}/{site}_25830.tif", "w", driver="GTiff", width=w, height=h, count=1,
                       dtype="float32", crs="EPSG:25830", transform=dst_t, nodata=np.nan,
                       compress="deflate", predictor=3, tiled=True) as d:
        d.write(out, 1)
