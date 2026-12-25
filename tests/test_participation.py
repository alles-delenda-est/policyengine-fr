"""Tests for the IKKS (2007) extensive (participation) labor-supply margin."""

from __future__ import annotations

import copy
import math

import numpy as np
import pytest

from policyengine_fr.behavioral import (
    compute_active_emtr,
    compute_labor_and_eti_offsets,
    compute_participation_tax_rates,
    evaluate_behavioral_reform,
    load_behavioral_parameters,
    participation_elasticities,
)
from policyengine_fr.behavioral import participation as participation_mod
from policyengine_fr.behavioral.labor_supply import _bracket_elasticities
from policyengine_fr.population import SyntheticFrancePopulation
from policyengine_fr.population.runner import _weighted_quantile
from policyengine_fr.reforms import (
    make_are_delta_reform,
    make_csg_all_bases_delta_reform,
    make_ir_proportional_reform,
    make_lvt_shift_reform,
    make_pension_indexation_reform,
    make_tva_delta_reform,
)


@pytest.fixture(scope="module")
def pop_2025_participation():
    """Shared 2025 calibrated synthetic population + baseline + EMTR + PTR."""
    pop_model = SyntheticFrancePopulation(year=2025)
    base_run = pop_model.evaluate(None)
    emtr_base = compute_active_emtr(pop_model, None)
    ptr_base = compute_participation_tax_rates(pop_model, None)
    return pop_model, base_run, emtr_base, ptr_base


def test_ptr_bounds_and_single_smic_worker_median(pop_2025_participation):
    """1. PTRs: eligible count > 0, in [-0.5, 0.98], and single SMIC worker median PTR in [0.2, 0.9]."""
    pop_model, base_run, _, ptr_base = pop_2025_participation
    pop = pop_model.pop

    elig = ptr_base.eligible
    assert int(np.sum(elig)) > 0
    assert np.all(np.isfinite(ptr_base.ptr))
    assert np.all(ptr_base.ptr[~elig] == 0.0)
    assert np.all((ptr_base.ptr[elig] >= -0.5) & (ptr_base.ptr[elig] <= 0.98))

    single_adult_hh = (~pop.has_partner) & (pop.nb_children == 0)
    is_single_adult_ind = single_adult_hh[pop.ind_to_hh]
    smic_like = (
        elig
        & is_single_adult_ind
        & (ptr_base.earnings >= 18_000.0)
        & (ptr_base.earnings <= 24_000.0)
    )
    assert np.any(smic_like)

    w_ind = base_run.weights[pop.ind_to_hh]
    median_ptr = _weighted_quantile(ptr_base.ptr[smic_like], w_ind[smic_like], 0.50)
    assert 0.2 <= median_ptr <= 0.9


def test_participation_elasticity_calibration(pop_2025_participation):
    """2. Earnings-weighted participation elasticity matches target within +-0.015 for all bands."""
    pop_model, base_run, _, ptr_base = pop_2025_participation
    pop = pop_model.pop
    w_ind = np.asarray(base_run.weights, dtype=np.float64)[pop.ind_to_hh]
    elig = ptr_base.eligible
    earnings = ptr_base.earnings

    cfg = load_behavioral_parameters()["labor_supply"]["participation"]
    targets = cfg["earnings_weighted_target"]

    w_e = w_ind[elig] * earnings[elig]
    denom = math.fsum(w_e.tolist())
    assert denom > 0.0

    for band in ("low", "central", "high"):
        eps = participation_elasticities(
            earnings=earnings,
            eligible=elig,
            ind_weights=w_ind,
            band=band,  # type: ignore[arg-type]
        )
        agg_eps = math.fsum((w_e * eps[elig]).tolist()) / denom
        target_val = float(targets[band])
        assert abs(agg_eps - target_val) <= 0.015


def test_symmetry_on_ir_hike_and_cut(pop_2025_participation):
    """3. IR proportional hike (+10%) vs cut (-10%): opposite delta_workers signs, theta_ext >= 0."""
    pop_model, base_run, emtr_base, ptr_base = pop_2025_participation

    ev_hike = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=make_ir_proportional_reform(1.10),
        lever_family="ir",
        emtr_base=emtr_base,
        ptr_base=ptr_base,
        compute_reform_emtr=True,
        include_participation=True,
    )
    ev_cut = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=make_ir_proportional_reform(0.90),
        lever_family="ir",
        emtr_base=emtr_base,
        ptr_base=ptr_base,
        compute_reform_emtr=True,
        include_participation=True,
    )

    assert ev_hike.participation_change_workers["central"] < 0.0
    assert ev_cut.participation_change_workers["central"] > 0.0
    for band in ("low", "central", "high"):
        assert ev_hike.theta_participation_micro[band] >= 0.0
        assert ev_cut.theta_participation_micro[band] >= 0.0


