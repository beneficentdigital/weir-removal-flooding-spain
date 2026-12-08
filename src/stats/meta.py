"""Random- and mixed-effects meta-analysis, copied from Viechtbauer (2010), J. Stat. Softw. 36(3)
("Conducting Meta-Analyses in R with the metafor Package"; read in full 2026-12-03).

Paper -> code:
  Eq. 1-2  y_i = theta_i + e_i, e_i ~ N(0, v_i) (v_i known); theta_i = mu + u_i, u_i ~ N(0, tau^2).
  Eq. 3    mixed-effects model (meta-regression): theta_i = b0 + b1 x_i1 + ... + u_i.
  2.4      two steps: estimate tau^2, then weighted least squares with w_i = 1 / (v_i + tau^2).
  3.3      tau^2 by REML (the package default; "approximately unbiased and quite efficient").
  3.6      REML by Fisher scoring, start = Hedges estimator, stop when the change is < 1e-5, at most 100
           iterations, step halving keeps tau^2 >= 0.
  3.3/3.4  Knapp & Hartung (2003) adjustment: coefficients tested against t with k - p df, so intervals
           account for the uncertainty in tau^2 (3.6: without it "confidence intervals ... not wide enough").
           Standard errors scaled by s^2 = sum w_i (y_i - fitted_i)^2 / (k - p) (Knapp & Hartung 2003).
  3.4      Cochran's Q (QE for residual heterogeneity) and I^2 reported.
Checked against the paper's own BCG vaccine results (test_meta.py).
"""
import numpy as np
from scipy import stats


def _wls(y, v, X, tau2):
    w = 1.0 / (v + tau2)
    XtWX = X.T @ (X * w[:, None])
    cov = np.linalg.inv(XtWX)
    b = cov @ (X.T @ (w * y))
    return b, cov, w


def _hedges(y, v, X):
    """Hedges (method of moments, OLS-based) estimator: start value for REML (paper 3.6)."""
    k, p = X.shape
    H = X @ np.linalg.pinv(X.T @ X) @ X.T
    e = y - H @ y
    return max(0.0, (e @ e - np.sum(v * (1 - np.diag(H)))) / (k - p))


def reml_tau2(y, v, X, tol=1e-5, maxiter=100):
    tau2 = _hedges(y, v, X)
    for _ in range(maxiter):
        w = 1.0 / (v + tau2)
        W = np.diag(w)
        P = W - W @ X @ np.linalg.inv(X.T @ W @ X) @ X.T @ W
        Py = P @ y
        score = 0.5 * (Py @ Py - np.trace(P))
        info = 0.5 * np.trace(P @ P)
        step = score / info
        new = tau2 + step
        while new < 0:  # step halving
            step /= 2
            new = tau2 + step
            if abs(step) < tol:
                new = 0.0
                break
        if abs(new - tau2) < tol:
            return new
        tau2 = new
    return tau2


def rma(y, v, mods=None, knha=True, level=0.95):
    """Fit the random-effects model (mods None) or mixed-effects meta-regression (mods: k x p' array).
    Returns dict with coefficients, se, ci, p, tau2, QE, I2, k, df."""
    y, v = np.asarray(y, float), np.asarray(v, float)
    k = len(y)
    X = np.ones((k, 1)) if mods is None else np.column_stack([np.ones(k), np.asarray(mods, float)])
    p = X.shape[1]
    tau2 = reml_tau2(y, v, X)
    b, cov, w = _wls(y, v, X, tau2)
    # residual heterogeneity QE uses fixed-effects weights 1/v_i
    bF, _, wF = _wls(y, v, X, 0.0)
    QE = float(np.sum(wF * (y - X @ bF) ** 2))
    if knha:
        s2 = float(np.sum(w * (y - X @ b) ** 2) / (k - p))
        cov = cov * s2
        dist, df = stats.t(k - p), k - p
    else:
        dist, df = stats.norm(), None
    se = np.sqrt(np.diag(cov))
    q = dist.ppf(0.5 + level / 2)
    stat = b / se
    pval = 2 * dist.sf(np.abs(stat))
    # I^2 (random-effects model only; Higgins & Thompson 2002 via typical sampling variance)
    vt = (k - 1) * np.sum(wF) / (np.sum(wF) ** 2 - np.sum(wF ** 2)) if p == 1 else np.nan
    I2 = 100 * tau2 / (tau2 + vt) if p == 1 else np.nan
    return {"b": b, "se": se, "ci_lb": b - q * se, "ci_ub": b + q * se, "stat": stat, "pval": pval,
            "tau2": tau2, "QE": QE, "QE_df": k - p, "QE_p": float(stats.chi2(k - p).sf(QE)), "I2": I2,
            "k": k, "df": df, "cov": cov}
