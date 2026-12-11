"""Check G, geometry flags per site (Addendum 7; a flagged site is not reported).

  G1 centreline > 150 m from OSM at > 10 % of sections: the section centre (lowest point near the OSM centreline,
     geometry.py) is at offset offs[cen] from the OSM line; flagged sections |offset| > 150 m.
  G2 bed above a bank at > 10 % of sections: modelled bed zb above the LiDAR ground at either bank station.
  G3 section truncated inside the channel: the D1 cut ends inside the bank stations (any section).
  G4 another structure in the reach without a known height: a LiDAR step found by the D2 rule but not modelled
     (no OSM weir/dam within 200 m), listed with its drop. Under the agreed D2 rule such steps are not structures,
     so they are listed, not flagged (2026-12-10).
Inputs: data/processed/hydraulics/geom_<site>_mdt02.npz, data/processed/hydraulics_v2/{run,sections,structures}_<site>
Usage: .venv-model/bin/python src/hydraulics/check_g.py N05 N06 N10
"""
import sys

import numpy as np
import pandas as pd

H, V2 = "data/processed/hydraulics", "data/processed/hydraulics_v2"
rows = []
for sid in sys.argv[1:]:
    g = dict(np.load(f"{H}/geom_{sid}_mdt02.npz"))
    run = np.load(f"{V2}/run_{sid}.npz")
    sec = pd.read_csv(f"{V2}/sections_{sid}.csv")
    st = pd.read_csv(f"{V2}/structures_{sid}.csv")
    B = float(pd.read_csv(f"{H}/geom.csv").set_index("site_id").loc[sid, "B_m"])
    offs, zb = g["offs"], run["zb"]
    yc = offs[g["cen"]]
    g1 = np.mean(np.abs(yc) > 150)
    # bank stations as modelled: per-section LiDAR banks if recorded (2026-12-10), else the photo width B centred
    bl = sec.bank_l.values if "bank_l" in sec else yc - B / 2
    br = sec.bank_r.values if "bank_r" in sec else yc + B / 2
    zl = np.array([np.interp(bl[k], offs, g["Z"][k]) for k in range(len(zb))])
    zr = np.array([np.interp(br[k], offs, g["Z"][k]) for k in range(len(zb))])
    g2 = np.mean((zb > zl) | (zb > zr))
    g3 = int(np.sum((sec.left_m > bl) | (sec.right_m < br)))
    other = st[~st.modelled.astype(bool)] if len(st) else st
    g4 = [(int(r.pos), round(float(r.drop), 2)) for r in other.itertuples()]
    flag = (g1 > 0.10) or (g2 > 0.10) or g3 > 0  # G4 listed only: unconfirmed steps are not structures (D2)
    rows.append(dict(site=sid, G1_share_off_osm=round(g1, 3), G2_share_bed_above_bank=round(g2, 3),
                     G3_truncated_sections=g3, G4_unmodelled_steps=g4, flagged=flag))
df = pd.DataFrame(rows)
pd.set_option("display.width", 200)
print(df.to_string(index=False))
df.to_csv(f"{V2}/check_g.csv", index=False)
