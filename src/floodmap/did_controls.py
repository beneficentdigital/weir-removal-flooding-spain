"""Control-reach (difference-in-differences) comparison, exactly as in analysis-plan.md.

Per site, stack site rows and control rows for the same events:
    log(excess% + 0.1) ~ log(Q) + after + site_reach + after:site_reach
excess% = flooded % of eligible land minus the dry-land false-alarm % of the same image and place.
The after:site_reach coefficient is the effect, reported as a multiplier with a +-2 SE interval.
Run for the site's whole reach (up + down), and for upstream and downstream separately.
Primary sites are pooled by inverse-variance weighting.
Output: data/processed/did_results.csv
"""
import numpy as np
import pandas as pd

EPS = 0.1
PRIMARY = ["N04", "N05", "N06", "N07", "N10"]
site = pd.read_csv("data/processed/s1_curves.csv")
fa = pd.read_csv("data/processed/s1_false_alarm.csv")
ctrl = pd.read_csv("data/processed/s1_controls.csv")
names = pd.read_csv("data/processed/picked_sites_v2.csv").set_index("site_id").site_town
site = site.merge(fa[["site_id", "peak_date", "dry_flagged_pct"]], on=["site_id", "peak_date"])
site = site[site.period.isin(["before", "after"])]
ctrl = ctrl[ctrl.period.isin(["before", "after"]) & (ctrl.eligible_ha > 0)]


def site_rows(g, side):
    if side == "both":
        fl = g.upstream_flooded_ha.fillna(0) + g.downstream_flooded_ha.fillna(0)
        el = g.upstream_eligible_ha.fillna(0) + g.downstream_eligible_ha.fillna(0)
    else:
        fl, el = g[f"{side}_flooded_ha"], g[f"{side}_eligible_ha"]
    d = pd.DataFrame({"peak_date": g.peak_date, "q": g.peak_q_m3s, "after": (g.period == "after").astype(float),
                      "pct": 100 * fl / el, "fa": g.dry_flagged_pct, "is_site": 1.0})
    return d[el.values > 0]


rows = []
for sid in sorted(site.site_id.unique()):
    c = ctrl[ctrl.site_id == sid]
    if c.empty:
        rows.append({"site_id": sid, "site": names[sid], "side": "both", "note": "no control reach"})
        continue
    cr = pd.DataFrame({"peak_date": c.peak_date, "q": c.peak_q_m3s, "after": (c.period == "after").astype(float),
                       "pct": 100 * c.flooded_ha / c.eligible_ha, "fa": c.dry_flagged_pct, "is_site": 0.0})
    for side in ("both", "upstream", "downstream"):
        s = site_rows(site[site.site_id == sid], side)
        d = pd.concat([s, cr]).dropna()
        d = d[d.peak_date.isin(s.peak_date)]  # only events observed at the site
        nb = int(((d.is_site == 1) & (d.after == 0)).sum())
        na = int(((d.is_site == 1) & (d.after == 1)).sum())
        if nb < 4 or na < 4:
            rows.append({"site_id": sid, "site": names[sid], "side": side, "n_before": nb, "n_after": na, "note": "too few events"})
            continue
        y = np.log((d.pct - d.fa).clip(lower=0) + EPS)
        X = np.column_stack([np.ones(len(d)), np.log(d.q), d.after, d.is_site, d.after * d.is_site])
        b = np.linalg.lstsq(X, y, rcond=None)[0]
        e = y - X @ b
        se = np.sqrt(np.diag(e @ e / (len(y) - X.shape[1]) * np.linalg.pinv(X.T @ X)))
        rows.append({"site_id": sid, "site": names[sid], "side": side, "n_before": nb, "n_after": na,
                     "effect": round(np.exp(b[4]), 2), "lo95": round(np.exp(b[4] - 2 * se[4]), 2),
                     "hi95": round(np.exp(b[4] + 2 * se[4]), 2), "b": b[4], "se": se[4],
                     "control_change": round(np.exp(b[2]), 2)})

out = pd.DataFrame(rows)
pooled = []
for side in ("both", "upstream", "downstream"):
    q = out[(out.side == side) & out.site_id.isin(PRIMARY) & out.b.notna()]
    if q.empty:
        continue
    w = 1 / q.se ** 2
    m, s = (w * q.b).sum() / w.sum(), 1 / np.sqrt(w.sum())
    verdict = "reduced" if np.exp(m + 2 * s) < 1 else ("worse" if np.exp(m - 2 * s) > 1 else "no detectable change")
    pooled.append({"site_id": "POOLED", "site": f"primary sites ({', '.join(q.site)})", "side": side,
                   "effect": round(np.exp(m), 2), "lo95": round(np.exp(m - 2 * s), 2), "hi95": round(np.exp(m + 2 * s), 2),
                   "note": verdict})
out = pd.concat([out, pd.DataFrame(pooled)], ignore_index=True)
out.drop(columns=["b", "se"]).to_csv("data/processed/did_results.csv", index=False)
print(out.drop(columns=["b", "se"]).to_string(index=False))
