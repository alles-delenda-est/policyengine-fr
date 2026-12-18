"""Tests for cross-repo reforms reused from `LVTShift` and `budget_fr_sim_test`."""

from __future__ import annotations

import pytest

from policyengine_fr import CountryTaxBenefitSystem, Simulation
from policyengine_fr.reforms import (
    load_lvt_yields,
    lvt_variant_rate,
    make_csg_delta_reform,
    make_d_p6_targeted_pension_underindexation_reform,
    make_ir_freeze_brackets_reform,
    make_ir_proportional_reform,
    make_lvt_shift_reform,
)


def _owner_situation(
    *,
    salaire_brut: float = 50_000.0,
    tf_locale: float = 2_000.0,
    thrs_locale: float = 500.0,
    terrain: float = 120_000.0,
    loyers_bruts: float = 0.0,
    regime_micro_foncier: bool = True,
    plus_values: float = 0.0,
    patrimoine_autre: float = 0.0,
    revenus_capital: float = 0.0,
) -> dict:
    return {
        "individus": {
            "a1": {
                "age": {"2024": 45},
                "salaire_brut": {"2024": salaire_brut},
                "revenus_capital": {"2024": revenus_capital},
            }
        },
        "foyers_fiscaux": {
            "ff1": {
                "declarants": ["a1"],
                "revenus_fonciers_bruts": {"2024": loyers_bruts},
                "regime_micro_foncier": {"2024": regime_micro_foncier},
                "plus_values_immobilieres": {"2024": plus_values},
                "patrimoine_immobilier_autre": {"2024": patrimoine_autre},
            }
        },
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {
            "m1": {
                "personnes_de_reference": ["a1"],
                "taxe_fonciere_locale": {"2024": tf_locale},
                "thrs_locale": {"2024": thrs_locale},
                "valeur_terrain_imposable": {"2024": terrain},
            }
        },
    }


def test_country_tax_benefit_system_accepts_reform_directly():
    tbs = CountryTaxBenefitSystem(reform=make_lvt_shift_reform("S1"))
    assert tbs.variables["taxe_fonciere"].is_neutralized is True


def test_lvt_yields_provenance_and_rates():
    yields_data, source = load_lvt_yields()
    assert source["repo"] == "alles-delenda-est/LVTShift"
    assert len(source["sha256"]) == 64
    assert yields_data["land_base"]["taxable_meur"] == 6_122_450
    assert pytest.approx(lvt_variant_rate("S1"), rel=1e-6) == 0.0110
    assert pytest.approx(lvt_variant_rate("S2"), rel=1e-6) == 0.0116
    assert pytest.approx(lvt_variant_rate("S2_IFI"), rel=1e-6) == 0.0120
    assert pytest.approx(lvt_variant_rate("S3"), rel=1e-6) == 0.0130
    assert pytest.approx(lvt_variant_rate("S3_IFI"), rel=1e-6) == 0.0134


def test_lvt_s1_replaces_tf_and_thrs_with_land_value_tax():
    sit = _owner_situation(tf_locale=2_000, thrs_locale=500, terrain=100_000)
    base = Simulation(situation=sit)
    ref = Simulation(situation=sit, reform=make_lvt_shift_reform("S1"))

    assert float(base.calculate("taxe_fonciere", "2024")[0]) == pytest.approx(2_060.0)
    assert float(
        base.calculate("taxe_habitation_residence_secondaire", "2024")[0]
    ) == pytest.approx(515.0)
    assert float(base.calculate("taxe_valeur_sol", "2024")[0]) == 0.0

    assert float(ref.calculate("taxe_fonciere", "2024")[0]) == 0.0
    assert (
        float(ref.calculate("taxe_habitation_residence_secondaire", "2024")[0]) == 0.0
    )
    # 100 000 × 1,10 % = 1 100 € -> apartment with low land share gains disposable income
    assert float(ref.calculate("taxe_valeur_sol", "2024")[0]) == pytest.approx(1_100.0)
    delta_rd = float(ref.calculate("revenu_disponible", "2024")[0]) - float(
        base.calculate("revenu_disponible", "2024")[0]
    )
    assert delta_rd == pytest.approx(2_060.0 + 515.0 - 1_100.0, abs=0.05)


