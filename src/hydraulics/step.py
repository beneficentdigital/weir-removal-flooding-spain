"""1D steady subcritical standard-step solver with an inline weir (analysis-plan.md, Addendum 3).

Follows the HEC-RAS Hydraulic Reference Manual v5.0 (USACE 2016), SI units:
  - energy equation (2-1) with he = L*Sf + C*|a2 V2^2/2g - a1 V1^2/2g| (2-2)
  - discharge-weighted reach length (2-3): all three flow paths are the 100 m section spacing here,
    so L = 100 m exactly
  - conveyance K = (1/n) A R^(2/3) (2-4, 2-5) per subdivision: left overbank, channel, right overbank
  - alpha from (2-11); friction slope by average conveyance Sf = ((Q1+Q2)/(K1+K2))^2 (2-13)
  - iteration: tolerance 0.003 m; 2nd trial = 70 % of the 1st error; then secant (2-18); max 20;
    if no balance, the minimum-error trial is kept and compared with critical depth
  - critical depth: minimum specific energy, checked whenever Fr > 0.94 (subcritical profile)
  - inline weir: Q = C L H^1.5 (8-6) over the crest profile, H = upstream energy head;
    submergence by Villemonte (1947) in v1; v2 (Addendum 7): FHWA curve, Fig. 5-8; above 0.95 submergence
    the weir section is solved by the energy equation with the area below the crest blocked
  - downstream boundary: normal depth at the reach bed slope
"""
import numpy as np

G = 9.81
TOL, MAXIT = 0.003, 20
SUBM_MAX = 0.95


