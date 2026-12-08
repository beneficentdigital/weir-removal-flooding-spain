"""Flow-adjusted before/after comparison of Sentinel-1 flooded area, corrected for false alarms.

Per site: excess_pct = floodplain flagged % minus dry-land flagged % on the same image (the share of
"water" that the rule also finds where floods cannot reach). Fit log(excess_pct + 0.1) ~ log(Q) + after (0.1% ~ dry-land noise floor).
Also reports signal-to-noise (median floodplain % / median dry-land %): below ~3 the radar cannot
tell floods from noise at that site, and the result is reported as "not measurable".
Output: data/processed/before_after_results.csv
"""
import numpy as np
import pandas as pd

c = pd.read_csv("data/processed/s1_curves.csv")
f = pd.read_csv("data/processed/s1_false_alarm.csv")
c["ha"] = c[["upstream_flooded_ha", "downstream_flooded_ha"]].sum(axis=1, min_count=1)
c["elig"] = c[["upstream_eligible_ha", "downstream_eligible_ha"]].sum(axis=1, min_count=1)
c["flood_pct"] = 100 * c.ha / c.elig
m = c.merge(f[["site_id", "peak_date", "dry_flagged_pct"]], on=["site_id", "peak_date"])
m["excess_pct"] = (m.flood_pct - m.dry_flagged_pct).clip(lower=0)
m = m[m.period.isin(["before", "after"])]

EPS = 0.1  # percent of floodplain
rows = []
for s, g in m.groupby("site_town"):
    snr = g.flood_pct.median() / max(g.dry_flagged_pct.median(), 0.01)
    nb, na = (g.period == "before").sum(), (g.period == "after").sum()
    row = {"site": s, "n_before": nb, "n_after": na, "signal_to_noise": round(snr, 1)}
    if nb >= 4 and na >= 4:
        X = np.column_stack([np.ones(len(g)), np.log(g.peak_q_m3s), (g.period == "after").astype(float)])
        y = np.log(g.excess_pct.values + EPS)  # EPS ~ typical dry-land noise, so a doubling of real flooding reads as ~2x
        b = np.linalg.lstsq(X, y, rcond=None)[0]
        e = y - X @ b
        se = np.sqrt(np.diag(e @ e / (len(y) - 3) * np.linalg.inv(X.T @ X)))
        row.update({"after_multiplier": round(np.exp(b[2]), 2), "lo95": round(np.exp(b[2] - 2 * se[2]), 2),
                    "hi95": round(np.exp(b[2] + 2 * se[2]), 2)})
    if snr < 3:
        row["verdict"] = "not measurable by radar here"
    elif "lo95" not in row:
        row["verdict"] = "too few images on one side"
    elif row["lo95"] > 1:
        row["verdict"] = "more flooding after"
    elif row["hi95"] < 1:
        row["verdict"] = "less flooding after"
    else:
        row["verdict"] = "no clear change"
    rows.append(row)
out = pd.DataFrame(rows)
out.to_csv("data/processed/before_after_results.csv", index=False)
print(out.to_string(index=False))
