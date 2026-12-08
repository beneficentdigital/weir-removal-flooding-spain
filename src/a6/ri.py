"""Note 1 to Amendment 4 (frozen 2026-12-07): randomization-inference critical values from placebo t-statistics,
with an out-of-sample re-test. Reads data/processed/a6/validation_calib/v3_*.csv (made by
A6_ESTIMATOR=calib python3 src/a6/validate.py 200). Writes ri_critical.json and ri_retest.csv there."""
import json

import numpy as np
import pandas as pd
from scipy import stats

D = "data/processed/a6/validation_calib"
SEED, MARK = 20261208, 0.08


def pooled_se(p):
    return (p.hi - p.lo) / (2 * stats.t(p.k - 1).ppf(0.975))


def main():
    s = pd.read_csv(f"{D}/v3_single.csv", dtype={"code": str})
    p = pd.read_csv(f"{D}/v3_pooled.csv")
    s["t"] = s.effect / s.se
    p["se"] = pooled_se(p)
    p["t"] = p.mu / p.se
    rows = []
    # single site, design a, split by site
    a0 = s[(s.design == "a") & (s.delta == 0)]
    codes = np.array(sorted(a0.code.unique()))
    rng = np.random.default_rng(SEED)
    half = set(rng.choice(codes, len(codes) // 2, replace=False))
    for name, fit, test in (("half1->half2", a0.code.isin(half), ~a0.code.isin(half)),
                            ("half2->half1", ~a0.code.isin(half), a0.code.isin(half))):
        c = np.quantile(a0[fit].t.abs(), 0.95)
        rej = (a0[test].t.abs() > c).mean()
        rows.append({"level": "single", "test": name, "c": c, "n_test": int(test.sum()), "reject": rej})
    c1 = float(np.quantile(a0.t.abs(), 0.95))
    b0 = s[(s.design == "b") & (s.delta == 0)]
    rows.append({"level": "single", "test": "all a -> design b", "c": c1, "n_test": len(b0), "reject": (b0.t.abs() > c1).mean()})
    # pooled, design a, split by replicate
    pa = p[(p.design == "a") & (p.delta == 0)]
    for name, fit, test in (("reps0-99->100-199", pa.rep < 100, pa.rep >= 100), ("reps100-199->0-99", pa.rep >= 100, pa.rep < 100)):
        c = np.quantile(pa[fit].t.abs(), 0.95)
        rows.append({"level": "pooled", "test": name, "c": c, "n_test": int(test.sum()), "reject": (pa[test].t.abs() > c).mean()})
    cp = float(np.quantile(pa.t.abs(), 0.95))
    for z in ("Z1", "Z2"):
        pb = p[(p.design == "b") & (p.delta == 0) & (p.zone == z)]
        rows.append({"level": "pooled", "test": f"all a -> design b {z}", "c": cp, "n_test": len(pb), "reject": (pb.t.abs() > cp).mean()})
    # power with the RI critical values
    for d in sorted(s.delta.unique()):
        if d == 0:
            continue
        for design in ("a", "b"):
            g = s[(s.design == design) & (s.delta == d)]
            rows.append({"level": "single", "test": f"power +{d:g} pp design {design}", "c": c1, "n_test": len(g), "reject": (g.t.abs() > c1).mean()})
            for z in (["fake"] if design == "a" else ["Z1", "Z2"]):
                g = p[(p.design == design) & (p.delta == d) & (p.zone == z)]
                rows.append({"level": "pooled", "test": f"power +{d:g} pp design {design} {z}", "c": cp, "n_test": len(g), "reject": (g.t.abs() > cp).mean()})
    R = pd.DataFrame(rows)
    R["pass"] = np.where(R.test.str.startswith("power"), "", np.where(R.reject <= MARK, "PASS", "FAIL"))
    R.to_csv(f"{D}/ri_retest.csv", index=False)
    json.dump({"c_single": c1, "c_pooled": cp, "seed": SEED}, open(f"{D}/ri_critical.json", "w"), indent=1)
    print(f"c_single = {c1:.2f} (analytic ~2.0-4.3 by df), c_pooled = {cp:.2f}")
    print(R.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