def test_lvt_s1_neutralizes_annualised_dmto_on_real_estate_owner():
    sit = _owner_situation(
        tf_locale=2_000,
        thrs_locale=500,
        terrain=100_000,
        patrimoine_autre=300_000,
    )
    base = Simulation(situation=sit)
    ref = Simulation(situation=sit, reform=make_lvt_shift_reform("S1"))

    dmto_base = float(base.calculate("droits_mutation_annualises", "2024")[0])
    assert dmto_base == pytest.approx(540.02, abs=0.1)
    assert float(ref.calculate("droits_mutation_annualises", "2024")[0]) == 0.0

    delta_rd = float(ref.calculate("revenu_disponible", "2024")[0]) - float(
        base.calculate("revenu_disponible", "2024")[0]
    )
    assert delta_rd == pytest.approx(2_060.0 + 515.0 + dmto_base - 1_100.0, abs=0.1)


def test_lvt_s3_ifi_removes_ifi_gains_and_rental_taxes_but_keeps_pfu():
    sit = _owner_situation(
        tf_locale=3_000,
        thrs_locale=0,
        terrain=800_000,
        loyers_bruts=12_000,
        plus_values=30_000,
        patrimoine_autre=2_000_000,
        revenus_capital=10_000,
    )
    base = Simulation(situation=sit)
    ref = Simulation(situation=sit, reform=make_lvt_shift_reform("S3_IFI"))

    assert float(base.calculate("ifi", "2024")[0]) > 0
    assert float(
        base.calculate("impot_plus_values_immobilieres", "2024")[0]
    ) == pytest.approx(5_700.0)
    assert float(ref.calculate("ifi", "2024")[0]) == 0.0
    assert float(ref.calculate("impot_plus_values_immobilieres", "2024")[0]) == 0.0
    # S3_IFI removes net rental income from taxable RNI while keeping financial PFU + PS untouched
    assert float(ref.calculate("revenu_net_imposable", "2024")[0]) < float(
        base.calculate("revenu_net_imposable", "2024")[0]
    )
    assert float(ref.calculate("pfu_ir", "2024")[0]) == pytest.approx(1_280.0)
    assert float(
        ref.calculate("prelevements_sociaux_patrimoine", "2024")[0]
    ) == pytest.approx(1_720.0)
    assert float(ref.calculate("taxe_valeur_sol", "2024")[0]) == pytest.approx(
        800_000 * 0.0134
    )


def test_lvt_s3_does_not_leak_rsa_or_wipe_rfr():
    """S3 exempts rents from IR/PS without falsely making landlords RSA-eligible."""
    sit = _owner_situation(
        salaire_brut=0,
        tf_locale=2_000,
        thrs_locale=0,
        terrain=150_000,
        loyers_bruts=30_000,
        regime_micro_foncier=False,
    )
    base = Simulation(situation=sit)
    ref = Simulation(situation=sit, reform=make_lvt_shift_reform("S3"))

    assert float(base.calculate_add("rsa", "2024")[0]) == 0.0
    assert float(ref.calculate_add("rsa", "2024")[0]) == 0.0
    assert float(
        base.calculate("revenu_fiscal_de_reference", "2024")[0]
    ) == pytest.approx(30_000.0 * (1.0 - 0.068), abs=0.05)
    assert float(
        ref.calculate("revenu_fiscal_de_reference", "2024")[0]
    ) == pytest.approx(30_000.0, abs=0.05)
    assert float(ref.calculate("revenu_net_imposable", "2024")[0]) == 0.0


def test_budget_levers_ir_proportional_and_csg_delta():
    sit = _owner_situation(salaire_brut=80_000, tf_locale=0, thrs_locale=0, terrain=0)
    base = Simulation(situation=sit)
    ir_up = Simulation(situation=sit, reform=make_ir_proportional_reform(1.05))
    csg_up = Simulation(situation=sit, reform=make_csg_delta_reform(0.01))

    # Above the décote zone, scaling all IR bracket rates by 1.05 scales impot_brut by 1.05
    assert float(ir_up.calculate("impot_brut", "2024")[0]) == pytest.approx(
        1.05 * float(base.calculate("impot_brut", "2024")[0]), rel=1e-4
    )
    # +1 pp CSG on 98.25 % of 80 000 € = +786 € CSG
    assert float(csg_up.calculate("csg", "2024")[0]) - float(
        base.calculate("csg", "2024")[0]
    ) == pytest.approx(80_000 * 0.9825 * 0.01, abs=0.1)


