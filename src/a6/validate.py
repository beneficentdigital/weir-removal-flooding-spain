"""Amendment 3 to Addendum 6 (frozen 2026-12-07): validation checks V2-V5. Laptop only, no Earth Engine.
V1 (flood maps vs GFM's DLR and LIST layers) needs per-pixel exports and is not here.

Implementation decisions are fixed in the plan (Amendment 3, "Implementation decisions").
Outputs in data/processed/a6/validation/:
  v2_dryday.csv, v4_events.csv, v3_single.csv, v3_pooled.csv, v3_summary.csv, v5_loo.csv, summary.txt
Usage: python3 src/a6/validate.py [n_replicates]
"""
import os
import sys

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from a6.analyse import MIN_AFTER_CAL, MIN_BEFORE_CAL, MIN_EVENTS, MIN_ZONE_PX, OUT, bacip, calib, events_pot, shares  # noqa: E402
from stats.meta import rma  # noqa: E402

EST = os.environ.get("A6_ESTIMATOR", "bacip")  # "calib" = Amendment 4
VOUT = f"{OUT}/validation" + ("" if EST == "bacip" else f"_{EST}")
SEED = 20261207
V2_PP = 0.5
V3_MAX_REJECT = 0.08
POWER_DELTAS = (0.0, 1.0, 3.0)


def load():
    S = pd.read_csv(f"{OUT}/sites.csv", dtype={"code": str})
    E = pd.read_csv(f"{OUT}/site_effects.csv", dtype={"code": str, "cluster": str})
    S = S[S.code.isin(E.code.unique())].reset_index(drop=True)
    data = {}
    for s in S.itertuples():
        raw = pd.read_csv(f"{OUT}/passes/{s.code}.csv")
        w = shares(raw)
        px = raw.groupby("zone").n_elig.max().to_dict()
        km2 = np.nanmean([s.C1_catchment_km2, s.C2_catchment_km2])
        ev, info = events_pot(w, km2)
        data[s.code] = {"s": s, "w": w, "px": px, "ev": ev, "info": info}
    kept = E.drop_duplicates("code").set_index("code").kept.to_dict()
    return S, E, data, kept


# ---------------- V2: dry-day stability -----------------------------------------------------------------
def v2(data):
    rows = []
    for code, d in data.items():
        w, year, u = d["w"].copy(), int(d["s"].year), d["info"]["threshold_pct"]
        dry = w[(w.ctrl <= w.ctrl.median()) & ~(w[["C1", "C2"]] >= u).any(axis=1)]
        dry = dry[dry.date.dt.year != year]
        aft = dry.date.dt.year > year
        ch = {}
        for z in ("Z1", "Z2", "C1", "C2"):
            b, a = dry.loc[~aft, z].dropna(), dry.loc[aft, z].dropna()
            ch[z] = a.mean() - b.mean() if len(a) and len(b) else np.nan
        cc = [abs(ch[c]) for c in ("C1", "C2") if ch[c] == ch[c]]
        for z in ("Z1", "Z2"):
            flag = bool(ch[z] == ch[z] and cc and abs(ch[z]) > V2_PP and all(abs(ch[z]) > c for c in cc))
            rows.append({"code": code, "zone": z, "n_dry_passes": len(dry), "change_zone_pp": ch[z],
                         "change_C1_pp": ch["C1"], "change_C2_pp": ch["C2"], "flagged": flag})
    return pd.DataFrame(rows)


# ---------------- V4: are the events floods? ------------------------------------------------------------
def v4(data):
    rows = []
    for code, d in data.items():
        w = d["w"]
        summer = w[w.date.dt.month.isin([6, 7, 8])].ctrl.dropna()
        p99 = summer.quantile(0.99) if len(summer) else np.nan
        u = d["info"]["threshold_pct"]
        rows.append({"code": code, "threshold_pct": u, "summer_p99_pct": p99, "n_summer_passes": len(summer),
                     "passes": bool(u > p99)})
    return pd.DataFrame(rows)


