"""Addendum 6 analysis: events, per-site BACIP effect (Stewart-Oaten, Bence & Osenberg 1992) and pooling
(Viechtbauer 2010; src/stats/meta.py).

Implementation decisions not spelled out in the frozen plan, fixed before any outcome was computed
(research.md P):
  - ENRR gives the demolition year only: passes in that year are neither before nor after.
  - Two controls: a pass is a flood pass if ANY valid control has >= 0.5 % flooded (plan wording "a control
    reach"); the control share used in D is the mean of the controls valid on that pass.
  - Valid zone x pass: n_valid >= 20 % of n_elig (plan) and n_elig > 0.
  - Event grouping: flood passes are chained when <= 7 days apart; the event keeps the pass with the highest
    control share (plan). If the impact zone is not valid on that pass, the event is missing for that zone.
  - Ljung-Box on before-period D at lags 1..min(5, n-1); additivity = OLS slope of D on control share in the
    before period; "clearly depends" = slope p < 0.05, then the regression approach is used.
Usage: python src/a6/analyse.py [sites.csv]
"""
import glob
import os
import sys

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.diagnostic import acorr_ljungbox

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from stats.meta import rma  # noqa: E402

FLOOD_PCT, GAP_DAYS, MIN_VALID, MIN_EVENTS = 0.5, 7, 0.2, 3
MIN_ZONE_PX = 50  # Addendum 6 exclusion rule: < 50 floodplain pixels (2 ha) in the impact zone, applied per zone
OUT = "data/processed/a6"


def shares(p):
    p = p.copy()
    ok = (p.n_elig > 0) & (p.n_valid >= MIN_VALID * p.n_elig)
    p["share"] = np.where(ok, 100 * p.n_flood / p.n_valid.where(p.n_valid > 0), np.nan)
    w = p.pivot_table(index=["date", "orbit"], columns="zone", values="share", aggfunc="first").reset_index()
    for z in ("Z1", "Z2", "C1", "C2"):
        if z not in w:
            w[z] = np.nan
    w["ctrl_max"] = w[["C1", "C2"]].max(axis=1)
    w["ctrl"] = w[["C1", "C2"]].mean(axis=1)
    w["date"] = pd.to_datetime(w.date)
    return w


def events(w):
    f = w[w.ctrl_max >= FLOOD_PCT].sort_values("date").copy()
    if f.empty:
        return f
    f["ev"] = (f.date.diff().dt.days.fillna(GAP_DAYS + 1) > GAP_DAYS).cumsum()
    return f.loc[f.groupby("ev").ctrl.idxmax()].reset_index(drop=True)


# --- Amendment 1 to Addendum 6 (DRAFT): peaks over threshold on the control series --------------------------
LAMBDA, TROUGH, NOISE_Q, KM2_PER_MI2 = 2.0, 0.75, 0.90, 2.589988
YEARS = 11  # 2015-01-01 .. 2025-12-31


def theta_days(ctrl_km2):
    """USWRC (1976/1982) minimum separation: 5 days + ln(drainage area in square miles)."""
    return 5 + np.log(ctrl_km2 / KM2_PER_MI2)


def decluster(ser, u, theta):
    """ser: DataFrame(date, ctrl) sorted by date, all passes. Peaks >= u, merged unless >= theta days apart AND the
    control share between them drops below TROUGH x the smaller peak (no pass between -> merged).
    Returns index labels of the kept peak passes."""
    d = ser.date.values.astype("datetime64[D]").astype(np.int64)
    x = ser.ctrl.values
    cand = np.where(x >= u)[0]
    keep = []
    for j in cand:
        if not keep:
            keep.append(j); continue
        i = keep[-1]
        between = x[i + 1:j]
        indep = (d[j] - d[i] >= theta) and between.size > 0 and between.min() < TROUGH * min(x[i], x[j])
        if indep:
            keep.append(j)
        elif x[j] > x[i]:
            keep[-1] = j
    return ser.index[keep]


