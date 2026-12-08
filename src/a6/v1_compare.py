"""Amendment 3, V1 step 3 (laptop): our map vs GFM's independent algorithms on the same Sentinel-1 pass.
Pixels: A6 eligible floodplain inside the site's Z1/Z2/C1/C2, classified 0/1 in both maps, not in the GFM
exclusion mask or reference water (GFM QA 2023 §3.3; Roth et al. 2025 §3).
Metrics (Roth 2025 Eq. 2-3; GFM KPI-3): CSI = TP/(TP+FP+FN), user's accuracy TP/(TP+FP), producer's accuracy
TP/(TP+FN), bias (TP+FP)/(TP+FN). CSI is not computed when the reference has < 50 flooded pixels.
Figure per site: Sentinel-1 VV backscatter with the flood OUTLINES of ours, DLR and LIST (no fill), for the user's
pass/fail visual check.
Usage: python3 src/a6/v1_compare.py CODE [...]   -> data/processed/a6/v1/metrics.csv, reports/a6_v1/v1_<code>.png
"""
import glob
import os
import sys

import numpy as np
import pandas as pd
import rasterio

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from floodmap import gfm  # noqa: E402

OUT, FIG = "data/processed/a6/v1", "reports/a6_v1"
GFM_LAYERS = ("dlr_flood_extent", "list_flood_extent", "tuw_flood_extent", "ensemble_flood_extent", "exclusion_mask", "reference_water_mask")
MIN_REF = 50
ZN = {1: "Z1", 2: "Z2", 3: "C1", 4: "C2"}


def read_ours(code):
    fs = sorted(glob.glob(f"{OUT}/a6v1_{code}*.tif"))
    if len(fs) != 1:
        raise SystemExit(f"{code}: expected one exported tif, found {fs}")
    with rasterio.open(fs[0]) as r:
        a = r.read()
        return {"cls": a[0], "elig": a[1], "zone": a[2], "sigma0": a[3]}, r.bounds, r.width, r.height


def elig_grid(bounds, w, h):
    """A6 eligible floodplain on the export grid, by a live request (no harmonic fit; cheap). Used for every site,
    because the first export (473) carried an empty elig band (unmask after reproject; fixed in v1_export)."""
    import io
    import ee
    import requests
    from a6.sites import ELIG
    from a6.passes import PROJ
    rect = ee.Geometry.Rectangle([bounds.left, bounds.top - h * 20, bounds.left + w * 20, bounds.top], "EPSG:25830", False)
    # reproject(PROJ) then clip, exactly the path the A6 counts use; a plain pixel download computes the slope term wrong
    url = ELIG.reproject(PROJ).clip(rect).toUint8().getDownloadURL({"format": "NPY", "crs": "EPSG:25830", "dimensions": f"{w}x{h}",
                                                                    "crsTransform": [20, 0, bounds.left, 0, -20, bounds.top]})
    r = requests.get(url, timeout=300)
    r.raise_for_status()
    return np.load(io.BytesIO(r.content))["e"]


def gfm_grid(items, bounds, w, h):
    out = {k: np.full((h, w), 255, np.uint8) for k in GFM_LAYERS[:4]}
    excl = np.zeros((h, w), bool)
    refw = np.zeros((h, w), bool)
    for it in items:
        L = {}
        for k in GFM_LAYERS:  # one missing asset (HTTP 404 on EODC, seen for 559) must not drop the whole acquisition
            try:
                L.update(gfm.read_item(it, tuple(bounds), w, h, (k,), crs="EPSG:25830"))
            except Exception as e:
                print("  GFM layer unreadable:", it["id"], k, str(e)[:80], flush=True)
        for k in GFM_LAYERS[:4]:
            if k in L:
                v = L[k]
                out[k] = np.where(v == 1, 1, np.where((v == 0) & (out[k] == 255), 0, out[k])).astype(np.uint8)
        excl |= L.get("exclusion_mask", np.zeros((h, w))) == 1
        refw |= L.get("reference_water_mask", np.zeros((h, w))) == 1
    return out, excl, refw


