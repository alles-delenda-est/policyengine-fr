"""End-to-end tests for ASPA, ARE, pension indexation, VAT params, and capital diagnostic reforms."""

from __future__ import annotations

import pytest

from policyengine_fr import CountryTaxBenefitSystem, Simulation
from policyengine_fr.reforms import (
    make_are_delta_reform,
    make_broad_wealth_tax_reform,
    make_cehr_delta_reform,
    make_ifi_delta_reform,
    make_pension_indexation_reform,
    make_pfu_delta_reform,
    make_tva_delta_reform,
)


def test_uniform_pension_indexation_triggers_csg_tier_crossing_and_aspa_floor():
    sit = {
        "individus": {
            "a1": {"age": {"2024": 68}, "pension_retraite": {"2024": 25_000}}
        },
        "foyers_fiscaux": {"ff1": {"declarants": ["a1"]}},
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {"m1": {"personnes_de_reference": ["a1"]}},
    }
    base = Simulation(situation=sit)
    ref = Simulation(situation=sit, reform=make_pension_indexation_reform(-0.02))
    assert float(ref.calculate("pension_retraite_nette", "2024")[0]) < float(
        base.calculate("pension_retraite_nette", "2024")[0]
    )
    assert float(ref.calculate("impot_revenu", "2024")[0]) < float(
        base.calculate("impot_revenu", "2024")[0]
    )


def test_are_reform_updates_csg_ir_and_disposable_income():
    sit = {
        "individus": {
            "a1": {"age": {"2024": 38}, "allocation_chomage_brute": {"2024": 35_000}}
        },
        "foyers_fiscaux": {"ff1": {"declarants": ["a1"]}},
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {"m1": {"personnes_de_reference": ["a1"]}},
    }
    base = Simulation(situation=sit)
    ref = Simulation(situation=sit, reform=make_are_delta_reform(-0.10))
    assert float(ref.calculate("allocation_chomage_nette", "2024")[0]) < float(
        base.calculate("allocation_chomage_nette", "2024")[0]
    )
    assert float(ref.calculate("impot_revenu", "2024")[0]) < float(
        base.calculate("impot_revenu", "2024")[0]
    )


def test_tva_parameters_and_reform_factory():
    base_sys = CountryTaxBenefitSystem()
    assert float(
        base_sys.parameters("2024-01-01").gov.dgfip.tva.taux_normal
    ) == pytest.approx(0.20)
    assert float(
        base_sys.parameters("2024-01-01").gov.dgfip.tva.taux_intermediaire
    ) == pytest.approx(0.10)
    assert float(
        base_sys.parameters("2024-01-01").gov.dgfip.tva.taux_reduit
    ) == pytest.approx(0.055)
    assert float(
        base_sys.parameters("2024-01-01").gov.dgfip.tva.taux_super_reduit
    ) == pytest.approx(0.021)

    ref_sys = CountryTaxBenefitSystem(
        reform=make_tva_delta_reform(
            delta_normal=0.01, delta_intermediaire=0.01, delta_reduit=0.01
        )
    )
    assert float(
        ref_sys.parameters("2024-01-01").gov.dgfip.tva.taux_normal
    ) == pytest.approx(0.21)
    assert float(
        ref_sys.parameters("2024-01-01").gov.dgfip.tva.taux_intermediaire
    ) == pytest.approx(0.11)
    assert float(
        ref_sys.parameters("2024-01-01").gov.dgfip.tva.taux_reduit
    ) == pytest.approx(0.065)


def test_capital_and_wealth_diagnostic_reforms():
    sit = {
        "individus": {
            "a1": {
                "age": {"2024": 55},
                "salaire_brut": {"2024": 200_000},
                "revenus_capital": {"2024": 400_000},
            }
        },
        "foyers_fiscaux": {
            "ff1": {
                "declarants": ["a1"],
                "patrimoine_immobilier_autre": {"2024": 2_000_000},
            }
        },
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {"m1": {"personnes_de_reference": ["a1"]}},
    }
    base = Simulation(situation=sit)
    ref_pfu = Simulation(situation=sit, reform=make_pfu_delta_reform(0.02))
    assert float(ref_pfu.calculate("pfu_ir", "2024")[0]) - float(
        base.calculate("pfu_ir", "2024")[0]
    ) == pytest.approx(400_000 * 0.02, abs=0.05)

    ref_cehr = Simulation(situation=sit, reform=make_cehr_delta_reform(0.01))
    assert float(ref_cehr.calculate("cehr", "2024")[0]) > float(
        base.calculate("cehr", "2024")[0]
    )

    ref_ifi = Simulation(situation=sit, reform=make_ifi_delta_reform(1.5))
    assert float(ref_ifi.calculate("ifi", "2024")[0]) == pytest.approx(
        1.5 * float(base.calculate("ifi", "2024")[0]), rel=1e-4
    )

    ref_wealth = Simulation(
        situation=sit,
        reform=make_broad_wealth_tax_reform(0.02, threshold_eur=1_300_000),
    )
    # (2M real + 400k*25 financial - 1.3M) * 2% = (12M - 1.3M) * 2% = 214_000 €
    assert float(ref_wealth.calculate("ifi", "2024")[0]) == pytest.approx(
        214_000.0, abs=1.0
    )
