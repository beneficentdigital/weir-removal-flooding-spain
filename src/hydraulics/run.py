"""Run the with/without-weir model over the flow sweep and the sensitivity set (analysis-plan.md, Addendum 3).

Bed line: Amendment 2 (2026-11-28), one straight line per side joined at the weir, each lowered by the
normal depth of a rectangular channel of width B at the median daily flow (n_ch = 0.040).
Sections: elevation-model ground outside the channel; a rectangular channel of width B cut to the bed
line, centred on the section's channel centre. Overbank n on both sides, channel n in the cut.
Weir: crest at bed + P across the channel, at the section nearest the weir point (pos = 0).

Usage: python src/hydraulics/run.py N06 [N05 ...]
       python src/hydraulics/run.py --terrain mdt02 N06 ...   (Amendment 4: reads geom_<site>_mdt02.npz,
                                                               writes run_/summary_<site>_mdt02.*)
Output per site: data/processed/hydraulics/run_<site>.npz (all water-surface profiles) and
                 data/processed/hydraulics/summary_<site>.csv (one row per flow x combination)
"""
import itertools
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

sys.path.insert(0, "src/hydraulics")
from step import Section, profile  # noqa: E402

OUT = "data/processed/hydraulics"
P_SET = [0.5, 1.0, 1.5, 2.0, 2.5]
P_KNOWN = {"N04": [2.5]}
C_SET = [1.44, 1.71]
NCH_SET = [0.030, 0.040, 0.050]
NFP_SET = [0.035, 0.045, 0.070]
SUBM_SET = [True, False]
CENTRAL = dict(C=1.44 + (1.71 - 1.44) / 2, nch=0.040, nfp=0.045, subm=True)  # C central = midpoint
NEGLIGIBLE = 0.05
MIN_UP_SLOPE = 1e-4
TAG = ""  # terrain tag: "" = FABDEM, "_mdt02" = LiDAR (Amendment 4)


def rect_normal_depth(Q, B, n, S):
    lo, hi = 1e-4, 50.0
    for _ in range(80):
        y = 0.5 * (lo + hi)
        if (1 / n) * B * y * (B * y / (B + 2 * y)) ** (2 / 3) * np.sqrt(S) < Q:
            lo = y
        else:
            hi = y
    return 0.5 * (lo + hi)


def bed_line(pos, zc, B, qmed):
    """Amendment 2: downstream fit on 0-8 km; upstream slope fitted on 2-8 km upstream through the weir value."""
    d = pos > 0
    b_d, a = np.polyfit(pos[d], zc[d], 1)
    S_d = -b_d
    u = (pos <= -2000) & (pos >= -8000)
    S_u = S_d
    if u.sum() >= 5:
        b_u = np.sum(pos[u] * (zc[u] - a)) / np.sum(pos[u] ** 2)  # least squares with fixed intercept a
        S_u = -b_u if -b_u >= MIN_UP_SLOPE else S_d
    yn_d = rect_normal_depth(qmed, B, 0.040, S_d)
    yn_u = rect_normal_depth(qmed, B, 0.040, S_u)
    zb = np.where(pos > 0, a - S_d * pos - yn_d, a - S_u * pos - yn_u)
    return zb, dict(S_down=S_d, S_up=S_u, yn_down=yn_d, yn_up=yn_u, surface_at_weir=a)


def build_sections(g, zb, B, nch, nfp):
    secs, clamped = [], 0
    offs = g["offs"]
    for k in range(len(g["Z"])):
        z = g["Z"][k]
        yc = offs[g["cen"][k]]
        yl, yr = yc - B / 2, yc + B / 2
        zbl, zbr = np.interp(yl, offs, z), np.interp(yr, offs, z)
        bed = zb[k]
        if bed > min(zbl, zbr):
            clamped += 1
            zbl, zbr = max(zbl, bed), max(zbr, bed)
        L, R = offs < yl, offs > yr
        y = np.concatenate([offs[L], [yl, yl, yr, yr], offs[R]])
        zz = np.concatenate([z[L], [zbl, bed, bed, zbr], z[R]])
        secs.append(Section(y, zz, yl, yr, nfp, nch, nfp))
    return secs, clamped


