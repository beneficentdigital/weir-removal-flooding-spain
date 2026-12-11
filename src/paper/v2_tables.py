"""LaTeX tables for the V2 paper, written straight from exports/paper_v2 (no hand-copied numbers).

paper/tab_rise.tex         Table 1: water added at the weir (HEC-RAS energy) at lowest / 2 / 10 / 100-yr / largest flow
paper/tab_sensitivity.tex  Table 2: central and range over 19 settings (v2 solver), 2-yr flood and largest flow
paper/tab_storage.tex      Table 3: extra water held, m3 and minutes of flow (HEC-RAS energy)
paper/tab_check_h.tex      Table A: agreement with HEC-RAS (check H), per site
Usage: .venv-model/bin/python src/paper/v2_tables.py <hecras_results_dir>
"""
import sys

import numpy as np
import pandas as pd

D, P_OUT = "exports/paper_v2", "paper"
PS = (0.5, 1.0, 1.5, 2.0, 2.5)
SITES = [("Villagonzalo", "Villagonzalo (Guadiana)", {"2-year flood": 258.2, "10-year flow": 568.4,
                                                       "100-year flow": 1098.8}),
         ("Ribadesella", "Ribadesella (Sella)", {"2-year flood": 161.4, "10-year flow": 228.7, "100-year flow": 268.1})]


def num(v, d=2):
    s = f"{v:.{d}f}"
    return s.replace("-", "$-$") if not s.startswith("-0.00") else f"{0:.{d}f}"


def q_txt(q):
    return f"{q:,.0f}"


f = pd.read_csv(f"{D}/rise_by_flow.csv")
rows = []
for site, label, floods in SITES:
    g = f[f.site == site]
    Q = np.array(sorted(g.Q.unique()))
    lines = [("lowest modelled", Q.min())] + [(k, v) for k, v in floods.items()] + [("largest modelled", Q.max())]
    for i, (lab, q) in enumerate(lines):
        vals = []
        for P in PS:
            e = g[g.P == P].sort_values("Q")
            vals.append(float(np.interp(np.log(q), np.log(e.Q), e.rise_hecras_energy)))
        first = label if i == 0 else ""
        rows.append(f"{first} & {lab}, {q_txt(q)} & " + " & ".join(num(v) for v in vals) + r"\\")
    rows.append(r"\addlinespace")
open(f"{P_OUT}/tab_rise.tex", "w").write("\n".join([
    r"\begin{tabular}{llrrrrr}", r"\toprule",
    r" & & \multicolumn{5}{c}{Weir height}\\ \cmidrule(l){3-7}",
    r"Site & Flow (m$^3$\,s$^{-1}$) & 0.5\,m & 1.0\,m & 1.5\,m & 2.0\,m & 2.5\,m\\", r"\midrule",
    *rows[:-1], r"\bottomrule", r"\end{tabular}", ""]))

s = pd.read_csv(f"{D}/sensitivity.csv")
rows = []
for site, label, _ in SITES:
    for j, P in enumerate(PS):
        a = s[(s.site == site) & (s.P == P) & (s.flow == "2-year flood")].iloc[0]
        b = s[(s.site == site) & (s.P == P) & (s.flow == "largest modelled")].iloc[0]
        rows.append(f"{label if j == 0 else ''} & {P:.1f}\\,m & {num(a.central)} ({num(a.lo)} to {num(a.hi)}) & "
                    f"{num(b.central)} ({num(b.lo)} to {num(b.hi)})\\\\")
    rows.append(r"\addlinespace")
open(f"{P_OUT}/tab_sensitivity.tex", "w").write("\n".join([
    r"\begin{tabular}{llll}", r"\toprule", r"Site & Weir height & 2-year flood & Largest modelled flow\\",
    r"\midrule", *rows[:-1], r"\bottomrule", r"\end{tabular}", ""]))

st = pd.read_csv(f"{D}/storage.csv")
rows = []
for site, label, floods in SITES:
    for lab in ("2-year", "10-year", "100-year"):
        for P in (1.0, 2.5):
            r = st[(st.site == site) & (st.P == P) & (st.flood == lab)].iloc[0]
            rows.append(f"{site} & {lab} & {q_txt(r.Q)} & {P:.1f}\\,m & {r.extra_volume_m3:,.0f} & {r.minutes:.1f}\\\\")
open(f"{P_OUT}/tab_storage.tex", "w").write("\n".join([
    r"\begin{tabular}{llrrrr}", r"\toprule",
    r"Site & Flood & Flow (m$^3$\,s$^{-1}$) & Weir height & Extra volume (m$^3$) & Minutes of flow\\", r"\midrule",
    *rows, r"\bottomrule", r"\end{tabular}", ""]))

if len(sys.argv) > 1:
    h = pd.read_csv(f"{sys.argv[1]}/H_summary.csv")
    det = pd.read_csv(f"{sys.argv[1]}/H_detail_at_weir.csv")
    det["ok"] = (det.dh_ours - det.dh_ras).abs() <= det.tol
    rows = []
    for sid, name in (("N05", "Badajoz (test site)"), ("N06", "Villagonzalo"), ("N10", "Ribadesella")):
        hh = h[h.project.str.startswith(sid)]
        dd = det[det.project.str.startswith(sid)]
        e, dflt = dd[dd.setting == "energy"], dd[dd.setting == "default"]
        rows.append(f"{name} & {hh.noweir_within_10cm.mean() * 100:.1f}\\% & {e.ok.mean() * 100:.1f}\\% & "
                    f"{dflt.ok.mean() * 100:.1f}\\% & {(dflt.dh_ras < 0).mean() * 100:.0f}\\%\\\\")
    d2 = det[det.project != "synthetic"]
    e, dflt = d2[d2.setting == "energy"], d2[d2.setting == "default"]
    hh = h[h.project != "synthetic"]
    rows.append(r"\midrule")
    rows.append(f"All & {hh.noweir_within_10cm.mean() * 100:.1f}\\% & {e.ok.mean() * 100:.1f}\\% & "
                f"{dflt.ok.mean() * 100:.1f}\\% & {(dflt.dh_ras < 0).mean() * 100:.0f}\\%\\\\")
    open(f"{P_OUT}/tab_check_h.tex", "w").write("\n".join([
        r"\begin{tabular}{lrrrr}", r"\toprule",
        r" & No weir: & \multicolumn{2}{c}{Weir effect within 0.10\,m or 20\%} & HEC-RAS default:\\",
        r"Site & within 0.10\,m & vs HEC-RAS energy & vs HEC-RAS default & weir lowers water\\", r"\midrule",
        *rows, r"\bottomrule", r"\end{tabular}", ""]))
print("tables written to", P_OUT)