def test_d_p6_targeted_pension_underindexation_matches_day1_clawback_band():
    """Verify `budget_fr_sim_test` day1 Decision D-P6:
    1) Pensions <= €24,000/yr (€2,000/mo) are strictly unaffected.
    2) For higher pensions (e.g. €48,000/yr = €4,000/mo, TMI 30 % + CSG 8.3 % /
       CRDS 0.5 % / CASA 0.3 %), the mechanical fiscal offset (clawback of gross
       savings via lower IR + CSG/CRDS/CASA) falls inside D-P6's [0.35, 0.45] band.
    """
    reform = make_d_p6_targeted_pension_underindexation_reform(0.02)

    low_sit = {
        "individus": {
            "a1": {"age": {"2024": 68}, "pension_retraite": {"2024": 20_000}}
        },
        "foyers_fiscaux": {"ff1": {"declarants": ["a1"]}},
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {"m1": {"personnes_de_reference": ["a1"]}},
    }
    assert float(
        Simulation(situation=low_sit, reform=reform).calculate(
            "revenu_disponible", "2024"
        )[0]
    ) == pytest.approx(
        float(Simulation(situation=low_sit).calculate("revenu_disponible", "2024")[0]),
        abs=0.01,
    )

    high_sit = {
        "individus": {
            "a1": {"age": {"2024": 68}, "pension_retraite": {"2024": 48_000}}
        },
        "foyers_fiscaux": {"ff1": {"declarants": ["a1"]}},
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {"m1": {"personnes_de_reference": ["a1"]}},
    }
    b_sim = Simulation(situation=high_sit)
    r_sim = Simulation(situation=high_sit, reform=reform)
    assert float(
        r_sim.calculate("pension_retraite_effective", "2024")[0]
    ) == pytest.approx(47_520.0, abs=0.05)
    gross_cut = (48_000 - 24_000) * 0.02  # €480 gross pension cut on excess above 24k
    net_loss = float(b_sim.calculate("revenu_disponible", "2024")[0]) - float(
        r_sim.calculate("revenu_disponible", "2024")[0]
    )
    fiscal_clawback_share = 1.0 - (net_loss / gross_cut)
    assert 0.34 <= fiscal_clawback_share <= 0.45, (
        f"Expected mechanical fiscal offset in [0.34, 0.45] per day1 D-P6, got {fiscal_clawback_share:.4f}"
    )

    # Just above threshold: marginal slice only (not clamped to 24,000)
    near_sit = {
        "individus": {
            "a1": {"age": {"2024": 68}, "pension_retraite": {"2024": 25_000}}
        },
        "foyers_fiscaux": {"ff1": {"declarants": ["a1"]}},
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {"m1": {"personnes_de_reference": ["a1"]}},
    }
    r_near = Simulation(situation=near_sit, reform=reform)
    assert float(
        r_near.calculate("pension_retraite_effective", "2024")[0]
    ) == pytest.approx(24_980.0, abs=0.05)


def test_d_p6_updates_rfr_and_csg_tier():
    """Verify D-P6 propagates effective pension into RFR and pension CSG tiers."""
    sit = {
        "individus": {
            "a1": {"age": {"2024": 68}, "pension_retraite": {"2024": 27_700}}
        },
        "foyers_fiscaux": {"ff1": {"declarants": ["a1"]}},
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {"m1": {"personnes_de_reference": ["a1"]}},
    }
    b_sim = Simulation(situation=sit)
    r_sim = Simulation(
        situation=sit, reform=make_d_p6_targeted_pension_underindexation_reform(0.05)
    )
    assert float(
        b_sim.calculate("revenu_fiscal_de_reference", "2024")[0]
    ) == pytest.approx(24_930.0)
    assert float(b_sim.calculate("taux_csg_pension", "2024")[0]) == pytest.approx(0.083)
    # 27,700 - (27,700 - 24,000) * 0.05 = 27,515 -> * 0.90 = 24,763.50 < 24,813
    assert float(
        r_sim.calculate("revenu_fiscal_de_reference", "2024")[0]
    ) == pytest.approx(24_763.50, abs=0.1)
    assert float(r_sim.calculate("taux_csg_pension", "2024")[0]) == pytest.approx(0.066)


