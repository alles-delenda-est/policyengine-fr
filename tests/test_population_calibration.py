"""Tests for French household population calibration, convergence, latency, and proxies."""

from __future__ import annotations

import statistics
import numpy as np
import pytest

from policyengine_fr.population import (
    SyntheticFrancePopulation,
    audit_calibration,
    rake_weights,
)
from policyengine_fr.population.archetypes import ARCHETYPES
from policyengine_fr.population.runner import _compute_inequality_metrics
from policyengine_fr.reforms import (
    make_csg_all_bases_delta_reform,
    make_tva_delta_reform,
)


def test_p3_weight_and_input_hygiene():
    """P3: Positive bounded weights [0.25, 4.0], finite non-negative inputs, explicit mois_chomage."""
    pop = SyntheticFrancePopulation(year=2025)
    cal = pop.calibration_result
    assert cal.converged is True
    assert np.all(np.isfinite(cal.weights))
    assert np.all(cal.weights > 0.0)
    assert np.all(cal.ratios >= 0.25 - 1e-9)
    assert np.all(cal.ratios <= 4.0 + 1e-9)

    for arr_name in (
        "salaire_brut",
        "pension_retraite",
        "allocation_chomage_brute",
        "revenus_capital",
        "revenus_capital_exoneres_ir",
        "revenus_fonciers_bruts",
        "patrimoine_immobilier_rp",
        "patrimoine_immobilier_autre",
        "valeur_terrain_imposable",
    ):
        arr = getattr(pop.pop, arr_name)
        assert np.all(np.isfinite(arr))
        assert np.all(arr >= 0.0)

    # Unemployed archetype must supply explicit < 12 mois_chomage (never default-12 loophole)
    unemp_arch_idx = next(i for i, a in enumerate(ARCHETYPES) if a.is_unemployed)
    unemp_ind_mask = pop.pop.archetype_idx[pop.pop.ind_to_hh] == unemp_arch_idx
    assert np.all(pop.pop.mois_chomage[unemp_ind_mask] < 12.0)


@pytest.mark.parametrize("year", [2024, 2025])
def test_p4_macro_and_distributional_calibration(year: int):
    """P4: All 17 hard macro anchors + Gini (0.302), poverty (15.4%), and D9/D1 gates pass."""
    report = audit_calibration(year=year)
    assert report["raking_converged"] is True
    assert report["raking_iterations"] <= 200
    assert report["all_passed"] is True, f"Audit failed for {year}: {report}"

    # Not raking targets: flat tax of the top 10 % and top 1 % (DGFiP n° 41 and n° 53).
    top_10_pct, top_1_pct = {2024: (9_420.0, 8_050.0), 2025: (7_570.0, 6_030.0)}[year]
    pop = SyntheticFrancePopulation(year=year)
    run = pop.evaluate(None)
    p, w = pop.pop.p_mid, run.weights
    flat_tax = w * run.household_arrays["pfu_ir"] / 1e6
    assert flat_tax[p >= 0.90].sum() == pytest.approx(top_10_pct, rel=0.03)
    assert flat_tax[p >= 0.99].sum() == pytest.approx(top_1_pct, rel=0.05)
    # The percentile coordinate must still be one after raking.
    for top in (0.01, 0.001, 0.0001, 0.00001):
        assert w[p >= 1.0 - top].sum() / w.sum() == pytest.approx(top, rel=1e-3)


def test_inequality_is_measured_between_persons():
    """One poor person living alone and a rich household of four, one record each: 20 % are poor."""
    metrics = _compute_inequality_metrics(
        np.array([10_000.0, 40_000.0]), np.array([1.0, 1.0]), np.array([1.0, 4.0])
    )
    assert metrics["poverty_rate_60pct"] == pytest.approx(0.2)
    # Shares of the poorest 20 %: 10 / 170 of all living standards
    assert metrics["gini"] == pytest.approx(0.2 - 10.0 / 170.0)

    # The population uses household sizes, not consumption units.
    pop = SyntheticFrancePopulation(year=2025)
    run = pop.evaluate(None)
    persons = np.bincount(pop.pop.ind_to_hh, minlength=pop.pop.n_households)
    expected = _compute_inequality_metrics(
        run.household_arrays["ndv_uc"], run.weights, persons
    )
    assert run.inequality["gini"] == pytest.approx(expected["gini"], abs=1e-9)


def test_p4_raking_jitter_stability():
    """P4 jitter: bounded-logit Newton raking still converges under +-2% target perturbations."""
    rng = np.random.default_rng(42)
    pop = SyntheticFrancePopulation(year=2025)
    # Use clean 5-column non-degenerate benchmark matrix extracted from baseline
    run = pop.evaluate(None)
    arr = run.household_arrays
    w0 = pop.pop.prior_weights
    X = np.column_stack(
        [
            np.ones_like(w0),
            arr["foyers_fiscaux"],
            arr["salaires_declares"] / 1e6,
            arr["pensions_brutes"] / 1e6,
            arr["sol_menages"] / 1e6,
        ]
    )
    base_targets = X.T @ run.weights
    for _ in range(5):
        jitter = rng.uniform(0.98, 1.02, size=base_targets.size)
        res = rake_weights(
            w0, X, base_targets * jitter, lower=0.25, upper=4.0, tol=1e-6, max_iter=200
        )
        assert res.converged is True
        assert res.iterations <= 200
        assert res.max_rel_error <= 1e-5
        assert np.all(res.ratios >= 0.25 - 1e-9)
        assert np.all(res.ratios <= 4.0 + 1e-9)


