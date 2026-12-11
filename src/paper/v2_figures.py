"""Paper figures from the v2 / HEC-RAS tables (exports/paper_v2), same style as src/paper/figures_model.py.
Figures 2-6: rise at the weir against flow, backwater along the river (Villagonzalo), common scale, calibration,
Spain-wide reach. Primary values: HEC-RAS with the weir as a cross-section (energy method); sensitivity points: v2 solver.
Usage: .venv-model/bin/python src/paper/v2_figures.py
"""
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

D = OUT = "exports/paper_v2"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#666666", "axes.labelcolor": "#191919", "xtick.color": "#666666", "ytick.color": "#666666",
    "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6, "axes.axisbelow": True,
    "legend.frameon": False, "lines.linewidth": 2,
})
TXT, TXT2 = "#191919", "#666666"
SHADES = {0.5: "#bcd7f6", 1.0: "#7fb3ee", 1.5: "#3d8fe6", 2.0: "#1c62b8", 2.5: "#0b3d7a"}
SITES = [("Villagonzalo", "Villagonzalo (Guadiana)", 258.2), ("Ribadesella", "Ribadesella (Sella)", 161.4)]
SITE_COL = {"Villagonzalo": "#f47230", "Ribadesella": "#00b894"}


def save(fig, name):
    fig.tight_layout()
    fig.savefig(f"{OUT}/{name}.pdf")
    fig.savefig(f"{OUT}/{name}.png", dpi=220)
    plt.close(fig)


# Fig 2: rise at the weir against flow
f = pd.read_csv(f"{D}/rise_by_flow.csv")
ymax = max(2.5, f.rise_hecras_energy.max() * 1.05)
fig, axs = plt.subplots(1, 2, figsize=(7.0, 2.7), sharey=True)
for ax, (k, title, q2) in zip(axs, SITES):
    for P, c in SHADES.items():
        e = f[(f.site == k) & (f.P == P)].sort_values("Q")
        ax.plot(e.Q, e.rise_hecras_energy, color=c, lw=1.8, label=f"weir {P:.1f} m")
    ax.axvline(q2, color=TXT2, lw=0.8, ls=(0, (3, 2)))
    ax.text(q2 * 1.08, ymax * 0.97, "2-yr flood", fontsize=7, color=TXT2, va="top")
    ax.set_xscale("log")
    ax.set_title(title, fontsize=8.5, color=TXT, loc="left")
    ax.set_xlabel("Flow (m³/s, log scale)")
    ax.set_ylim(-0.03, ymax)
axs[0].set_ylabel("Water level added by the weir (m)")
axs[1].legend(loc="upper right", fontsize=7, bbox_to_anchor=(1.0, 0.85))
save(fig, "fig_rise_vs_flow")

# Fig 3: backwater along the river, Villagonzalo, 2.5 m weir
p = pd.read_csv(f"{D}/profiles.csv")
p = p[(p.site == "Villagonzalo") & (p.P == 2.5)]
Qs = np.array(sorted(p.Q.unique()))
targets = [(10, "low flow"), (258.2, "near 2-year flood"), (568, "near 10-year flow"), (1099, "near 100-year flow"),
           (Qs.max(), "largest modelled")]
fig, ax = plt.subplots(figsize=(7.0, 2.8))
for (t, lab), c in zip(targets, ["#0b3d7a", "#1c62b8", "#3d8fe6", "#7fb3ee", "#bcd7f6"]):
    q = Qs[int(np.argmin(np.abs(np.log(Qs / t))))]
    e = p[p.Q == q].sort_values("dist_m")
    e = e[(e.dist_m >= -8000) & (e.dist_m <= 1000)]
    ax.plot(e.dist_m / 1000, e.dh_hecras_energy, color=c, label=f"{q:,.0f} m³/s ({lab})")
ax.axvline(0, color=TXT2, lw=0.8)
ax.text(-0.08, 0.99, "weir", fontsize=7, color=TXT2, transform=ax.get_xaxis_transform(), va="top", ha="right")
ax.set_xlabel("Distance along the river from the weir (km; negative = upstream)")
ax.set_ylabel("Water level added (m)")
ax.legend(loc="upper left", fontsize=7)
save(fig, "fig_backwater_profile")

