"""Random choices with a given expected number of people."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np


def solve(f: Callable[[float], float], target: float, low: float, high: float) -> float:
    """Where the increasing function ``f`` reaches ``target`` (bisection on a log scale)."""
    for _ in range(60):
        middle = float(np.sqrt(low * high))
        low, high = (middle, high) if f(middle) < target else (low, middle)
    return float(np.sqrt(low * high))


def choose(
    draw: np.ndarray, propensity: np.ndarray, w: np.ndarray, people: float
) -> np.ndarray:
    """About ``people`` (weighted) records, in proportion to ``propensity``; all of those with one
    if there are not enough. ``draw``: independent numbers in (0, 1)."""
    k = solve(
        lambda x: float(np.sum(w * np.minimum(x * propensity, 1.0))), people, 1e-9, 1e9
    )
    return draw < k * propensity


def to_total(amount: np.ndarray, w: np.ndarray, total_meur: float) -> np.ndarray:
    return amount * (total_meur * 1e6 / float(np.sum(w * amount)))


def weighted_rank(x: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Share of the total weight below each value, its own weight counted half."""
    order = np.argsort(x, kind="stable")
    cum = np.cumsum(w[order])
    out = np.empty(x.size, dtype=np.float64)
    out[order] = (cum - 0.5 * w[order]) / cum[-1]
    return out