def test_ir_freeze_brackets_reform_reverts_2025_to_2024_and_leaves_2024_unchanged():
    """Verify `make_ir_freeze_brackets_reform`:
    1) In 2025, single person reverts to exact 2024 barème (11 497) & décote (889).
    2) In 2025, family quotient capping reverts to 2024 cap (1 791 EUR / half-part).
    3) In 2024, all IR amounts are strictly unchanged.
    """
    freeze = make_ir_freeze_brackets_reform()

    single_sit = {
        "individus": {
            "a1": {
                "age": {"2025": 35, "2024": 35},
                "salaire_declare": {"2025": 30_000, "2024": 30_000},
            }
        },
        "foyers_fiscaux": {"ff1": {"declarants": ["a1"]}},
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {"m1": {"personnes_de_reference": ["a1"]}},
    }
    b25 = Simulation(situation=single_sit)
    r25 = Simulation(situation=single_sit, reform=freeze)

    assert float(b25.calculate("impot_brut", "2025")[0]) == pytest.approx(
        1_694.00, abs=0.05
    )
    assert float(b25.calculate("impot_revenu", "2025")[0]) == pytest.approx(
        1_563.54, abs=0.05
    )
    # Frozen 2024 thresholds: (27 000 - 11 497) * 0.11 = 1 705.33; decote = 889 - 0.4525 * 1 705.33 = 117.34
    assert float(r25.calculate("impot_brut", "2025")[0]) == pytest.approx(
        1_705.33, abs=0.05
    )
    assert float(r25.calculate("decote", "2025")[0]) == pytest.approx(117.34, abs=0.05)
    assert float(r25.calculate("impot_revenu", "2025")[0]) == pytest.approx(
        1_587.99, abs=0.05
    )

    # 2024 itself is completely untouched
    assert float(r25.calculate("impot_brut", "2024")[0]) == pytest.approx(
        float(b25.calculate("impot_brut", "2024")[0]), abs=0.01
    )
    assert float(r25.calculate("impot_revenu", "2024")[0]) == pytest.approx(
        float(b25.calculate("impot_revenu", "2024")[0]), abs=0.01
    )

    # Couple + 2 children at 140 000 EUR (below 144 260 EUR so 10% abatement is equal in 2024/2025)
    # still hits the general QF cap: 2 × 1 791 = 3 582 EUR under 2024 freeze vs 2 × 1 807 in 2025.
    family_sit = {
        "individus": {
            "a1": {"age": {"2025": 40}, "salaire_declare": {"2025": 140_000}},
            "a2": {"age": {"2025": 40}, "salaire_declare": {"2025": 0}},
            "e1": {"age": {"2025": 8}},
            "e2": {"age": {"2025": 10}},
        },
        "foyers_fiscaux": {
            "ff1": {"declarants": ["a1", "a2"], "personnes_a_charge": ["e1", "e2"]}
        },
        "familles": {"fam1": {"parents": ["a1", "a2"], "enfants": ["e1", "e2"]}},
        "menages": {
            "m1": {
                "personnes_de_reference": ["a1"],
                "conjoints": ["a2"],
                "enfants": ["e1", "e2"],
            }
        },
    }
    f_b25 = Simulation(situation=family_sit)
    f_r25 = Simulation(situation=family_sit, reform=freeze)
    f_b24_like = Simulation(
        situation={
            "individus": {
                "a1": {"age": {"2024": 40}, "salaire_declare": {"2024": 140_000}},
                "a2": {"age": {"2024": 40}, "salaire_declare": {"2024": 0}},
                "e1": {"age": {"2024": 8}},
                "e2": {"age": {"2024": 10}},
            },
            "foyers_fiscaux": {
                "ff1": {"declarants": ["a1", "a2"], "personnes_a_charge": ["e1", "e2"]}
            },
            "familles": {"fam1": {"parents": ["a1", "a2"], "enfants": ["e1", "e2"]}},
            "menages": {
                "m1": {
                    "personnes_de_reference": ["a1"],
                    "conjoints": ["a2"],
                    "enfants": ["e1", "e2"],
                }
            },
        }
    )
    assert float(f_r25.calculate("plafonnement_quotient_familial", "2025")[0]) > 0
    assert float(f_r25.calculate("impot_revenu", "2025")[0]) > float(
        f_b25.calculate("impot_revenu", "2025")[0]
    )
    assert float(f_r25.calculate("impot_revenu", "2025")[0]) == pytest.approx(
        float(f_b24_like.calculate("impot_revenu", "2024")[0]), abs=0.05
    )


