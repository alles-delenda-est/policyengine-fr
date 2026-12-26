"""Tests for `make_csg_all_bases_delta_reform` across wages, pensions, ARE, and capital."""

from __future__ import annotations

import pytest

from policyengine_fr import CountryTaxBenefitSystem, Simulation
from policyengine_fr.reforms import (
    make_csg_all_bases_delta_reform,
    make_lvt_shift_reform,
)


def _mixed_household_situation() -> dict:
    return {
        "individus": {
            "a1": {
                "age": {"2024": 45, "2026": 47},
                "salaire_brut": {"2024": 60_000, "2026": 60_000},
                "revenus_capital": {"2024": 10_000, "2026": 10_000},
            },
            "a2": {
                "age": {"2024": 68, "2026": 70},
                "pension_retraite": {"2024": 36_000, "2026": 36_000},
                "allocation_chomage_brute": {"2024": 0, "2026": 0},
            },
        },
        "foyers_fiscaux": {
            "ff1": {
                "declarants": ["a1", "a2"],
                "revenus_fonciers_bruts": {"2024": 12_000, "2026": 12_000},
                "regime_micro_foncier": {"2024": True, "2026": True},
            }
        },
        "familles": {"fam1": {"parents": ["a1", "a2"], "enfants": []}},
        "menages": {"m1": {"personnes_de_reference": ["a1"], "conjoints": ["a2"]}},
    }


def test_csg_all_bases_shifts_wages_pensions_and_preserves_lfss_2026_step():
    sit = _mixed_household_situation()
    base = Simulation(situation=sit)

    # 0. Income exempt from income tax: 17.2 % social levies, in disposable income,
    # but neither flat tax nor reference income; 17.2 % is kept in 2026.
    exempt_sit = _mixed_household_situation()
    exempt_sit["individus"]["a1"]["revenus_capital_exoneres_ir"] = {
        "2024": 1_000,
        "2026": 1_000,
    }
    exempt = Simulation(situation=exempt_sit)
    for year in ("2024", "2026"):
        change = {
            name: float(exempt.calculate(name, year)[0] - base.calculate(name, year)[0])
            for name in (
                "pfu_ir",
                "cehr",
                "revenu_fiscal_de_reference",
                "prelevements_sociaux_patrimoine",
                "revenu_disponible",
            )
        }
        assert change["pfu_ir"] == change["cehr"] == 0.0
        assert change["revenu_fiscal_de_reference"] == 0.0
        assert change["prelevements_sociaux_patrimoine"] == pytest.approx(172, abs=0.05)
        assert change["revenu_disponible"] == pytest.approx(828, abs=0.05)
    s3 = make_lvt_shift_reform("S3")
    levies = [
        float(sim.calculate("prelevements_sociaux_patrimoine", "2024")[0])
        for sim in (
            Simulation(situation=exempt_sit, reform=s3),
            Simulation(situation=sit, reform=s3),
        )
    ]
    assert levies[0] - levies[1] == pytest.approx(172, abs=0.05)

    # RSA and ASPA count this income; prime d'activité and APL do not.
    def single(age, exempt_income, **income):
        return Simulation(
            situation={
                "individus": {
                    "a1": {
                        "age": {"2024": age},
                        "revenus_capital_exoneres_ir": {"2024": exempt_income},
                        **{name: {"2024": value} for name, value in income.items()},
                    }
                },
                "foyers_fiscaux": {"ff1": {"declarants": ["a1"]}},
                "familles": {
                    "fam1": {
                        "parents": ["a1"],
                        "enfants": [],
                        "recours_aspa": {"2024-06": True},
                    }
                },
                "menages": {"m1": {"personnes_de_reference": ["a1"]}},
            }
        )

    for name, age, income, expected in (
        ("rsa", 40, {}, -100.0),
        ("aspa", 70, {"pension_retraite": 6_000}, -100.0),
        ("prime_activite", 40, {"salaire_brut": 15_000}, 0.0),
    ):
        without, with_exempt = (
            float(single(age, x, **income).calculate(name, "2024-06")[0])
            for x in (0, 1_200)
        )
        assert without > 100.0, name
        assert with_exempt - without == pytest.approx(expected, abs=0.05), name
    ref = Simulation(situation=sit, reform=make_csg_all_bases_delta_reform(0.01))

    # 1. Wages (+1 pp on 98.25% of 60k = +589.50 €)
    delta_csg_sal = float(ref.calculate("csg", "2024")[0]) - float(
        base.calculate("csg", "2024")[0]
    )
    assert delta_csg_sal == pytest.approx(60_000 * 0.9825 * 0.01, abs=0.05)

    # 2. Pension (+1 pp on 36k normal tier = +360 €)
    delta_csg_ret = float(ref.calculate("csg_retraite", "2024")[1]) - float(
        base.calculate("csg_retraite", "2024")[1]
    )
    assert delta_csg_ret == pytest.approx(36_000 * 0.01, abs=0.05)

    # 3. 2024 patrimoine: +1 pp on 10k capital + 8.4k micro-foncier = +184 €
    delta_pat_24 = float(
        ref.calculate("prelevements_sociaux_patrimoine", "2024")[0]
    ) - float(base.calculate("prelevements_sociaux_patrimoine", "2024")[0])
    assert delta_pat_24 == pytest.approx(18_400 * 0.01, abs=0.05)

    # 4. LFSS 2026 step check: taux_global moves from 18.6% to 19.6% (NOT overwritten to 18.2%)!
    ref_sys = CountryTaxBenefitSystem(reform=make_csg_all_bases_delta_reform(0.01))
    assert float(
        ref_sys.parameters("2026-01-01").gov.urssaf.patrimoine.taux_global
    ) == pytest.approx(0.196, rel=1e-6)
    assert float(
        ref_sys.parameters("2026-01-01").gov.urssaf.patrimoine.taux_immobilier
    ) == pytest.approx(0.182, rel=1e-6)
    delta_pat_26 = float(
        ref.calculate("prelevements_sociaux_patrimoine", "2026")[0]
    ) - float(base.calculate("prelevements_sociaux_patrimoine", "2026")[0])
    assert delta_pat_26 == pytest.approx(18_400 * 0.01, abs=0.05)


