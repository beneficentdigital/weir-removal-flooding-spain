"""Flooded width at the town sections and downstream storage (analysis-plan.md, Addendum 3, Outputs).

From the saved profiles in run_<site>.npz (every flow x combination, with and without the weir):
  - top width T per section = wetted width of the section at that water level (all subdivisions, as in a
    1D model: every part of the section below the water level counts)
  - flooded width: dT = T(with weir) - T(without) at the upstream town sections (town flag and pos <= 0)
  - storage: dV = sum over sections of dh * T(with weir) * 100 m (the registered dV = integral of dh x top width dx);
    the exact sum of dA * 100 m is kept as a cross-check. Reported as minutes of flow, dV / Q / 60.
Flows (Addendum 3 amendment): the lowest Q2 and every source's Q2 for width; every source's Q10 for storage,
  where it lies inside the sweep (otherwise "not estimable"), plus the largest dV/Q at any sweep flow from
  the lowest Q2 upwards, which bounds the storage whatever Q10 is.
Values at a marker flow are log-Q interpolated on the sweep per combination (as summarise.py).
Central: C 1.575, n 0.040 / 0.045, Villemonte. Range: over C {1.44, 1.71}, n and submergence for that P.
Output: data/processed/hydraulics/width_town.csv, storage.csv
Usage: python3 src/hydraulics/width_storage.py
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "src/hydraulics")
from run import build_sections  # noqa: E402

OUT = "data/processed/hydraulics"
SITES = {"N05": "Badajoz", "N06": "Villagonzalo", "N10": "Ribadesella"}  # usable sites (research.md, H)
L = 100.0


def parse(key):
    p = key.split("_")
    if p[0] == "none":
        return dict(P=None, nch=float(p[1][1:]), nfp=float(p[2]))
    return dict(P=float(p[0][1:]), C=float(p[1][1:]), nch=float(p[2][1:]), nfp=float(p[3]), subm=p[4] == "V")


def widths(secs, ws):
    T = np.empty(ws.shape)
    A = np.empty(ws.shape)
    for i in range(ws.shape[0]):
        for k, s in enumerate(secs):
            a, _, t = s.props(ws[i, k])
            T[i, k], A[i, k] = t.sum(), a.sum()
    return T, A


def logi(q, Q, y):
    return float(np.interp(np.log(q), np.log(Q), y))


def main():
    marks = pd.read_csv(f"{OUT}/flow_markers.csv")
    wrows, srows = [], []
    for sid, name in SITES.items():
        g = dict(np.load(f"{OUT}/geom_{sid}.npz"))
        r = np.load(f"{OUT}/run_{sid}.npz")
        secs, _ = build_sections(g, g["_zb"], float(g["_B"]), 0.04, 0.045)  # n does not change T or A at a given level
        Q, pos = r["flows"], r["pos"]
        tz = g["town"].astype(bool) & (pos <= 0)
        m = marks[marks.site_id == sid]
        q2_low = m.Q2.min()
        qmax = Q.max()
        base = {}
        for key in r.files:
            if key.startswith("none_"):
                c = parse(key)
                base[(c["nch"], c["nfp"])] = (r[key], *widths(secs, r[key]))
        per = []  # one row per combination and flow
        for key in r.files:
            if not key.startswith("P"):
                continue
            c = parse(key)
            ws = r[key]
            T, A = widths(secs, ws)
            ws0, T0, A0 = base[(c["nch"], c["nfp"])]
            dh = ws - ws0
            dT = T - T0
            dV = (dh * T).sum(axis=1) * L
            dVa = (A - A0).sum(axis=1) * L
            for i, q in enumerate(Q):
                per.append({**c, "Q": q, "dT_town_max": dT[i, tz].max() if tz.any() else np.nan,
                            "T0_town_at_max": T0[i, tz][np.argmax(dT[i, tz])] if tz.any() else np.nan,
                            "dV_m3": dV[i], "dVA_m3": dVa[i], "min_of_flow": dV[i] / q / 60})
        per = pd.DataFrame(per)
        per.to_csv(f"{OUT}/width_storage_{sid}.csv", index=False)
        keys = ["P", "C", "nch", "nfp", "subm"]

        def at(q, col):
            return per.groupby(keys).apply(lambda d: logi(q, d.Q.values, d[col].values)).rename(col).reset_index()

        def summarise(df, col, P):
            s = df[(df.P == P) & (np.isclose(df.C, 1.44) | np.isclose(df.C, 1.71))]
            c = df[(df.P == P) & np.isclose(df.C, 1.575) & np.isclose(df.nch, 0.04) & np.isclose(df.nfp, 0.045) & df.subm]
            return float(c[col].iloc[0]), float(s[col].min()), float(s[col].max())

        # flooded width at the town sections, at each source's Q2
        q2s = [("lowest Q2", q2_low)] + [(f"Q2 {r_.source}", r_.Q2) for r_ in m.itertuples() if r_.Q2 == r_.Q2 and r_.Q2 != q2_low]
        for lab, q in q2s:
            if not tz.any():
                wrows.append({"site_id": sid, "site": name, "flow": lab, "Q": q, "note": "no town sections upstream of the weir"})
                continue
            a = at(q, "dT_town_max").merge(at(q, "T0_town_at_max"))
            for P in sorted(per.P.unique()):
                cen, lo, hi = summarise(a, "dT_town_max", P)
                t0 = summarise(a, "T0_town_at_max", P)[0]
                wrows.append({"site_id": sid, "site": name, "flow": lab, "Q": round(q, 1), "P": P, "n_town_sections": int(tz.sum()),
                              "dT_central_m": round(cen, 1), "dT_min_m": round(lo, 1), "dT_max_m": round(hi, 1),
                              "T_without_m": round(t0, 1)})
        # storage at each source's Q10 (inside the sweep only) and the bound over the sweep
        for r_ in m.itertuples():
            q = r_.Q10
            for P in sorted(per.P.unique()):
                row = {"site_id": sid, "site": name, "flow": f"Q10 {r_.source}", "Q": round(q, 1) if q == q else None, "P": P}
                if not (q == q) or q > qmax:
                    row["note"] = "not estimable: Q10 missing or above the sweep (GEV fit unusable)"
                else:
                    a = at(q, "dV_m3").merge(at(q, "min_of_flow")).merge(at(q, "dVA_m3"))
                    cen, lo, hi = summarise(a, "min_of_flow", P)
                    row.update(dV_central_m3=round(summarise(a, "dV_m3", P)[0]), dVA_central_m3=round(summarise(a, "dVA_m3", P)[0]),
                               min_central=round(cen, 2), min_min=round(lo, 2), min_max=round(hi, 2))
                srows.append(row)
        sw = per[per.Q >= q2_low * 0.999]
        for P in sorted(per.P.unique()):
            s = sw[(sw.P == P) & (np.isclose(sw.C, 1.44) | np.isclose(sw.C, 1.71))]
            j = s.min_of_flow.idxmax()
            srows.append({"site_id": sid, "site": name, "flow": "largest over sweep, Q >= lowest Q2", "Q": round(s.at[j, "Q"], 1), "P": P,
                          "dV_central_m3": None, "min_max": round(s.at[j, "min_of_flow"], 2), "dV_at_max_m3": round(s.at[j, "dV_m3"])})
        print(sid, "done", flush=True)
    w, s = pd.DataFrame(wrows), pd.DataFrame(srows)
    w.to_csv(f"{OUT}/width_town.csv", index=False)
    s.to_csv(f"{OUT}/storage.csv", index=False)
    pd.set_option("display.width", 250)
    print(w.to_string(index=False))
    print(s.to_string(index=False))


if __name__ == "__main__":
    main()
