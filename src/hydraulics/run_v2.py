"""v2 model runs, central settings, for check H (analysis-plan.md Addendum 7). Writes our answers and the matching
HEC-RAS projects; nothing here is a result until check H passes.

Per site (LiDAR MDT02 geometry, flows as in v1):
  - structures: LiDAR drops confirmed by OSM (geometry_v2.detect_structures + data/raw/osm/weirs), as inline weirs
    present in BOTH the no-weir and the with-weir runs; the main weir is the one tested
  - bed line stepped at those structures (geometry_v2.bed_line_stepped), lowered by normal depth at the median flow
  - sections: elevation-model ground + rectangular channel of width B (as v1), Section(connected=True);
    cut at the highest no-weir water surface + 2 m (first pass on uncut sections)
  - weirs: C 1.575, FHWA submergence, v2 layout; solver v2 (robust root)
Usage: .venv-model/bin/python src/hydraulics/run_v2.py N05 N06 N10
Output: data/processed/hydraulics_v2/{run_<sid>.npz, structures_<sid>.csv, sections_<sid>.csv}; hecras/<sid>_P<P>/
"""
import json
import os
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

sys.path.insert(0, "src/hydraulics")
import geometry_v2 as g2  # noqa: E402
from hecras_io import write_project  # noqa: E402
from run import rect_normal_depth  # noqa: E402
from step import Section, normal_ws, profile  # noqa: E402

H = "data/processed/hydraulics"
OUT = "data/processed/hydraulics_v2"
os.makedirs(OUT, exist_ok=True)
P_SET = [0.5, 1.0, 1.5, 2.0, 2.5]
C, NCH, NFP = 1.575, 0.040, 0.045
OSM_MATCH = 200.0
WEIR_DIST, WEIR_WIDTH = 45.0, 10.0  # HEC-RAS: weir 45 m below the headwater section, 10 m crest breadth


def confirmed_structures(sid, g, pos):
    cand = g2.detect_structures(pos, g["zc"])
    f = f"data/raw/osm/weirs/weirs_{sid}.json"
    pts = []
    for e in json.load(open(f))["elements"] if os.path.exists(f) else []:
        lat, lon = (e["lat"], e["lon"]) if "lat" in e else (e["center"]["lat"], e["center"]["lon"])
        p = gpd.GeoSeries([Point(lon, lat)], crs=4326).to_crs(25830).iloc[0]
        pts.append((p.x, p.y, e["id"]))
    cx, cy = g["cx"], g["cy"]
    for c in cand:
        i = c["i"]
        best = None
        for x, y, oid in pts:
            d = np.hypot(cx[i - 1:i + 3] - x, cy[i - 1:i + 3] - y).min()
            if d <= OSM_MATCH and (best is None or d < best[0]):
                best = (d, oid)
        c["osm_id"], c["osm_dist_m"] = (best[1], round(best[0])) if best else (None, None)
        c["modelled"] = best is not None
    return cand


BANK_RISE, MIN_WIDTH = 0.5, 5.0  # m (2026-12-10, check G; Addendum 7 log)


def lidar_banks(g):
    """Per-section channel edges from LiDAR (2026-12-10, replaces the fixed photo width B centred on the low point):
    from the lowest point near the OSM centreline outward, the first crossing of (low point + BANK_RISE), linearly
    interpolated between samples; width at least MIN_WIDTH."""
    offs = g["offs"]
    yl, yr = np.empty(len(g["Z"])), np.empty(len(g["Z"]))
    for k in range(len(g["Z"])):
        z, c = g["Z"][k], int(g["cen"][k])
        lev = z[c] + BANK_RISE
        a = c
        while a > 0 and z[a - 1] <= lev:
            a -= 1
        b = c
        while b < len(z) - 1 and z[b + 1] <= lev:
            b += 1
        yl[k] = offs[a] if a == 0 else offs[a - 1] + (offs[a] - offs[a - 1]) * (lev - z[a - 1]) / (z[a] - z[a - 1])
        yr[k] = offs[b] if b == len(z) - 1 else offs[b] + (offs[b + 1] - offs[b]) * (lev - z[b]) / (z[b + 1] - z[b])
        if yr[k] - yl[k] < MIN_WIDTH:
            m = 0.5 * (yl[k] + yr[k])
            yl[k], yr[k] = m - MIN_WIDTH / 2, m + MIN_WIDTH / 2
    return yl, yr