class Section:
    """Cross section as a ground polyline (y station, z) with bank stations yl, yr."""

    def __init__(self, y, z, yl, yr, n_lob, n_ch, n_rob, connected=False):
        self.y, self.z = np.asarray(y, float), np.asarray(z, float)
        self.yl, self.yr = yl, yr
        self.connected = connected
        ym = 0.5 * (self.y[1:] + self.y[:-1])
        # segment ownership: vertical bank walls (y == yl or yr) belong to the channel
        self.part = np.where(ym < yl, 0, np.where(ym > yr, 2, 1))
        self.n = np.array([n_lob, n_ch, n_rob])
        self.zmin = self.z.min()
        self.zch = self.z[(self.y >= yl) & (self.y <= yr)].min()  # channel invert (reporting only); solver bounds use zmin, the section low point (HEC-RAS)
        # Addendum 7, D1 (v2 only, connected=True): ground behind a higher point is not wetted until the water
        # overtops that point, as with HEC-RAS levee stations. barrier[i] = highest ground between the channel
        # invert and segment i; the segment takes water only when ws > barrier[i].
        self.barrier = np.full(len(self.y) - 1, -np.inf)
        self.levees = {}  # side -> (station, elevation), only for connected="levee"
        # 2026-12-10 (check H): HEC-RAS computes overbank conveyance separately for each wet stretch separated by
        # dry ground (matched exactly at N05 downstream end, Addendum 7 log). v2 ("levee") sections do the same.
        self.k_pieces = connected == "levee"
        if connected:
            inch = np.nonzero((self.y >= yl) & (self.y <= yr))[0]
            ic = inch[np.argmin(self.z[inch])]
            if connected == "levee":
                # 2026-12-10 (check H): exactly as HEC-RAS levee stations, one per side, so both models see the
                # same geometry. Per side: the lowest point cut off from the channel (lower than ground between it
                # and the channel); the levee is the highest point between the channel and it. Segments beyond the
                # levee take water only when ws > levee elevation; none before it are blocked.
                # 2026-12-10: HEC-RAS only accepts levees on the floodplain side of the bank stations (left levee
                # <= left bank, right levee >= right bank), so cut-off points and levees are searched outside the
                # channel only; the bank point itself may be the levee.
                for side, idx in (("L", np.arange(ic, -1, -1)), ("R", np.arange(ic, len(self.y)))):
                    run = np.maximum.accumulate(self.z[idx])
                    outside = self.y[idx] < yl if side == "L" else self.y[idx] > yr
                    at_or_out = self.y[idx] <= yl if side == "L" else self.y[idx] >= yr
                    cut_off = np.nonzero((self.z[idx] < run - 1e-9) & outside)[0]
                    if not len(cut_off):
                        continue
                    lowest = cut_off[np.argmin(self.z[idx][cut_off])]
                    cand = np.nonzero(at_or_out[:lowest])[0]
                    if not len(cand):
                        continue
                    j = idx[cand[np.argmax(self.z[idx][cand])]]
                    self.levees[side] = (float(self.y[j]), float(self.z[j]))
                    segs = np.arange(0, j) if side == "L" else np.arange(j, len(self.y) - 1)
                    self.barrier[segs] = self.z[j]
            else:  # True: any higher point between the channel and the segment (2026-12-09 version)
                for i in range(len(self.y) - 1):
                    self.barrier[i] = self.z[i + 1:ic + 1].max() if i < ic else self.z[ic:i + 1].max()
            self.zmin = self.zch

    def props(self, ws):
        """Area, wetted perimeter and top width per subdivision at water surface ws."""
        y1, y2, z1, z2 = self.y[:-1], self.y[1:], self.z[:-1], self.z[1:]
        d1, d2 = ws - z1, ws - z2
        dy = y2 - y1
        both = (d1 > 0) & (d2 > 0)
        one = (d1 > 0) ^ (d2 > 0)
        a = np.where(both, 0.5 * (d1 + d2) * dy, 0.0)
        p = np.where(both, np.hypot(dy, z2 - z1), 0.0)
        t = np.where(both, dy, 0.0)
        # partly wet segment: wet triangle
        dw = np.where(one, np.maximum(d1, d2), 0.0)
        dd = np.abs(d1 - d2)
        frac = np.where(one & (dd > 0), dw / np.where(dd > 0, dd, 1), 0.0)
        a += np.where(one, 0.5 * dw * dy * frac, 0.0)
        p += np.where(one, np.hypot(dy, z2 - z1) * frac, 0.0)
        t += np.where(one, dy * frac, 0.0)
        if self.connected:
            wet = ws > self.barrier
            a, p, t = a * wet, p * wet, t * wet
        A = np.bincount(self.part, a, 3)
        P = np.bincount(self.part, p, 3)
        T = np.bincount(self.part, t, 3)
        self._seg = (a, p)
        return A, P, T

    def hyd(self, ws, Q):
        A, P, T = self.props(ws)
        K = np.where(P > 0, (1 / self.n) * A * np.where(P > 0, A / np.where(P > 0, P, 1), 0) ** (2 / 3), 0.0)
        if self.k_pieces:
            a, p = self._seg
            wet = a > 0
            # piece id: a new piece starts at each wet segment after a dry one or a subdivision change
            start = wet & np.r_[True, ~wet[:-1] | (self.part[1:] != self.part[:-1])]
            gid = np.cumsum(start) - 1
            ng = int(gid[-1]) + 1 if start.any() else 0
            if ng:
                ag = np.bincount(gid[wet], a[wet], ng)
                pg = np.bincount(gid[wet], p[wet], ng)
                sg = np.bincount(gid[wet], self.part[wet], ng) / np.maximum(np.bincount(gid[wet], None, ng), 1)
                sub = np.rint(sg).astype(int)
                kg = np.where(pg > 0, ag * (ag / np.where(pg > 0, pg, 1)) ** (2 / 3), 0.0) / self.n[sub]
                kp = np.bincount(sub, kg, 3)
                K[0], K[2] = kp[0], kp[2]
        At, Kt, Tt = A.sum(), K.sum(), T.sum()
        ok = A > 0
        alpha = At ** 2 * np.sum(K[ok] ** 3 / A[ok] ** 2) / Kt ** 3 if Kt > 0 else 1.0  # (2-11)
        V = Q / At if At > 0 else np.inf
        hv = alpha * V ** 2 / (2 * G)
        fr = V / np.sqrt(G * At / Tt) if Tt > 0 else np.inf
        return dict(A=At, K=Kt, T=Tt, alpha=alpha, hv=hv, fr=fr, Asub=A, Ksub=K, Tsub=T)


