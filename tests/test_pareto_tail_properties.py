"""Property tests for income groups and the top of the distribution (P6)."""

from __future__ import annotations

import math
import numpy as np

from policyengine_fr.population import SyntheticFrancePopulation


def test_p6_tail_aggregation_float64_and_lorenz_nesting():
    """P6: float64 math.fsum parity (rel=1e-10) & strict Lorenz nesting across tail brackets."""
    pop = SyntheticFrancePopulation(year=2025)
    run = pop.evaluate(None)
    w = run.weights
    ndv = run.household_arrays["revenu_disponible"]

    fsum_ndv = math.fsum((w * ndv).tolist()) / 1e6
    np_ndv = float(np.sum(w * ndv, dtype=np.float64)) / 1e6
    assert abs(fsum_ndv - np_ndv) / max(abs(fsum_ndv), 1.0) <= 1e-10
    outside = run.outside_households_meur["revenu_disponible_meur"]
    national = run.aggregates_meur["revenu_disponible_meur"]
    assert abs(fsum_ndv + outside - national) <= 1e-6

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
