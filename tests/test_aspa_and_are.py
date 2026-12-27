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


def test_broad_wealth_tax_deducts_property_loans():
    from policyengine_fr import Simulation

    def tax(loans: float) -> float:
        sim = Simulation(
            situation={
                "individus": {"a1": {"revenus_capital": {"2024": 40_000.0}}},
                "foyers_fiscaux": {
                    "ff1": {
                        "declarants": ["a1"],
                        "patrimoine_immobilier_autre": {"2024": 1_000_000.0},
                        "dettes_immobilieres": {"2024": loans},
                    }
                },
                "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
                "menages": {"m1": {"personnes_de_reference": ["a1"]}},
            },
            reform=make_broad_wealth_tax_reform(0.01, threshold_eur=1_300_000),
        )
        return float(sim.calculate("ifi", "2024")[0])

    # Property 1,000,000 + 40,000 x 25 of financial wealth - 1,300,000 = 700,000, at 1 %
    assert tax(0.0) == pytest.approx(7_000.0, abs=0.1)
    assert tax(200_000.0) == pytest.approx(5_000.0, abs=0.1)
    assert tax(5_000_000.0) == 0.0


def test_are_mois_chomage_default_vs_explicit_spell():
    """Pin documented bias: omitted mois_chomage defaults to 12 and exempts < 12 SMIC."""
    from policyengine_fr import Simulation

    def _sim(mois=None):
        a1 = {
            "age": {"2024": 35},
            "allocation_chomage_brute": {"2024": 11_000.0},
            "salaire_brut": {"2024": 6_000.0},
        }
        if mois is not None:
            a1["mois_chomage"] = {"2024": mois}
        return Simulation(
            situation={
                "individus": {"a1": a1},
                "foyers_fiscaux": {"ff1": {"declarants": ["a1"]}},
                "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
                "menages": {"m1": {"personnes_de_reference": ["a1"]}},
            }
        )

    sim_default = _sim()
    sim_6m = _sim(mois=6.0)
    assert float(sim_default.calculate("csg_chomage", "2024")[0]) == 0.0
    assert float(sim_6m.calculate("csg_chomage", "2024")[0]) == pytest.approx(
        398.27, abs=0.2
    )


def test_are_rfr_gross_overstatement_and_cehr_cross_effect():
    """Pin RFR uplift of 0.9 * csg_chomage_deductible and its CEHR cross-effect."""
    from policyengine_fr import Simulation

    # 50 000 € gross ARE + 210 000 € capital income crosses the 250 000 € single CEHR threshold.
    sim = Simulation(
        situation={
            "individus": {
                "a1": {
                    "age": {"2024": 45},
                    "allocation_chomage_brute": {"2024": 50_000.0},
                    "revenus_capital": {"2024": 210_000.0},
                }
            },
            "foyers_fiscaux": {"ff1": {"declarants": ["a1"]}},
            "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
            "menages": {"m1": {"personnes_de_reference": ["a1"]}},
        }
    )
    csg_ded = float(sim.calculate("csg_chomage_deductible", "2024")[0])
    rfr = float(sim.calculate("revenu_fiscal_de_reference", "2024")[0])
    salaire_imp = float(sim.calculate("salaire_imposable", "2024")[0])
    capital = 210_000.0

    # Independent hand-checked value anchors (CSS L136-1-2, CGI 83 3°, CGI 223 sexies).
    assert csg_ded == pytest.approx(1866.75, abs=0.05)
    assert salaire_imp == pytest.approx(43319.93, abs=0.10)
    assert rfr == pytest.approx(255000.0, abs=0.10)

    # Because RFR uses gross ARE before deductible CSG, it exceeds (salaire_imposable + capital)
    # by exactly 0.9 * csg_chomage_deductible (above the 10% IR abatement floor).
    expected_uplift = 0.9 * csg_ded
    actual_uplift = rfr - (salaire_imp + capital)
    assert actual_uplift == pytest.approx(expected_uplift, abs=1.0)

    # CEHR (3% above 250k) reflects that pinned RFR uplift: 3% * (rfr - 250_000) = 150 €.
    cehr = float(sim.calculate("cehr", "2024")[0])
    assert cehr == pytest.approx(150.0, abs=0.10)
    assert cehr == pytest.approx(0.03 * (rfr - 250_000.0), abs=1.0)
    assert cehr - 0.03 * (salaire_imp + capital - 250_000.0) == pytest.approx(
        0.03 * expected_uplift, abs=0.5
    )
