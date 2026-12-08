"""Pilot of src/floodmap/tuw_bayes.py: one known flood pass, compared with TU Wien's own GFM output for that pass.

Site: Villagonzalo (Guadiana), Storm Leonardo, Sentinel-1 pass 2026-02-14 ~18:27 UTC (ascending).
Fit period as in the paper: 2015-01-01 to 2020-12-31.
Compares, on a common 20 m EPSG:25829 grid, our classification with GFM 'tuw_flood_extent' (TU Wien member)
and 'ensemble_flood_extent', on pixels classified (0/1) by both.
Writes data/processed/tuw/pilot_N06_20260214.npz and reports/floodmap/tuw_pilot_N06_20260214.png.
"""
import io
import os
import sys

import ee
import numpy as np
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from floodmap import gfm, tuw_bayes as tb  # noqa: E402

ee.Initialize(project=os.environ["EE_PROJECT"])
ee.data.setDeadline(120000)  # no Earth Engine call may hang longer than 2 min
X0, Y0, X1, Y1 = 736000, 4304000, 750000, 4318000  # EPSG:25829, around the Villagonzalo reach
W, H = (X1 - X0) // tb.SCALE, (Y1 - Y0) // tb.SCALE
proj = ee.Projection("EPSG:25829", [tb.SCALE, 0, X0, 0, -tb.SCALE, Y1])
region = ee.Geometry.Rectangle([X0, Y0, X1, Y1], "EPSG:25829", False)
DAY = "2026-02-14"
FIT = ("2015-01-01", "2021-01-01")
OUT = "data/processed/tuw"
os.makedirs(OUT, exist_ok=True)
os.makedirs("reports/floodmap", exist_ok=True)

imgs = tb.s1(region, DAY, "2026-02-15").filter(ee.Filter.eq("orbitProperties_pass", "ASCENDING"))
info = imgs.aggregate_array("relativeOrbitNumber_start").getInfo(), imgs.aggregate_array("system:index").getInfo()
print("target images:", info)
orbit = info[0][0]
T = int(os.environ.get("TILE_PX", 100))  # tile size in pixels; Earth Engine's live requests time out on large areas
BANDS = ["cls", "p_flood", "sigma0", "mu_l", "mu_w", "n", "s_l", "theta"]


def pull(image, bands, x0, y1, w, h):
    url = image.select(bands).toFloat().getDownloadURL({"format": "NPY", "crs": "EPSG:25829", "dimensions": f"{w}x{h}",
                                                        "crsTransform": [tb.SCALE, 0, x0, 0, -tb.SCALE, y1]})
    for k in range(4):
        try:
            r = requests.get(url, timeout=(20, 90))
            r.raise_for_status()
            return np.load(io.BytesIO(r.content))
        except Exception as e:
            print("  retry", k, str(e)[:120], flush=True)
    raise RuntimeError("tile failed")


ours = {b: np.full((H, W), np.nan, np.float32) for b in BANDS}


def run_tile(i, j):
    w, h = min(T, W - i), min(T, H - j)
    tx0, ty1 = X0 + i * tb.SCALE, Y1 - j * tb.SCALE
    pad = 3 * tb.SCALE  # so the 3x3 majority filter sees neighbours at tile edges
    treg = ee.Geometry.Rectangle([tx0 - pad, ty1 - h * tb.SCALE - pad, tx0 + w * tb.SCALE + pad, ty1 + pad], "EPSG:25829", False)
    timgs = tb.s1(treg, DAY, "2026-02-15").filter(ee.Filter.eq("relativeOrbitNumber_start", orbit))
    first = ee.Image(timgs.first())
    img = (timgs.mosaic().setDefaultProjection(first.select("VV").projection())  # mosaic() drops the 10 m grid
           .set("system:time_start", first.get("system:time_start")))
    par = tb.params(treg, orbit, *FIT, proj)
    res = tb.classify(img, par, proj, treg).addBands(par.select(["n", "s_l", "theta"]))
    a = pull(res, BANDS, tx0, ty1, w, h)
    for b in BANDS:
        ours[b][j:j + h, i:i + w] = a[b]
    return i, j


from concurrent.futures import ThreadPoolExecutor, as_completed  # noqa: E402
jobs = [(i, j) for j in range(0, H, T) for i in range(0, W, T)]
done = 0
with ThreadPoolExecutor(int(os.environ.get("THREADS", 8))) as ex:
    for f in as_completed([ex.submit(run_tile, i, j) for i, j in jobs]):
        f.result()
        done += 1
        print(f"tiles {done}/{len(jobs)}", flush=True)
