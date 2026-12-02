"""1,180-slice Pareto-tail quantile grid and monotone PCHIP + Pareto interpolator.

Partition of [0, 1):
- 990 body slices of width 0.001   covering P0–P99   ([0.000, 0.990))
-  90 upper slices of width 0.0001 covering P99–P99.9 ([0.990, 0.999))
- 100 tail slices of width 0.00001 covering P99.9–P100 ([0.999, 1.000])
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np


@dataclass(frozen=True)
class QuantileGrid:
    """Exact partition of the household income distribution into 1,180 slices."""

    p_lo: np.ndarray
    p_hi: np.ndarray
    mass: np.ndarray
    p_mid: np.ndarray
    tier: np.ndarray  # 0=body (0.1%), 1=top1_ex_01 (0.01%), 2=top01 (0.001%)

    @property
    def n_slices(self) -> int:
        return int(self.mass.size)


def build_quantile_grid() -> QuantileGrid:
    """Construct the exact 1,180-slice Pareto-tail grid (total mass == 1.0)."""
    lo_body = np.arange(990, dtype=np.float64) / 1_000.0
    hi_body = np.arange(1, 991, dtype=np.float64) / 1_000.0
    mass_body = np.full(990, 1.0 / 1_000.0, dtype=np.float64)

    lo_mid = 0.99 + np.arange(90, dtype=np.float64) / 10_000.0
    hi_mid = 0.99 + np.arange(1, 91, dtype=np.float64) / 10_000.0
    mass_mid = np.full(90, 1.0 / 10_000.0, dtype=np.float64)

    lo_top = 0.999 + np.arange(100, dtype=np.float64) / 100_000.0
    hi_top = 0.999 + np.arange(1, 101, dtype=np.float64) / 100_000.0
    hi_top[-1] = 1.0
    mass_top = np.full(100, 1.0 / 100_000.0, dtype=np.float64)

    p_lo = np.concatenate([lo_body, lo_mid, lo_top])
    p_hi = np.concatenate([hi_body, hi_mid, hi_top])
    mass = np.concatenate([mass_body, mass_mid, mass_top])
    p_mid = 0.5 * (p_lo + p_hi)
    tier = np.concatenate(
        [
            np.zeros(990, dtype=np.int32),
            np.ones(90, dtype=np.int32),
            np.full(100, 2, dtype=np.int32),
        ]
    )
    return QuantileGrid(p_lo=p_lo, p_hi=p_hi, mass=mass, p_mid=p_mid, tier=tier)


def _pchip_slopes(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Compute monotone-preserving Fritsch–Carlson slopes in pure NumPy."""
    n = x.size
    if n < 2:
        return np.zeros_like(y)
    h = np.diff(x)
    delta = np.diff(y) / h
    d = np.zeros(n, dtype=np.float64)
    if n == 2:
        d[:] = delta[0]
        return d

    for k in range(1, n - 1):
        if delta[k - 1] * delta[k] > 0.0:
            w1 = 2.0 * h[k] + h[k - 1]
            w2 = h[k] + 2.0 * h[k - 1]
            d[k] = (w1 + w2) / (w1 / delta[k - 1] + w2 / delta[k])
        else:
            d[k] = 0.0

    def _edge_slope(h0: float, h1: float, d0: float, d1: float) -> float:
        slope = ((2.0 * h0 + h1) * d0 - h0 * d1) / (h0 + h1)
        if np.sign(slope) != np.sign(d0):
            return 0.0
        if np.sign(d0) != np.sign(d1) and abs(slope) > abs(3.0 * d0):
            return 3.0 * d0
        return float(slope)

    d[0] = _edge_slope(h[0], h[1], delta[0], delta[1])
    d[-1] = _edge_slope(h[-1], h[-2], delta[-1], delta[-2])
    return d