def critical_ws(sec, Q, top=None):
    """Water surface of minimum specific energy (grid search then golden-section refinement).
    2026-12-10 (Addendum 7 log), as HEC-RAS (Hydraulic Ref. Manual CPD-69 App. C-4 "the lowest valid minimum", and its
    picks in run 16): with several local minima, the lowest one not at a break caused by overtopping a levee; if all
    are at breaks, the lowest one."""
    lo = sec.zmin + 0.01
    hi = top if top is not None else sec.zmin + 30
    grid = np.linspace(lo, hi, 300)
    E = np.array([w + sec.hyd(w, Q)["hv"] for w in grid])
    energy = lambda w: w + sec.hyd(w, Q)["hv"]
    loc = [i for i in range(1, len(grid) - 1) if E[i] <= E[i - 1] and E[i] <= E[i + 1]] or [int(np.argmin(E))]
    g = (np.sqrt(5) - 1) / 2
    found = []
    for i in loc:
        a, b = grid[max(i - 1, 0)], grid[min(i + 1, len(grid) - 1)]
        for _ in range(40):
            c, d = b - g * (b - a), a + g * (b - a)
            if energy(c) < energy(d):
                b = d
            else:
                a = c
        # where a levee is just overtopped the area jumps and the energy drops in a step; the midpoint could sit just
        # below the step (N05: Fr 6, velocity head 75 m), so take the lowest-energy point of the final bracket
        w = min((a, 0.5 * (a + b), b), key=energy)
        found.append((energy(w), w))
    tol = 1.5 * (grid[1] - grid[0])
    breaks = [z for _, z in getattr(sec, "levees", {}).values()]
    valid = [f for f in found if all(abs(f[1] - z) > tol for z in breaks)]
    return min(w for _, w in (valid or found))


def normal_ws(sec, Q, S):
    lo, hi = sec.zmin + 1e-3, sec.zmin + 60
    for _ in range(80):
        m = 0.5 * (lo + hi)
        if sec.hyd(m, Q)["K"] * np.sqrt(S) < Q:
            lo = m
        else:
            hi = m
    return 0.5 * (lo + hi)


