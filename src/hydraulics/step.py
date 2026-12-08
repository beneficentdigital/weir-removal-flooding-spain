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
    submergence by Villemonte (1947), Q/Qfree = (1 - (hd/H)^1.5)^0.385; above 0.95 submergence
    the weir section is solved by the energy equation with the area below the crest blocked
  - downstream boundary: normal depth at the reach bed slope
"""
import numpy as np

G = 9.81
TOL, MAXIT = 0.003, 20
SUBM_MAX = 0.95


class Section:
    """Cross section as a ground polyline (y station, z) with bank stations yl, yr."""

    def __init__(self, y, z, yl, yr, n_lob, n_ch, n_rob):
        self.y, self.z = np.asarray(y, float), np.asarray(z, float)
        self.yl, self.yr = yl, yr
        ym = 0.5 * (self.y[1:] + self.y[:-1])
        # segment ownership: vertical bank walls (y == yl or yr) belong to the channel
        self.part = np.where(ym < yl, 0, np.where(ym > yr, 2, 1))
        self.n = np.array([n_lob, n_ch, n_rob])
        self.zmin = self.z.min()
        self.zch = self.z[(self.y >= yl) & (self.y <= yr)].min()  # channel invert (reporting only); solver bounds use zmin, the section low point (HEC-RAS)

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
        A = np.bincount(self.part, a, 3)
        P = np.bincount(self.part, p, 3)
        T = np.bincount(self.part, t, 3)
        return A, P, T

    def hyd(self, ws, Q):
        A, P, T = self.props(ws)
        K = np.where(P > 0, (1 / self.n) * A * np.where(P > 0, A / np.where(P > 0, P, 1), 0) ** (2 / 3), 0.0)
        At, Kt, Tt = A.sum(), K.sum(), T.sum()
        ok = A > 0
        alpha = At ** 2 * np.sum(K[ok] ** 3 / A[ok] ** 2) / Kt ** 3 if Kt > 0 else 1.0  # (2-11)
        V = Q / At if At > 0 else np.inf
        hv = alpha * V ** 2 / (2 * G)
        fr = V / np.sqrt(G * At / Tt) if Tt > 0 else np.inf
        return dict(A=At, K=Kt, T=Tt, alpha=alpha, hv=hv, fr=fr, Asub=A, Ksub=K, Tsub=T)


def critical_ws(sec, Q, top=None):
    """Water surface of minimum specific energy (grid search then golden-section refinement)."""
    lo = sec.zmin + 0.01
    hi = top if top is not None else sec.zmin + 30
    grid = np.linspace(lo, hi, 300)
    E = np.array([w + sec.hyd(w, Q)["hv"] for w in grid])
    i = int(np.argmin(E))
    a, b = grid[max(i - 1, 0)], grid[min(i + 1, len(grid) - 1)]
    g = (np.sqrt(5) - 1) / 2
    for _ in range(40):
        c, d = b - g * (b - a), a + g * (b - a)
        if c + sec.hyd(c, Q)["hv"] < d + sec.hyd(d, Q)["hv"]:
            b = d
        else:
            a = c
    return 0.5 * (a + b)


def normal_ws(sec, Q, S):
    lo, hi = sec.zmin + 1e-3, sec.zmin + 60
    for _ in range(80):
        m = 0.5 * (lo + hi)
        if sec.hyd(m, Q)["K"] * np.sqrt(S) < Q:
            lo = m
        else:
            hi = m
    return 0.5 * (lo + hi)


def step(sec1, ws1, sec2, Q, L, cc, ce):
    """Standard step from downstream section 1 (known ws1) to upstream section 2. Returns ws2, info."""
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
    if not converged or sec2.hyd(ws2, Q)["fr"] > 0.94:
        wcr = critical_ws(sec2, Q)
        if ws2 < wcr or not converged:
            if not converged and ws2 >= wcr:
                pass  # keep minimum-error trial above critical
            else:
                ws2, crit = wcr, True
    return ws2, dict(converged=converged, critical=crit, iters=len(errs))


def ws_from_energy(sec, Q, eg):
    """Subcritical water surface with total energy eg."""
    wcr = critical_ws(sec, Q, top=eg)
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


def weir_q(eg, ws_tail, crest_y, crest_z, C, submergence):
    """Flow over the crest profile for upstream energy eg and tailwater ws_tail; also the main-crest submergence."""
    dy = np.gradient(crest_y)
    H = np.maximum(eg - crest_z, 0)
    q = C * dy * H ** 1.5  # (8-6), per strip
    hd = np.maximum(ws_tail - crest_z, 0)
    r = np.where(H > 0, hd / np.where(H > 0, H, 1), 0)
    if submergence:
        q = q * np.where(r < 1, (1 - np.clip(r, 0, 1) ** 1.5) ** 0.385, 0)
    return q.sum()


def weir_upstream_ws(sec_up, sec_tail, ws_tail, Q, crest_z_ch, C, submergence, L, cc=0.3, ce=0.5):
    """Upstream water surface at an inline weir. Returns ws, mode."""
    # crest profile: the upstream section ground, raised to the crest across the main channel
    y = np.arange(sec_up.y[0], sec_up.y[-1] + 0.5, 1.0)
    zg = _ground_at(sec_up, y)
    inch = (y >= sec_up.yl) & (y <= sec_up.yr)
    cz = np.where(inch, np.maximum(zg, crest_z_ch), zg)

    # energy-equation solution with the area below the crest blocked (drowned weir / lower bound)
    blocked = blocked_section(sec_up, crest_z_ch)
    ws_energy, _ = step(sec_tail, ws_tail, blocked, Q, L, cc, ce)

    lo, hi = crest_z_ch + 1e-4, crest_z_ch + 40
    for _ in range(80):
        m = 0.5 * (lo + hi)
        if weir_q(m, ws_tail, y, cz, C, submergence) < Q:
            lo = m
        else:
            hi = m
    eg = 0.5 * (lo + hi)
    H = eg - crest_z_ch
    r = max(ws_tail - crest_z_ch, 0) / H
    ws_weir = ws_from_energy(sec_up, Q, eg)
    if submergence and r > SUBM_MAX:
        return ws_energy, "energy (drowned)"
    if ws_weir < ws_energy:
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


def blocked_section(sec, crest):
    z = sec.z.copy()
    inch = (sec.y >= sec.yl) & (sec.y <= sec.yr)
    z[inch] = np.maximum(z[inch], crest)
    return Section(sec.y, z, sec.yl, sec.yr, *sec.n)


def profile(secs, Q, S_bed, L=100.0, weir=None, cc=0.1, ce=0.3):
    """Water surfaces for sections ordered upstream -> downstream.
    weir = dict(k=index of the section at the weir, crest=elev, C=..., submergence=bool) or None."""
    n = len(secs)
    ws = np.full(n, np.nan)
    info = [None] * n
    ws[-1] = normal_ws(secs[-1], Q, S_bed)
    info[-1] = "normal depth"
    for k in range(n - 2, -1, -1):
        if weir is not None and k == weir["k"]:
            ws[k], info[k] = weir_upstream_ws(secs[k], secs[k + 1], ws[k + 1], Q, weir["crest"], weir["C"],
                                             weir["submergence"], L)
        else:
            c1, c2 = (0.3, 0.5) if weir is not None and k == weir["k"] - 1 else (cc, ce)
            ws[k], inf = step(secs[k + 1], ws[k + 1], secs[k], Q, L, c1, c2)
            info[k] = "critical" if inf["critical"] else ("ok" if inf["converged"] else "unbalanced")
    return ws, info
