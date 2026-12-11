"""Simulator data for the mayors' site from the v2 model (working paper version 2, 2026-12-10).

Levels: HEC-RAS 7.0.2 on the v2 LiDAR geometry (check-H run 17): no weir = plan p01, weir of height P = plan p03 (weir
as a cross-section, energy method), the numbers the paper reports. Speeds: main-channel velocity at each drawn level
from the same v2 sections (channel share of the flow by conveyance / channel wetted area), n 0.040 / 0.045.

Step 1 (needs the downloaded HEC-RAS results): writes exports/paper_v2/levels_hecras.csv.
Step 2: builds site/src/data/simulator.json (same layout as the v1 file, src/story/build_site_data.py).
Usage (repo root):
  .venv-model/bin/python src/story/build_sim_v2.py <hecras_results_dir>   # both steps
  .venv-model/bin/python src/story/build_sim_v2.py                        # step 2 only, from the CSV
"""
import contextlib
import io
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "src/hydraulics")
from compare_h import read_ws  # noqa: E402

LEVELS = "exports/paper_v2/levels_hecras.csv"
SIM = "site/src/data/simulator.json"
HEIGHTS = [0.5, 1.0, 2.0, 2.5]  # as in the v1 site file (plus 0 = no weir)
SITES = {"N06": dict(name="Villagonzalo", river="Guadiana", default_height=2.0,
                     height_note=("the 2 m LiDAR step at the weir (2.61 m) indicates 2–2.5 m",
                                  "el escalón del LiDAR de 2 m en el azud (2,61 m) indica 2–2,5 m"),
                     flow_source="GloFAS v4 1997–2026"),
         "N10": dict(name="Ribadesella", river="Sella", default_height=0.5,
                     height_note=("about 0.5–1 m is plausible from the LiDAR step",
                                  "el escalón del LiDAR hace plausible unos 0,5–1 m"),
                     flow_source="GloFAS v4 1997–2026")}


def r(x, n=2):
    return None if x is None or not np.isfinite(x) else round(float(x), n)


def step1(res):
    rows = []
    for sid in SITES:
        run = np.load(f"data/processed/hydraulics_v2/run_{sid}.npz")
        pos, zb = run["pos"], run["zb"]
        w0, rs, _ = read_ws(f"{res}/{sid}_P1.0/{sid}.p01.hdf")
        rs = np.asarray(rs, float)
        flows = np.array(sorted(pd.read_csv(f"{res}/{sid}_P1.0/ours.csv").Q.unique()))
        sets = {0.0: w0}
        for P in (0.5, 1.0, 1.5, 2.0, 2.5):
            w3, rs3, _ = read_ws(f"{res}/{sid}_P{P}/{sid}.p03.hdf")
            rs3 = np.asarray(rs3, float)
            sets[P] = w3[:, [int(np.nonzero(np.isclose(rs3, x))[0][0]) for x in rs]]
        for P, w in sets.items():
            for i, Q in enumerate(flows):
                for k in range(len(rs)):
                    rows.append(dict(site_id=sid, P=P, Q=Q, k=k, chainage_m=pos[k], bed_m=zb[k], ws=w[i, k]))
    pd.DataFrame(rows).to_csv(LEVELS, index=False)
    print("wrote", LEVELS, len(rows))


def v2_sections(sid):
    """The v2 sections exactly as run (run_v2.site rebuilds them; its file outputs are identical and kept quiet)."""
    import run_v2
    from step import Section
    run_v2.write_project = lambda *a, **k: list(range(10000))
    _to_csv = pd.DataFrame.to_csv
    pd.DataFrame.to_csv = lambda self, p=None, *a, **k: None  # no file outputs from this rebuild
    run_v2.np.savez_compressed = lambda *a, **k: None
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            d = run_v2.site(sid)
    finally:
        pd.DataFrame.to_csv = _to_csv
        run_v2.np.savez_compressed = np.savez_compressed
    return [Section(s["y"], s["z"], s["yl"], s["yr"], *s["n"], connected="levee") for s in d["secs_d"]]


