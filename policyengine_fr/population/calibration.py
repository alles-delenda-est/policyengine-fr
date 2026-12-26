"""Pure-NumPy Deville–Särndal (1992) bounded-logit damped Newton calibration."""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class CalibrationResult:
    """Output of bounded-logit damped Newton raking."""

    weights: np.ndarray
    ratios: np.ndarray
    converged: bool
    iterations: int
    max_rel_error: float


def _g_and_deriv(
    u: np.ndarray, lower: float, upper: float
) -> tuple[np.ndarray, np.ndarray]:
    """Bounded-logit link F(u) in (lower, upper) and derivative F'(u)."""
    span = upper - lower
    alpha = (upper - 1.0) / (1.0 - lower)
    exp_clip = np.clip(
        -u * span / ((upper - 1.0) * (1.0 - lower)) * span * 0.25, -40.0, 40.0
    )
    # Standard Deville–Särndal Case 4 (1992) logit parameterization:
    # A = (upper - lower) / ((1 - lower) * (upper - 1)) so F(0) = 1 and F'(0) = 1.
    a = span / ((1.0 - lower) * (upper - 1.0))
    z = np.clip(a * u, -40.0, 40.0)
    ez = np.exp(z)
    denom = 1.0 + ez / alpha
    # Rewrite cleanly: F(u) = (lower*(upper-1) + upper*(1-lower)*exp(a*u)) / ((upper-1) + (1-lower)*exp(a*u))
    # Numerator/denominator form that avoids overflow at large positive/negative z:
    _ = exp_clip
    sig = np.where(z >= 0.0, 1.0 / (1.0 + np.exp(-z)), np.exp(z) / (1.0 + np.exp(z)))
    num = lower * (upper - 1.0) * (1.0 - sig) + upper * (1.0 - lower) * sig
    den = (upper - 1.0) * (1.0 - sig) + (1.0 - lower) * sig
    f_u = num / den
    f_prime = (upper - 1.0) * (1.0 - lower) * span * sig * (1.0 - sig) * a / (den * den)
    return f_u, np.maximum(f_prime, 1e-12)


def rake_weights(
    w0: np.ndarray,
    X: np.ndarray,
    targets: np.ndarray,
    *,
    lower: float = 0.25,
    upper: float = 4.0,
    tol: float = 1e-6,
    max_iter: int = 200,
    ridge: float = 1e-8,
    mobility: np.ndarray | None = None,
) -> CalibrationResult:
    """Calibrate sample weights w = w0 * F(X @ lam) toward exact macro targets.

    Uses Deville–Särndal (1992) bounded-logit raking so weight multipliers remain
    strictly inside ``(lower, upper)``, solved via damped Newton with adaptive
    Tikhonov regularization and backtracking line search (pure NumPy, float64).

    ``mobility`` (one positive number per record, 1 by default) says how readily a weight
    moves: the 1/q of Deville and Särndal. Records with very large amounts would otherwise
    absorb most of any correction of a total.
    """
    if not (0.0 < lower < 1.0 < upper):
        raise ValueError(f"Expected 0 < lower < 1 < upper, got ({lower}, {upper})")

    w0_f = np.asarray(w0, dtype=np.float64)
    X_f = np.asarray(X, dtype=np.float64)
    t_f = np.asarray(targets, dtype=np.float64)

    if X_f.ndim != 2 or X_f.shape[0] != w0_f.size or X_f.shape[1] != t_f.size:
        raise ValueError("Incompatible shapes between w0, X, and targets")
    if np.any(w0_f <= 0.0):
        raise ValueError("Initial weights w0 must be strictly positive")

    q = np.ones_like(w0_f) if mobility is None else np.asarray(mobility, np.float64)
    if q.shape != w0_f.shape or np.any(q <= 0.0):
        raise ValueError("mobility must be one positive number per record")

    # Normalize each constraint column by max(|target|, 1.0) for conditioning & order invariance
    scales = np.maximum(np.abs(t_f), 1.0)
    Xs = X_f / scales[None, :]
    ts = t_f / scales

    lam = np.zeros(t_f.size, dtype=np.float64)
    k_dim = t_f.size
    converged = False
    max_rel = float("inf")
    it = 0

    for it in range(1, max_iter + 1):
        u = q * (Xs @ lam)
        f_u, f_prime = _g_and_deriv(u, lower, upper)
        w = w0_f * f_u
        est_s = Xs.T @ w
        res = est_s - ts
        max_rel = float(np.max(np.abs(res)))
        if max_rel <= tol:
            converged = True
            return CalibrationResult(
                weights=w,
                ratios=f_u,
                converged=True,
                iterations=it - 1,
                max_rel_error=max_rel,
            )

        # Jacobian J = Xs.T @ diag(w0 * f_prime) @ Xs
        w_deriv = w0_f * f_prime * q
        jac = (Xs.T * w_deriv[None, :]) @ Xs
        # Scale-invariant Tikhonov ridge
        diag_scale = np.maximum(np.diag(jac), 1e-12)
        step = np.linalg.solve(jac + ridge * np.diag(diag_scale), res)

        # Backtracking line search to guarantee monotone residual reduction
        res_norm = float(np.dot(res, res))
        alpha_ls = 1.0
        accepted = False
        while alpha_ls >= 2.0**-14:
            cand_lam = lam - alpha_ls * step
            cand_f, _ = _g_and_deriv(q * (Xs @ cand_lam), lower, upper)
            cand_res = (Xs.T @ (w0_f * cand_f)) - ts
            cand_norm = float(np.dot(cand_res, cand_res))
            if cand_norm < res_norm * (1.0 - 1e-6 * alpha_ls):
                lam = cand_lam
                accepted = True
                break
            alpha_ls *= 0.5

        if not accepted:
            # Increase ridge softly and take tiny gradient-like step before exiting
            step_fallback = np.linalg.solve(
                jac + 1e-3 * np.diag(diag_scale) + 1e-9 * np.eye(k_dim), res
            )
            lam = lam - 0.1 * step_fallback

    f_u, _ = _g_and_deriv(q * (Xs @ lam), lower, upper)
    w = w0_f * f_u
    max_rel = float(np.max(np.abs((Xs.T @ w) - ts)))
    converged = max_rel <= tol
    return CalibrationResult(
        weights=w,
        ratios=f_u,
        converged=converged,
        iterations=it,
        max_rel_error=max_rel,
    )
