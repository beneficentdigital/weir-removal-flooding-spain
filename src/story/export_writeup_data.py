"""Export the data behind the write-up's figures as plain CSVs (exports/writeup_figures/), with a README of columns.

1. hydraulics_level_vs_flow.csv   water level near the weir against flow, with and without the weir (central settings)
2. hydraulics_long_profile.csv    water surface along the river at every modelled flow, with and without the weir
3. v1_map_check_by_site.csv       V1: our flood map vs GFM DLR / LIST / TU Wien per site
4. placebo_false_alarms.csv       V3 placebo false-positive rates and power, old method vs Amendment 4 method
5. placebo_ri_retest.csv          randomization-inference re-test (out of sample)
6. gauge_flow_ratios_by_year.csv  yearly flow ratio of each candidate gauge to its neighbour, by flow class
7. gauge_stage_at_fixed_flow.csv  yearly water level at fixed flows at the two candidate gauges
Usage: python3 src/story/export_writeup_data.py
"""
import os

import numpy as np
import pandas as pd

OUT = "exports/writeup_figures"
H = "data/processed/hydraulics"
SITES = {"N05": "Badajoz (Guadiana)", "N06": "Villagonzalo (Guadiana)", "N10": "Ribadesella (Sella)"}
CENTRAL = "C1.575_n0.04_0.045_V"  # weir coefficient 1.575, Manning n 0.040 channel / 0.045 floodplain, Villemonte submergence
NONE = "none_n0.04_0.045"


def hydraulics():
    lv, lp = [], []
    for sid, name in SITES.items():
        r = np.load(f"{H}/run_{sid}.npz")
        pos, flows, zb = r["pos"], r["flows"], r["zb"]
        up = np.where(pos < 0)[0]
        k0 = up[np.argmax(pos[up])]                      # first section upstream of the weir
        k500 = int(np.argmin(np.abs(pos + 500)))
        k1000 = int(np.argmin(np.abs(pos + 1000)))
        cases = [("no weir", 0.0, NONE)] + [(f"weir {p} m", p, f"P{p}_{CENTRAL}") for p in (0.5, 1.0, 1.5, 2.0, 2.5)]
        base = r[NONE]
        for label, p, key in cases:
            ws = r[key]
            for i, q in enumerate(flows):
                lv.append({"site": name, "site_id": sid, "case": label, "weir_height_m": p, "flow_m3s": round(float(q), 2),
                           "level_at_weir_m": round(float(ws[i, k0]), 3), "level_500m_up_m": round(float(ws[i, k500]), 3),
                           "level_1km_up_m": round(float(ws[i, k1000]), 3),
                           "rise_at_weir_m": round(float(ws[i, k0] - base[i, k0]), 3),
                           "rise_500m_up_m": round(float(ws[i, k500] - base[i, k500]), 3),
                           "rise_1km_up_m": round(float(ws[i, k1000] - base[i, k1000]), 3)})
                if p in (0.0, 0.5, 1.0):
                    for j in range(len(pos)):
                        lp.append({"site": name, "site_id": sid, "case": label, "weir_height_m": p,
                                   "flow_m3s": round(float(q), 2), "chainage_m": float(pos[j]),
                                   "bed_m": round(float(zb[j]), 3), "water_level_m": round(float(ws[i, j]), 3)})
    pd.DataFrame(lv).to_csv(f"{OUT}/hydraulics_level_vs_flow.csv", index=False)
    pd.DataFrame(lp).to_csv(f"{OUT}/hydraulics_long_profile.csv", index=False)


def v1():
    s = pd.read_csv("data/processed/a6/v1/summary.csv", dtype={"code": str})
    sel = pd.read_csv("data/processed/a6/v1/selection.csv", dtype={"code": str})[["code", "date", "orbit", "ctrl_share"]]
    s = s.merge(sel, on="code")
    s = s.rename(columns={"code": "site", "date": "pass_date", "orbit": "s1_orbit", "ctrl_share": "control_flooded_pct_ours",
                          "valid_px": "floodplain_px_judged", "ours_flood_px": "ours_flooded_px",
                          "dlr_flood_px": "dlr_flooded_px", "list_flood_px": "list_flooded_px",
                          "ours_pct": "ours_flooded_pct", "csi_vs_dlr": "csi_ours_vs_dlr", "csi_vs_list": "csi_ours_vs_list",
                          "csi_dlr_vs_list": "csi_dlr_vs_list", "csi_vs_tuw": "csi_ours_vs_gfm_tuw"})
    s["dlr_flooded_pct"] = (100 * s.dlr_flooded_px / s.floodplain_px_judged).round(2)
    s["list_flooded_pct"] = (100 * s.list_flooded_px / s.floodplain_px_judged).round(2)
    s["no_flood_in_reference"] = (s.dlr_flooded_px < 50) & (s.list_flooded_px < 50)
    s.round(3).to_csv(f"{OUT}/v1_map_check_by_site.csv", index=False)