def events_pot(w, ctrl_km2):
    """Largest threshold (>= the NOISE_Q quantile of all control passes) whose declustered series has
    >= LAMBDA events per year. Returns (events DataFrame, info dict)."""
    ser = w.dropna(subset=["ctrl"]).sort_values(["date", "orbit"])
    theta = theta_days(ctrl_km2)
    floor = ser.ctrl.quantile(NOISE_Q)
    us = np.unique(ser.ctrl[ser.ctrl >= floor].values)[::-1]
    chosen, idx, flag = None, None, ""
    for u in us:
        k = decluster(ser, u, theta)
        if len(k) / YEARS >= LAMBDA:
            chosen, idx = u, k
            break
    if chosen is None:
        chosen, idx, flag = floor, decluster(ser, floor, theta), f"lambda < {LAMBDA} even at the noise floor"
    ev = ser.loc[idx].reset_index(drop=True)
    yc = ev.date.dt.year.value_counts().reindex(range(2015, 2026), fill_value=0)
    disp = yc.var(ddof=1) / yc.mean() if yc.mean() > 0 else np.nan
    chi2 = (len(yc) - 1) * disp
    p = 2 * min(stats.chi2.cdf(chi2, len(yc) - 1), stats.chi2.sf(chi2, len(yc) - 1)) if disp == disp else np.nan
    info = {"threshold_pct": chosen, "noise_floor_pct": floor, "theta_days": theta, "n_events": len(ev),
            "lambda": len(ev) / YEARS, "dispersion_index": disp, "dispersion_p": p, "pot_flag": flag}
    return ev, info


def bacip(ev, zone, year):
    e = ev[["date", "ctrl", zone]].dropna()
    e = e.assign(D=e[zone] - e.ctrl, after=e.date.dt.year > year)[e.date.dt.year != year]
    b, a = e[~e.after], e[e.after]
    r = {"n_before": len(b), "n_after": len(a)}
    if len(b) < MIN_EVENTS or len(a) < MIN_EVENTS:
        r["status"] = f"excluded: < {MIN_EVENTS} events before or after"
        return r
    eff = a.D.mean() - b.D.mean()
    va, vb = a.D.var(ddof=1) / len(a), b.D.var(ddof=1) / len(b)
    se = np.sqrt(va + vb)
    df = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1)) if se > 0 else np.nan
    q = stats.t(df).ppf(0.975) if df == df else np.nan
    lb = acorr_ljungbox(b.D.values, lags=list(range(1, min(5, len(b) - 1) + 1)), return_df=True).lb_pvalue.min() if len(b) > 2 else np.nan
    sl = stats.linregress(b.ctrl, b.D) if b.ctrl.nunique() > 1 else None
    r.update({"D_before": b.D.mean(), "D_after": a.D.mean(), "welch_effect": eff, "welch_se": se, "welch_df": df,
              "welch_lo": eff - q * se, "welch_hi": eff + q * se, "ljungbox_min_p": lb,
              "additivity_slope": sl.slope if sl else np.nan, "additivity_p": sl.pvalue if sl else np.nan})
    if sl is not None and sl.pvalue < 0.05:
        m = e.ctrl.median()
        pr = []
        for g in (b, a):
            X = np.column_stack([np.ones(len(g)), g.ctrl.values])
            beta, res, *_ = np.linalg.lstsq(X, g[zone].values, rcond=None)
            dfr = len(g) - 2
            s2 = np.sum((g[zone].values - X @ beta) ** 2) / dfr if dfr > 0 else np.nan
            x0 = np.array([1, m])
            pr.append((x0 @ beta, np.sqrt(s2 * x0 @ np.linalg.inv(X.T @ X) @ x0) if dfr > 0 else np.nan))
        eff, se = pr[1][0] - pr[0][0], np.hypot(pr[0][1], pr[1][1])
        r.update({"method": "regression", "effect": eff, "se": se, "at_ctrl_share": m})
    else:
        r.update({"method": "welch", "effect": r["welch_effect"], "se": se})
    r["status"] = "ok"
    return r