def test_inactive_lever_families_have_zero_participation(pop_2025_participation):
    """4. Pensions, ARE, and LVT reforms yield theta_participation_micro == 0 across all bands."""
    pop_model, base_run, emtr_base, ptr_base = pop_2025_participation

    specs = (
        ("pensions", make_pension_indexation_reform(-0.01)),
        ("are", make_are_delta_reform(-0.10)),
        ("lvt", make_lvt_shift_reform("S1")),
    )
    for fam, ref_cls in specs:
        ev = evaluate_behavioral_reform(
            pop_model=pop_model,
            base_run=base_run,
            reform=ref_cls,
            lever_family=fam,
            emtr_base=emtr_base,
            ptr_base=ptr_base,
            compute_reform_emtr=False,
        )
        for band in ("low", "central", "high"):
            assert ev.theta_participation_micro[band] == 0.0
            assert ev.participation_change_workers[band] == 0.0


def test_monotone_bands_on_ir_rise(pop_2025_participation):
    """5. For an IR rise, theta_participation low <= central <= high."""
    pop_model, base_run, emtr_base, ptr_base = pop_2025_participation

    ev = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=make_ir_proportional_reform(1.10),
        lever_family="ir",
        emtr_base=emtr_base,
        ptr_base=ptr_base,
        compute_reform_emtr=True,
    )
    assert (
        ev.theta_participation_micro["low"]
        <= ev.theta_participation_micro["central"]
        <= ev.theta_participation_micro["high"]
    )


def test_backward_compatibility_without_ptr_base(pop_2025_participation):
    """6. Calling compute_labor_and_eti_offsets without ptr_base matches include_participation=False."""
    pop_model, base_run, emtr_base, _ = pop_2025_participation
    reform = make_ir_proportional_reform(1.10)
    ref_run = pop_model.evaluate(reform)
    emtr_ref = compute_active_emtr(pop_model, reform)
    ev_no_part = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=reform,
        lever_family="ir",
        emtr_base=emtr_base,
        compute_reform_emtr=True,
        include_participation=False,
    )

    lab_no_ptr = compute_labor_and_eti_offsets(
        pop_model=pop_model,
        base_run=base_run,
        ref_run=ref_run,
        emtr_base=emtr_base,
        emtr_reform=emtr_ref,
        lever_family="ir",
        band="central",
        r_stat_meur=ev_no_part.r_stat_meur,
    )
    assert lab_no_ptr.theta_ext_micro == 0.0
    assert lab_no_ptr.delta_participation_workers == 0.0
    assert lab_no_ptr.delta_participation_meur == 0.0
    assert lab_no_ptr.theta_real_micro == lab_no_ptr.theta_real_intensive_micro
    assert ev_no_part.theta_real_micro["central"] == round(
        lab_no_ptr.theta_real_micro, 4
    )
    assert ev_no_part.theta_participation_micro["central"] == 0.0


def test_aggregate_intensive_plus_extensive_elasticity(pop_2025_participation):
    """7. Uniform 1% keep-share shock yields intensive + extensive earnings elasticity in [0.22, 0.30]."""
    pop_model, base_run, _, ptr_base = pop_2025_participation
    pop = pop_model.pop
    w_hh = np.asarray(base_run.weights, dtype=np.float64)
    w_ind = w_hh[pop.ind_to_hh]

    x_val = math.log(1.01)

    elig = ptr_base.eligible
    earnings = ptr_base.earnings
    eps_ext = participation_elasticities(
        earnings=earnings,
        eligible=elig,
        ind_weights=w_ind,
        band="central",
    )
    ext_num = math.fsum((w_ind[elig] * eps_ext[elig] * earnings[elig] * x_val).tolist())
    ext_den = math.fsum((w_ind[elig] * earnings[elig]).tolist())
    ext_resp = ext_num / ext_den

    sal_hh = np.asarray(base_run.household_arrays["salaires_bruts"], dtype=np.float64)
    eti_vec, e_l_vec = _bracket_elasticities(sal_hh, pop.p_mid, "central")
    e_l_eff = np.minimum(e_l_vec, eti_vec)
    int_num = math.fsum((w_hh * e_l_eff * sal_hh * x_val).tolist())
    int_den = math.fsum((w_hh * sal_hh).tolist())
    int_resp = int_num / int_den

    total_elasticity = (ext_resp + int_resp) / x_val
    assert 0.22 <= total_elasticity <= 0.30