# Fig 4: common scale
sp = pd.read_csv(f"{D}/sensitivity_points.csv")
sp = sp[sp.setting != "C1.575_n0.04_0.045"]
fig, ax = plt.subplots(figsize=(7.0, 3.1))
ax.scatter(sp.h0 / sp.P, sp.rise / sp.P, s=3, color="#c8c8c8", lw=0, label="sensitivity runs (our solver, 18 settings)", zorder=1)
for site, col in SITE_COL.items():
    for P, gg in f[f.site == site].groupby("P"):
        gg = gg.sort_values("Q")
        ax.plot(gg.h0_hecras / P, gg.rise_hecras_energy / P, color=col, lw=0.9, alpha=0.9, marker="o", ms=1.8, zorder=2)
    ax.plot([], [], color=col, lw=1.6, label=f"{site}, central settings (HEC-RAS)")
ax.set_xscale("log")
ax.set_xlim(0.05, 25)
ax.set_ylim(-0.05, 1.45)
ax.axvspan(2, 25, color="#eef5fd", zorder=0)
ax.text(2.2, 1.42, "flow depth more than twice the weir height", fontsize=7.5, color=TXT2, va="top")
ax.set_xlabel("Flow depth at the weir without the weir, divided by weir height  (h₀ / P, log scale)")
ax.set_ylabel("Water added by the weir,\ndivided by weir height  (Δh / P)")
ax.legend(loc="upper right", bbox_to_anchor=(1.0, 0.86), fontsize=7, markerscale=4)
save(fig, "fig_general_curve")

# Fig 5: calibration
cb = pd.read_csv(f"{D}/calibration.csv")
fig, ax = plt.subplots(figsize=(7.0, 2.9))
obs = cb.obs_km2.iloc[0]
ax.axvspan(obs * 0.9, obs * 1.1, color="#eef5fd", zorder=0)
ax.text(obs, 0.55, "observed\nflood\n(GFM,\n14 Feb\n2026)", fontsize=7, color=TXT2, ha="center", va="top",
        transform=ax.get_xaxis_transform())
start = cb[(cb.kind == "flow") & (cb.flow_factor == 1.0)]
for P, col in [(2.5, "#0b3d7a"), (1.0, "#7fb3ee")]:
    for kind, mk, ls in [("flow", "o", "-"), ("roughness", "s", "--")]:
        g = cb[cb.kind == kind]
        if kind == "roughness":
            g = pd.concat([start, g])
        g = g.sort_values("mod_km2")
        ax.plot(g.mod_km2, g[f"rise_P{P}"], color=col, marker=mk, ms=4, ls=ls, lw=1.4)
ax.plot([], [], color="#0b3d7a", lw=1.6, label="2.5 m weir")
ax.plot([], [], color="#7fb3ee", lw=1.6, label="1.0 m weir")
ax.plot([], [], color=TXT2, marker="o", ms=4, ls="-", label="higher flow")
ax.plot([], [], color=TXT2, marker="s", ms=4, ls="--", label="higher roughness")
u = start.iloc[0]
ax.annotate("uncalibrated model", xy=(u.mod_km2, u["rise_P2.5"]), xytext=(u.mod_km2 + 0.6, u["rise_P2.5"] + 0.05),
            fontsize=7, color=TXT, arrowprops=dict(arrowstyle="-", color="#999999", lw=0.8))
ax.set_ylim(0, max(1.05, cb[["rise_P2.5"]].max().max() * 1.15))
ax.set_xlabel("Flooded area of the model without the weir (km²)")
ax.set_ylabel("Water added by the weir\nnext to it (m)")
ax.legend(loc="upper right", fontsize=7, ncol=2)
save(fig, "fig_calibration")

# Fig 6: Spain-wide reach
n = pd.read_csv(f"{D}/spain_reach.csv")
UP = float(pd.read_csv(f"{D}/spain_reach_factor.csv").ratio_max.max())
L, Lu = np.sort(n.L0_m.values) / 1000, np.sort(n.upper_m.values) / 1000
y = np.arange(1, len(L) + 1) / len(L) * 100
fig, ax = plt.subplots(figsize=(7.0, 2.7))
ax.step(L, y, where="post", color="#257de0", lw=2, label="typical estimate, P / S")
ax.step(Lu, y, where="post", color="#0b3d7a", lw=2, ls=(0, (4, 2)), label=f"upper estimate, {UP:.1f} × P / S")
ax.axvline(1, color=TXT2, lw=0.8)
ax.set_xscale("log")
ax.set_xlim(0.005, max(10, Lu.max() * 1.2))
ax.set_xticks([0.01, 0.1, 1, 10], ["10 m", "100 m", "1 km", "10 km"])
ax.set_ylim(0, 100)
ax.set_yticks([0, 25, 50, 75, 100])
ax.set_xlabel("Estimated stretch upstream where the weir raised the water (log scale)")
ax.set_ylabel("Removals (cumulative %)")
ax.legend(loc="lower right", fontsize=7.5)
save(fig, "fig_national_reach")
print("figures written to", OUT)
