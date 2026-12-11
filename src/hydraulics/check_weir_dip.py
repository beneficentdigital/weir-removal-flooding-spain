"""Diagnostic (2026-12-08, not in the plan): why some with-weir runs give a LOWER water level than no weir.

For every combination and flow where dh at the weir section < -0.01 m, recompute the with-weir profile
  (a) as run (step.py),
  (b) with the blocked-area energy solution switched off: the weir section takes the weir-equation level
      (Villemonte-reduced if subm) even when it is below the energy solution or above 95 % submergence,
and report, for each: dh at the weir section, at the first and fifth section upstream, the energy-grade
difference at the weir section, and the solver mode.
Output: data/processed/hydraulics/check_weir_dip<tag>.csv
Usage: python3 src/hydraulics/check_weir_dip.py [--terrain mdt02] N06 N05
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "src/hydraulics")
import step as st  # noqa: E402
from run import build_sections  # noqa: E402

OUT = "data/processed/hydraulics"


def weir_only(sec_up, sec_tail, ws_tail, Q, crest_z_ch, C, submergence, L, cc=0.3, ce=0.5):
    y = np.arange(sec_up.y[0], sec_up.y[-1] + 0.5, 1.0)
    zg = st._ground_at(sec_up, y)
    inch = (y >= sec_up.yl) & (y <= sec_up.yr)
    cz = np.where(inch, np.maximum(zg, crest_z_ch), zg)
    lo, hi = crest_z_ch + 1e-4, crest_z_ch + 40
    for _ in range(80):
        m = 0.5 * (lo + hi)
        if st.weir_q(m, ws_tail, y, cz, C, submergence) < Q:
            lo = m
        else:
            hi = m
    eg = 0.5 * (lo + hi)
    return st.ws_from_energy(sec_up, Q, eg), "weir equation only"


def egl(sec, ws, Q):
    return ws + sec.hyd(ws, Q)["hv"]


def main(tag, sites):
    rows = []
    orig = st.weir_upstream_ws
    for sid in sites:
        d = pd.read_csv(f"{OUT}/summary_{sid}{tag}.csv")
        neg = d[d.dh_weir < -0.01]
        g = dict(np.load(f"{OUT}/geom_{sid}{tag}.npz"))
        zb, B, S = g["_zb"], float(g["_B"]), float(g["_S_down"])
        kw = int(np.argmin(np.abs(g["pos"])))
        cache = {}
        for r in neg.itertuples():
            key = (r.nch, r.nfp)
            if key not in cache:
                cache[key] = build_sections(g, zb, B, r.nch, r.nfp)[0]
            secs = cache[key]
            weir = dict(k=kw, crest=zb[kw] + r.P, C=r.C, submergence=bool(r.subm))
            base, _ = st.profile(secs, r.Q, S, weir=None)
            out = {"site_id": sid, "terrain": tag.strip("_") or "fabdem", "Q": r.Q, "P": r.P, "C": r.C, "nch": r.nch,
                   "nfp": r.nfp, "subm": r.subm, "mode_as_run": r.weir_mode}
            for lab, fn in (("asrun", orig), ("weironly", weir_only)):
                st.weir_upstream_ws = fn
                ws, info = st.profile(secs, r.Q, S, weir=weir)
                st.weir_upstream_ws = orig
                out[f"dh_weir_{lab}"] = ws[kw] - base[kw]
                out[f"dh_up1_{lab}"] = ws[kw - 1] - base[kw - 1]
                out[f"dh_up5_{lab}"] = ws[kw - 5] - base[kw - 5]
                out[f"degl_weir_{lab}"] = egl(secs[kw], ws[kw], r.Q) - egl(secs[kw], base[kw], r.Q)
                out[f"dh_up_min_{lab}"] = (ws[:kw] - base[:kw]).min()
            rows.append(out)
    df = pd.DataFrame(rows)
    df.to_csv(f"{OUT}/check_weir_dip{tag}.csv", index=False)
    return df


if __name__ == "__main__":
    a = sys.argv[1:]
    tag = ""
    if a[:1] == ["--terrain"]:
        tag = "" if a[1] == "fabdem" else f"_{a[1]}"
        a = a[2:]
    df = main(tag, a or ["N06", "N05"])
    pd.set_option("display.width", 250)
    print(len(df), "cases with dh at the weir section < -0.01 m")
    print(df.groupby(["site_id", "subm", "mode_as_run"]).agg(
        n=("Q", "size"), dh_weir_asrun=("dh_weir_asrun", "min"), dh_up1_asrun=("dh_up1_asrun", "min"),
        dh_up5_asrun=("dh_up5_asrun", "min"), dh_up_min_asrun=("dh_up_min_asrun", "min"),
        degl_weir_asrun=("degl_weir_asrun", "min"),
        dh_weir_weironly=("dh_weir_weironly", "min"), dh_up_min_weironly=("dh_up_min_weironly", "min")).round(3).to_string())