def test_reforms_match_baseline_when_neutral():
    """Neutral reform parameters must match baseline formulas across all copied variables."""
    sit = {
        "individus": {
            "a1": {
                "age": {"2024": 68},
                "salaire_brut": {"2024": 12_000},
                "pension_retraite": {"2024": 22_000},
                "pensions_alimentaires_percues": {"2024": 2_400},
                "revenus_capital": {"2024": 3_000},
            }
        },
        "foyers_fiscaux": {
            "ff1": {
                "declarants": ["a1"],
                "pensions_alimentaires_versees": {"2024": 1_200},
                "revenus_fonciers_bruts": {"2024": 0},
                "plus_values_immobilieres": {"2024": 1_500},
            }
        },
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {"m1": {"personnes_de_reference": ["a1"]}},
    }
    base = Simulation(situation=sit)
    dp6_zero = Simulation(
        situation=sit, reform=make_d_p6_targeted_pension_underindexation_reform(0.0)
    )
    for var in (
        "revenu_fiscal_de_reference",
        "csg_retraite",
        "crds_retraite",
        "casa_retraite",
        "pension_retraite_declaree",
        "pension_retraite_nette",
        "revenu_disponible",
    ):
        assert float(dp6_zero.calculate(var, "2024")[0]) == pytest.approx(
            float(base.calculate(var, "2024")[0]), abs=1e-4
        )

    lvt_s3_no_rents = Simulation(situation=sit, reform=make_lvt_shift_reform("S3"))
    assert float(
        lvt_s3_no_rents.calculate("revenu_net_imposable", "2024")[0]
    ) == pytest.approx(
        float(base.calculate("revenu_net_imposable", "2024")[0]), abs=1e-4
    )


def test_dp6_and_lvt_s3_composition_is_order_independent():
    """Composing D-P6 and LVT S3 in either order must produce identical RFR, IR, and disposable income."""
    from policyengine_core.reforms import Reform

    sit = {
        "individus": {
            "a1": {"age": {"2024": 68}, "pension_retraite": {"2024": 36_000}}
        },
        "foyers_fiscaux": {
            "ff1": {
                "declarants": ["a1"],
                "revenus_fonciers_bruts": {"2024": 20_000},
                "regime_micro_foncier": {"2024": False},
            }
        },
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {
            "m1": {
                "personnes_de_reference": ["a1"],
                "taxe_fonciere_locale": {"2024": 1_500},
                "valeur_terrain_imposable": {"2024": 100_000},
            }
        },
    }
    dp6 = make_d_p6_targeted_pension_underindexation_reform(0.04)
    lvt_s3 = make_lvt_shift_reform("S3")

    class DP6ThenS3(Reform):
        name = "DP6 then S3"

        def apply(self):
            dp6.apply(self)
            lvt_s3.apply(self)

    class S3ThenDP6(Reform):
        name = "S3 then DP6"

        def apply(self):
            lvt_s3.apply(self)
            dp6.apply(self)

    sim_ab = Simulation(situation=sit, reform=DP6ThenS3)
    sim_ba = Simulation(situation=sit, reform=S3ThenDP6)

    # Effective pension = 36_000 - (36_000 - 24_000)*0.04 = 35_520 -> *0.90 = 31_968; plus 20_000 rent (no 6.8% CSG) = 51_968
    assert float(
        sim_ab.calculate("revenu_fiscal_de_reference", "2024")[0]
    ) == pytest.approx(51_968.0, abs=0.1)
    for var in (
        "revenu_fiscal_de_reference",
        "revenu_net_imposable",
        "impot_revenu",
        "prelevements_sociaux_patrimoine",
        "revenu_disponible",
    ):
        assert float(sim_ab.calculate(var, "2024")[0]) == pytest.approx(
            float(sim_ba.calculate(var, "2024")[0]), abs=1e-4
        )


def test_studio_pristine_base_system_prevents_parameter_cache_bleed():
    """Regression test: querying baseline parameters before cloning a Reform must not leak stale rates."""
    from policyengine_fr.studio import BASE_SYSTEM, _PRISTINE_BASE_SYSTEM

    # Force parameter cache population on BASE_SYSTEM just as live /api/simulate does.
    _ = float(BASE_SYSTEM.parameters("2024").gov.dgfip.ir.bareme.rates[1])
    _ = float(BASE_SYSTEM.parameters("2024").gov.urssaf.csg.activite.deductible.taux)
    reformed = make_ir_proportional_reform(1.10)(_PRISTINE_BASE_SYSTEM)
    reformed_rate = float(reformed.parameters("2024").gov.dgfip.ir.bareme.rates[1])
    assert reformed_rate == pytest.approx(0.121, rel=1e-6)