MIN_BEFORE_CAL, MIN_AFTER_CAL = 5, 3  # Amendment 4


def calib(ev, zone, year):
    """Amendment 4 (frozen 2026-12-07): paired-catchment calibration regression on ln(1 + %) (Alila et al. 2009 Eq. 1;
    Stewart-Oaten et al. 1992). Effect = mean After residual from the Before fit; SE from the prediction of a mean."""
    e = ev[["date", "ctrl", zone]].dropna()
    e = e[e.date.dt.year != year]
    x, y, after = np.log1p(e.ctrl.values), np.log1p(e[zone].values), (e.date.dt.year > year).values
    xb, yb, xa, ya = x[~after], y[~after], x[after], y[after]
    r = {"n_before": len(xb), "n_after": len(xa)}
    if len(xb) < MIN_BEFORE_CAL or len(xa) < MIN_AFTER_CAL:
        r["status"] = f"excluded: < {MIN_BEFORE_CAL} events before or < {MIN_AFTER_CAL} after"
        return r
    sxx = np.sum((xb - xb.mean()) ** 2)
    if not sxx > 0:
        r["status"] = "excluded: no spread in control before (calibration not estimable)"
        return r
    b1 = np.sum((xb - xb.mean()) * (yb - yb.mean())) / sxx
    b0 = yb.mean() - b1 * xb.mean()
    df = len(xb) - 2
    s2 = np.sum((yb - b0 - b1 * xb) ** 2) / df
    eff = np.mean(ya - b0 - b1 * xa)
    se = np.sqrt(s2 * (1 / len(xa) + 1 / len(xb) + (xa.mean() - xb.mean()) ** 2 / sxx))
    q = stats.t(df).ppf(0.975)
    r.update({"method": "calibration", "effect": eff, "se": se, "df": df, "lo": eff - q * se, "hi": eff + q * se,
              "b0": b0, "b1": b1, "status": "ok"})
    return r


def clusters(S, codes):
    """Addendum 6 independence rule: sites sharing a control reach or with overlapping impact zones form one
    cluster; it keeps the tallest removal (tie: more Z1+Z2 floodplain, then lower code; tie-break added 2026-12-05)."""
    import geopandas as gpd
    S = S[S.code.isin(codes)].copy()
    par = {c: c for c in S.code}

    def find(c):
        while par[c] != c:
            par[c] = par[par[c]]
            c = par[c]
        return c

    def union(a, b):
        par[find(a)] = find(b)

    ctrl = {}
    for r in S.itertuples():
        for h in (r.C1_hyriv, r.C2_hyriv):
            if h == h:
                ctrl.setdefault(int(h), []).append(r.code)
    for cs in ctrl.values():
        for c in cs[1:]:
            union(cs[0], c)
    g = gpd.read_file(f"{OUT}/geoms.gpkg")
    g = g[g.code.astype(str).isin(S.code) & g.part.isin(["Z1", "Z2"])].to_crs(25830)
    g["code"] = g.code.astype(str)
    j = gpd.sjoin(g, g, predicate="intersects")
    for a, b in zip(j.code_left, j.code_right):
        if a != b:
            union(a, b)
    S["cluster"] = [find(c) for c in S.code]
    S["fp"] = S.Z1_floodplain_ha.fillna(0) + S.Z2_floodplain_ha.fillna(0)
    keep = S.sort_values(["height_m", "fp", "code"], ascending=[False, False, True]).groupby("cluster").code.first()
    S["kept"] = S.code.isin(set(keep))
    return S[["code", "cluster", "kept"]]


