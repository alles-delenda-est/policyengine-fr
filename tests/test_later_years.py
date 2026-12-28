"""The same population in a later year (docs/ASSUMPTIONS.md §4.20), on made-up files."""

from __future__ import annotations

import numpy as np
import pytest

from policyengine_fr.population import SyntheticFrancePopulation, load_households
from policyengine_fr.population.census import growth_between
from policyengine_fr.population.runner import RAKED_AMOUNTS

PAY = ("wage_a", "wage_b", *(f"child_wage_{j}" for j in range(1, 6)))


@pytest.fixture(scope="module")
def start() -> SyntheticFrancePopulation:
    return SyntheticFrancePopulation(year=2025)


def changed(names: tuple[str, ...], factor: float) -> dict[str, np.ndarray]:
    return {k: x * factor if k in names else x for k, x in load_households().items()}


def in_households(model: SyntheticFrancePopulation, name: str) -> float:
    """Total without people in care homes, who stay as many."""
    return float(np.sum(model.weights * model.evaluate().household_arrays[name]))


def test_no_change_gives_the_base_year(start):
    same = SyntheticFrancePopulation(2025, households=load_households(), start=start)
    assert same.calibration_result.converged
    np.testing.assert_allclose(same.weights, start.weights, rtol=1e-9)
    base, later = start.evaluate(), same.evaluate()
    assert later.aggregates_meur == pytest.approx(base.aggregates_meur, rel=1e-9)
    assert later.counts == pytest.approx(base.counts, rel=1e-9)
    assert later.inequality == pytest.approx(base.inequality, rel=1e-9)


def test_pay_up_by_a_tenth(start):
    later = SyntheticFrancePopulation(2025, households=changed(PAY, 1.1), start=start)
    assert later.calibration_result.converged
    assert later.growth.wages == pytest.approx(1.1)
    assert later.growth.pay == pytest.approx(1.1)
    assert later.growth.pensions == later.growth.earners == 1.0
    grown = {
        k: in_households(later, k) / in_households(start, k)
        for k in ("salaires_bruts", "salaires_declares", "pensions_brutes")
    }
    assert grown["salaires_declares"] == pytest.approx(1.1, abs=0.003)
    assert grown["salaires_bruts"] == pytest.approx(1.1, abs=0.01)
    assert grown["pensions_brutes"] == pytest.approx(1.0, abs=1e-5)
    # A progressive scale with unchanged thresholds
    tax = in_households(later, "impot_revenu") / in_households(start, "impot_revenu")
    assert 1.12 < tax < 1.30


def test_twice_as_many_households_double_every_total(start):
    """Numbers of people set on published figures (students, disability, alimony...) must follow."""
    later = SyntheticFrancePopulation(
        2025, households=changed(("weight",), 2.0), start=start
    )
    assert later.calibration_result.converged
    base_run, run = start.evaluate(), later.evaluate()
    for name, x in base_run.household_arrays.items():
        total = np.sum(run.weights * run.household_arrays[name])
        assert total == pytest.approx(2.0 * np.sum(base_run.weights * x), rel=1e-5), (
            name
        )
    np.testing.assert_array_equal(later.pop.is_student, start.pop.is_student)
    np.testing.assert_array_equal(later.pop.handicap_aah, start.pop.handicap_aah)
    # Except people outside households, who are not in the file
    assert run.outside_households_meur == pytest.approx(
        base_run.outside_households_meur
    )
    assert run.inequality["gini"] == pytest.approx(base_run.inequality["gini"])


def test_targets_move_with_the_totals_before_adjustment(start):
    """Older, fewer earners, more property: the adjustment converges on the carried totals."""
    households = changed(("property", "rents"), 1.2)
    old = households["age_a"] >= 65
    households["weight"] = households["weight"] * np.where(old, 1.4, 0.95)
    later = SyntheticFrancePopulation(2025, households=households, start=start)
    result = later.calibration_result
    assert result.converged and result.max_rel_error <= 1e-6
    assert np.all((result.ratios >= 0.25) & (result.ratios <= 4.0))
    before, after = start.evaluate(), later.evaluate()
    w0, w0_later = start.pop.prior_weights, later.pop.prior_weights
    for name in RAKED_AMOUNTS:
        x, y = before.household_arrays[name], after.household_arrays[name]
        unadjusted = np.sum(w0_later * y) / np.sum(w0 * x)
        adjusted = np.sum(later.weights * y) / np.sum(start.weights * x)
        assert adjusted == pytest.approx(unadjusted, rel=1e-4), name
    assert later.growth.pensions > 1.2 > 1.0 > later.growth.earners
    # Each number set on a published figure follows its own group, not the number of households
    g = later.growth

    def people(model, who: np.ndarray, to_household: np.ndarray) -> float:
        return float(np.sum(model.pop.prior_weights[to_household] * who))

    def ratio(field: str, to_household: str) -> float:
        now, then = (
            people(m, getattr(m.pop, field), getattr(m.pop, to_household))
            for m in (later, start)
        )
        return now / then

    homes = np.arange(start.pop.n_households)
    students = people(later, later.pop.is_student, homes) / people(
        start, start.pop.is_student, homes
    )
    assert students == pytest.approx(g.young_adults, rel=0.02)
    assert ratio("handicap_aah", "ind_to_hh") == pytest.approx(g.working_age, rel=0.02)
    assert g.households - g.working_age > 0.05  # so that the two can be told apart
    # Households keep the base year's scale of spending
    assert after.consumption.conso_scale == before.consumption.conso_scale


def test_wrong_arguments(start):
    file = load_households()
    with pytest.raises(ValueError, match="needs the households"):
        SyntheticFrancePopulation(2025, start=start)
    with pytest.raises(ValueError, match="start is for 2025"):
        SyntheticFrancePopulation(2024, households=file, start=start)
    without_rents = {k: x for k, x in file.items() if k != "rents"}
    with pytest.raises(ValueError, match="households lack rents"):
        SyntheticFrancePopulation(2025, households=without_rents, start=start)
    with pytest.raises(ValueError, match="households lack rents"):
        SyntheticFrancePopulation(2025, households=without_rents)
    later = SyntheticFrancePopulation(2025, households=file, start=start)
    with pytest.raises(ValueError, match="itself a later year"):
        SyntheticFrancePopulation(2025, households=file, start=later)


def test_wealth_tax_grows_with_property(start):
    """Thresholds do not move with property: a fifth more of it brings much more than a fifth."""
    later = SyntheticFrancePopulation(
        2025, households=changed(("property", "rents"), 1.2), start=start
    )
    now, before = (in_households(m, "ifi") for m in (later, start))
    assert 1.25 < now / before < 1.6


def test_growth_from_nothing_is_refused():
    file = load_households()
    no_benefit = changed(("jobless_a", "jobless_b"), 0.0)
    for one, other in ((file, no_benefit), (no_benefit, file)):
        with pytest.raises(ValueError, match="unemployment_benefits: nothing in one"):
            growth_between(one, other)
    assert growth_between(no_benefit, no_benefit).unemployment_benefits == 1.0