def test_af_deplafonnement_and_premier_enfant_reforms():
    """Universal full-rate AF restores full benefit to high-income families; 1st-child AF covers 1-child families."""
    from policyengine_fr.population import SyntheticFrancePopulation
    from policyengine_fr.reforms import (
        make_af_deplafonnement_reform,
        make_af_premier_enfant_reform,
    )

    sit_2ch_rich = {
        "individus": {
            "p1": {"age": {"2025": 40}, "salaire_brut": {"2025": 160_000}},
            "e1": {"age": {"2025": 8}},
            "e2": {"age": {"2025": 10}},
        },
        "foyers_fiscaux": {
            "ff1": {"declarants": ["p1"], "personnes_a_charge": ["e1", "e2"]}
        },
        "familles": {"fam1": {"parents": ["p1"], "enfants": ["e1", "e2"]}},
        "menages": {"m1": {"personnes_de_reference": ["p1"], "enfants": ["e1", "e2"]}},
    }
    base_2ch = Simulation(situation=sit_2ch_rich)
    ref_deplaf = Simulation(
        situation=sit_2ch_rich, reform=make_af_deplafonnement_reform()
    )
    af_base = float(base_2ch.calculate_add("allocations_familiales", "2025")[0])
    af_full = float(ref_deplaf.calculate_add("allocations_familiales", "2025")[0])
    assert af_full == pytest.approx(4.0 * af_base, rel=1e-5)

    # Regression for CSS D521-1 complement_degressif: families just above plafond_1 or
    # plafond_2 must receive exact full-rate AF (not ~2x full rate via double-counting)
    # 2025 2-child plafonds: p1 = 65_473 + 2*6_546 = 78_565; p2 = 91_627 + 2*6_546 = 104_719
    # Full rate in 2025: (3*466.44 + 9*474.37) * 0.32 = 1_813.97 EUR
    sit_near_p1 = {
        "individus": {
            "p1": {"age": {"2025": 40}, "salaire_imposable": {"2025": 78_665}},
            "e1": {"age": {"2025": 8}},
            "e2": {"age": {"2025": 10}},
        },
        "foyers_fiscaux": {
            "ff1": {"declarants": ["p1"], "personnes_a_charge": ["e1", "e2"]}
        },
        "familles": {"fam1": {"parents": ["p1"], "enfants": ["e1", "e2"]}},
        "menages": {"m1": {"personnes_de_reference": ["p1"], "enfants": ["e1", "e2"]}},
    }
    sit_near_p2 = {
        "individus": {
            "p1": {"age": {"2025": 40}, "salaire_imposable": {"2025": 104_819}},
            "e1": {"age": {"2025": 8}},
            "e2": {"age": {"2025": 10}},
        },
        "foyers_fiscaux": {
            "ff1": {"declarants": ["p1"], "personnes_a_charge": ["e1", "e2"]}
        },
        "familles": {"fam1": {"parents": ["p1"], "enfants": ["e1", "e2"]}},
        "menages": {"m1": {"personnes_de_reference": ["p1"], "enfants": ["e1", "e2"]}},
    }
    for sit_edge in (sit_near_p1, sit_near_p2):
        af_edge = float(
            Simulation(
                situation=sit_edge, reform=make_af_deplafonnement_reform()
            ).calculate_add("allocations_familiales", "2025")[0]
        )
        assert af_edge == pytest.approx(af_full, rel=1e-5)

    # BMAF Q1 vs Q2 preservation under bmaf_multiplier != 1.0:
    # 2026-02 still reads 2025 BMAF (474.37 * 1.10), whereas 2026-05 reads 2026 BMAF (478.16 * 1.10)
    ref_bmaf_scaled = make_af_premier_enfant_reform(
        taux_premier_enfant=0.16, bmaf_multiplier=1.10
    )
    sit_q1_q2 = {
        "individus": {
            "p1": {"age": {"2026": 35}, "salaire_brut": {"2026": 25_000}},
            "e1": {"age": {"2026": 4}},
        },
        "foyers_fiscaux": {"ff1": {"declarants": ["p1"], "personnes_a_charge": ["e1"]}},
        "familles": {"fam1": {"parents": ["p1"], "enfants": ["e1"]}},
        "menages": {"m1": {"personnes_de_reference": ["p1"], "enfants": ["e1"]}},
    }
    sim_scaled = Simulation(situation=sit_q1_q2, reform=ref_bmaf_scaled)
    assert float(
        sim_scaled.calculate("allocations_familiales", "2026-02")[0]
    ) == pytest.approx(474.37 * 1.10 * 0.16, rel=1e-4)
    assert float(
        sim_scaled.calculate("allocations_familiales", "2026-05")[0]
    ) == pytest.approx(478.16 * 1.10 * 0.16, rel=1e-4)

    # Macro sanity check on SyntheticFrancePopulation(2025): ~0.8–1.5 MdEUR/yr
    pop = SyntheticFrancePopulation(2025)
    pop_base = pop.evaluate(None).aggregates_meur["allocations_familiales_meur"]
    pop_deplaf = pop.evaluate(make_af_deplafonnement_reform()).aggregates_meur[
        "allocations_familiales_meur"
    ]
    assert 600.0 <= (pop_deplaf - pop_base) <= 1_800.0

    # First-child AF extends eligibility to 1-child families without breaking 2+ child rate
    sit_1ch = {
        "individus": {
            "p1": {"age": {"2025": 35}, "salaire_brut": {"2025": 35_000}},
            "e1": {"age": {"2025": 4}},
        },
        "foyers_fiscaux": {"ff1": {"declarants": ["p1"], "personnes_a_charge": ["e1"]}},
        "familles": {"fam1": {"parents": ["p1"], "enfants": ["e1"]}},
        "menages": {"m1": {"personnes_de_reference": ["p1"], "enfants": ["e1"]}},
    }
    base_1ch = Simulation(situation=sit_1ch)
    assert float(base_1ch.calculate_add("allocations_familiales", "2025")[0]) == 0.0
    ref_1ch = Simulation(
        situation=sit_1ch,
        reform=make_af_premier_enfant_reform(taux_premier_enfant=0.16),
    )
    af_1ch = float(ref_1ch.calculate_add("allocations_familiales", "2025")[0])
    assert af_1ch > 800.0
    # 2-child rich family remains quarter-modulated under default 1st-child reform
    ref_1ch_on_2ch = Simulation(
        situation=sit_2ch_rich,
        reform=make_af_premier_enfant_reform(taux_premier_enfant=0.16),
    )
    assert float(
        ref_1ch_on_2ch.calculate_add("allocations_familiales", "2025")[0]
    ) == pytest.approx(af_base, rel=1e-5)


