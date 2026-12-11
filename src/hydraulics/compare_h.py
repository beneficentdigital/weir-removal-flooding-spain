"""Check H (analysis-plan.md Addendum 7): our v2 answers vs HEC-RAS 7.0.2 on the same geometry and flows.

Criteria (agreed 2026-12-09): no-weir water surface within 0.10 m at 95 % of sections; dh at the weir within 0.10 m
or 20 % (whichever larger) in 95 % of cases; every disagreement listed, not averaged away.

Reads HEC-RAS plan results (<name>.p01.hdf = no weir, .p02.hdf = with weir) from a downloaded results folder.
Usage: .venv-model/bin/python src/hydraulics/compare_h.py <results_dir> <project_name> [<ours.csv> | <site_id> <P>]
"""
import sys

import h5py
import numpy as np
import pandas as pd


def find(h, name):
    hits = []
    h.visititems(lambda k, v: hits.append(k) if isinstance(v, h5py.Dataset) and k.endswith(name) else None)
    return hits


def read_ws(path):
    """Water surface (profiles x sections) and section river stations, from a HEC-RAS steady plan HDF."""
    with h5py.File(path, "r") as h:
        ws_paths = [p for p in find(h, "Cross Sections/Water Surface") if "Steady Profiles" in p]  # not "Critical ..."
        if not ws_paths:
            print("structure:")
            h.visit(print)
            raise SystemExit(f"no steady water surface in {path}")
        ws = np.array(h[ws_paths[0]])
        rs_paths = [p for p in find(h, "Attributes") if p.startswith("Geometry/Cross Sections")]
        att = h[rs_paths[0]][()]
        rs = np.array([float(r.decode().strip()) for r in att["RS"]])
        names_p = find(h, "Profile Names")
        profiles = [x.decode().strip() for x in h[names_p[0]][()]] if names_p else None
    return ws, rs, profiles


def compare(ours, ras0, ras1, rs, k_weir):
    """ours: DataFrame Q, k, rs, ws_noweir, ws_weir. ras0/ras1: profiles x sections, columns ordered by rs."""
    flows = sorted(ours.Q.unique())
    rows = []
    for i, Q in enumerate(flows):
        o = ours[ours.Q == Q].set_index("rs")
        for j, r in enumerate(rs):
            if r not in o.index:
                continue
            rows.append(dict(Q=Q, rs=r, k=int(o.loc[r, "k"]), ours0=o.loc[r, "ws_noweir"], ras0=ras0[i, j],
                             ours1=o.loc[r, "ws_weir"], ras1=ras1[i, j]))
    d = pd.DataFrame(rows)
    d["d_noweir"] = d.ours0 - d.ras0
    d["dh_ours"] = d.ours1 - d.ours0
    d["dh_ras"] = d.ras1 - d.ras0
    d["d_dh"] = d.dh_ours - d.dh_ras
    pass_ws = (d.d_noweir.abs() <= 0.10).mean()
    w = d[d.k == k_weir].copy()
    w["tol"] = np.maximum(0.10, 0.20 * w.dh_ras.abs())
    pass_dh = (w.d_dh.abs() <= w.tol).mean()
    return d, w, pass_ws, pass_dh


if __name__ == "__main__":
    res, name = sys.argv[1], sys.argv[2]
    ws0, rs, prof = read_ws(f"{res}/{name}.p01.hdf")
    ws1, rs1, _ = read_ws(f"{res}/{name}.p02.hdf")
    print("profiles:", prof, "| sections:", len(rs), "rs range", rs.min(), rs.max())
    ours = pd.read_csv(sys.argv[3])
    kw = int(ours.loc[ours["mode"].fillna("") != "", "k"].iloc[0]) if "mode" in ours else int(sys.argv[4])
    d, w, pws, pdh = compare(ours, ws0, ws1, rs, kw)
    print(f"no-weir water surface within 0.10 m: {pws:.1%} of section-flows (need 95 %)")
    print(f"dh at the weir within 0.10 m or 20 %: {pdh:.1%} of flows (need 95 %)")
    print(w[["Q", "dh_ours", "dh_ras", "d_dh", "tol"]].round(3).to_string(index=False))
    bad = d[d.d_noweir.abs() > 0.10]
    if len(bad):
        print("no-weir disagreements > 0.10 m:")
        print(bad[["Q", "rs", "ours0", "ras0", "d_noweir"]].round(3).to_string(index=False))
    d.to_csv(f"{res}/{name}_compare.csv", index=False)
