"""Tests for Day 2b behavioral response bounds, situs immunity, and Laffer/ETI invariants (B1-B3)."""

from __future__ import annotations

import numpy as np
import pytest

from policyengine_fr.behavioral import (
    combine_non_double_counting,
    compute_active_emtr,
    compute_demand_response,
    compute_emigration_response,
    compute_labor_and_eti_offsets,
    evaluate_behavioral_reform,
    household_mpc,
)
from policyengine_fr.behavioral.labor_supply import main_earners
from policyengine_fr.population import SyntheticFrancePopulation
from policyengine_fr.reforms import (
    make_are_delta_reform,
    make_broad_wealth_tax_reform,
    make_cehr_delta_reform,
    make_ifi_delta_reform,
    make_ir_proportional_reform,
    make_lvt_shift_reform,
    make_pension_indexation_reform,
    make_pfu_delta_reform,
    make_tva_delta_reform,
)


@pytest.fixture(scope="module")
def pop_2025():
    """Shared 2025 calibrated synthetic population + baseline + active EMTR."""
    pop_model = SyntheticFrancePopulation(year=2025)
    base_run = pop_model.evaluate(None)
    emtr_base = compute_active_emtr(pop_model, None)
    return pop_model, base_run, emtr_base


def test_b1_mpc_bounds_and_decile_monotonicity(pop_2025):
    """B1: Bounded HtM/insee MPCs, monotonic bands & deciles, |delta_C| <= |delta_Y|."""
    pop_model, base_run, _ = pop_2025
    p_mid = pop_model.pop.p_mid
    is_owner = pop_model.pop.is_owner
    w = base_run.weights

    m_low = household_mpc(p_mid=p_mid, is_owner=is_owner, band="low")
    m_ctr = household_mpc(p_mid=p_mid, is_owner=is_owner, band="central")
    m_hi = household_mpc(p_mid=p_mid, is_owner=is_owner, band="high")

    for arr in (m_low, m_ctr, m_hi):
        assert np.all(np.isfinite(arr))
        assert np.all((arr > 0.0) & (arr < 1.0))

    assert np.all(m_low <= m_ctr + 1e-12)
    assert np.all(m_ctr <= m_hi + 1e-12)

    d1_d2 = p_mid < 0.2
    d3_d5 = (p_mid >= 0.2) & (p_mid < 0.5)
    top1 = p_mid >= 0.99

    mean_d1_d2 = float(np.average(m_ctr[d1_d2], weights=w[d1_d2]))
    mean_d3_d5 = float(np.average(m_ctr[d3_d5], weights=w[d3_d5]))
    mean_top1 = float(np.average(m_ctr[top1], weights=w[top1]))
    assert mean_d1_d2 > mean_d3_d5 > mean_top1

    # Demand response obeys |delta_C| <= |delta_Y| and finite effective MPC
    fake_dy = np.where(p_mid < 0.3, -400.0, -100.0)
    dem = compute_demand_response(weights=w, delta_ndv=fake_dy, mpc_arr=m_ctr)
    assert 0.0 < dem.m_effective < 1.0
    assert abs(dem.total_delta_c_meur) <= abs(dem.total_delta_y_meur) + 1e-9