def test_p5_raking_idempotence_and_order_invariance():
    """P5: Re-raking leaves weights unchanged (<1e-8) and permuting columns <1e-5."""
    pop = SyntheticFrancePopulation(year=2025)
    run = pop.evaluate(None)
    arr = run.household_arrays
    w_cal = run.weights
    X = np.column_stack(
        [
            np.ones_like(w_cal),
            arr["foyers_fiscaux"],
            arr["salaires_declares"] / 1e6,
            arr["pensions_brutes"] / 1e6,
            arr["sol_menages"] / 1e6,
            arr["ifi"] / 1e6,
        ]
    )
    targets = X.T @ w_cal

    # Idempotence starting from already-calibrated weights
    res_idem = rake_weights(
        w_cal, X, targets, lower=0.25, upper=4.0, tol=1e-9, max_iter=50
    )
    assert res_idem.converged is True
    assert np.max(np.abs(res_idem.weights - w_cal) / w_cal) < 1e-8

    # Column-permutation invariance from prior weights w0
    w0 = pop.pop.prior_weights
    res_orig = rake_weights(
        w0, X, targets, lower=0.25, upper=4.0, tol=1e-8, max_iter=200
    )
    perm = [4, 0, 5, 2, 1, 3]
    res_perm = rake_weights(
        w0, X[:, perm], targets[perm], lower=0.25, upper=4.0, tol=1e-8, max_iter=200
    )
    assert res_orig.converged is True and res_perm.converged is True
    assert np.max(np.abs(res_perm.weights - res_orig.weights) / res_orig.weights) < 1e-5


def test_warm_reform_latency_and_pristine_base_isolation():
    """Warm evaluate(reform) median < 1500ms (~270ms local) with zero base cache bleed."""
    pop = SyntheticFrancePopulation(year=2025)
    base_before = pop.evaluate(None)
    reform = make_csg_all_bases_delta_reform(0.01)

    _ = pop.evaluate(reform)  # warm-up
    timings = [pop.evaluate(reform).elapsed_ms for _ in range(3)]
    assert statistics.median(timings) < 1500.0

    ref_run = pop.evaluate(reform)
    assert (
        ref_run.aggregates_meur["csg_totale_modeled_meur"]
        > base_before.aggregates_meur["csg_totale_modeled_meur"] + 15_000.0
    )

    base_after = pop.evaluate(None)
    assert base_after.aggregates_meur["csg_totale_modeled_meur"] == pytest.approx(
        base_before.aggregates_meur["csg_totale_modeled_meur"], rel=1e-10
    )


def test_tva_delta_reform_live_passthrough():
    """Live statutory TVA delta reform increases household VAT via Insee BDF layer."""
    pop = SyntheticFrancePopulation(year=2025)
    base = pop.evaluate(None)
    tva_up = pop.evaluate(make_tva_delta_reform(delta_normal=0.01))

    delta_vat = (
        tva_up.aggregates_meur["tva_menages_meur"]
        - base.aggregates_meur["tva_menages_meur"]
    )
    # +1 pt normal VAT on ~44% of ~1,546 Md€ TTC household consumption yields ~+4,500-6,200 M€
    assert 4_000.0 < delta_vat < 7_000.0
    assert tva_up.consumption.non_household_vat_wedge_meur > 50_000.0


def test_opt_in_apl_proxy_is_non_statutory():
    """Statutory APL runs in baseline core while opt-in proxy remains explicitly non-statutory."""
    pop = SyntheticFrancePopulation(year=2025)
    base = pop.evaluate(None)
    apl_proxy = pop.estimate_opt_in_apl_proxy(base)

    assert apl_proxy.is_statutory is False
    assert apl_proxy.aggregate_meur == pytest.approx(16_000.0, rel=1e-3)
    assert apl_proxy.beneficiary_households > 1_000_000.0
    assert base.aggregates_meur["apl_meur"] == pytest.approx(13_090.0, rel=0.05)


def test_household_taxe_fonciere_thrs_calibration_and_lvt_s1_sign():
    """Household taxe_fonciere (~31.1 MdEUR) & THRS (~3.0 MdEUR) calibration avoids artificial LVT S1 hike."""
    from policyengine_fr.reforms import make_lvt_shift_reform

    pop = SyntheticFrancePopulation(year=2025)
    base = pop.evaluate(None)
    aggs = base.aggregates_meur

    assert 29_500.0 <= aggs["taxe_fonciere_meur"] <= 32_500.0
    assert 2_700.0 <= aggs["thrs_meur"] <= 3_300.0

    lvt_s1 = pop.evaluate(make_lvt_shift_reform("S1"))
    r_stat_meur = (
        base.aggregates_meur["revenu_disponible_meur"]
        - lvt_s1.aggregates_meur["revenu_disponible_meur"]
    )
    assert r_stat_meur < 0.0