def test_malformed_deciles_raises_value_error(monkeypatch):
    """8. Input validation: malformed decile list (9 values) raises ValueError."""
    orig_params = copy.deepcopy(load_behavioral_parameters())
    bad_params = copy.deepcopy(orig_params)
    bad_params["labor_supply"]["participation"]["deciles"]["central"] = [0.1] * 9

    monkeypatch.setattr(
        participation_mod,
        "load_behavioral_parameters",
        lambda: bad_params,
    )

    earnings = np.array([20_000.0, 35_000.0], dtype=np.float64)
    eligible = np.array([True, True], dtype=bool)
    weights = np.array([1.0, 1.0], dtype=np.float64)

    with pytest.raises(ValueError, match="10"):
        participation_elasticities(
            earnings=earnings,
            eligible=eligible,
            ind_weights=weights,
            band="central",
        )


def test_vat_rise_and_cut_move_participation_symmetrically(pop_2025_participation):
    """9. A VAT rise lowers the real gain from work (fewer workers), a cut raises it."""
    pop_model, base_run, emtr_base, ptr_base = pop_2025_participation

    out = {}
    for label, delta in (("rise", 0.02), ("cut", -0.02)):
        ev = evaluate_behavioral_reform(
            pop_model=pop_model,
            base_run=base_run,
            reform=make_tva_delta_reform(delta_normal=delta),
            lever_family="tva",
            emtr_base=emtr_base,
            ptr_base=ptr_base,
            compute_reform_emtr=False,
        )
        out[label] = ev
    assert out["rise"].participation_change_workers["central"] < 0.0
    assert out["cut"].participation_change_workers["central"] > 0.0
    for band in ("low", "central", "high"):
        assert 0.0 <= out["rise"].theta_participation_micro[band] <= 0.92