def test_csg_all_bases_deductibility_modes():
    sys_prop = CountryTaxBenefitSystem(
        reform=make_csg_all_bases_delta_reform(0.01, deductibility_mode="proportional")
    )
    sys_all_ded = CountryTaxBenefitSystem(
        reform=make_csg_all_bases_delta_reform(
            0.01, deductibility_mode="all_deductible"
        )
    )
    sys_non_ded = CountryTaxBenefitSystem(
        reform=make_csg_all_bases_delta_reform(
            0.01, deductibility_mode="non_deductible"
        )
    )
    assert float(
        sys_prop.parameters("2024-01-01").gov.urssaf.csg.activite.deductible.taux
    ) == pytest.approx(0.102 * (6.8 / 9.2), rel=1e-5)
    assert float(
        sys_all_ded.parameters("2024-01-01").gov.urssaf.csg.activite.deductible.taux
    ) == pytest.approx(0.078, rel=1e-5)
    assert float(
        sys_non_ded.parameters("2024-01-01").gov.urssaf.csg.activite.deductible.taux
    ) == pytest.approx(0.068, rel=1e-5)


def test_csg_all_bases_guards_against_pension_tier_inversion():
    # Dropping median (6.6%) by -3.0 pp would hit 3.6% <= 3.8% reduced -> must raise ValueError.
    with pytest.raises(ValueError, match="invert pension CSG tiers"):
        CountryTaxBenefitSystem(reform=make_csg_all_bases_delta_reform(-0.03))