def _run(args):
    sid, combo, flows, tag = args
    g = dict(np.load(f"{OUT}/geom_{sid}{tag}.npz"))
    zb, B, S_d = g["_zb"], float(g["_B"]), float(g["_S_down"])
    secs, _ = build_sections(g, zb, B, combo["nch"], combo["nfp"])
    kw = int(np.argmin(np.abs(g["pos"])))
    weir = None
    if combo["P"] is not None:
        weir = dict(k=kw, crest=zb[kw] + combo["P"], C=combo["C"], submergence=combo["subm"])
    out, modes = [], []
    for Q in flows:
        ws, info = profile(secs, Q, S_d, weir=weir)
        out.append(ws)
        modes.append((info[kw] if weir else "", sum(i == "critical" for i in info), sum(i == "unbalanced" for i in info)))
    return combo, np.array(out), modes


def site(sid):
    g = dict(np.load(f"{OUT}/geom_{sid}{TAG}.npz"))
    gm = pd.read_csv(f"{OUT}/geom.csv").set_index("site_id").loc[sid]
    B = float(gm.B_m)
    flows = pd.read_csv(f"{OUT}/flows.csv").query("site_id == @sid").Q.values
    zc = g["Z"][np.arange(len(g["Z"])), g["cen"]]
    zb, bl = bed_line(g["pos"], zc, B, flows[0])
    np.savez_compressed(f"{OUT}/geom_{sid}{TAG}.npz", **{k: v for k, v in g.items() if not k.startswith("_")},
                        _zb=zb, _B=B, _S_down=bl["S_down"])
    _, clamped = build_sections(g, zb, B, 0.04, 0.045)
    print(sid, {k: round(v, 5) for k, v in bl.items()}, "sections with bed above a bank:", clamped, flush=True)

    combos = [dict(P=None, C=None, nch=a, nfp=b, subm=None) for a, b in itertools.product(NCH_SET, NFP_SET)]
    combos += [dict(P=p, C=c, nch=a, nfp=b, subm=s) for p, c, a, b, s in
               itertools.product(P_KNOWN.get(sid, P_SET), C_SET, NCH_SET, NFP_SET, SUBM_SET)]
    # central C (midpoint of the Table 8-1 range) is run too, for the central statement
    combos += [dict(P=p, C=CENTRAL["C"], nch=CENTRAL["nch"], nfp=CENTRAL["nfp"], subm=True) for p in P_KNOWN.get(sid, P_SET)]
    with Pool() as pool:
        res = pool.map(_run, [(sid, c, flows, TAG) for c in combos])
    base = {(c["nch"], c["nfp"]): ws for c, ws, _ in res if c["P"] is None}
    base_modes = {(c["nch"], c["nfp"]): m for c, _, m in res if c["P"] is None}
    pos, town = g["pos"], g["town"].astype(bool)
    kw = int(np.argmin(np.abs(pos)))
    rows, store = [], {}
    for c, ws, modes in res:
        key = f"none_n{c['nch']}_{c['nfp']}" if c["P"] is None else f"P{c['P']}_C{c['C']:.3f}_n{c['nch']}_{c['nfp']}_{'V' if c['subm'] else 'free'}"
        store[key] = ws
        if c["P"] is None:
            continue
        dh = ws - base[(c["nch"], c["nfp"])]
        for i, Q in enumerate(flows):
            up = dh[i, : kw + 1][::-1]  # from the weir upstream
            below = np.nonzero(up < NEGLIGIBLE)[0]
            reach = (below[0] * 100.0) if len(below) else (kw * 100.0)
            tz = town & (pos <= 0)
            rows.append({"Q": Q, "i": i, **c, "weir_mode": modes[i][0], "n_critical": modes[i][1], "n_unbalanced": modes[i][2],
                         "n_critical_noweir": base_modes[(c["nch"], c["nfp"])][i][1], "dh_weir": dh[i, kw],
                         "dh_town_max": dh[i, tz].max() if tz.any() else np.nan,
                         "reach_m": reach, "reach_capped": not len(below),
                         "dh_down_max_abs": np.abs(dh[i, kw + 1:]).max()})
    np.savez_compressed(f"{OUT}/run_{sid}{TAG}.npz", flows=flows, pos=pos, zb=zb, **store)
    df = pd.DataFrame(rows)
    df.to_csv(f"{OUT}/summary_{sid}{TAG}.csv", index=False)
    return df


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--terrain"]:
        TAG = "" if args[1] == "fabdem" else f"_{args[1]}"
        args = args[2:]
    for s in args:
        site(s)