def pchip_interpolate(
    x_knots: np.ndarray, y_knots: np.ndarray, x_eval: np.ndarray
) -> np.ndarray:
    """Evaluate monotone piecewise-cubic Hermite interpolator in pure NumPy."""
    x = np.asarray(x_knots, dtype=np.float64)
    y = np.asarray(y_knots, dtype=np.float64)
    xq = np.clip(np.asarray(x_eval, dtype=np.float64), x[0], x[-1])
    d = _pchip_slopes(x, y)

    idx = np.clip(np.searchsorted(x, xq, side="right") - 1, 0, x.size - 2)
    h = x[idx + 1] - x[idx]
    t = (xq - x[idx]) / h
    t2 = t * t
    t3 = t2 * t

    h00 = 2.0 * t3 - 3.0 * t2 + 1.0
    h10 = t3 - 2.0 * t2 + t
    h01 = -2.0 * t3 + 3.0 * t2
    h11 = t3 - t2
    return h00 * y[idx] + h10 * h * d[idx] + h01 * y[idx + 1] + h11 * h * d[idx + 1]


# Insee Filosofi-anchored French living-standard curve (EUR/year per UC, 2025 base)
# spliced onto a Pareto Type-I tail at p_splice = 0.99 with shape alpha > 1.
_BODY_KNOTS_P = np.array(
    [
        0.00,
        0.01,
        0.05,
        0.10,
        0.20,
        0.30,
        0.40,
        0.50,
        0.60,
        0.70,
        0.80,
        0.90,
        0.95,
        0.98,
        0.99,
    ],
    dtype=np.float64,
)
_BODY_KNOTS_Y = np.array(
    [
        5_700.0,
        11_200.0,
        14_100.0,
        16_600.0,
        20_600.0,
        23_500.0,
        26_200.0,
        28_900.0,
        31_700.0,
        34_800.0,
        38_600.0,
        44_200.0,
        52_200.0,
        66_500.0,
        85_000.0,
    ],
    dtype=np.float64,
)

PARETO_SPLICE_P = 0.99
PARETO_ALPHA = (
    2.70  # strictly > 1 so conditional tail means E[Y | p > 0.99999] are finite
)


def slice_conditional_mean_living_standard(
    grid: QuantileGrid,
    *,
    alpha: float = PARETO_ALPHA,
    y_splice: float = float(_BODY_KNOTS_Y[-1]),
) -> np.ndarray:
    """Return exact strictly increasing conditional slice means across all 1,180 slices.

    - Body (`p < 0.99`): 6-point Gauss–Legendre integral over PCHIP spline.
    - Upper tail (`p >= 0.99`): closed-form Pareto integral with finite mean (`alpha > 1`).
    """
    if alpha <= 1.0:
        raise ValueError(
            f"Pareto shape alpha must exceed 1.0 for finite mean, got {alpha}"
        )

    out = np.empty(grid.n_slices, dtype=np.float64)
    body_mask = grid.p_lo < PARETO_SPLICE_P
    gl_nodes, gl_weights = np.polynomial.legendre.leggauss(6)
    u_pts = 0.5 * (gl_nodes + 1.0)
    w_pts = 0.5 * gl_weights

    p_eval_body = (
        grid.p_lo[body_mask, None]
        + (grid.p_hi[body_mask, None] - grid.p_lo[body_mask, None]) * u_pts[None, :]
    )
    y_eval_body = pchip_interpolate(_BODY_KNOTS_P, _BODY_KNOTS_Y, p_eval_body)
    out[body_mask] = np.sum(y_eval_body * w_pts[None, :], axis=1)

    tail_mask = ~body_mask
    tail_lo = np.maximum(1.0 - grid.p_lo[tail_mask], 0.0)
    tail_hi = np.maximum(1.0 - grid.p_hi[tail_mask], 0.0)
    exp = 1.0 - 1.0 / alpha
    scale = y_splice * ((1.0 - PARETO_SPLICE_P) ** (1.0 / alpha)) / exp
    out[tail_mask] = scale * (tail_lo**exp - tail_hi**exp) / grid.mass[tail_mask]

    # Assert exact conservation of probability mass across grid construction
    if abs(math.fsum(grid.mass.tolist()) - 1.0) > 1e-12:
        raise AssertionError("QuantileGrid mass does not sum to 1.0 within 1e-12")
    return out