def channel_speed(sec, ws, Q):
    if ws is None or not np.isfinite(ws) or ws <= sec.zch + 0.01:
        return None
    h = sec.hyd(ws, Q)
    A, K = h["Asub"], h["Ksub"]
    if A[1] <= 0 or h["K"] <= 0:
        return None
    return round(float(Q * K[1] / h["K"] / A[1]), 3)


def step2():
    lv = pd.read_csv(LEVELS)
    fm = pd.read_csv("data/processed/hydraulics/flow_markers.csv")
    out = []
    for sid, meta in SITES.items():
        d = lv[lv.site_id == sid]
        flows = sorted(d.Q.unique())
        base = d[(d.P == 0) & (d.Q == flows[0])].sort_values("k")
        ch, bed = base.chainage_m.values, base.bed_m.values
        order = np.argsort(ch)
        grid = {P: d[d.P == P].pivot_table(index="Q", columns="k", values="ws").loc[flows].values[:, order]
                for P in [0.0] + HEIGHTS + [1.5]}
        levels = {str(P): [[r(v) for v in row] for row in grid[P]] for P in [0.0] + HEIGHTS}
        secs = v2_sections(sid)
        secs = [secs[i] for i in order]
        speed = {str(P): [[channel_speed(secs[k], v, Q) for k, v in enumerate(row)] for Q, row in zip(flows, grid[P])]
                 for P in [0.0] + HEIGHTS}
        chs = ch[order]
        kw = int(np.argmin(np.abs(chs)))  # headwater section of the weir (-50 m)
        k1 = int(np.argmin(np.abs(chs + 1000)))
        rise = [dict(h=P, Q=r(Q, 1), at_weir=r(grid[P][i, kw] - grid[0.0][i, kw]),
                     up_1km=r(grid[P][i, k1] - grid[0.0][i, k1]))
                for P in [0.0] + HEIGHTS for i, Q in enumerate(flows)]
        m = fm[(fm.site_id == sid) & fm.source.str.startswith("GloFAS")].iloc[0]
        markers = [dict(key="normal", Q=r(m.median_daily, 1)), dict(key="Q2", Q=r(m.Q2, 1)),
                   dict(key="Q10", Q=r(m.Q10, 1)), dict(key="Q100", Q=r(m.Q100, 1))]
        out.append(dict(id=sid, **meta, terrain="LiDAR MDT02 2 m", chainage_m=[r(v, 1) for v in chs],
                        bed_m=[r(v) for v in bed[order]], flows_m3s=[r(f, 1) for f in flows],
                        heights_m=[0.0] + HEIGHTS, levels=levels, markers=markers, rise_at_weir=rise, speed_ms=speed))
    meta = dict(status="Working paper version 2 (December 2026): model checked against HEC-RAS 7.0.2 (Addendum 7, "
                       "check H passed, run 17)",
                validation="HEC-RAS on the v2 LiDAR geometry, weir as a cross-section (energy method), central settings "
                           "= the paper's Table 2. An observed flood (14 Feb 2026) could not narrow the values.",
                model="1D steady flow with/without weir, central settings (C 1.575, n 0.040/0.045, FHWA submergence)",
                source="exports/paper_v2/levels_hecras.csv (src/story/build_sim_v2.py)",
                speed="speed_ms: main-channel velocity at each drawn level (channel share of the flow by conveyance / "
                      "channel wetted area), v2 sections, n 0.040/0.045; drives the animation")
    json.dump(dict(meta=meta, sites=out), open(SIM, "w"), ensure_ascii=False, separators=(",", ":"))
    for s in out:
        print(s["id"], len(s["chainage_m"]), "sections", len(s["flows_m3s"]), "flows")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        step1(sys.argv[1])
    step2()
