"""Years beyond the last fully parameterised year must never be silent.

Without a guard, policyengine-core reuses the last dated parameter value, so a
2026 simulation silently applies 2025 rules (e.g. employer reduced rates and
réduction générale that the 2026 reform replaced). Audit 2026-12-03.
"""

from __future__ import annotations

import warnings

import pytest
from policyengine_core.simulations import SimulationBuilder

import policyengine_fr
from policyengine_fr import (
    LAST_FULLY_PARAMETERISED_YEAR,
    CountryTaxBenefitSystem,
    PartiallyParameterisedYearWarning,
    UnsupportedYearError,
)

SINGLE = {"individus": {"a": {"salaire_brut": {"2025": 30_000, "2026": 30_000}}}}


def _impot(tbs: CountryTaxBenefitSystem, year: str) -> float:
    sim = SimulationBuilder().build_from_entities(tbs, SINGLE)
    return float(sim.calculate("impot_revenu", year)[0])


def test_last_fully_parameterised_year_is_2025():
    assert LAST_FULLY_PARAMETERISED_YEAR == 2025


def test_supported_year_runs_without_warning():
    tbs = CountryTaxBenefitSystem(strict_years=False)
    with warnings.catch_warnings():
        warnings.simplefilter("error", PartiallyParameterisedYearWarning)
        assert _impot(tbs, "2025") > 0


def test_later_year_warns_once_and_still_computes():
    tbs = CountryTaxBenefitSystem(strict_years=False)
    with pytest.warns(PartiallyParameterisedYearWarning, match="2026") as record:
        value = _impot(tbs, "2026")
        _impot(tbs, "2026")
    assert value > 0
    assert (
        sum(issubclass(w.category, PartiallyParameterisedYearWarning) for w in record)
        == 1
    )
    assert "2025" in str(record[0].message)


def test_strict_mode_refuses_later_year():
    tbs = CountryTaxBenefitSystem(strict_years=True)
    with pytest.raises(UnsupportedYearError, match="2026"):
        _impot(tbs, "2026")
    assert _impot(tbs, "2025") > 0  # supported years unaffected


def test_strict_mode_from_environment(monkeypatch):
    monkeypatch.setenv("POLICYENGINE_FR_STRICT_YEARS", "1")
    tbs = CountryTaxBenefitSystem()
    with pytest.raises(UnsupportedYearError):
        _impot(tbs, "2027")


def test_simulation_with_reform_is_also_guarded(monkeypatch):
    from policyengine_fr.reforms import make_ir_proportional_reform

    monkeypatch.delenv("POLICYENGINE_FR_STRICT_YEARS", raising=False)

    with pytest.warns(PartiallyParameterisedYearWarning):
        sim = policyengine_fr.Simulation(
            situation=SINGLE, reform=make_ir_proportional_reform(1.05)
        )
        sim.calculate("impot_revenu", "2026")


def test_guarded_parameters_remain_picklable_and_cloneable():
    import pickle

    tbs = CountryTaxBenefitSystem(strict_years=True)
    restored = pickle.loads(pickle.dumps(tbs.parameters))
    clone = tbs.parameters.clone()
    for node in (restored, clone):
        with pytest.raises(UnsupportedYearError):
            node("2026-01-01")
        assert node("2025-01-01") is not None


def test_each_later_year_warns_separately():
    tbs = CountryTaxBenefitSystem(strict_years=False)
    with pytest.warns(PartiallyParameterisedYearWarning) as record:
        tbs.parameters("2026-01-01")
        tbs.parameters("2027-01-01")
        tbs.parameters("2026-06-01")
    years = sorted(str(w.message).split("; ")[1][:4] for w in record)
    assert years == ["2026", "2027"]


def test_system_clone_gets_its_own_guarded_tree():
    tbs = CountryTaxBenefitSystem(strict_years=True)
    clone = tbs.clone()
    assert clone.parameters is not tbs.parameters
    rate = clone.parameters.gov.dgfip.ir.bareme.brackets[1].rate
    rate.update(period="year:2025:1", value=0.99)
    assert tbs.parameters("2025-01-01").gov.dgfip.ir.bareme.rates[1] == pytest.approx(
        0.11
    )
    with pytest.raises(UnsupportedYearError):
        clone.parameters("2026-01-01")


def test_core_reform_object_inherits_guard():
    from policyengine_core.reforms import Reform

    class NoOp(Reform):
        def apply(self):
            pass

    reformed = NoOp(CountryTaxBenefitSystem(strict_years=True))
    with pytest.raises(UnsupportedYearError):
        reformed.parameters("2026-01-01")