print("grid", ours["cls"].shape, "n images in fit (median)", np.nanmedian(ours["n"]))

items = [i for i in gfm.search_bbox([-6.26, 38.84, -6.12, 38.97], DAY, DAY) if i["properties"]["datetime"].startswith(DAY + "T18")]
bounds = (X0, Y0, X1, Y1)
tuw = np.full((H, W), 255, np.uint8)
ens = np.full((H, W), 255, np.uint8)
excl = np.zeros((H, W), bool)
for it in items:
    L = gfm.read_item(it, bounds, W, H, ("tuw_flood_extent", "ensemble_flood_extent", "exclusion_mask"), crs="EPSG:25829")
    for arr, k in ((tuw, "tuw_flood_extent"), (ens, "ensemble_flood_extent")):
        v = L[k]
        arr[:] = np.where(v == 1, 1, np.where((v == 0) & (arr == 255), 0, arr))
    excl |= L["exclusion_mask"] == 1
np.savez_compressed(f"{OUT}/pilot_N06_{DAY.replace('-', '')}_final.npz", ours_cls=ours["cls"].astype(np.uint8), tuw=tuw, ens=ens,
                    excl=excl, p_flood=ours["p_flood"], sigma0=ours["sigma0"], mu_l=ours["mu_l"])


def agree(a, b, name):
    v = (a <= 1) & (b <= 1)
    tp, fp, fn, tn = [int(((a == i) & (b == j) & v).sum()) for i, j in ((1, 1), (1, 0), (0, 1), (0, 0))]
    iou = tp / max(tp + fp + fn, 1)
    print(f"ours vs {name}: both classified {v.sum():,} px; flood ours {tp + fp:,}, {name} {tp + fn:,}; "
          f"agree flood {tp:,}; ours-only {fp:,}; {name}-only {fn:,}; IoU {iou:.2f}; OA {(tp + tn) / max(v.sum(), 1):.3f}")


oc = ours["cls"].astype(np.uint8)
print("ours: flood", int((oc == 1).sum()), "non-flood", int((oc == 0).sum()), "unclassified", int((oc == 255).sum()))
print("TUW (GFM): flood", int((tuw == 1).sum()), "non-flood", int((tuw == 0).sum()), "no data", int((tuw == 255).sum()))
agree(oc, tuw, "GFM-TUW")
agree(oc, ens, "GFM-ensemble")
agree(tuw, ens, "(GFM-TUW vs ensemble)")

# Figure: radar backscatter itself (evidence), then outline-free class maps side by side.
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402

cm = ListedColormap(["#e8e4d8", "#1f5fbf", "#9a9a9a"])  # non-flood, flood, unclassified/no data


def lab(c):
    return np.where(c == 1, 1, np.where(c == 0, 0, 2))


ext = [X0 / 1000, X1 / 1000, Y0 / 1000, Y1 / 1000]
fig, ax = plt.subplots(1, 4, figsize=(22, 6.4), constrained_layout=True)
ax[0].imshow(ours["sigma0"], cmap="gray", vmin=-25, vmax=0, extent=ext)
ax[0].set_title(f"Sentinel-1 VV backscatter (dB), {DAY} 18:27 UTC\n(dark = smooth water)")
for a_, arr, t in ((ax[1], oc, "Ours: TU Wien Bayes method in Earth Engine\n(fit 2015-2020, same parameters for any date)"),
                   (ax[2], tuw, "GFM TU Wien member (tuw_flood_extent, v4.1.0 NRT)"),
                   (ax[3], ens, "GFM ensemble (3 algorithms)")):
    a_.imshow(lab(arr), cmap=cm, vmin=0, vmax=2, extent=ext, interpolation="nearest")
    a_.set_title(t)
for a_ in ax:
    a_.set_xlabel("x (km, EPSG:25829)")
ax[0].set_ylabel("y (km)")
fig.text(0.5, -0.02, "Blue = flood, beige = not flooded, grey = unclassified / masked / no data. "
         "Villagonzalo, Guadiana; same 20 m grid in all panels.", ha="center")
fig.savefig(f"reports/floodmap/tuw_pilot_N06_{DAY.replace('-', '')}_final.png", dpi=110, bbox_inches="tight")
print("figure written")
