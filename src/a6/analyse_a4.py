"""Addendum 6 analysis under Amendments 3-4 (frozen 2026-12-07).
Per site and zone: calibration-regression effect (analyse.calib) on the POT events, log scale ln(1 + %).
Exclusions: < 50 floodplain px; < 5 events before or < 3 after; zero residual variance; V2-flagged zones;
V4-failing sites ("no detectable floods", counted, not pooled); cluster rule (taller site kept).
Single-site interval: effect ± c1·se (randomization inference, Note 1 to Amendment 4).
Pooled: rma (REML, Knapp-Hartung) on the kept effects; V5 leave-one-out decision stability.
Writes data/processed/a6/site_effects_a4.csv and prints the pooled results.
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from a6.analyse import MIN_ZONE_PX, OUT, calib, clusters, events_pot, shares  # noqa: E402
from stats.meta import rma  # noqa: E402

V = f"{OUT}/validation_calib"


def decision(lo, hi):
    return "more" if lo > 0 else "less" if hi < 0 else "no detectable change"


def main():
    S = pd.read_csv(f"{OUT}/sites.csv", dtype={"code": str})
    c1 = json.load(open(f"{V}/ri_critical.json"))["c_single"]
    v2 = pd.read_csv(f"{V}/v2_dryday.csv", dtype={"code": str})
    v4 = pd.read_csv(f"{V}/v4_events.csv", dtype={"code": str})
    flagged = set(zip(v2.code[v2.flagged], v2.zone[v2.flagged]))
    nofl = set(v4.code[~v4.passes])
    rows = []
    for s in S.itertuples():
        f = f"{OUT}/passes/{s.code}.csv"
        if not os.path.exists(f):
            continue
        raw = pd.read_csv(f)
        w = shares(raw)
        km2 = np.nanmean([s.C1_catchment_km2, s.C2_catchment_km2])
        ev, info = events_pot(w, km2)
        for z in ("Z1", "Z2"):
            px = raw.loc[raw.zone == z, "n_elig"].max()
            r = {"code": s.code, "name": s.name, "height_m": s.height_m, "year": s.year, "zone": z, "zone_px": px,
                 "threshold_pct": info["threshold_pct"], "n_flood_events": len(ev)}
            if not px >= MIN_ZONE_PX:
                r["status"] = f"excluded: < {MIN_ZONE_PX} floodplain pixels in zone"
            elif s.code in nofl:
                r["status"] = "counted, not pooled: no detectable floods (V4)"
            elif (s.code, z) in flagged:
                r["status"] = "excluded: dry-day baseline shift (V2)"
            else:
                r.update(calib(ev, z, s.year))
                if r.get("status") == "ok" and not r["se"] > 1e-9:
                    r["status"] = "excluded: zero residual variance"
                if r.get("status") == "ok":
                    r["ri_lo"], r["ri_hi"] = r["effect"] - c1 * r["se"], r["effect"] + c1 * r["se"]
                    r["ratio"] = np.exp(r["effect"])
            rows.append(r)
    R = pd.DataFrame(rows)
    C = clusters(S, set(R.code))
    R = R.merge(C, on="code", how="left")
    drop = (R.status == "ok") & ~R.kept
    R.loc[drop, "status"] = "merged: shares a control or zone with a taller site (cluster " + R.loc[drop, "cluster"] + ")"
    lines = []
    for z in ("Z1", "Z2"):
        k = R[(R.zone == z) & (R.status == "ok")].reset_index()
        if len(k) < 3:
            lines.append(f"{z}: only {len(k)} sites; no pooling")
            continue
        m = rma(k.effect, k.se ** 2)
        mu, lo, hi = m["b"][0], m["ci_lb"][0], m["ci_ub"][0]
        full = decision(lo, hi)
        loo = []
        for i in range(len(k)):
            mi = rma(np.delete(k.effect.values, i), np.delete(k.se.values ** 2, i))
            loo.append((k.code[i], mi["b"][0], decision(mi["ci_lb"][0], mi["ci_ub"][0])))
        dep = [c for c, _, d in loo if d != full]
        R.loc[k["index"], "loo_mu"] = [x[1] for x in loo]
        h = rma(k.effect, k.se ** 2, mods=k.height_m.values[:, None]) if len(k) >= 4 else None
        lines.append(f"{z}: k={len(k)} pooled log effect {mu:+.3f} [{lo:+.3f}, {hi:+.3f}] = ratio {np.exp(mu):.3f} "
                     f"[{np.exp(lo):.3f}, {np.exp(hi):.3f}]; tau2 {m['tau2']:.4f}, I2 {m['I2']:.0f}%; decision: {full}; "
                     f"V5 {'PASS' if not dep else 'FAIL (depends on ' + ', '.join(dep) + ')'}; LOO mu range "
                     f"{min(x[1] for x in loo):+.3f} to {max(x[1] for x in loo):+.3f}"
                     + (f"; height slope {h['b'][1]:+.3f}/m [{h['ci_lb'][1]:+.3f}, {h['ci_ub'][1]:+.3f}]" if h else ""))
    R.to_csv(f"{OUT}/site_effects_a4.csv", index=False)
    lines.append("status counts: " + str(R.groupby("zone").status.value_counts().to_dict()))
    open(f"{OUT}/analysis_a4.txt", "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