def step(sec1, ws1, sec2, Q, L, cc, ce, robust=False):
    """Standard step from downstream section 1 (known ws1) to upstream section 2. Returns ws2, info.
    robust (v2, Addendum 7): if the secant trials fail or end at/below critical depth, look for the subcritical
    root by bisection above critical depth before falling back to critical (v1 fell back to critical even when a
    subcritical balance existed: up to 1 m too low in the synthetic tests)."""
    h1 = sec1.hyd(ws1, Q)

    def computed(ws2):
        h2 = sec2.hyd(ws2, Q)
        sf = ((Q + Q) / (h1["K"] + h2["K"])) ** 2  # (2-13)
        dhv = h2["hv"] - h1["hv"]
        C = cc if dhv < 0 else ce  # velocity head increasing downstream -> contraction
        he = L * sf + C * abs(dhv)  # (2-2)
        return ws1 + h1["hv"] + he - h2["hv"]  # (2-1)

    # first trial: carry the downstream depth above the channel invert to the upstream section
    trials = [max(ws1 + (sec2.zmin - sec1.zmin), sec2.zmin + 0.05)]
    errs = []
    for it in range(MAXIT):
        wa = trials[-1]
        wc = computed(wa)
        errs.append(wa - wc)
        if abs(errs[-1]) < TOL:
            break
        if it == 0:
            nxt = wa - 0.7 * errs[-1]  # 70 % of the first error
        else:
            w0, w1, e0, e1 = trials[-2], trials[-1], errs[-2], errs[-1]
            nxt = w1 - e1 * (w0 - w1) / (e0 - e1) if e0 != e1 else w1 - 0.7 * e1  # secant (2-18)
            # manual: change limited to 50 % of the assumed depth
            dep = w1 - sec2.zmin
            nxt = np.clip(nxt, w1 - 0.5 * dep, w1 + 0.5 * dep)
        trials.append(max(nxt, sec2.zmin + 0.01))
    converged = abs(errs[-1]) < TOL
    ws2 = trials[-1] if converged else trials[int(np.argmin(np.abs(errs)))]
    crit = False
    if robust:
        if converged and sec2.hyd(ws2, Q)["fr"] <= 0.94:
            return ws2, dict(converged=True, critical=False, iters=len(errs))
        wcr = critical_ws(sec2, Q)
        if converged and ws2 >= wcr:
            return ws2, dict(converged=True, critical=False, iters=len(errs))
        f = lambda w: w - computed(w)
        lo, hi = wcr, wcr + 1.0
        while f(hi) < 0 and hi < wcr + 60:
            hi = wcr + 2 * (hi - wcr)
        if f(lo) < 0 < f(hi):
            for _ in range(60):
                m = 0.5 * (lo + hi)
                lo, hi = (m, hi) if f(m) < 0 else (lo, m)
            return 0.5 * (lo + hi), dict(converged=True, critical=False, iters=len(errs) + 60)
        return wcr, dict(converged=False, critical=True, iters=len(errs))
    if not converged or sec2.hyd(ws2, Q)["fr"] > 0.94:
        wcr = critical_ws(sec2, Q)
        if ws2 < wcr or not converged:
            if not converged and ws2 >= wcr:
                pass  # keep minimum-error trial above critical
            else:
                ws2, crit = wcr, True
    return ws2, dict(converged=converged, critical=crit, iters=len(errs))


def ws_from_energy(sec, Q, eg):
    """Subcritical water surface with total energy eg (critical depth if eg is below the critical energy)."""
    # 2026-12-10 (check H): critical depth is searched without the eg cap. With the cap, an eg below the section's
    # critical energy (possible since the weir search may start below the crest, N05 existing structure) returned
    # the search's lower bound, a near-empty section.
    wcr = critical_ws(sec, Q)
    lo, hi = wcr, eg
    if lo + sec.hyd(lo, Q)["hv"] >= eg:
        return wcr
    for _ in range(60):
        m = 0.5 * (lo + hi)
        if m + sec.hyd(m, Q)["hv"] < eg:
            lo = m
        else:
            hi = m
    return 0.5 * (lo + hi)


# Addendum 7: FHWA (Bradley 1978) submergence curve for broad-crested weirs, HEC-RAS 5.0 Reference Manual Fig. 5-8,
# digitised by eye (submergence ratio, discharge reduction factor); linear in between.
FHWA_R = np.array([0.0, 0.76, 0.84, 0.88, 0.90, 0.92, 0.94, 0.96, 0.98, 0.994, 1.0])
FHWA_F = np.array([1.0, 1.00, 0.985, 0.958, 0.928, 0.878, 0.82, 0.72, 0.575, 0.40, 0.0])


def subm_factor(r, method):
    """method True or "villemonte": Villemonte (1947) (v1; HEC-RAS uses it for sharp-crested weirs only);
    "fhwa": Fig. 5-8 curve (HEC-RAS, broad-crested); False/None: free flow."""
    r = np.clip(r, 0, 1)
    if method is True or method == "villemonte":
        return np.where(r < 1, (1 - r ** 1.5) ** 0.385, 0)
    if method == "fhwa":
        return np.interp(r, FHWA_R, FHWA_F)
    return np.ones_like(r)


def weir_q(eg, ws_tail, crest_y, crest_z, C, submergence):
    """Flow over the crest profile for upstream energy eg and tailwater ws_tail; also the main-crest submergence."""
    dy = np.gradient(crest_y)
    H = np.maximum(eg - crest_z, 0)
    q = C * dy * H ** 1.5  # (8-6), per strip
    hd = np.maximum(ws_tail - crest_z, 0)
    r = np.where(H > 0, hd / np.where(H > 0, H, 1), 0)
    if submergence:
        q = q * subm_factor(r, submergence)
    return q.sum()