def sections(g, zb, B, cut=None, banks=None):
    out = []
    offs = g["offs"]
    for k in range(len(g["Z"])):
        z = g["Z"][k]
        yc = offs[g["cen"][k]]
        yl, yr = (yc - B / 2, yc + B / 2) if banks is None else (banks[0][k], banks[1][k])
        zbl, zbr = max(np.interp(yl, offs, z), zb[k]), max(np.interp(yr, offs, z), zb[k])
        keep = np.ones(len(offs), bool)
        if cut is not None:
            lo, hi = cut[k]
            keep = (np.arange(len(offs)) >= lo) & (np.arange(len(offs)) <= hi)
        L_, R_ = (offs < yl) & keep, (offs > yr) & keep
        y = np.concatenate([offs[L_], [yl, yl, yr, yr], offs[R_]])
        zz = np.concatenate([z[L_], [zbl, zb[k], zb[k], zbr], z[R_]])
        out.append(dict(y=y, z=zz, yl=yl, yr=yr, n=(NFP, NCH, NFP)))
    return out


SPAN_DROP = 0.1  # m: ground this far below the highest point so far = past the bank top


def weir_span(s, crest):
    """Stations the weir crest covers (2026-12-10, Addendum 7 log): bank top to bank top. From each bank station
    outward, the crest covers the ground until the ground reaches the crest, or falls more than SPAN_DROP below the
    highest point so far (past the bank top). Without this the crest left a slot at bed level where the LiDAR river
    is wider than the modelled channel (N10: 4-14 m) and a 2.5 m weir raised the water ~1 m (both models)."""
    y, z = s["y"], s["z"]
    span = []
    for side in ("L", "R"):
        idx = np.nonzero(y < s["yl"])[0][::-1] if side == "L" else np.nonzero(y > s["yr"])[0]
        edge, top = (s["yl"] if side == "L" else s["yr"]), -np.inf
        for i in idx:
            if z[i] < top - SPAN_DROP:
                break
            edge, top = y[i], max(top, z[i])
            if z[i] >= crest:
                break
        span.append(float(edge))
    return tuple(span)


def crest_profile(s, crest, span=None):
    y, z = s["y"], s["z"]
    ya, yb = span if span is not None else (s["yl"], s["yr"])
    inch = (y >= ya) & (y <= yb)
    return y, np.where(inch, np.maximum(z, crest), z)


