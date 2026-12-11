"""Study numbers from the v2 model and HEC-RAS (Addendum 7), for the paper update (2026-12-10).

For each site and weir height (P 0.5-2.5 m), from one downloaded HEC-RAS results folder (check H layout:
<dir>/<site>_P<P>/{ours.csv, <site>.p01/.p02/.p03.hdf}):
  - rise at the weir (headwater section) at the 2-, 10- and 100-year flows (GloFAS v4), interpolated in log Q over
    the 25 modelled flows, for: our solver (v2), HEC-RAS with the weir as a cross-section (energy method, p03) and
    HEC-RAS inline weir default (weir equation, p02);
  - backwater length: furthest distance upstream of the weir where the rise exceeds 0.05 m (HEC-RAS p03 and ours),
    at each flow; the largest over all flows is used for the Spain-wide factor (as in src/paper/spain_reach.py);
  - extra water held upstream at each flood (HEC-RAS p03 flow areas, with minus without weir, x section spacing,
    summed upstream of the weir), in minutes of that flood's flow.
Outputs: exports/paper_v2/{rise_at_floods,rise_by_flow,reach_by_flow,profiles,storage,slopes}.csv; printed summary.
Usage: .venv-model/bin/python src/paper/v2_study.py <results_dir>
"""
import os
import sys

import h5py
import numpy as np
import pandas as pd

sys.path.insert(0, "src/hydraulics")
from compare_h import read_ws  # noqa: E402

RES = sys.argv[1]
OUT = "exports/paper_v2"
SPACING = 100.0
FLOODS = {"N06": ("Villagonzalo", {"2-year": 258.2, "10-year": 568.4, "100-year": 1098.8}),
          "N10": ("Ribadesella", {"2-year": 161.4, "10-year": 228.7, "100-year": 268.1})}
PS = (0.5, 1.0, 1.5, 2.0, 2.5)
AREA = "Results/Steady/Output/Output Blocks/Base Output/Steady Profiles/Cross Sections/Additional Variables/" \
       "Area including Ineffective Total"


def aligned(path, rs_ref):
    """Water surface and area, profiles x sections, on the river stations rs_ref (p03 has an extra section)."""
    ws, rs, _ = read_ws(path)
    with h5py.File(path, "r") as h:
        area = np.array(h[AREA])
    cols = [int(np.nonzero(np.isclose(rs, r))[0][0]) for r in rs_ref]
    return ws[:, cols], area[:, cols]


def at_flow(flows, values, q):
    return float(np.interp(np.log(q), np.log(flows), values))


def reach(dist_up, d):
    up = dist_up >= 0
    hit = up & (d > 0.05)
    return float(dist_up[hit].max()) if hit.any() else 0.0


def reach_contig(dist_up, d):
    """Distance upstream over which the rise stays above 0.05 m without a break, from the weir (2026-12-10: isolated
    1D two-solution flips far upstream made the 'furthest point' version jump; Addendum 7 log)."""
    out = 0.0
    for k in np.argsort(dist_up):
        if dist_up[k] < 0:
            continue
        if not d[k] > 0.05:
            break
        out = float(dist_up[k])
    return out