# ---------------- V3: placebo false-positive rate and power ----------------------------------------------
def single_ci(r):
    # zero-variance rule as analyse.py; 1e-9 tolerance because adding a power shift to an all-zero zone turns an
    # exact 0 into ~1e-15 rounding noise (found 2026-12-07 in the smoke test, before the full run)
    if r.get("status") != "ok" or not r.get("se", 0) > 1e-9:
        return None
    if r["method"] == "calibration":
        return r["effect"], r["se"], r["lo"], r["hi"]
    if r["method"] == "welch":
        return r["effect"], r["se"], r["welch_lo"], r["welch_hi"]
    q = stats.t(r["n_before"] + r["n_after"] - 4).ppf(0.975)
    return r["effect"], r["se"], r["effect"] - q * r["se"], r["effect"] + q * r["se"]


def fake_years(ev):
    y = ev.date.dt.year
    nb, na = (MIN_EVENTS, MIN_EVENTS) if EST == "bacip" else (MIN_BEFORE_CAL, MIN_AFTER_CAL)
    return [Y for Y in range(2016, 2025) if (y < Y).sum() >= nb and (y > Y).sum() >= na]


def placebo_units(data):
    """Each unit: events table with columns date, ctrl, <zone>; the fake zone name; site code; design."""
    units = []
    for code, d in data.items():
        s, w = d["s"], d["w"]
        # design (a): one control as the fake impact zone, the other as the only control
        if s.C1_hyriv == s.C1_hyriv and s.C2_hyriv == s.C2_hyriv:
            for fake, other, km2 in (("C1", "C2", s.C2_catchment_km2), ("C2", "C1", s.C1_catchment_km2)):
                if not d["px"].get(fake, 0) >= MIN_ZONE_PX:
                    continue
                ww = w[["date", "orbit", fake, other]].rename(columns={other: "ctrl"}).assign(ctrl_max=lambda x: x.ctrl)
                ev, _ = events_pot(ww, km2)
                units.append({"code": code, "design": "a", "zone": fake, "ev": ev[["date", "ctrl", fake]]})
        # design (b): real impact zones, real events before the removal year only
        pre = d["ev"][d["ev"].date.dt.year < int(s.year)]
        for z in ("Z1", "Z2"):
            if d["px"].get(z, 0) >= MIN_ZONE_PX:
                units.append({"code": code, "design": "b", "zone": z, "ev": pre[["date", "ctrl", z]]})
    for u in units:
        u["years"] = fake_years(u["ev"].dropna())
    return units


def run_unit(u, Y, delta):
    ev = u["ev"].copy()
    if delta:
        ev.loc[ev.date.dt.year > Y, u["zone"]] += delta
    return single_ci((calib if EST == "calib" else bacip)(ev, u["zone"], Y))


def v3(data, kept, n_rep):
    rng = np.random.default_rng(SEED)
    units = placebo_units(data)
    single, pooled = [], []
    for rep in range(n_rep):
        draw = {i: int(rng.choice(u["years"])) for i, u in enumerate(units) if u["years"]}
        pick_a = {code: rng.choice(["C1", "C2"]) for code in data}
        for delta in POWER_DELTAS:
            res = {}
            for i, Y in draw.items():
                u = units[i]
                ci = run_unit(u, Y, delta)
                if ci is None:
                    continue
                res[i] = ci
                single.append({"rep": rep, "delta": delta, "code": u["code"], "design": u["design"],
                               "zone": u["zone"], "fake_year": Y, "effect": ci[0], "se": ci[1], "lo": ci[2],
                               "hi": ci[3], "reject": bool(ci[2] > 0 or ci[3] < 0)})
            for design, zones in (("a", ["fake"]), ("b", ["Z1", "Z2"])):
                for zone in zones:
                    sel = [ci for i, ci in res.items() if units[i]["design"] == design and kept.get(units[i]["code"], True)
                           and (units[i]["zone"] == pick_a[units[i]["code"]] if design == "a" else units[i]["zone"] == zone)]
                    if len(sel) < 3:
                        continue
                    y, se = np.array([c[0] for c in sel]), np.array([c[1] for c in sel])
                    m = rma(y, se ** 2)
                    lo, hi = m["ci_lb"][0], m["ci_ub"][0]
                    pooled.append({"rep": rep, "delta": delta, "design": design, "zone": zone, "k": len(sel),
                                   "mu": m["b"][0], "lo": lo, "hi": hi, "reject": bool(lo > 0 or hi < 0)})
        if rep % 20 == 0:
            print(f"V3 replicate {rep}/{n_rep}", flush=True)
    return pd.DataFrame(single), pd.DataFrame(pooled), units