def weir_upstream_ws(sec_up, sec_tail, ws_tail, Q, crest_z_ch, C, submergence, L, cc=0.3, ce=0.5, layout="v1",
                     energy_floor=True, span=None):
    """Upstream water surface at an inline weir. Returns ws, mode.
    layout "v1": the weir is at the headwater section, whose channel is blocked below the crest (as run in v1).
    layout "v2" (Addendum 7, HEC-RAS ch. 8 layout): the weir lies between the headwater section (unblocked) and the
    tailwater section; the energy branch steps tail -> structure section (blocked) over L/2 -> headwater over L/2."""
    # crest profile: the upstream section ground, raised to the crest across the main channel
    # strip midpoints, 0.5 m strips (Addendum 7: the old 1 m grid included both end points and made a
    # 20 m crest 21 m long)
    y = np.arange(sec_up.y[0] + 0.25, sec_up.y[-1], 0.5)
    zg = _ground_at(sec_up, y)
    # span (2026-12-10): stations the crest covers; default the bank stations. v2 sites pass the wetted river
    # width from LiDAR (Addendum 7 log), which can be wider than the modelled channel.
    ya, yb = span if span is not None else (sec_up.yl, sec_up.yr)
    inch = (y >= ya) & (y <= yb)
    cz = np.where(inch, np.maximum(zg, crest_z_ch), zg)

    # energy-equation solution with the area below the crest blocked (drowned weir / lower bound)
    blocked = blocked_section(sec_up, crest_z_ch, span)
    if layout == "v2":
        ws_struct, _ = step(sec_tail, ws_tail, blocked, Q, L / 2, cc, ce, robust=True)
        ws_energy, _ = step(blocked, ws_struct, sec_up, Q, L / 2, cc, ce, robust=True)
    else:
        ws_energy, _ = step(sec_tail, ws_tail, blocked, Q, L, cc, ce)

    # 2026-12-10 (check H): the search starts at the LOWEST point of the crest profile, not at the main crest.
    # Where floodplain ground beside the weir is lower than the crest, water passes around the weir over that
    # ground (as in HEC-RAS); starting at the crest forced the upstream level up to the crest (N06 P2.5).
    # 2026-12-10 (run 16, Addendum 7 log): a crest strip behind a levee of the headwater section takes flow only
    # once the energy level is above that levee (as HEC-RAS: N05 existing structure at low flows)
    lev = np.full(len(y), -np.inf)
    for side, (ys, zs) in getattr(sec_up, "levees", {}).items():
        lev = np.where((y < ys) if side == "L" else (y > ys), np.maximum(lev, zs), lev)

    def reach(e):  # crest strips that take water at energy level e (e = -inf: those not behind a levee)
        return np.where((e > lev) | ~np.isfinite(lev), cz, np.inf)

    lo, hi = (reach(-np.inf).min() if layout == "v2" else crest_z_ch) + 1e-4, crest_z_ch + 40
    lo = min(lo, hi - 1)
    for _ in range(80):
        m = 0.5 * (lo + hi)
        if weir_q(m, ws_tail, y, reach(m), C, submergence) < Q:
            lo = m
        else:
            hi = m
    eg = 0.5 * (lo + hi)
    H = eg - crest_z_ch
    r = max(ws_tail - crest_z_ch, 0) / H if H > 0 else 0.0
    ws_weir = ws_from_energy(sec_up, Q, eg)
    if submergence and r > SUBM_MAX:
        return ws_energy, "energy (drowned)"
    # v2 keeps the rule below. HEC-RAS switches to the energy method only above 0.95 submergence (5-22), but advises
    # the energy method where the structure is at floodplain ground level with much overbank flow or high tailwater
    # (perched / low-water bridges, 5-26 to 5-27). With the crest at ground level across the floodplain, the weir
    # equation alone gave water up to 0.4 m LOWER than no weir in the synthetic tests (Addendum 7 log).
    # v2: the weir equation controls alone only if EVERY strip carrying flow is free (tailwater below that strip's
    # crest). Judging by the main crest only (2026-12-09 morning) let ground-level floodplain strips that were
    # already drowned act as lossless spillways: at Badajoz the effect fell to ~0.1 m then jumped to ~0.8 m between
    # neighbouring flows (Addendum 7 log).
    czr = reach(eg)
    flowing = eg > czr
    if layout == "v2" and not np.any(flowing & (ws_tail > czr)):
        return ws_weir, "weir"
    if energy_floor and ws_weir < ws_energy:
        return ws_energy, "energy (weir below energy solution)"
    return ws_weir, "weir" + (" submerged" if r > 0 and submergence else "")