def placebo():
    a = pd.read_csv("data/processed/a6/validation/v3_summary.csv").assign(method="old (BACIP Welch/regression switch)")
    b = pd.read_csv("data/processed/a6/validation_calib/v3_summary.csv").assign(method="Amendment 4 (calibration regression), analytic intervals")
    d = pd.concat([a, b])
    d["design"] = d.design.map({"a": "a: one control river as fake impact zone", "b": "b: real zones, pre-removal years only"})
    d = d.rename(columns={"delta": "added_effect_pp", "n": "n_draws", "reject_rate": "share_flagged"})
    d["what"] = np.where(d.added_effect_pp == 0, "false-alarm rate", "power (detection rate)")
    d[["method", "level", "design", "zone", "what", "added_effect_pp", "n_draws", "share_flagged"]].round(4).to_csv(
        f"{OUT}/placebo_false_alarms.csv", index=False)
    pd.read_csv("data/processed/a6/validation_calib/ri_retest.csv").round(4).to_csv(f"{OUT}/placebo_ri_retest.csv", index=False)


def gauges():
    a = pd.read_csv("data/raw/roea/DUERO/afliq.csv", sep=";", usecols=["indroea", "fecha", "altura", "caudal"])
    a["date"] = pd.to_datetime(a.fecha, format="%d/%m/%Y")
    Q = a.pivot_table(index="date", columns="indroea", values="caudal")
    rows = []
    for t, n, rem, lo, hi, pair in ((2103, 2102, 2010, 1999, 2021, "Cistierna (Esla) vs Riano reservoir outlet"),
                                    (2098, 2115, 2011, 2004, 2021, "Villamanin (Bernesga) vs Leon")):
        d = Q[[t, n]].dropna()
        d = d[(d[t] > 0) & (d[n] > 0) & (d.index.year >= lo) & (d.index.year <= hi)].copy()
        d["wy"] = d.index.year + (d.index.month >= 10)
        d["lr"] = np.log(d[t] / d[n])
        q1, q2 = d[n].quantile([1 / 3, 2 / 3]).values
        d["cls"] = np.where(d[n] < q1, "low", np.where(d[n] < q2, "medium", "high"))
        for (wy, c), g in d.groupby(["wy", "cls"]):
            rows.append({"pair": pair, "gauge": t, "neighbour": n, "removal_year": rem, "water_year": int(wy),
                         "flow_class": c, "ratio_median": round(float(np.exp(g.lr.median())), 3), "n_days": len(g),
                         "period": "removal year" if wy == rem else ("before" if wy < rem else "after")})
    pd.DataFrame(rows).to_csv(f"{OUT}/gauge_flow_ratios_by_year.csv", index=False)
    st = []
    for g0, rem, name in ((2103, 2010, "Cistierna (Esla)"), (2098, 2011, "Villamanin (Bernesga)")):
        d = a[a.indroea == g0].dropna(subset=["altura", "caudal"]).copy()
        d = d[(d.date.dt.year >= rem - 12) & (d.date.dt.year <= rem + 12)]
        d["wy"] = d.date.dt.year + (d.date.dt.month >= 10)
        qs = d.caudal.quantile([0.2, 0.5, 0.9, 0.99]).values
        for wy, gg in d.groupby("wy"):
            for lab, q in zip(["Q20", "Q50", "Q90", "Q99"], qs):
                m = gg[(gg.caudal >= q * 0.85) & (gg.caudal <= q * 1.15)]
                st.append({"gauge": name, "indroea": g0, "removal_year": rem, "water_year": int(wy), "flow_level": lab,
                           "flow_m3s": round(float(q), 2), "stage_median_m": round(float(m.altura.median()), 3) if len(m) >= 3 else None,
                           "n_days": len(m)})
    pd.DataFrame(st).to_csv(f"{OUT}/gauge_stage_at_fixed_flow.csv", index=False)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    hydraulics()
    v1()
    placebo()
    gauges()
    print("written:", sorted(os.listdir(OUT)))
