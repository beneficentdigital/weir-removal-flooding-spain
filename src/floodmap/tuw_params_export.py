"""Export TU Wien Bayes parameters (Bauer-Marschallinger et al. 2022, Sections 2.2-2.3.2) for one area and one
relative orbit to an Earth Engine asset: 7 harmonic coefficients, s_l, n, theta_rho. Computed once, stored, reused
(the paper also precomputes and stores these).
usage: python3 src/floodmap/tuw_params_export.py <name> <x0> <y0> <x1> <y1> <epsg> <orbit> <fit_start> <fit_end>
"""
import os
import sys

import ee

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from floodmap import tuw_bayes as tb  # noqa: E402

ee.Initialize(project=os.environ["EE_PROJECT"])
ROOT = f"projects/{os.environ['EE_PROJECT']}/assets/tuw_params"
name, x0, y0, x1, y1, epsg, orbit, fs, fe = sys.argv[1:10]
x0, y0, x1, y1, orbit = int(x0), int(y0), int(x1), int(y1), int(orbit)
try:
    ee.data.createAsset({"type": "FOLDER"}, ROOT)
except ee.EEException:
    pass
crs = f"EPSG:{epsg}"
proj = ee.Projection(crs, [tb.SCALE, 0, x0, 0, -tb.SCALE, y1])
region = ee.Geometry.Rectangle([x0, y0, x1, y1], crs, False)
par = tb.params(region, orbit, fs, fe, proj).toFloat()
aid = f"{ROOT}/{name}_o{orbit}_{fs[:4]}_{fe[:4]}"
task = ee.batch.Export.image.toAsset(image=par, description=f"{name}_o{orbit}", assetId=aid, crs=crs,
                                     crsTransform=[tb.SCALE, 0, x0, 0, -tb.SCALE, y1],
                                     dimensions=f"{(x1 - x0) // tb.SCALE}x{(y1 - y0) // tb.SCALE}", maxPixels=1e9)
task.start()
print(aid, task.id)
