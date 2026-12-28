"""Taxable bases of the property wealth tax (IFI), set on the tax administration's figures by bracket.

The household file has the right property in all, but too few people between 1.3 and 10 M€ and too
much property above. Payers are the tax units with the most taxable property, in the same order as
in the file; the size of their base is set on the published mean tax (docs/ASSUMPTIONS.md §4.19).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

# Bases start this far above the floor of a bracket: the model stores amounts in single precision
FLOOR_MARGIN_EUR = 100.0


def _bisect(mean: Callable[[float], float], goal: float, lo: float, hi: float) -> float:
    """The parameter that gives ``goal``; ``mean`` falls as the parameter rises."""
    if not mean(hi) <= goal <= mean(lo):
        raise ValueError(f"mean wealth tax of {goal:.0f} € out of reach in its bracket")
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if mean(mid) > goal else (lo, mid)
    return 0.5 * (lo + hi)


def published_bases(
    base: np.ndarray,
    w: np.ndarray,
    due: Callable[[np.ndarray], np.ndarray],
    brackets: list[dict[str, Any]],
) -> np.ndarray:
    """Taxable base of each tax unit, from its own ``base``, whose order is kept.

    ``brackets``, from the lowest: ``from_eur``, ``payers`` and ``mean_tax_eur`` of each.
    ``due``: the tax on a base. Inside a bracket, bases rise with rank along a power curve, and
    along a Pareto tail in the last one. Others keep their base, held under the threshold."""
    order = np.argsort(-base, kind="stable")
    above = np.empty(base.size)  # tax units with more property, own half included
    above[order] = np.cumsum(w[order]) - 0.5 * w[order]
    out = np.array(base, dtype=np.float64)
    top = 0.0
    ceiling = np.inf
    for bracket in reversed(brackets):
        floor = float(bracket["from_eur"]) + FLOOR_MARGIN_EUR
        bottom = top + float(bracket["payers"])
        if bottom <= top:
            raise ValueError(f"no payers in the bracket from {floor:.0f} €")
        who = (above >= top) & (above < bottom) & (base > 0.0)
        if not who.any():
            raise ValueError(f"no tax unit for the bracket from {floor:.0f} €")
        rank, weight = (bottom - above[who]) / (bottom - top), w[who]

        if np.isinf(ceiling):

            def curve(t: float, rank=rank, floor=floor) -> np.ndarray:
                return floor * (1.0 - np.minimum(rank, 1.0 - 1e-9)) ** (-1.0 / t)

            lo, hi = 1.05, 60.0
        else:

            def curve(t: float, rank=rank, floor=floor, ceiling=ceiling) -> np.ndarray:
                return floor + (ceiling - floor) * rank ** np.exp(t)

            lo, hi = -8.0, 8.0

        def mean(t: float, curve=curve, weight=weight) -> float:
            return float(np.average(due(curve(t)), weights=weight))

        out[who] = curve(_bisect(mean, float(bracket["mean_tax_eur"]), lo, hi))
        top, ceiling = bottom, float(bracket["from_eur"])
    others = above >= top
    # Below the threshold with a margin: amounts are stored in single precision
    out[others] = np.minimum(out[others], ceiling - FLOOR_MARGIN_EUR)
    return out
