"""Paper figures from the model exports. Usage (repo root): python3 src/paper/figures_model.py exports/writeup_figures/ exports/paper data/processed/hydraulics/run_N06.npz"""
import sys, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.ticker

D = sys.argv[1]
OUT = sys.argv[2]
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#666666", "axes.labelcolor": "#191919", "xtick.color": "#666666", "ytick.color": "#666666",
    "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6, "axes.axisbelow": True,
    "legend.frameon": False, "lines.linewidth": 2,
})
BLUE, ORANGE, AQUA, GREY = "#257de0", "#f47230", "#00b894", "#9c9c9c"
TXT, TXT2 = "#191919", "#666666"

# ---------- Fig: rise at weir vs flow ----------
h = pd.read_csv(D + "hydraulics_level_vs_flow.csv")
sites = [("Villagonzalo", "Villagonzalo (Guadiana)", 258.2), ("Ribadesella", "Ribadesella (Sella)", 161.4)]
fig, axs = plt.subplots(1, 2, figsize=(7.0, 2.7), sharey=True)
for ax, (k, title, q2) in zip(axs, sites):
    d = h[h.site.str.startswith(k)]
    for H, c in [(0.5, "#bcd7f6"), (1.0, "#7fb3ee"), (1.5, "#3d8fe6"), (2.0, "#1c62b8"), (2.5, "#0b3d7a")]:
        e = d[d.weir_height_m == H].sort_values("flow_m3s")
        ax.plot(e.flow_m3s, e.rise_at_weir_m, color=c, lw=1.8, label=f"weir {H:.1f} m")
    ax.axvline(q2, color=TXT2, lw=0.8, ls=(0, (3, 2)))
    ax.text(q2 * 1.08, 2.42, "2-yr flood", fontsize=7, color=TXT2, va="top")
    ax.set_xscale("log"); ax.set_title(title, fontsize=8.5, color=TXT, loc="left")
    ax.set_xlabel("Flow (m³/s, log scale)")
    ax.set_ylim(-0.03, 2.5)
axs[0].set_ylabel("Water level added by the weir (m)")
axs[1].legend(loc="upper right", fontsize=7, bbox_to_anchor=(1.0, 0.85))
fig.tight_layout()
fig.savefig(OUT + "/fig_rise_vs_flow.pdf"); fig.savefig(OUT + "/fig_rise_vs_flow.png", dpi=220)

# ---------- Fig: backwater along the river, Villagonzalo, 2.5 m weir (LiDAR-indicated height), central settings ----------
z = np.load(sys.argv[3])
pos, Qs = z["pos"], z["flows"]
d = z["P2.5_C1.575_n0.04_0.045_V"] - z["none_n0.04_0.045"]
targets = [(10, "low flow"), (258.2, "near 2-year flood"), (568, "near 10-year flow"), (1099, "near 100-year flow"), (2827, "largest modelled")]
shades = ["#0b3d7a", "#1c62b8", "#3d8fe6", "#7fb3ee", "#bcd7f6"]
fig, ax = plt.subplots(figsize=(7.0, 2.8))
m = (pos >= -6000) & (pos <= 1000)
for (t, lab), c in zip(targets, shades):
    i = int(np.argmin(np.abs(np.log(Qs / t))))
    ax.plot(pos[m] / 1000, d[i][m], color=c)
    ax.text(0.12, d[i][pos == -50][0], f"{Qs[i]:,.0f} m³/s ({lab})", fontsize=7, color=TXT, va="center")
ax.axvline(0, color=TXT2, lw=0.8)
ax.text(-0.08, 0.99, "weir", fontsize=7, color=TXT2, transform=ax.get_xaxis_transform(), va="top", ha="right")
ax.set_xlabel("Distance along the river from the weir (km; negative = upstream)")
ax.set_ylabel("Water level added (m)")
ax.set_xlim(-6, 1.9)
fig.tight_layout()
fig.savefig(OUT + "/fig_backwater_profile.pdf"); fig.savefig(OUT + "/fig_backwater_profile.png", dpi=220)

# ---------- Fig: V1 map check ----------
m = pd.read_csv(D + "v1_map_check_by_site.csv").sort_values("ours_flooded_pct", ascending=False)
x = np.arange(len(m)); wdt = 0.26
fig, ax = plt.subplots(figsize=(7.0, 2.6))
ax.bar(x - wdt, m.ours_flooded_pct, wdt - 0.03, color=BLUE, label="Our map (TU Wien method)")
ax.bar(x, m.dlr_flooded_pct, wdt - 0.03, color=ORANGE, label="GFM DLR")
ax.bar(x + wdt, m.list_flooded_pct, wdt - 0.03, color=AQUA, label="GFM LIST")
ax.set_xticks(x, [f"site {r.site}" + ("*" if r.no_flood_in_reference else "") for r in m.itertuples()], fontsize=7)
ax.tick_params(axis="x", pad=24 if False else 2)
ax.set_ylabel("Floodplain mapped as flooded (%)")
ax.set_ylim(0, 60); ax.set_yticks([0, 20, 40, 60])
ax.legend(loc="upper right", fontsize=7.5)
ax.xaxis.set_ticks_position("none")
for lab in ax.get_xticklabels(): lab.set_y(-0.0)
fig.tight_layout()
fig.savefig(OUT + "/fig_v1.pdf"); fig.savefig(OUT + "/fig_v1.png", dpi=220)

# ---------- Fig: gauge ratios ----------
g = pd.read_csv(D + "gauge_flow_ratios_by_year.csv")
pairs = [("Cistierna", "Esla at Cistierna vs Riaño outlet\n(2.0 m weir removed 2010)", [2010]),
         ("Villamanin", "Bernesga at Villamanín vs León\n(dam removed 2011, weir 2012)", [2011, 2012])]
fig, axs = plt.subplots(1, 2, figsize=(7.0, 2.6))
for ax, (k, title, yrs) in zip(axs, pairs):
    d = g[g.pair.str.startswith(k)]
    for cls, c in [("medium", BLUE), ("high", ORANGE)]:
        e = d[d.flow_class == cls].sort_values("water_year")
        ax.plot(e.water_year, e.ratio_median, color=c, marker="o", ms=3.5, lw=1.6, label=f"{cls} flows")
    for y in yrs:
        ax.axvline(y, color=TXT2, lw=0.8, ls=(0, (3, 2)))
    ax.set_title(title, fontsize=8, color=TXT, loc="left")
    ax.set_xlabel("Hydrological year")
    ax.set_ylim(0, 1.8)
    ax.xaxis.set_major_locator(matplotlib.ticker.MultipleLocator(5))
axs[0].set_ylabel("Flow ratio, gauge / neighbour")
axs[0].legend(loc="lower left", fontsize=7.5)
fig.tight_layout()
fig.savefig(OUT + "/fig_gauges.pdf"); fig.savefig(OUT + "/fig_gauges.png", dpi=220)
