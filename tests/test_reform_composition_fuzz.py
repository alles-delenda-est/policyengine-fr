"""B4: 4-way permutation fuzz test for order-invariant reform composition (`day2_master_plan.md`)."""

from __future__ import annotations

import itertools

import pytest
from hypothesis import given, settings, strategies as st
from policyengine_core.reforms import Reform

from policyengine_fr import CountryTaxBenefitSystem, Simulation
from policyengine_fr.reforms import (
    make_csg_all_bases_delta_reform,
    make_d_p6_targeted_pension_underindexation_reform,
    make_ir_proportional_reform,
    make_lvt_shift_reform,
)

ALL_PERMS_4 = list(itertools.permutations(range(4)))


@given(
    salaire_brut=st.floats(min_value=0.0, max_value=140_000.0),
    pension=st.floats(min_value=0.0, max_value=80_000.0),
    loyers=st.floats(min_value=0.0, max_value=40_000.0),
    capital=st.floats(min_value=0.0, max_value=50_000.0),
    perm_idx=st.integers(min_value=0, max_value=len(ALL_PERMS_4) - 1),
    year=st.sampled_from(["2024", "2025"]),
)
@settings(max_examples=24, deadline=None)
def test_b4_four_way_reform_composition_permutation_invariance(
    salaire_brut: float,
    pension: float,
    loyers: float,
    capital: float,
    perm_idx: int,
    year: str,
):
    """Any permutation of (LVT S3_IFI, D-P6, CSG all-bases, IR proportional) must give identical outputs."""
    reforms = [
        make_lvt_shift_reform("S3_IFI"),
        make_d_p6_targeted_pension_underindexation_reform(0.03),
        make_csg_all_bases_delta_reform(0.008),
        make_ir_proportional_reform(1.05),
    ]

    def _compose(order: tuple[int, ...]) -> type[Reform]:
        class PermReform(Reform):
            name = f"Perm {order}"

            def apply(self):
                for idx in order:
                    reforms[idx].apply(self)

        return PermReform

    sit = {
        "individus": {
            "a1": {
                "age": {year: 68 if pension > 0 else 45},
                "salaire_brut": {year: float(round(salaire_brut, 2))},
                "pension_retraite": {year: float(round(pension, 2))},
                "revenus_capital": {year: float(round(capital, 2))},
            }
        },
        "foyers_fiscaux": {
            "ff1": {
                "declarants": ["a1"],
                "revenus_fonciers_bruts": {year: float(round(loyers, 2))},
                "patrimoine_immobilier_autre": {year: 1_800_000.0},
            }
        },
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {
            "m1": {
                "personnes_de_reference": ["a1"],
                "taxe_fonciere_locale": {year: 2_000.0},
                "valeur_terrain_imposable": {year: 120_000.0},
            }
        },
    }

    sim_ref = Simulation(situation=sit, reform=_compose((0, 1, 2, 3)))
    sim_perm = Simulation(situation=sit, reform=_compose(ALL_PERMS_4[perm_idx]))

    for var in (
        "revenu_fiscal_de_reference",
        "revenu_net_imposable",
        "impot_revenu",
        "csg",
        "csg_retraite",
        "prelevements_sociaux_patrimoine",
        "ifi",
        "taxe_valeur_sol",
        "revenu_disponible",
    ):
        v_ref = float(sim_ref.calculate(var, year)[0])
        v_perm = float(sim_perm.calculate(var, year)[0])
        assert v_perm == pytest.approx(v_ref, abs=1e-4)