def site(sid):
    g = dict(np.load(f"{H}/geom_{sid}_mdt02.npz"))
    pos = g["pos"]
    idx = np.arange(len(pos))
    g["zc"] = g["Z"][idx, g["cen"]]
    g["cx"], g["cy"] = g["X"][idx, g["cen"]], g["Y"][idx, g["cen"]]
    B = float(pd.read_csv(f"{H}/geom.csv").set_index("site_id").loc[sid, "B_m"])
    flows = pd.read_csv(f"{H}/flows.csv").query("site_id == @sid").Q.values
    st = confirmed_structures(sid, g, pos)
    pd.DataFrame(st).to_csv(f"{OUT}/structures_{sid}.csv", index=False)
    mod = [c for c in st if c["modelled"]]

    # bed: per stretch, lowered by normal depth at the median flow with that stretch's slope
    edges = [0] + [c["i"] + 1 for c in mod] + [len(pos)]
    banks = lidar_banks(g)
    W = banks[1] - banks[0]
    yn = np.zeros(len(pos))
    for a, b in zip(edges[:-1], edges[1:]):
        S = max(-np.polyfit(pos[a:b], g["zc"][a:b], 1)[0], 1e-4) if b - a >= 3 else 1e-3
        yn[a:b] = [rect_normal_depth(flows[0], W[k], NCH, S) for k in range(a, b)]
    zb = g2.bed_line_stepped(pos, g["zc"], [c["i"] for c in mod], yn)
    a = edges[-2]
    S_d = max(-np.polyfit(pos[a:], zb[a:], 1)[0], 1e-4)

    def span(secs_d, k, crest):
        return weir_span(secs_d[k], crest)

    def base_weirs(secs_d):
        return [dict(k=c["i"], crest=c["crest"], C=C, submergence="fhwa", layout="v2", span=span(secs_d, c["i"], c["crest"]))
                for c in mod]

    def run(secs_d, weir_P=None):
        secs = [Section(s["y"], s["z"], s["yl"], s["yr"], *s["n"], connected="levee") for s in secs_d]
        kw = int(np.argmin(np.abs(pos)))
        ws_all = []
        for Q in flows:
            w = base_weirs(secs_d)
            if weir_P is not None:
                w = w + [dict(k=kw, crest=zb[kw] + weir_P, C=C, submergence="fhwa", layout="v2",
                              span=span(secs_d, kw, zb[kw] + weir_P))]
            ws, _ = profile(secs, Q, S_d, weir=w or None, v2=True)
            ws_all.append(ws)
        return np.array(ws_all)

    # D1: first pass uncut, cut at max no-weir level + 2 m
    uncut = sections(g, zb, B, banks=banks)
    ws0 = run(uncut)
    level = np.nanmax(ws0, axis=0) + g2.CUT_MARGIN
    cut, rec = [], []
    for k in range(len(pos)):
        lo, hi, okl, okr = g2.cut_section(g["offs"], g["Z"][k], g["cen"][k], level[k])
        cut.append((lo, hi))
        rec.append(dict(k=k, pos=pos[k], cut_level=level[k], left_m=g["offs"][lo], right_m=g["offs"][hi],
                        left_closed=okl, right_closed=okr, bank_l=banks[0][k], bank_r=banks[1][k]))
    pd.DataFrame(rec).to_csv(f"{OUT}/sections_{sid}.csv", index=False)
    secs_d = sections(g, zb, B, cut, banks=banks)
    for s_ in secs_d:  # same levee stations in our solver and in HEC-RAS
        s_["levees"] = Section(s_["y"], s_["z"], s_["yl"], s_["yr"], *s_["n"], connected="levee").levees

    store = {"none": run(secs_d)}
    last = secs_d[-1]
    last = Section(last["y"], last["z"], last["yl"], last["yr"], *last["n"], connected="levee")
    dn_ws = [normal_ws(last, Q, S_d) for Q in flows]  # HEC-RAS known-WS boundary = our normal depth
    kw = int(np.argmin(np.abs(pos)))
    for P in P_SET:
        store[f"P{P}"] = run(secs_d, P)
        bw = [dict(k=c["i"], crest_y=crest_profile(secs_d[c["i"]], c["crest"], span(secs_d, c["i"], c["crest"]))[0],
                   crest_z=crest_profile(secs_d[c["i"]], c["crest"], span(secs_d, c["i"], c["crest"]))[1], coef=C,
                   dist=WEIR_DIST, width=WEIR_WIDTH)
              for c in mod]
        cy, cz = crest_profile(secs_d[kw], zb[kw] + P, span(secs_d, kw, zb[kw] + P))
        folder = f"hecras/{sid}_P{P}"
        rs = write_project(folder, sid, secs_d, 100.0, list(flows), S_d,
                           weir=dict(k=kw, crest_y=cy, crest_z=cz, coef=C, dist=WEIR_DIST, width=WEIR_WIDTH),
                           title=f"{sid} P{P} v2", base_weirs=bw, dn_ws=dn_ws)
        pd.DataFrame([dict(Q=Q, k=k, rs=rs[k], ws_noweir=store["none"][i, k], ws_weir=store[f"P{P}"][i, k],
                           mode="weir" if k == kw else "")
                      for i, Q in enumerate(flows) for k in range(len(pos))]).to_csv(f"{folder}/ours.csv", index=False)
    np.savez_compressed(f"{OUT}/run_{sid}.npz", flows=flows, pos=pos, zb=zb, **store)
    dh = store["P1.0"] - store["none"]
    print(sid, "structures modelled:", [(int(c["pos"]), round(c["crest"], 2)) for c in mod],
          "| sections closed both sides:", sum(r["left_closed"] and r["right_closed"] for r in rec), "/", len(rec),
          "| min dh (P1.0):", round(float(np.nanmin(dh)), 3), flush=True)
    # for post hoc studies (src/paper/v2_calibration.py): the built geometry and the weir set-up
    return dict(g=g, secs_d=secs_d, zb=zb, S_d=S_d, pos=pos, kw=kw, base_weirs=base_weirs, span=span, flows=flows)


if __name__ == "__main__":
    for s in sys.argv[1:]:
        site(s)