def binom_hi(n, p=0.05):
    return stats.binom.ppf(0.975, n, p) / n if n else np.nan


# ---------------- V5: leave-one-out decision stability -------------------------------------------------
def decision(lo, hi):
    return "more" if lo > 0 else "less" if hi < 0 else "no detectable change"


def v5(E, v2t, v4t):
    flagged = set(zip(v2t.code[v2t.flagged], v2t.zone[v2t.flagged]))
    nofl = set(v4t.code[~v4t.passes])
    rows, out = [], []
    for z in ("Z1", "Z2"):
        k = E[(E.zone == z) & (E.status == "ok") & ~E.code.isin(nofl)]
        k = k[[(c, z) not in flagged for c in k.code]].reset_index(drop=True)
        if len(k) < 3:
            out.append(f"V5 {z}: only {len(k)} sites left after V2/V4 exclusions; not poolable")
            continue
        m = rma(k.effect, k.se ** 2)
        full = decision(m["ci_lb"][0], m["ci_ub"][0])
        diff = []
        for i in range(len(k)):
            mi = rma(np.delete(k.effect.values, i), np.delete(k.se.values ** 2, i))
            di = decision(mi["ci_lb"][0], mi["ci_ub"][0])
            rows.append({"zone": z, "left_out": k.code[i], "decision": di, "same_as_full": di == full})
            if di != full:
                diff.append(k.code[i])
        out.append(f"V5 {z}: k={len(k)}; {'PASS' if not diff else 'FAIL: decision depends on site(s) ' + ', '.join(diff)}")
    return pd.DataFrame(rows), out


def main(n_rep):
    os.makedirs(VOUT, exist_ok=True)
    S, E, data, kept = load()
    lines = [f"Amendment 3 validation, {len(data)} sites, {n_rep} placebo replicates, seed {SEED}", ""]

    t2 = v2(data); t2.to_csv(f"{VOUT}/v2_dryday.csv", index=False)
    lines.append(f"V2 dry-day stability: {int(t2.flagged.sum())} of {len(t2)} zones flagged "
                 f"({', '.join(f'{c} {z}' for c, z in zip(t2.code[t2.flagged], t2.zone[t2.flagged])) or 'none'})")

    t4 = v4(data); t4.to_csv(f"{VOUT}/v4_events.csv", index=False)
    lines.append(f"V4 events are floods: {int(t4.passes.sum())} of {len(t4)} sites pass; fail "
                 f"(no detectable floods): {', '.join(t4.code[~t4.passes]) or 'none'}")

    sg, pl, units = v3(data, kept, n_rep)
    sg.to_csv(f"{VOUT}/v3_single.csv", index=False); pl.to_csv(f"{VOUT}/v3_pooled.csv", index=False)
    summ = []
    for (delta, design), g in sg.groupby(["delta", "design"]):
        summ.append({"level": "single", "delta": delta, "design": design, "zone": "all", "n": len(g),
                     "reject_rate": g.reject.mean()})
    for (delta, design, zone), g in pl.groupby(["delta", "design", "zone"]):
        summ.append({"level": "pooled", "delta": delta, "design": design, "zone": zone, "n": len(g),
                     "reject_rate": g.reject.mean()})
    sm = pd.DataFrame(summ); sm.to_csv(f"{VOUT}/v3_summary.csv", index=False)
    lines.append(f"V3 placebo units: {len(units)} ({sum(1 for u in units if u['years'])} with a valid fake year)")
    for r in sm[sm.delta == 0].itertuples():
        verdict = "PASS" if r.reject_rate <= V3_MAX_REJECT else "FAIL"
        lines.append(f"V3 false positives, {r.level} design {r.design} {r.zone}: {r.reject_rate:.1%} of {r.n} "
                     f"(mark <= {V3_MAX_REJECT:.0%}) {verdict}")
    for r in sm[sm.delta > 0].itertuples():
        lines.append(f"V3 power +{r.delta:g} pp, {r.level} design {r.design} {r.zone}: detected {r.reject_rate:.1%} of {r.n}")

    t5, out5 = v5(E, t2, t4); t5.to_csv(f"{VOUT}/v5_loo.csv", index=False)
    lines += out5
    txt = "\n".join(lines)
    open(f"{VOUT}/summary.txt", "w").write(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 200)
