"""Check src/stats/meta.py against the numbers printed in Viechtbauer (2010), BCG vaccine data (Section 3.2-3.4)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from stats.meta import rma  # noqa: E402

# trial, year, tpos, tneg, cpos, cneg, ablat, alloc  (paper p. 9)
BCG = [(1948, 4, 119, 11, 128, 44, "random"), (1949, 6, 300, 29, 274, 55, "random"),
       (1960, 3, 228, 11, 209, 42, "random"), (1977, 62, 13536, 248, 12619, 52, "random"),
       (1973, 33, 5036, 47, 5761, 13, "alternate"), (1953, 180, 1361, 372, 1079, 44, "alternate"),
       (1973, 8, 2537, 10, 619, 19, "random"), (1980, 505, 87886, 499, 87892, 13, "random"),
       (1968, 29, 7470, 45, 7232, 27, "random"), (1961, 17, 1699, 65, 1600, 42, "systematic"),
       (1974, 186, 50448, 141, 27197, 18, "systematic"), (1969, 5, 2493, 3, 2338, 33, "systematic"),
       (1976, 27, 16886, 29, 17825, 33, "systematic")]
a, b, c, d = (np.array([r[i] for r in BCG], float) for i in (1, 2, 3, 4))
year = np.array([r[0] for r in BCG], float)
ablat = np.array([r[5] for r in BCG], float)
alloc = [r[6] for r in BCG]
yi = np.log((a / (a + b)) / (c / (c + d)))
vi = 1 / a - 1 / (a + b) + 1 / c - 1 / (c + d)


def close(x, ref, tol, name):
    ok = abs(x - ref) <= tol
    print(f"{'OK  ' if ok else 'FAIL'} {name}: ours {x:.4f}, paper {ref:.4f}")
    return ok


ok = []
r = rma(yi, vi, knha=False)  # paper p. 14
ok += [close(r["tau2"], 0.3132, 5e-4, "RE tau2"), close(r["b"][0], -0.7145, 5e-4, "RE mu"),
       close(r["se"][0], 0.1798, 5e-4, "RE se"), close(r["ci_lb"][0], -1.0669, 5e-4, "RE ci.lb"),
       close(r["QE"], 152.2330, 5e-3, "Q"), close(r["I2"], 92.22, 0.05, "I2")]
r = rma(yi, vi, mods=np.column_stack([ablat, year]), knha=False)  # paper p. 16
ok += [close(r["tau2"], 0.1108, 5e-4, "ME tau2"), close(r["b"][1], -0.0280, 5e-4, "ME ablat"),
       close(r["se"][1], 0.0102, 5e-4, "ME ablat se"), close(r["QE"], 28.3251, 5e-3, "QE")]
rnd = np.array([x == "random" for x in alloc], float)
sys_ = np.array([x == "systematic" for x in alloc], float)
r = rma(yi, vi, mods=np.column_stack([rnd, sys_, ablat]), knha=True)  # paper p. 20 (Knapp-Hartung)
ok += [close(r["tau2"], 0.1446, 5e-4, "KH tau2"), close(r["b"][3], -0.0273, 5e-4, "KH ablat"),
       close(r["se"][3], 0.0095, 5e-4, "KH ablat se"), close(r["ci_lb"][3], -0.0488, 5e-4, "KH ablat ci.lb"),
       close(r["ci_ub"][3], -0.0058, 5e-4, "KH ablat ci.ub"), close(r["pval"][3], 0.0186, 5e-4, "KH ablat p")]
print("ALL OK" if all(ok) else "SOME FAILED")
sys.exit(0 if all(ok) else 1)
