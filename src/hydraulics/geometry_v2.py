"""v2 geometry (analysis-plan.md Addendum 7, D1 + D2), built from the existing sampled sections (no new downloads).

D2, other structures in the reach: from the channel low point along the river (LiDAR shows the pool water surface
above a weir, so a weir is a drop that persists): a structure is placed between sections i and i+1 when
median(z[i-2..i]) - median(z[i+1..i+3]) exceeds MIN_DROP after removing the reach slope. Single-section spikes
(up then straight back down: bridges, banks) do not persist and are not picked. The main weir (|pos| <= 150 m) is
excluded. Crest = median(z[i-2..i]) (the pool level at low flow).

Bed line: Amendment 2 practice per stretch between structures: least-squares line through the channel low points
of the stretch, lowered by the normal depth of a rectangular channel of width B at the median flow (n 0.040).

D1, section ends: each section is cut at the first ground point outward from the channel that is at or above
CUT_LEVEL = (highest no-weir water surface at that section over all flows) + CUT_MARGIN; computed with the
uncut sections first, then cut. Low ground behind a higher point inside the kept section is handled by the solver's
levee rule (Section(connected=True)).
"""
import numpy as np

MIN_DROP = 0.5
CUT_MARGIN = 2.0


def detect_structures(pos, zc, main_halfwidth=150.0):
    n = len(zc)
    slope = np.polyfit(pos, zc, 1)[0]
    out = []
    for i in range(2, n - 3):
        if abs(pos[i]) <= main_halfwidth or abs(pos[i + 1]) <= main_halfwidth:
            continue
        up = np.median(zc[i - 2:i + 1])
        dn = np.median(zc[i + 1:i + 4])
        drop = up - dn + slope * (pos[i + 2] - pos[i - 1])  # slope < 0: remove the expected fall
        if drop > MIN_DROP:
            out.append(dict(i=i, pos=float(pos[i]), crest=float(up), drop=float(drop)))
    # keep the largest drop of any run of neighbouring picks
    kept = []
    for s in out:
        if kept and s["i"] - kept[-1]["i"] <= 2:
            if s["drop"] > kept[-1]["drop"]:
                kept[-1] = s
        else:
            kept.append(s)
    return kept


def bed_line_stepped(pos, zc, breaks, yn):
    """Piecewise least-squares bed through the channel low points, broken at the structure indices, lowered by yn."""
    zb = np.empty_like(zc)
    edges = [0] + [b + 1 for b in sorted(breaks)] + [len(zc)]
    for a, b in zip(edges[:-1], edges[1:]):
        if b - a >= 3:
            c = np.polyfit(pos[a:b], zc[a:b], 1)
            zb[a:b] = np.polyval(c, pos[a:b])
        else:
            zb[a:b] = np.median(zc[a:b])
    # 2026-12-10 (check G2): never above the local LiDAR low point. A straight line through a reach with a step (N06,
    # the tested weir's own step) ran 0.6-1.5 m above the river for 2 km downstream of the weir.
    zb = np.minimum(zb, zc)
    return zb - yn


def cut_section(offs, z, ic, level):
    """Indices kept: from the first point at/above level on the left to the first at/above level on the right."""
    lo = ic
    while lo > 0 and z[lo] < level:
        lo -= 1
    hi = ic
    while hi < len(z) - 1 and z[hi] < level:
        hi += 1
    return lo, hi, bool(z[lo] >= level), bool(z[hi] >= level)