def scores(a, b, mask):
    v = mask & (a <= 1) & (b <= 1)
    tp, fp, fn, tn = [int(((a == i) & (b == j) & v).sum()) for i, j in ((1, 1), (1, 0), (0, 1), (0, 0))]
    ref = tp + fn
    return {"n_px": int(v.sum()), "tp": tp, "fp": fp, "fn": fn, "tn": tn, "ref_flood_px": ref,
            "csi": tp / (tp + fp + fn) if ref >= MIN_REF else np.nan,
            "ua": tp / (tp + fp) if tp + fp else np.nan, "pa": tp / ref if ref else np.nan,
            "bias": (tp + fp) / ref if ref else np.nan}


def figure(code, o, g, mask, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    zs = [z for z in (1, 2, 3, 4) if ((o["zone"] == z) & mask).any()]
    fig, axs = plt.subplots(len(zs), 1, figsize=(11, 7.5 * len(zs)), constrained_layout=True, squeeze=False)
    for ax, z in zip(axs[:, 0], zs):
        m = (o["zone"] == z)
        rr, cc = np.where(m & mask)  # crop to the judged floodplain pixels (+30 px context), not the whole zone
        r0, r1, c0, c1 = max(rr.min() - 30, 0), rr.max() + 30, max(cc.min() - 30, 0), cc.max() + 30
        sl = (slice(r0, r1), slice(c0, c1))
        ax.imshow(o["sigma0"][sl], cmap="gray", vmin=-25, vmax=0, interpolation="nearest")
        for arr, col, lab in ((o["cls"], "#00d0ff", "ours"), (g["dlr_flood_extent"], "#ffb000", "DLR"), (g["list_flood_extent"], "#ff3fd0", "LIST")):
            f = ((arr == 1) & mask)[sl].astype(float)
            if f.any():
                ax.contour(f, levels=[0.5], colors=[col], linewidths=1.6)
            ax.plot([], [], color=col, label=lab)
        ax.contour((m & (o["elig"] == 1))[sl].astype(float), levels=[0.5], colors=["#7CFC00"], linewidths=0.6, linestyles="dotted")
        ax.plot([], [], color="#7CFC00", ls="dotted", label="eligible floodplain")
        n = int((m & mask).sum())
        ax.set_title(f"{ZN[z]}: {n} floodplain pixels judged (20 m)")
        ax.set_xticks([]); ax.set_yticks([])
        ax.legend(loc="lower right", fontsize=7, framealpha=0.6)
    fig.suptitle(title + "\nGrey = Sentinel-1 VV backscatter (dark = smooth water). Lines = flood outlines only, no fill.")
    os.makedirs(FIG, exist_ok=True)
    fig.savefig(f"{FIG}/v1_{code}.png", dpi=90)
    plt.close(fig)


def main(codes):
    import ee
    ee.Initialize(project=os.environ["EE_PROJECT"])
    sel = pd.read_csv(f"{OUT}/selection.csv", dtype={"code": str}).set_index("code")
    rows = []
    for code in codes:
        r = sel.loc[code]
        o, bounds, w, h = read_ours(code)
        o["elig"] = elig_grid(bounds, w, h)
        ids = set(r.item_ids.split(";"))
        items = [it for it in gfm.search_bbox(list(map(float, r.bbox.split(","))), r.date, r.date) if it["id"] in ids]
        g, excl, refw = gfm_grid(items, bounds, w, h)
        base = (o["elig"] == 1) & (o["zone"] > 0) & ~excl & ~refw
        for pair, a, b in (("ours_vs_dlr", o["cls"], g["dlr_flood_extent"]), ("ours_vs_list", o["cls"], g["list_flood_extent"]),
                           ("dlr_vs_list", g["dlr_flood_extent"], g["list_flood_extent"]),
                           ("ours_vs_tuw", o["cls"], g["tuw_flood_extent"]), ("ours_vs_ensemble", o["cls"], g["ensemble_flood_extent"])):
            sc = scores(a.astype(np.uint8), b, base)
            rows.append({"code": code, "date": r.date, "orbit": r.orbit, "pair": pair, **sc})
            print(code, pair, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in sc.items()}, flush=True)
        figure(code, o, g, base, f"Site {code}, pass {r.date} (orbit {r.orbit}); ours vs GFM DLR and LIST")
    M = pd.DataFrame(rows)
    f = f"{OUT}/metrics.csv"
    if os.path.exists(f):
        old = pd.read_csv(f, dtype={"code": str})
        M = pd.concat([old[~old.code.isin(codes)], M])
    M.to_csv(f, index=False)


if __name__ == "__main__":
    main(sys.argv[1:])