def loo_rstudent(y, v):
    """Viechtbauer (2010) leave1out() and rstudent() for the random-effects model."""
    y, v = np.asarray(y, float), np.asarray(v, float)
    out = []
    for i in range(len(y)):
        m = rma(np.delete(y, i), np.delete(v, i))
        mu, se = m["b"][0], m["se"][0]
        out.append({"loo_mu": mu, "loo_lb": m["ci_lb"][0], "loo_ub": m["ci_ub"][0],
                    "rstudent": (y[i] - mu) / np.sqrt(v[i] + m["tau2"] + se ** 2)})
    return pd.DataFrame(out)


def main(sites_csv):
    S = pd.read_csv(sites_csv, dtype={"code": str})
    rows = []
    for s in S.itertuples():
        f = f"{OUT}/passes/{s.code}.csv"
        if not os.path.exists(f):
            continue
        w = shares(pd.read_csv(f))
        km2 = np.nanmean([getattr(s, "C1_catchment_km2", np.nan), getattr(s, "C2_catchment_km2", np.nan)])
        ev, info = events_pot(w, km2)  # Amendment 1 (frozen 2026-12-04); the 0.5 % rule `events` is kept for the record
        raw = pd.read_csv(f)
        for z in ("Z1", "Z2"):
            px = raw.loc[raw.zone == z, "n_elig"].max()
            r = {"code": s.code, "name": s.name, "height_m": s.height_m, "year": s.year, "zone": z, "n_passes": len(w),
                 "zone_px": px, "n_flood_events": len(ev), **info}
            if not px >= MIN_ZONE_PX:
                r["status"] = f"excluded: < {MIN_ZONE_PX} floodplain pixels in zone"
            else:
                r.update(bacip(ev, z, s.year))
                if r.get("status") == "ok" and not r["se"] > 0:
                    r["status"] = "excluded: zero sampling variance (effect not estimable)"  # gap note 2026-12-05
            rows.append(r)
            print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()}, flush=True)
    R = pd.DataFrame(rows)
    C = clusters(S, set(R.code))
    R = R.merge(C, on="code", how="left")
    drop = (R.status == "ok") & ~R.kept
    R.loc[drop, "status"] = "merged: shares a control or zone with a taller site (cluster " + R.loc[drop, "cluster"] + ")"
    for z in ("Z1", "Z2"):
        k = R[(R.zone == z) & (R.status == "ok")]
        if len(k) >= 3:
            L = loo_rstudent(k.effect, k.se ** 2)
            R.loc[k.index, ["loo_mu", "loo_lb", "loo_ub", "rstudent"]] = L.values
    R.to_csv(f"{OUT}/site_effects.csv", index=False)
    print("status:", R.groupby("zone").status.value_counts().to_dict())
    for z in ("Z1", "Z2"):
        k = R[(R.zone == z) & (R.status == "ok")]
        if len(k) < 3:
            print(z, f"only {len(k)} sites with an effect; no pooling")
            continue
        m = rma(k.effect, k.se ** 2)
        print(z, f"pooled (k={m['k']}): {m['b'][0]:.2f} pp [{m['ci_lb'][0]:.2f}, {m['ci_ub'][0]:.2f}], tau2 {m['tau2']:.2f}, I2 {m['I2']:.0f}%, Q {m.get('QE', np.nan):.1f}")
        print(z, f"leave-one-out mu range {k.loo_mu.min():.2f} to {k.loo_mu.max():.2f}; |rstudent| > 2: {list(k.code[k.rstudent.abs() > 2])}")
        if len(k) >= 4:
            h = rma(k.effect, k.se ** 2, mods=k.height_m.values[:, None])
            print(z, f"height slope {h['b'][1]:.2f} pp/m [{h['ci_lb'][1]:.2f}, {h['ci_ub'][1]:.2f}]")
            X = np.column_stack([np.ones(4), [1, 2, 3, 5]])
            pr = X @ h["b"]
            print(z, "predicted at 1/2/3/5 m:", ", ".join(f"{p:.2f}" for p in pr))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else f"{OUT}/sites.csv")