def _ground_at(sec, y):
    # the section polyline has duplicate stations at the banks; interpolate the outer ground there
    z = np.empty_like(y)
    for k, yy in enumerate(y):
        i = np.searchsorted(sec.y, yy, side="right") - 1
        i = min(max(i, 0), len(sec.y) - 2)
        y1, y2 = sec.y[i], sec.y[i + 1]
        z[k] = sec.z[i] if y2 == y1 else sec.z[i] + (sec.z[i + 1] - sec.z[i]) * (yy - y1) / (y2 - y1)
    return z


def blocked_section(sec, crest, span=None):
    z = sec.z.copy()
    ya, yb = span if span is not None else (sec.yl, sec.yr)
    inch = (sec.y >= ya) & (sec.y <= yb)
    z[inch] = np.maximum(z[inch], crest)
    if not sec.connected:
        return Section(sec.y, z, sec.yl, sec.yr, *sec.n)
    # 2026-12-10 (check H): keep the ORIGINAL section's levees. Recomputing them on the blocked section made the
    # weir crest itself a "levee" that cut off the floodplain around the weir (N06 P2.5: +0.6 m too high from
    # Q 99 up). HEC-RAS likewise keeps the section's levee stations at the structure.
    b = Section(sec.y, z, sec.yl, sec.yr, *sec.n)
    b.connected, b.barrier, b.levees = sec.connected, sec.barrier.copy(), dict(sec.levees)
    b.k_pieces = sec.k_pieces
    open_seg = ~np.isfinite(b.barrier)  # segments wetted without overtopping a levee
    pts = np.zeros(len(z), bool)
    pts[:-1] |= open_seg
    pts[1:] |= open_seg
    b.zmin = z[pts].min()
    return b


def profile(secs, Q, S_bed, L=100.0, weir=None, cc=0.1, ce=0.3, v2=False):
    """Water surfaces for sections ordered upstream -> downstream.
    weir = dict(k=index of the section at the weir, crest=elev, C=..., submergence=bool) or None,
    or (v2, Addendum 7 D2) a list of such dicts: several weirs in the reach."""
    n = len(secs)
    ws = np.full(n, np.nan)
    info = [None] * n
    weirs = {} if weir is None else {w["k"]: w for w in (weir if isinstance(weir, (list, tuple)) else [weir])}
    ws[-1] = normal_ws(secs[-1], Q, S_bed)
    info[-1] = "normal depth"
    for k in range(n - 2, -1, -1):
        if k in weirs:
            w = weirs[k]
            ws[k], info[k] = weir_upstream_ws(secs[k], secs[k + 1], ws[k + 1], Q, w["crest"], w["C"],
                                             w["submergence"], L, layout=w.get("layout", "v1"),
                                             energy_floor=w.get("energy_floor", True), span=w.get("span"))
        else:
            c1, c2 = (0.3, 0.5) if (k + 1) in weirs else (cc, ce)
            ws[k], inf = step(secs[k + 1], ws[k + 1], secs[k], Q, L, c1, c2, robust=v2)
            info[k] = "critical" if inf["critical"] else ("ok" if inf["converged"] else "unbalanced")
    return ws, info