def test_ir_plafond_qf_and_rgdu_slope_reforms():
    """QF ceiling reform lowers IR for high-income families; RGDU slope reform reshapes 2026 relief."""
    from policyengine_fr.reforms import (
        make_ir_plafond_qf_reform,
        make_rgdu_slope_reform,
    )

    sit_qf = {
        "individus": {
            "a1": {"age": {"2025": 42}, "salaire_declare": {"2025": 150_000}},
            "a2": {"age": {"2025": 40}, "salaire_declare": {"2025": 0}},
            "e1": {"age": {"2025": 6}},
            "e2": {"age": {"2025": 9}},
        },
        "foyers_fiscaux": {
            "ff1": {"declarants": ["a1", "a2"], "personnes_a_charge": ["e1", "e2"]}
        },
        "familles": {"fam1": {"parents": ["a1", "a2"], "enfants": ["e1", "e2"]}},
        "menages": {
            "m1": {
                "personnes_de_reference": ["a1"],
                "conjoints": ["a2"],
                "enfants": ["e1", "e2"],
            }
        },
    }
    base_qf = Simulation(situation=sit_qf)
    x2_qf = Simulation(situation=sit_qf, reform=make_ir_plafond_qf_reform(2.0))
    uncap_qf = Simulation(
        situation=sit_qf, reform=make_ir_plafond_qf_reform(uncap=True)
    )
    ir_base = float(base_qf.calculate("impot_revenu", "2025")[0])
    ir_x2 = float(x2_qf.calculate("impot_revenu", "2025")[0])
    ir_uncap = float(uncap_qf.calculate("impot_revenu", "2025")[0])
    assert ir_uncap <= ir_x2 < ir_base

    # 2026 RGDU slope reform: flattening exponent (1.75 -> 1.0) raises reduction at 2 SMIC
    sit_rgdu = {
        "individus": {
            "a1": {
                "age": {"2026": 35},
                "salaire_brut": {"2026": 43_753.76},
                "effectif_entreprise": {"2026": 10},
            }
        },
        "foyers_fiscaux": {"ff1": {"declarants": ["a1"]}},
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {"m1": {"personnes_de_reference": ["a1"]}},
    }
    base_26 = Simulation(situation=sit_rgdu)
    flat_26 = Simulation(
        situation=sit_rgdu, reform=make_rgdu_slope_reform(exposant=1.0, t_min=0.04)
    )
    assert float(flat_26.calculate("reduction_generale", "2026")[0]) > float(
        base_26.calculate("reduction_generale", "2026")[0]
    )
    with pytest.raises(ValueError, match="Specify at least one"):
        make_ir_plafond_qf_reform()


