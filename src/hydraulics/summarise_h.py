"""Check H summary over all projects in a downloaded HEC-RAS results folder (Addendum 7).
For each project: no-weir agreement (ours vs HEC-RAS p01), and weir-effect agreement at the weir section with
HEC-RAS default settings (p02) and with the weir as a cross-section, energy method (p03). Also HEC-RAS's own sign of dh.
Usage: .venv-model/bin/python src/hydraulics/summarise_h.py <results_dir>
"""
import glob
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "src/hydraulics")
from compare_h import read_ws  # noqa: E402

res = sys.argv[1]
rows, detail = [], []
for d in sorted(glob.glob(f"{res}/*/ours.csv")):
    folder = os.path.dirname(d)
    proj = os.path.basename(folder)
    name = "synth" if proj == "synthetic" else proj.split("_")[0]
    ours = pd.read_csv(d)
    kw = int(ours.loc[ours["mode"].fillna("") != "", "k"].iloc[0])
    w0, rs, _ = read_ws(f"{folder}/{name}.p01.hdf")
    w2, _, _ = read_ws(f"{folder}/{name}.p02.hdf")
    w3, rs3, _ = read_ws(f"{folder}/{name}.p03.hdf")
    # p03 has an extra cross-section at the weir (weir as raised ground): keep the sections shared with p01
    w3 = w3[:, [int(np.nonzero(np.isclose(np.asarray(rs3, float), r))[0][0]) for r in np.asarray(rs, float)]]
    flows = sorted(ours.Q.unique())
    o0 = np.array([ours[ours.Q == q].sort_values("k").ws_noweir.values for q in flows])
    o1 = np.array([ours[ours.Q == q].sort_values("k").ws_weir.values for q in flows])
    nan = np.isnan(w0).mean()
    ws_ok = np.nanmean(np.abs(o0 - w0) <= 0.10)
    dh_o = o1[:, kw] - o0[:, kw]
    out = {"project": proj, "hecras_nan_share": round(nan, 3), "noweir_within_10cm": round(ws_ok, 3),
           "noweir_max_abs_m": round(np.nanmax(np.abs(o0 - w0)), 3)}
    for tag, w in (("default", w2), ("energy", w3)):
        dh_r = w[:, kw] - w0[:, kw]
        tol = np.maximum(0.10, 0.20 * np.abs(dh_r))
        out[f"dh_ok_{tag}"] = round(np.mean(np.abs(dh_o - dh_r) <= tol), 3)
        out[f"ras_min_dh_{tag}"] = round(np.nanmin(w - w0), 3)
        for i, q in enumerate(flows):
            detail.append(dict(project=proj, setting=tag, Q=q, dh_ours=dh_o[i], dh_ras=dh_r[i], tol=tol[i]))
    out["ours_min_dh"] = round(np.nanmin(o1 - o0), 3)
    rows.append(out)
s = pd.DataFrame(rows)
pd.set_option("display.width", 250)
print(s.to_string(index=False))
s.to_csv(f"{res}/H_summary.csv", index=False)
pd.DataFrame(detail).to_csv(f"{res}/H_detail_at_weir.csv", index=False)
