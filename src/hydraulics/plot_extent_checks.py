"""Maps for checks 2 and 3: model extent vs GFM pass, and model Q100 vs T100 polygons, on a hillshade.
Each layer is drawn as an outline or light tint, so the ground and the other layer stay visible.
Output: reports/hydraulics/check2_<site>.png, check3_<site>.png
Usage: python3 src/hydraulics/plot_extent_checks.py
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LightSource, ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

OUT = "data/processed/hydraulics"
REP = "reports/hydraulics"
os.makedirs(REP, exist_ok=True)
NAMES = {"N05": "Badajoz", "N06": "Villagonzalo", "N10": "Ribadesella"}


def base(ax, e, title):
    dem = e["dem"]
    hs = LightSource(315, 45).hillshade(dem, vert_exag=3, dx=20, dy=20)
    b = e["bounds"]
    ext = (b[0], b[2], b[1], b[3])
    ax.imshow(hs, cmap="gray", extent=ext, vmin=0, vmax=1.2)
    ax.contour(e["dom"], levels=[0.5], colors="k", linewidths=0.6, linestyles="--", extent=ext, origin="upper")
    ax.set_title(title, fontsize=10)
    ax.set_xticks([]), ax.set_yticks([])
    return ext


def tint(ax, m, color, ext, alpha=0.45):
    ax.imshow(np.ma.masked_where(~m, m), cmap=ListedColormap([color]), alpha=alpha, extent=ext, interpolation="nearest")


def outline(ax, m, color, ext, lw=1.0):
    ax.contour(m.astype(float), levels=[0.5], colors=color, linewidths=lw, extent=ext, origin="upper")


g2 = pd.read_csv(f"{OUT}/check_extent_gfm.csv").set_index("site_id")
g3 = pd.read_csv(f"{OUT}/check_extent_t100.csv")
for sid, name in NAMES.items():
    e = dict(np.load(f"{OUT}/extent_{sid}.npz"))
    if "gfm_flood" in e:
        r = g2.loc[sid]
        fig, ax = plt.subplots(figsize=(9, 9 * e["dem"].shape[0] / e["dem"].shape[1] + 0.8))
        ext = base(ax, e, f"{name}: GFM pass {r.acq} (GloFAS {r.Q_glofas:.0f} m³/s) vs model, no weir, same flow. IoU {r.iou:.2f}")
        tint(ax, e["gfm_excl"] & e["dom"], "#999999", ext, 0.35)
        tint(ax, e["gfm_refw"] & e["dom"], "#1f4e9c", ext, 0.5)
        tint(ax, (e["gfm_flood"] == 1) & e["dom"], "#2a9df4", ext, 0.6)
        outline(ax, e["wet_gfm"], "#e8371a", ext, 1.1)
        ax.legend(handles=[Patch(color="#2a9df4", label="GFM flooded"), Patch(color="#1f4e9c", label="GFM normal water"),
                           Patch(color="#999999", label="GFM excluded (not judged)"), Patch(edgecolor="#e8371a", fill=False, label="model wet edge"),
                           Patch(edgecolor="k", fill=False, ls="--", label="model domain")], loc="lower left", fontsize=8)
        fig.savefig(f"{REP}/check2_{sid}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
    if "t100" in e:
        k = [x for x in e if x.startswith("wet_q100_") and x.endswith("_None")]
        if not k:
            continue
        r = g3[(g3.site_id == sid) & g3.P.isna() & g3.note.isna()].iloc[0]
        fig, ax = plt.subplots(figsize=(9, 9 * e["dem"].shape[0] / e["dem"].shape[1] + 0.8))
        ext = base(ax, e, f"{name}: model at {r.flow} = {r.Q:.0f} m³/s (no weir) vs T100 population-risk polygons. "
                          f"T100 inside model {r.t100_share_inside_model:.0%}")
        tint(ax, e["t100"], "#f2a900", ext, 0.45)
        outline(ax, e[k[0]], "#1f4e9c", ext, 1.1)
        ax.legend(handles=[Patch(color="#f2a900", label="SNCZI T100 population-risk polygons"),
                           Patch(edgecolor="#1f4e9c", fill=False, label="model wet edge at Q100"),
                           Patch(edgecolor="k", fill=False, ls="--", label="model domain")], loc="lower left", fontsize=8)
        fig.savefig(f"{REP}/check3_{sid}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
print("written to", REP)
