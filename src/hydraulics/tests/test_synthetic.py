"""Check S of analysis-plan.md Addendum 7: synthetic reaches with known answers.

S1  prismatic channel, no weir: water depth within 0.01 m of Manning normal depth at every section
S2  free weir: upstream energy level within 0.02 m of the weir equation, crest + (Q / (C L))^(2/3)
S3  water never lower with the weir than without it: dh >= -0.01 m at every section, flow and weir height
S4  a section crossing a ridge with disconnected low ground behind it gives the same result as the same
    section cut at the ridge (while the water is below the ridge top)

Run: .venv-model/bin/python -m pytest src/hydraulics/tests -q
"""
import inspect
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from step import Section, profile  # noqa: E402

L = 100.0
_HAS_CONNECTED = "connected" in inspect.signature(Section.__init__).parameters


def sec(y, z, yl, yr, n_lob, n_ch, n_rob):
    """Section as the v2 model builds it (low ground behind a higher point is not wetted until overtopped)."""
    kw = dict(connected="levee") if _HAS_CONNECTED else {}
    return Section(y, z, yl, yr, n_lob, n_ch, n_rob, **kw)


def rect_yn(Q, B, n, S):
    lo, hi = 1e-6, 50.0
    for _ in range(100):
        y = 0.5 * (lo + hi)
        if (1 / n) * B * y * (B * y / (B + 2 * y)) ** (2 / 3) * np.sqrt(S) < Q:
            lo = y
        else:
            hi = y
    return 0.5 * (lo + hi)


def reach(shape, n_sec=41, S=0.001, z0=100.0):
    """Sections upstream -> downstream; shape(bed) returns (y, z, yl, yr, n_lob, n_ch, n_rob)."""
    beds = z0 - S * L * np.arange(n_sec)
    return [sec(*shape(b)) for b in beds], beds


def rect(B=20.0, wall=20.0, n=0.04):
    return lambda b: ([0, 0, B, B], [b + wall, b, b, b + wall], 0.0, B, n, n, n)


def compound(B=20.0, bank=2.0, fp=200.0, wall=20.0, n_ch=0.04, n_fp=0.06):
    def f(b):
        y = [-fp, -fp, 0, 0, B, B, B + fp, B + fp]
        z = [b + wall, b + bank, b + bank, b, b, b + bank, b + bank, b + wall]
        return y, z, 0.0, B, n_fp, n_ch, n_fp
    return f


# ---------------------------------------------------------------- S1
@pytest.mark.parametrize("Q", [2.0, 20.0, 100.0, 400.0])
def test_S1_normal_depth(Q):
    S, B, n = 0.001, 20.0, 0.04
    secs, beds = reach(rect(B, n=n), S=S)
    ws, _ = profile(secs, Q, S, v2=True)
    err = np.abs((ws - beds) - rect_yn(Q, B, n, S))
    assert err.max() <= 0.01, f"max depth error {err.max():.4f} m"


# ---------------------------------------------------------------- S2
@pytest.mark.parametrize("Q", [5.0, 20.0, 60.0])
@pytest.mark.parametrize("C", [1.44, 1.71])
def test_S2_free_weir(Q, C):
    S, B, P = 0.001, 20.0, 3.0
    secs, beds = reach(rect(B), S=S)
    k = 20
    crest = beds[k] + P
    assert rect_yn(Q, B, 0.04, S) < P - 0.5  # tailwater well below the crest: free flow
    ws, info = profile(secs, Q, S, weir=dict(k=k, crest=crest, C=C, submergence="fhwa", layout="v2"), v2=True)
    eg = ws[k] + secs[k].hyd(ws[k], Q)["hv"]
    expected = crest + (Q / (C * B)) ** (2 / 3)
    assert abs(eg - expected) <= 0.02, f"energy {eg:.4f} vs weir equation {expected:.4f} ({info[k]})"


# ---------------------------------------------------------------- S3
FLOWS_S3 = [2.0, 10.0, 30.0, 60.0, 100.0, 200.0, 400.0, 800.0]


@pytest.mark.parametrize("P", [0.5, 1.0, 1.5, 2.0, 2.5])
@pytest.mark.parametrize("subm", ["fhwa", "villemonte"])  # v2 has no free-flow option: HEC-RAS always applies submergence
def test_S3_never_lower_with_weir(P, subm):
    S = 0.001
    secs, beds = reach(compound(), S=S)
    k = 20
    worst = []
    for Q in FLOWS_S3:
        base, _ = profile(secs, Q, S, v2=True)
        ws, info = profile(secs, Q, S, weir=dict(k=k, crest=beds[k] + P, C=1.575, submergence=subm, layout="v2"), v2=True)
        dh = ws - base
        worst.append((dh.min(), Q, int(np.argmin(dh)), info[k]))
    m = min(worst)
    assert m[0] >= -0.01, f"dh {m[0]:.3f} m at Q={m[1]}, section {m[2]} (weir {m[3]}); all: {worst}"


# ---------------------------------------------------------------- S4
def ridge(cut, B=20.0, bank=2.0, fp=50.0, ridge_h=6.0, ridge_w=30.0, basin=500.0, basin_drop=3.0):
    """Left side: floodplain at bank level, then a ridge 6 m above the bed, then a low basin 3 m below the bed."""
    def f(b):
        yR = -fp - ridge_w
        left_y = [yR - basin, yR - basin, yR, yR, -fp, -fp]
        left_z = [b + 20, b - basin_drop, b - basin_drop, b + ridge_h, b + ridge_h, b + bank]
        if cut:
            left_y, left_z = [yR, -fp, -fp], [b + ridge_h, b + ridge_h, b + bank]
        y = left_y + [0, 0, B, B, B + fp, B + fp]
        z = left_z + [b + bank, b, b, b + bank, b + bank, b + 20]
        return y, z, 0.0, B, 0.06, 0.04, 0.06
    return f


@pytest.mark.parametrize("Q", [5.0, 30.0, 100.0, 250.0])
def test_S4_ridge_equals_cut(Q):
    S = 0.001
    full, beds = reach(ridge(cut=False), S=S)
    cut, _ = reach(ridge(cut=True), S=S)
    ws_cut, _ = profile(cut, Q, S, v2=True)
    assert np.all(ws_cut - beds < 6.0 - 0.1), "test flow overtops the ridge; choose a lower flow"
    ws_full, _ = profile(full, Q, S, v2=True)
    d = np.abs(ws_full - ws_cut)
    assert d.max() <= 0.01, f"max difference {d.max():.3f} m"