def test_b2_emigration_bounds_zero_on_cuts_and_situs_immunity(pop_2025):
    """B2: Smooth emigration in [0, 1), 0 on tax cuts, and French-situs immunity (LVT/IFI << CEHR/PFU)."""
    pop_model, base_run, emtr_base = pop_2025

    # Tax cut -> zero emigration
    ir_cut = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=make_ir_proportional_reform(0.90),
        lever_family="ir",
        emtr_base=emtr_base,
        compute_reform_emtr=False,
    )
    assert ir_cut.theta_emigration["central"] == 0.0
    assert ir_cut.emigration_exits_foyers["central"] == 0.0

    # Extreme 200pp stress test -> bounded strictly < 1.0 and finite
    extreme_ref = pop_model.evaluate(make_broad_wealth_tax_reform(0.02))
    extreme_emig = compute_emigration_response(
        pop_model=pop_model,
        base_run=base_run,
        ref_run=extreme_ref,
        lever_family="broad_wealth",
        band="high",
        extra_wealth_rate_pp=2.0,
        extra_atr_delta=2.0,
    )
    assert np.all(np.isfinite(extreme_emig.pi_mig_tail))
    assert np.all(extreme_emig.pi_mig_tail >= 0.0)
    assert np.all(extreme_emig.pi_mig_tail < 1.0)
    assert 0.0 <= extreme_emig.theta_emigration <= 0.95
    assert np.isfinite(extreme_emig.emigration_exits_foyers)

    # Situs immunity: LVT & IFI suffer dramatically lower emigration leakage than mobile CEHR / PFU
    lvt_ev = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=make_lvt_shift_reform("S1"),
        lever_family="lvt",
        emtr_base=emtr_base,
        compute_reform_emtr=False,
    )
    ifi_ev = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=make_ifi_delta_reform(2.0),
        lever_family="ifi",
        emtr_base=emtr_base,
        compute_reform_emtr=False,
    )
    cehr_ev = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=make_cehr_delta_reform(0.02),
        lever_family="cehr",
        emtr_base=emtr_base,
        compute_reform_emtr=False,
    )
    pfu_ev = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=make_pfu_delta_reform(0.05),
        lever_family="pfu",
        emtr_base=emtr_base,
        compute_reform_emtr=False,
    )
    assert (
        lvt_ev.theta_emigration["central"]
        < ifi_ev.theta_emigration["central"]
        < pfu_ev.theta_emigration["central"]
    )
    assert ifi_ev.theta_emigration["central"] < cehr_ev.theta_emigration["central"]


def test_b3_laffer_continuity_eti_vs_real_and_non_double_counting(pop_2025):
    """B3: theta_real <= theta_eti, R_beh <= R_stat on hikes, symmetric cut offset, clean joint formula."""
    pop_model, base_run, emtr_base = pop_2025

    # Non-double-counting helper properties
    c0 = combine_non_double_counting(0.25, 0.10)
    assert pytest.approx(1.0 - 0.75 * 0.90) == c0
    assert c0 >= 0.25
    assert c0 <= 0.25 + 0.10
    assert combine_non_double_counting(0.25, 0.10) == pytest.approx(
        combine_non_double_counting(0.10, 0.25)
    )

    # IR sweep across cuts and hikes
    revs_beh = []
    for mult in (0.90, 1.05, 1.10, 1.20):
        ev = evaluate_behavioral_reform(
            pop_model=pop_model,
            base_run=base_run,
            reform=make_ir_proportional_reform(mult),
            lever_family="ir",
            emtr_base=emtr_base,
            compute_reform_emtr=True,
        )
        for band in ("low", "central", "high"):
            assert 0.0 <= ev.theta_real_micro[band] <= ev.theta_eti_micro[band] <= 0.95
            assert (
                ev.theta_total_with_emigration[band] >= ev.theta_eti_micro[band] - 1e-6
            )
            if ev.r_stat_meur > 0.0:
                assert ev.r_beh_meur[band] <= ev.r_stat_meur + 1e-9
            elif ev.r_stat_meur < 0.0:
                assert ev.r_beh_meur[band] >= ev.r_stat_meur - 1e-9
        revs_beh.append(ev.r_beh_meur["central"])

    # Monotonic Laffer curve over [-10%, +20%] IR changes
    assert revs_beh[0] < 0.0 < revs_beh[1] < revs_beh[2] < revs_beh[3]

    # Direct compute_labor_and_eti_offsets check: active EMTR > 0 & delta_labor_beh <= delta_labor_stat on IR +10%
    ref_ir10 = pop_model.evaluate(make_ir_proportional_reform(1.10))
    lab_res = compute_labor_and_eti_offsets(
        pop_model=pop_model,
        base_run=base_run,
        ref_run=ref_ir10,
        emtr_base=emtr_base,
        emtr_reform=compute_active_emtr(pop_model, make_ir_proportional_reform(1.10)),
        lever_family="ir",
        band="central",
    )
    assert lab_res.active_mean_emtr_reform >= lab_res.active_mean_emtr_base
    assert lab_res.delta_labor_beh_meur <= lab_res.delta_labor_stat_meur

    # ARE / Pension cuts target high-MPC households (m_effective > IR hike's m_effective)
    are_ev = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=make_are_delta_reform(-0.10),
        lever_family="are",
        emtr_base=emtr_base,
        compute_reform_emtr=False,
    )
    pen_ev = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=make_pension_indexation_reform(-0.01),
        lever_family="pensions",
        emtr_base=emtr_base,
        compute_reform_emtr=False,
    )
    ir_ev = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=make_ir_proportional_reform(1.10),
        lever_family="ir",
        emtr_base=emtr_base,
        compute_reform_emtr=False,
    )
    assert are_ev.m_effective["central"] > ir_ev.m_effective["central"]
    assert pen_ev.m_effective["central"] > ir_ev.m_effective["central"]


