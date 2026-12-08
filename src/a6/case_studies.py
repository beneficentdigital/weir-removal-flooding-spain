"""Gauge-first case studies (Amendment 2 to Addendum 6, frozen 2026-12-04). Laptop only: no Earth Engine calls.

For each case site (458, 451, 352, 498):
  - Gauge flood events: frozen screen rules (gauge_screen.gauge_events: POT, >= 2 events/yr, USWRC declustering),
    daily mean flow 1990 .. 2022-09-30. Events in the removal year are dropped (neither before nor after).
  - Seen passes: Sentinel-1 passes of the site's COMPUTED orbits (those in passes/<code>.csv, i.e. after
    passes.useful_orbits) that fall on a day of the event's above-threshold run. The screen itself used all orbits
    from Earth Engine for 458/451/498; this keeps only passes we actually have.
  - On each seen pass: D = zone share - mean of valid control shares (analyse.shares: zone valid if >= 20 % valid).
  - Model per zone: D ~ log(Q) + after (OLS). Effect = coefficient on `after` (pp), 95 % interval.
Outputs: data/processed/a6/case_passes.csv, case_effects.csv, reports/a6_cases/case_<code>.png and cases_all.png.
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import statsmodels.formula.api as smf  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from a6 import gauge_screen as G  # noqa: E402  (importing does not initialise Earth Engine)
from a6.analyse import shares  # noqa: E402

CASES = ["458", "451", "352", "498"]
OUT, FIG = "data/processed/a6", "reports/a6_cases"
BEFORE, AFTER = "#2a78d6", "#eb6834"  # categorical slots 1-2 of the validated default palette
INK, MUTED = "#1f1f1e", "#6b6a66"


def flows(indroea, basin):
    f = pd.read_csv(f"data/raw/roea/{basin}/afliq.csv", sep=";", usecols=["indroea", "fecha", "caudal"])
    f = f[f.indroea == indroea]
    q = pd.Series(f.caudal.values, index=pd.to_datetime(f.fecha, format="%d/%m/%Y")).sort_index()
    return q[~q.index.duplicated()][lambda s: s.index >= "1990-01-01"].dropna()


def site_passes(s, link):
    q = flows(int(link.indroea), link.basin)
    u, k, theta = G.gauge_events(q, link.gauge_km2)
    w = shares(pd.read_csv(f"{OUT}/passes/{s.code}.csv"))
    rows, n_ev = [], {"before": 0, "after": 0}
    for j in k:
        t = q.index[j]
        if t < G.S1_START or t > G.ROEA_END or t.year == int(s.year):
            continue
        lo = hi = j
        while lo > 0 and q.iloc[lo - 1] >= u:
            lo -= 1
        while hi < len(q) - 1 and q.iloc[hi + 1] >= u:
            hi += 1
        run = set(q.index[lo:hi + 1])
        after = t.year > int(s.year)
        n_ev["after" if after else "before"] += 1
        for p in w[w.date.isin(run)].itertuples():
            rows.append({"code": s.code, "event_peak": t.date(), "peak_q": q.iloc[j], "date": p.date.date(),
                         "orbit": p.orbit, "q": q.loc[p.date], "after": after, "ctrl": p.ctrl,
                         "Z1": p.Z1, "Z2": p.Z2, "D_Z1": p.Z1 - p.ctrl, "D_Z2": p.Z2 - p.ctrl})
    info = {"threshold_q": u, "theta_days": theta, "gauge_events_before": n_ev["before"],
            "gauge_events_after": n_ev["after"]}
    return pd.DataFrame(rows), info


def fit(d):
    d = d.dropna(subset=["D"]).assign(logq=lambda x: np.log(x.q), after=lambda x: x.after.astype(int))
    nb, na = int((d.after == 0).sum()), int((d.after == 1).sum())
    r = {"n_passes_before": nb, "n_passes_after": na,
         "n_events_before": d[d.after == 0].event_peak.nunique(), "n_events_after": d[d.after == 1].event_peak.nunique()}
    if nb < 1 or na < 1 or len(d) < 4:
        return {**r, "status": "not estimable: needs >= 1 pass before and after and >= 4 passes"}, None
    m = smf.ols("D ~ logq + after", d).fit()
    lo, hi = m.conf_int().loc["after"]
    verdict = "higher after" if lo > 0 else "lower after" if hi < 0 else "no direction (interval includes 0)"
    return {**r, "status": "ok", "effect_pp": m.params["after"], "lo": lo, "hi": hi, "se": m.bse["after"],
            "df_resid": m.df_resid, "slope_logq": m.params["logq"], "verdict": verdict}, m


def panel(ax, d, m, title):
    d = d.dropna(subset=["D"])
    for after, col, mk, lab in ((False, BEFORE, "o", "before removal"), (True, AFTER, "^", "after removal")):
        g = d[d.after == after]
        ax.scatter(g.q, g.D, s=42, marker=mk, color=col, edgecolor="white", linewidth=1.2, label=f"{lab} ({len(g)})", zorder=3)
        if m is not None and len(d):
            x = np.geomspace(d.q.min(), d.q.max(), 50)
            y = m.params["Intercept"] + m.params["logq"] * np.log(x) + m.params["after"] * after
            ax.plot(x, y, color=col, lw=2, zorder=2)
    ax.axhline(0, color=MUTED, lw=0.8, zorder=1)
    ax.set_xscale("log")
    ax.set_title(title, loc="left", fontsize=10, color=INK)
    ax.set_xlabel("gauge flow on pass day (m³/s, log)", color=MUTED, fontsize=9)
    ax.set_ylabel("D = zone − control flooded (pp)", color=MUTED, fontsize=9)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=8)
    ax.legend(frameon=False, fontsize=8, loc="best")


def main():
    S = pd.read_csv(f"{OUT}/sites.csv", dtype={"code": str})
    S = S[S.code.isin(CASES)].set_index("code").loc[CASES].reset_index()
    L = G.gauge_links(S).set_index("code")
    os.makedirs(FIG, exist_ok=True)
    allp, eff = [], []
    fig_all, axs_all = plt.subplots(len(CASES), 2, figsize=(10, 3.4 * len(CASES)), facecolor="#fcfcfb")
    for i, s in enumerate(S.itertuples()):
        link = L.loc[s.code]
        p, info = site_passes(s, link)
        allp.append(p)
        fig, axs = plt.subplots(1, 2, figsize=(10, 3.8), facecolor="#fcfcfb")
        for zi, z in enumerate(("Z1", "Z2")):
            d = p.assign(D=p[f"D_{z}"]) if len(p) else pd.DataFrame(columns=["D", "q", "after", "event_peak"])
            r, m = fit(d)
            r = {"code": s.code, "name": s.name, "river": s.river, "height_m": s.height_m, "removal_year": s.year,
                 "zone": z, "gauge": link.gauge, "indroea": int(link.indroea), **info, **r}
            eff.append(r)
            e = f"after {r['effect_pp']:+.1f} pp [{r['lo']:+.1f}, {r['hi']:+.1f}]" if r["status"] == "ok" else r["status"]
            t = f"{s.code} {s.river} ({s.height_m} m, removed {s.year}), {z}: {e}"
            panel(axs[zi], d, m, f"{z}: {e}")
            panel(axs_all[i, zi], d, m, t if zi == 0 else f"{z}: {e}")
            print(t, f"| passes {r['n_passes_before']}/{r['n_passes_after']}, events {r['n_events_before']}/{r['n_events_after']}")
        fig.suptitle(f"{s.code} {s.river}: weir {s.height_m} m removed {s.year}; gauge {link.gauge}; "
                     f"passes on gauged flood days", x=0.01, ha="left", fontsize=11, color=INK)
        fig.tight_layout()
        fig.savefig(f"{FIG}/case_{s.code}.png", dpi=150)
        plt.close(fig)
    fig_all.tight_layout()
    fig_all.savefig(f"{FIG}/cases_all.png", dpi=130)
    pd.concat(allp).to_csv(f"{OUT}/case_passes.csv", index=False)
    pd.DataFrame(eff).to_csv(f"{OUT}/case_effects.csv", index=False)


if __name__ == "__main__":
    main()
