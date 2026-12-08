"""Paper figures from the post hoc tables. Usage (repo root): python3 src/paper/figures_extra.py exports/paper exports/paper"""
import sys, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

IN, OUT = sys.argv[1], sys.argv[2]
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#666666", "xtick.color": "#666666", "ytick.color": "#666666",
    "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6, "axes.axisbelow": True, "legend.frameon": False,
})
SITE_COL = {"Villagonzalo": "#f47230", "Ribadesella": "#00b894"}
TXT2 = "#666666"

d = pd.read_csv(IN + "/all_runs.csv")
d = d[d["mode"] == "V"].copy()
d["r"], d["s"] = d.rise / d.P, d.h0 / d.P
cen = d[(d.C == 1.575) & (d.nch == 0.04) & (d.nfp == 0.045)]
oth = d.drop(cen.index)

fig, ax = plt.subplots(figsize=(7.0, 3.1))
ax.scatter(oth.s, oth.r, s=3, color="#c8c8c8", lw=0, label="sensitivity runs (all settings)", zorder=1)
for site, col in SITE_COL.items():
    g = cen[cen.site == site]
    for P, gg in g.groupby("P"):
        gg = gg.sort_values("Q")
        ax.plot(gg.s, gg.r, color=col, lw=1.2, alpha=0.9, zorder=2)
    ax.plot([], [], color=col, lw=1.6, label=f"{site}, central settings")
ax.set_xscale("log"); ax.set_xlim(0.05, 25); ax.set_ylim(-0.05, 1.0)
ax.axvspan(2, 25, color="#eef5fd", zorder=0)
ax.text(2.2, 0.97, "flow depth more than twice the weir height", fontsize=7.5, color=TXT2, va="top")
ax.set_xlabel("Flow depth at the weir without the weir, divided by weir height  (h₀ / P, log scale)")
ax.set_ylabel("Water added by the weir,\ndivided by weir height  (Δh / P)")
ax.legend(loc="upper right", bbox_to_anchor=(1.0, 0.84), fontsize=7, markerscale=4)
fig.tight_layout()
fig.savefig(OUT + "/fig_general_curve.pdf"); fig.savefig(OUT + "/fig_general_curve.png", dpi=220)

n = pd.read_csv(IN + "/spain_reach.csv").rename(columns={"L0_m": "L"})
L = np.sort(n.L.values) / 1000
Lu = np.sort(n.L.values * 3.2) / 1000
y = np.arange(1, len(L) + 1) / len(L) * 100
fig, ax = plt.subplots(figsize=(7.0, 2.7))
ax.step(L, y, where="post", color="#257de0", lw=2, label="typical estimate, P / S")
ax.step(Lu, y, where="post", color="#0b3d7a", lw=2, ls=(0, (4, 2)), label="upper estimate, 3.2 × P / S")
ax.axvline(1, color=TXT2, lw=0.8)
ax.set_xscale("log"); ax.set_xlim(0.005, 10)
ax.set_xticks([0.01, 0.1, 1, 10], ["10 m", "100 m", "1 km", "10 km"])
ax.set_ylim(0, 100); ax.set_yticks([0, 25, 50, 75, 100])
ax.set_xlabel("Estimated stretch upstream where the weir raised the water (log scale)")
ax.set_ylabel("Removals (cumulative %)")
ax.legend(loc="lower right", fontsize=7.5)
fig.tight_layout()
fig.savefig(OUT + "/fig_national_reach.pdf"); fig.savefig(OUT + "/fig_national_reach.png", dpi=220)

# ---------- calibration bracket ----------
cb = pd.read_csv(IN + "/calibration_test.csv")
fig, ax = plt.subplots(figsize=(7.0, 2.9))
obs = cb.obs_km2.iloc[0]
ax.axvspan(obs * 0.9, obs * 1.1, color="#eef5fd", zorder=0)
ax.text(obs, 0.80, "observed flood\n(GFM, 14 Feb 2026)", fontsize=7, color=TXT2, ha="center", va="top", transform=ax.get_xaxis_transform())
for P, col in [(2.5, "#0b3d7a"), (1.0, "#7fb3ee")]:
    for kind, mk, ls in [("flow", "o", "-"), ("roughness", "s", "--")]:
        g = cb[(cb.kind == kind) | ((cb.kind == "roughness") & (cb.nch == 0.04)) if False else (cb.kind == kind)]
        if kind == "roughness":
            g = pd.concat([cb[(cb.kind == "flow") & (cb.flow_factor == 1.0)], g])
        g = g.sort_values("mod_km2")
        g = g[g.mod_km2 <= 5.5]
        ax.plot(g.mod_km2, g[f"rise_P{P}"], color=col, marker=mk, ms=4, ls=ls, lw=1.4)
ax.plot([], [], color="#0b3d7a", lw=1.6, label="2.5 m weir")
ax.plot([], [], color="#7fb3ee", lw=1.6, label="1.0 m weir")
ax.plot([], [], color="#666666", marker="o", ms=4, ls="-", label="higher flow")
ax.plot([], [], color="#666666", marker="s", ms=4, ls="--", label="higher roughness")
u = cb[(cb.kind == "flow") & (cb.flow_factor == 1.0)].iloc[0]
ax.annotate("uncalibrated model", xy=(u.mod_km2, u["rise_P2.5"]), xytext=(u.mod_km2 + 0.05, u["rise_P2.5"] + 0.12), fontsize=7, color="#191919",
            arrowprops=dict(arrowstyle="-", color="#999999", lw=0.8))
ax.set_xlim(1.0, 5.5); ax.set_ylim(0, 1.05)
ax.set_xlabel("Flooded area of the model without the weir (km²)")
ax.set_ylabel("Water added by the weir\nnext to it (m)")
ax.legend(loc="upper right", fontsize=7, ncol=2)
fig.tight_layout()
fig.savefig(OUT + "/fig_calibration.pdf"); fig.savefig(OUT + "/fig_calibration.png", dpi=220)