os.makedirs(OUT, exist_ok=True)
rise_rows, reach_rows, store_rows, flow_rows, prof_rows, slope_rows = [], [], [], [], [], []
for sid, (name, floods) in FLOODS.items():
    run = np.load(f"data/processed/hydraulics_v2/run_{sid}.npz")
    zb_all, pos_all = run["zb"], run["pos"]
    u = (pos_all <= -500) & (pos_all >= -8000)
    S_up = float(-np.polyfit(pos_all[u], zb_all[u], 1)[0])  # upstream bed slope, as src/paper/collect_runs.py
    slope_rows.append(dict(site=name, S_up=S_up))
    for P in PS:
        f = f"{RES}/{sid}_P{P}"
        ours = pd.read_csv(f"{f}/ours.csv")
        kw = int(ours.loc[ours["mode"].fillna("") != "", "k"].iloc[0])
        flows = np.array(sorted(ours.Q.unique()))
        o0 = np.array([ours[ours.Q == q].sort_values("k").ws_noweir.values for q in flows])
        o1 = np.array([ours[ours.Q == q].sort_values("k").ws_weir.values for q in flows])
        w0, rs, _ = read_ws(f"{f}/{sid}.p01.hdf")
        w0, a0 = aligned(f"{f}/{sid}.p01.hdf", rs)
        w2, _ = aligned(f"{f}/{sid}.p02.hdf", rs)
        w3, a3 = aligned(f"{f}/{sid}.p03.hdf", rs)
        dist_up = np.asarray(rs, float) - float(rs[kw])  # m upstream of the headwater section (>= 0 upstream)
        d_ours, d_ras, d_def = o1 - o0, w3 - w0, w2 - w0
        for lab, q in floods.items():
            rise_rows.append(dict(site=name, P=P, flood=lab, Q=q,
                                  rise_ours=at_flow(flows, d_ours[:, kw], q),
                                  rise_hecras_energy=at_flow(flows, d_ras[:, kw], q),
                                  rise_hecras_default=at_flow(flows, d_def[:, kw], q)))
            # storage: HEC-RAS p03 areas at the two neighbouring modelled flows, interpolated
            vol = np.array([np.clip(a3[i] - a0[i], 0, None)[dist_up >= 0].sum() * SPACING for i in range(len(flows))])
            v = at_flow(flows, vol, q)
            store_rows.append(dict(site=name, P=P, flood=lab, Q=q, extra_volume_m3=v, minutes=v / q / 60))
        for i, q in enumerate(flows):
            flow_rows.append(dict(site=name, P=P, Q=q, rise_ours=d_ours[i, kw], rise_hecras_energy=d_ras[i, kw],
                                  rise_hecras_default=d_def[i, kw], h0_hecras=w0[i, kw] - zb_all[kw],
                                  h0_ours=o0[i, kw] - zb_all[kw]))
            for k in range(len(rs)):
                prof_rows.append(dict(site=name, P=P, Q=q, dist_m=-dist_up[k], dh_hecras_energy=d_ras[i, k],
                                      dh_ours=d_ours[i, k]))
            reach_rows.append(dict(site=name, P=P, Q=q, reach_hecras_energy=reach(dist_up, d_ras[i]),
                                   reach_ours=reach(dist_up, d_ours[i]),
                                   reach_contig_hecras_energy=reach_contig(dist_up, d_ras[i]),
                                   reach_contig_ours=reach_contig(dist_up, d_ours[i]),
                                   min_dh_hecras_energy=float(np.nanmin(d_ras[i])),
                                   min_dh_ours=float(np.nanmin(d_ours[i]))))

rise, rch, sto = pd.DataFrame(rise_rows), pd.DataFrame(reach_rows), pd.DataFrame(store_rows)
rise.to_csv(f"{OUT}/rise_at_floods.csv", index=False)
pd.DataFrame(flow_rows).to_csv(f"{OUT}/rise_by_flow.csv", index=False)
pd.DataFrame(prof_rows).to_csv(f"{OUT}/profiles.csv", index=False)
pd.DataFrame(slope_rows).to_csv(f"{OUT}/slopes.csv", index=False)
rch.to_csv(f"{OUT}/reach_by_flow.csv", index=False)
sto.to_csv(f"{OUT}/storage.csv", index=False)
pd.set_option("display.width", 200)
print("Rise at the weir (m) at the 2/10/100-year flows:")
print(rise.round(3).to_string(index=False))
print("\nLongest backwater (m, rise > 0.05 m, any flow):")
print(rch.groupby(["site", "P"])[["reach_hecras_energy", "reach_ours", "reach_contig_hecras_energy",
                                  "reach_contig_ours"]].max().to_string())
print("\nExtra water held (minutes of the flood flow), HEC-RAS energy:")
print(sto.pivot_table(index=["site", "P"], columns="flood", values="minutes").round(1).to_string())