def test_non_vat_levers_have_zero_statutory_vat_offset(pop_2025):
    """Non-VAT reforms must not book induced APC*conso_scale VAT changes into static r_stat."""
    pop_model, base_run, emtr_base = pop_2025
    w = base_run.weights

    for lever_family, reform in (
        ("pensions", make_pension_indexation_reform(-0.01)),
        ("ir", make_ir_proportional_reform(1.10)),
    ):
        ref_run = pop_model.evaluate(reform)
        expected_r_stat = float(
            -np.sum(
                w
                * (
                    ref_run.household_arrays["revenu_disponible"]
                    - base_run.household_arrays["revenu_disponible"]
                )
            )
            / 1e6
        )
        # People in care homes also pay, or lose, their share
        expected_r_stat -= (
            ref_run.outside_households_meur["revenu_disponible_meur"]
            - base_run.outside_households_meur["revenu_disponible_meur"]
        )
        ev = evaluate_behavioral_reform(
            pop_model=pop_model,
            base_run=base_run,
            reform=reform,
            lever_family=lever_family,
            emtr_base=emtr_base,
            compute_reform_emtr=False,
        )
        assert ev.r_stat_meur == pytest.approx(expected_r_stat, abs=0.05)

    pen_ev = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=make_pension_indexation_reform(-0.01),
        lever_family="pensions",
        emtr_base=emtr_base,
        compute_reform_emtr=False,
    )
    gross = 0.01 * base_run.aggregates_meur["pensions_brutes_meur"]
    clawback = 1.0 - pen_ev.r_stat_meur / gross
    assert 0.25 <= clawback <= 0.31

    tva_reform = make_tva_delta_reform(delta_normal=0.01)
    tva_ref = pop_model.evaluate(tva_reform)
    expected_tva_stat = float(
        np.sum(
            w
            * base_run.consumption.household_consumption_eur
            * (
                tva_ref.consumption.household_effective_vat_rate
                - base_run.consumption.household_effective_vat_rate
            )
        )
        / 1e6
    )
    tva_ev = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=tva_reform,
        lever_family="tva",
        emtr_base=emtr_base,
        compute_reform_emtr=False,
    )
    assert tva_ev.r_stat_meur > 0.0
    assert tva_ev.r_stat_meur == pytest.approx(expected_tva_stat, abs=0.05)


def test_every_household_with_wages_has_a_marginal_rate_measured(pop_2025):
    """The rate is measured on the main earner, who is not always the reference person."""
    pop = pop_2025[0].pop
    chosen = main_earners(pop)
    wages = np.bincount(pop.ind_to_hh, weights=pop.salaire_brut)
    assert np.array_equal(np.bincount(pop.ind_to_hh, weights=chosen), wages > 0.0)
    best = np.zeros(pop.n_households)
    np.maximum.at(best, pop.ind_to_hh, pop.salaire_brut)
    assert np.array_equal(pop.salaire_brut[chosen], best[pop.ind_to_hh[chosen]])
    assert np.any(chosen & (pop.role_men != "personne_de_reference"))