def test_cotisations_patronales_delta_reform_symmetric_and_targeted():
    """make_cotisations_patronales_delta_reform shifts cotisations_patronales & cout_du_travail symmetrically."""
    from policyengine_fr.reforms import make_cotisations_patronales_delta_reform

    with pytest.raises(ValueError, match="Unsupported target"):
        make_cotisations_patronales_delta_reform(1.0, target="invalid")

    sit = {
        "individus": {
            "a1": {
                "age": {"2025": 35, "2026": 35},
                "salaire_brut": {"2025": 60_000, "2026": 60_000},
                "effectif_entreprise": {"2025": 100, "2026": 100},
            }
        },
        "foyers_fiscaux": {"ff1": {"declarants": ["a1"]}},
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {"m1": {"personnes_de_reference": ["a1"]}},
    }

    base = Simulation(situation=sit)
    base_cp_25 = float(base.calculate("cotisations_patronales", "2025")[0])
    base_ct_25 = float(base.calculate("cout_du_travail", "2025")[0])

    # Specific target ("vieillesse") shifts symmetrically for +1 pp and -1 pp
    up_v = Simulation(
        situation=sit,
        reform=make_cotisations_patronales_delta_reform(1.0, target="vieillesse"),
    )
    dn_v = Simulation(
        situation=sit,
        reform=make_cotisations_patronales_delta_reform(-1.0, target="vieillesse"),
    )
    up_cp = float(up_v.calculate("cotisations_patronales", "2025")[0])
    dn_cp = float(dn_v.calculate("cotisations_patronales", "2025")[0])
    up_ct = float(up_v.calculate("cout_du_travail", "2025")[0])
    dn_ct = float(dn_v.calculate("cout_du_travail", "2025")[0])

    assert up_cp - base_cp_25 == pytest.approx(base_cp_25 - dn_cp, rel=1e-6)
    assert up_ct - base_ct_25 == pytest.approx(base_ct_25 - dn_ct, rel=1e-6)
    # 2025 PASS = 47,100 EUR -> +1 pp on vieillesse_plafonnee (471) + vieillesse_deplafonnee (600) = 1,071 EUR
    assert up_cp - base_cp_25 == pytest.approx(1_071.0, abs=1e-4)

    # Target "all" shifts all 7 rates; chomage preserves the 2025-05-01 step into 2026
    up_all = Simulation(
        situation=sit,
        reform=make_cotisations_patronales_delta_reform(1.0, target="all"),
    )
    assert float(up_all.calculate("cotisations_patronales", "2025")[0]) > up_cp
    p_ch = up_all.tax_benefit_system.parameters
    assert float(
        p_ch("2025-01-01").gov.urssaf.cotisations_patronales.chomage
    ) == pytest.approx(0.0505, abs=1e-6)
    assert float(
        p_ch("2026-01-01").gov.urssaf.cotisations_patronales.chomage
    ) == pytest.approx(0.05, abs=1e-6)


def test_runner_exposes_employer_cotisations_and_labor_cost():
    """SyntheticFrancePopulation(2025).evaluate() exposes positive employer cotisations & labor cost."""
    from policyengine_fr.population import SyntheticFrancePopulation

    pop = SyntheticFrancePopulation(2025)
    run = pop.evaluate()
    aggs = run.aggregates_meur
    for key in (
        "cotisations_patronales_meur",
        "reduction_generale_meur",
        "cotisations_patronales_nettes_meur",
        "cout_du_travail_meur",
    ):
        assert key in aggs
        assert aggs[key] > 0.0
    assert aggs["cout_du_travail_meur"] > aggs["salaires_bruts_meur"]
    assert (
        aggs["cotisations_patronales_nettes_meur"] < aggs["cotisations_patronales_meur"]
    )
