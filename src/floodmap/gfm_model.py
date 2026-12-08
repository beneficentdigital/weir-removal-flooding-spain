"""Addendum 2 model: change in the odds that a floodplain pixel is flooded at the same flow, beyond controls.

Per site (site zones Z1-Z4 + its control reaches as baseline zone "control"):
    flooded / valid ~ log(Q) + month + orbit + after + zone + after:zone      (binomial GLM)
Standard errors clustered by acquisition date. Effect per zone = exp(after:zone), +-2 SE (as in the main plan).
Zone x acquisition used only if >= 20% of its floodplain pixels are valid. Removal year excluded.
Placebo: fake removal on 1 Jan of (removal year - 2), before-removal data only, no year excluded.
Ribadesella (no control reach): site-only model, flooded ~ log(Q) + month + orbit + zone + after:zone, reported
as site-only before/after, not as an effect.
Primary sites pooled per zone by inverse-variance weighting.
Input:  data/processed/gfm/obs_<MODE>/*.csv   Output: data/processed/gfm/effects_<MODE>.csv
"""
import os
import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm

warnings.filterwarnings("ignore")
MODE = os.environ.get("MODE", "primary")
D = "data/processed/gfm"
PRIMARY = ["N04", "N05", "N06", "N07", "N10"]
ZONES = ["Z1", "Z2", "Z3", "Z4"]
MIN_COVER = 0.2
MIN_ACQ = 4  # per period, at the site (same floor as the main plan)

sites = pd.read_csv("data/processed/picked_sites_v2.csv").set_index("site_id")
import glob
obs = pd.concat([pd.read_csv(f, parse_dates=["date"]) for f in sorted(glob.glob(f"{D}/obs_{MODE}/*.csv"))])
obs = obs.drop_duplicates(["area", "acq", "zone"]).reset_index(drop=True)
obs = obs[(obs.floodplain_px > 0) & (obs.valid_px >= MIN_COVER * obs.floodplain_px)]