def test_ptr_matches_zeroing_one_worker_at_a_time(pop_2025_participation):
    """10. Each worker's PTR equals a direct run that zeroes only that worker's salary."""
    from policyengine_fr.population.runner import _fresh_base_system

    pop_model, _base_run, _emtr, ptr_base = pop_2025_participation
    pop = pop_model.pop
    y = str(pop_model.year)
    elig = np.flatnonzero(ptr_base.eligible)
    n_elig_hh = np.bincount(pop.ind_to_hh[elig], minlength=pop.n_households)[
        pop.ind_to_hh
    ]
    multi = elig[n_elig_hh[elig] >= 2]
    picks = [int(elig[0]), int(elig[len(elig) // 2]), int(multi[0]), int(multi[-1])]

    y1 = np.asarray(
        pop_model._build_simulation(_fresh_base_system()).calculate(
            "revenu_disponible", y
        ),
        dtype=np.float64,
    )
    for i in picks:
        sal = pop.salaire_brut.copy()
        sal[i] = np.float32(0.0)
        sim = pop_model._build_simulation(_fresh_base_system())
        sim.set_input("salaire_brut", y, sal.astype(np.float32))
        y0 = np.asarray(sim.calculate("revenu_disponible", y), dtype=np.float64)
        h = pop.ind_to_hh[i]
        expected = np.clip(
            1.0 - (y1[h] - y0[h]) / float(pop.salaire_brut[i]), -0.5, 0.98
        )
        assert ptr_base.ptr[i] == pytest.approx(expected, abs=1e-6)


def test_offset_booked_equals_participation_revenue_change(pop_2025_participation):
    """11. r_stat x theta_ext equals minus the participation revenue change (CSG +1 pt)."""
    pop_model, base_run, emtr_base, ptr_base = pop_2025_participation
    ev = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=make_csg_all_bases_delta_reform(0.01),
        lever_family="csg",
        emtr_base=emtr_base,
        ptr_base=ptr_base,
    )
    d_rev = ev.participation_delta_revenue_meur["central"]
    assert d_rev < -100.0  # a 1-point CSG rise costs over 100 M€ through exits
    booked = ev.r_stat_meur * ev.theta_participation_micro["central"]
    assert booked == pytest.approx(-d_rev, rel=0.01)
    assert ev.participation_change_workers["central"] < -10_000


@pytest.mark.parametrize(
    ("lever", "make_reform", "size"),
    [
        ("ir", make_ir_proportional_reform, 1.10),
        ("ir", make_ir_proportional_reform, 0.90),
        ("csg", make_csg_all_bases_delta_reform, 0.01),
    ],
)
def test_offset_booked_equals_intensive_revenue_change(
    pop_2025_participation, lever, make_reform, size
):
    """11b. r_stat x theta equals the tax lost on workers, not a share of a larger base.

    These taxes are also paid by pensioners and on capital income, so the full yield
    exceeds the yield on working households. A share measured on the latter and
    applied to the former would overstate the loss by about 30 %.
    """
    pop_model, base_run, emtr_base, _ = pop_2025_participation
    reform = make_reform(size)
    ev = evaluate_behavioral_reform(
        pop_model=pop_model,
        base_run=base_run,
        reform=reform,
        lever_family=lever,
        emtr_base=emtr_base,
        compute_reform_emtr=True,
        include_participation=False,
    )
    # Without r_stat_meur, shares refer to delta_labor_stat_meur: their product is the loss in euros.
    workers = compute_labor_and_eti_offsets(
        pop_model=pop_model,
        base_run=base_run,
        ref_run=pop_model.evaluate(reform),
        emtr_base=emtr_base,
        emtr_reform=compute_active_emtr(pop_model, reform),
        lever_family=lever,
        band="central",
    )
    assert abs(ev.r_stat_meur) > 1.2 * abs(workers.delta_labor_stat_meur)
    for theta, lost_share in (
        (ev.theta_real_micro["central"], workers.theta_real_micro),
        (ev.theta_eti_micro["central"], workers.theta_eti_micro),
    ):
        lost_meur = lost_share * workers.delta_labor_stat_meur
        assert abs(lost_meur) > 500.0
        assert ev.r_stat_meur * theta == pytest.approx(lost_meur, rel=0.001)


def test_top_1pct_elasticities_are_ordered_and_split_real_from_avoidance():
    """11c. Top 1 %: e_L <= ETI in every band; central avoidance (ETI - e_L) is 0.20."""
    top = load_behavioral_parameters()["labor_supply"]["brackets"]["top_1pct"]
    eti, e_l = top["eti"], top["e_L"]
    assert eti["low"] < eti["central"] < eti["high"]
    assert all(e_l[band] <= eti[band] for band in ("low", "central", "high"))
    assert eti["central"] - e_l["central"] == pytest.approx(0.20)


def test_vat_wedge_applies_inside_mixed_reforms(pop_2025_participation):
    """12. A VAT rise bundled with an IR rise adds to the participation response."""
    pop_model, base_run, emtr_base, ptr_base = pop_2025_participation
    common = dict(
        pop_model=pop_model,
        base_run=base_run,
        lever_family="ir",
        emtr_base=emtr_base,
        ptr_base=ptr_base,
    )
    ir_only = evaluate_behavioral_reform(
        reform=make_ir_proportional_reform(1.10), **common
    )
    mixed = evaluate_behavioral_reform(
        reform=(make_ir_proportional_reform(1.10), make_tva_delta_reform(0.02)),
        **common,
    )
    assert (
        mixed.participation_change_workers["central"]
        < ir_only.participation_change_workers["central"]
    )


def test_identical_earnings_share_one_decile():
    """13. Workers with equal earnings get the same elasticity, whatever their order."""
    earnings = np.array([10.0] * 5 + [20.0] * 5 + [30.0] * 10)
    eligible = np.ones(earnings.size, dtype=bool)
    weights = np.ones(earnings.size)
    eps = participation_elasticities(earnings, eligible, weights, "central")
    for value in (10.0, 20.0, 30.0):
        assert np.unique(eps[earnings == value]).size == 1
    shuffled = np.random.default_rng(0).permutation(earnings.size)
    eps_shuffled = participation_elasticities(
        earnings[shuffled], eligible, weights, "central"
    )
    assert np.array_equal(eps_shuffled, eps[shuffled])
