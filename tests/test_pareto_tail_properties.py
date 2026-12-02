"""Property tests for the 1,180-slice Pareto-tail quantile grid (P1, P2, P6)."""

from __future__ import annotations

import math
import numpy as np
import pytest

from policyengine_fr.population import (
    SyntheticFrancePopulation,
    build_quantile_grid,
    slice_conditional_mean_living_standard,
)


def test_p1_quantile_grid_exact_partition():
    """P1: Exact (990, 90, 100) = 1,180 slices, zero gap/overlap, mass == 1.0."""
    grid = build_quantile_grid()
    assert grid.n_slices == 1180
    assert int(np.sum(grid.tier == 0)) == 990
    assert int(np.sum(grid.tier == 1)) == 90
    assert int(np.sum(grid.tier == 2)) == 100

    assert grid.p_lo[0] == 0.0
    assert grid.p_hi[-1] == 1.0
    assert np.all(grid.mass > 0.0)
    assert np.all(grid.p_hi > grid.p_lo)
    assert np.allclose(grid.p_lo[1:], grid.p_hi[:-1], atol=1e-15)
    assert np.allclose(grid.mass, grid.p_hi - grid.p_lo, atol=1e-15)
    assert abs(math.fsum(grid.mass.tolist()) - 1.0) <= 1e-12


def test_p2_pareto_tail_monotonicity_and_finite_means():
    """P2: Conditional means strictly increasing through P99.999-P100; alpha <= 1 rejected."""
    grid = build_quantile_grid()
    means = slice_conditional_mean_living_standard(grid)
    assert means.shape == (1180,)
    assert np.all(np.isfinite(means))
    assert np.all(means > 0.0)
    # Strictly increasing everywhere across body, P99-P99.9, and P99.9-P100
    assert np.all(np.diff(means) > 0.0)

    with pytest.raises(ValueError, match="alpha must exceed 1.0"):
        slice_conditional_mean_living_standard(grid, alpha=1.0)


def test_p6_tail_aggregation_float64_and_lorenz_nesting():
    """P6: float64 math.fsum parity (rel=1e-10) & strict Lorenz nesting across tail brackets."""
    pop = SyntheticFrancePopulation(year=2025)
    run = pop.evaluate(None)
    w = run.weights
    ndv = run.household_arrays["revenu_disponible"]

    fsum_ndv = math.fsum((w * ndv).tolist()) / 1e6
    np_ndv = float(np.sum(w * ndv, dtype=np.float64)) / 1e6
    assert abs(fsum_ndv - np_ndv) / max(abs(fsum_ndv), 1.0) <= 1e-10
    assert abs(fsum_ndv - run.aggregates_meur["revenu_disponible_meur"]) <= 1e-6

    decile_hh = math.fsum(d["households"] for d in run.deciles)
    assert (
        abs(decile_hh - run.counts["menages_total"]) / run.counts["menages_total"]
        <= 1e-10
    )

    decile_ndv = math.fsum(d["total_ndv_meur"] for d in run.deciles)
    assert abs(decile_ndv - fsum_ndv) / fsum_ndv <= 1e-10

    tail = {item["id"]: item for item in run.pareto_tail}
    d10 = run.deciles[-1]
    # Strict nesting: Top 0.001% <= Top 0.01% <= Top 0.1% <= Top 1% <= D10
    assert 0.0 < tail["Top 0.001%"]["households"] < tail["Top 0.01%"]["households"]
    assert tail["Top 0.01%"]["households"] < tail["Top 0.1%"]["households"]
    assert tail["Top 0.1%"]["households"] < tail["Top 1%"]["households"]
    assert tail["Top 1%"]["households"] < d10["households"]

    assert (
        0.0
        < tail["Top 0.001%"]["total_ndv_meur"]
        < tail["Top 0.01%"]["total_ndv_meur"]
        < tail["Top 0.1%"]["total_ndv_meur"]
        < tail["Top 1%"]["total_ndv_meur"]
        < d10["total_ndv_meur"]
    )
    # Per-household mean rises strictly into the Pareto top tail
    assert (
        d10["mean_ndv_eur"]
        < tail["Top 1%"]["mean_ndv_eur"]
        < tail["Top 0.1%"]["mean_ndv_eur"]
        < tail["Top 0.01%"]["mean_ndv_eur"]
        < tail["Top 0.001%"]["mean_ndv_eur"]
    )