def fit(d, after, site_only=False):
    """Binomial GLM; returns {zone: (b, se, n_before_acq, n_after_acq)}."""
    d = d.assign(after=after.astype(float))
    X = pd.DataFrame({"logq": np.log(d.q_m3s)}, index=d.index)
    X = X.join(pd.get_dummies(d.date.dt.month, prefix="m", drop_first=True, dtype=float))
    X = X.join(pd.get_dummies(d.orbit, prefix="o", drop_first=True, dtype=float))
    zones = [z for z in ZONES if (d.zone == z).any()]
    base = "control" if not site_only else zones[0]
    if not site_only:
        X["after"] = d.after
    for z in zones:
        if z != base:
            X[f"zone_{z}"] = (d.zone == z).astype(float)
        X[f"after_{z}"] = d.after * (d.zone == z)
    X = sm.add_constant(X.loc[:, X.std() > 0], has_constant="add")
    y = np.column_stack([d.flooded_px, d.valid_px - d.flooded_px])
    groups = pd.factorize(d.date)[0]
    r = sm.GLM(y, X, family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": groups})
    out = {}
    for z in zones:
        k = f"after_{z}"
        if k not in r.params:
            continue
        s = d[d.zone == z]
        out[z] = (r.params[k], r.bse[k], s[s.after == 0].acq.nunique(), s[s.after == 1].acq.nunique())
    return out


rows = []
for sid in sorted(obs.site_id.unique()):
    y0 = int(sites.at[sid, "year"])
    d = obs[obs.site_id == sid].copy()
    site_only = not (d.zone == "control").any()
    for kind in ("real", "placebo"):
        if kind == "real":
            dd = d[d.date.dt.year != y0]
            after = dd.date.dt.year > y0
        else:
            dd = d[d.date.dt.year < y0]
            after = dd.date.dt.year >= y0 - 2
        # Estimability (amendment 2026-11-26): the odds ratio has no finite estimate unless a zone, and the
        # controls, show at least one flooded pixel both before and after. Such zones are left out of the fit.
        fpass = dd.assign(a=after.values, hit=dd.flooded_px > 0).groupby(["zone", "a"]).hit.sum()
        npass = lambda z, a: int(fpass.get((z, a), 0))
        ok = {z for z in dd.zone.unique() if npass(z, False) > 0 and npass(z, True) > 0}
        name = sites.at[sid, "site_town"]
        model = "site-only before/after" if site_only else "vs controls"
        skipped = [z for z in ZONES if (dd.zone == z).any() and (z not in ok or (not site_only and "control" not in ok))]
        for z in skipped:
            rows.append({"site_id": sid, "site": name, "kind": kind, "zone": z, "model": model,
                         "flood_passes_before": npass(z, False), "flood_passes_after": npass(z, True),
                         "note": "not estimable: no flood detected in one period" +
                                 ("" if site_only or "control" in ok else " (controls)")})
        keep = dd.zone.isin(ok) & (dd.zone.isin(set(ZONES) - set(skipped)) | (dd.zone == "control"))
        if not (dd[keep].zone.isin(ZONES)).any():
            continue
        try:
            res = fit(dd[keep], after[keep], site_only)
        except Exception as e:
            rows.append({"site_id": sid, "site": name, "kind": kind, "note": f"fit failed: {e}"})
            continue
        for z, (b, se, nb, na) in res.items():
            rec = {"site_id": sid, "site": name, "kind": kind, "zone": z, "model": model,
                   "n_before": nb, "n_after": na, "flood_passes_before": npass(z, False), "flood_passes_after": npass(z, True),
                   "b": b, "se": se}
            if nb < MIN_ACQ or na < MIN_ACQ:
                rec.update(b=np.nan, se=np.nan, note="too few acquisitions")
            else:
                rec.update(effect=round(np.exp(b), 2), lo95=round(np.exp(b - 2 * se), 2), hi95=round(np.exp(b + 2 * se), 2))
            rows.append(rec)

out = pd.DataFrame(rows)
pooled = []
for kind in ("real", "placebo"):
    for z in ZONES + ["all zones"]:
        q = out[(out.kind == kind) & out.site_id.isin(PRIMARY) & (out.model == "vs controls") & out.b.notna()]
        q = q if z == "all zones" else q[q.zone == z]
        if q.empty:
            continue
        w = 1 / q.se ** 2
        m, s = (w * q.b).sum() / w.sum(), 1 / np.sqrt(w.sum())
        # "all zones" treats zones of one site as independent: indicative only
        verdict = "reduced" if np.exp(m + 2 * s) < 1 else ("worse" if np.exp(m - 2 * s) > 1 else "no detectable change")
        pooled.append({"site_id": "POOLED", "site": f"primary ({', '.join(sorted(set(q.site)))})", "kind": kind, "zone": z,
                       "model": "vs controls", "effect": round(np.exp(m), 2), "lo95": round(np.exp(m - 2 * s), 2),
                       "hi95": round(np.exp(m + 2 * s), 2), "note": verdict})
out = pd.concat([out, pd.DataFrame(pooled)], ignore_index=True)
pl = out[(out.kind == "placebo") & (out.site_id != "POOLED") & out.b.notna()]
if len(pl) > 1:
    sd = pl.b.std()
    print(f"Placebo spread: SD of log-effects {sd:.2f} -> changes smaller than about x{np.exp(2 * sd):.2f} "
          f"(or ÷{np.exp(2 * sd):.2f}) are within placebo noise")
out.to_csv(f"{D}/effects_{MODE}.csv", index=False)
cols = ["site", "kind", "zone", "model", "n_before", "n_after", "flood_passes_before", "flood_passes_after", "effect", "lo95", "hi95", "note"]
for kind in ("placebo", "real"):
    print(f"\n== {kind} ==")
    print(out[out.kind == kind][cols].to_string(index=False))
