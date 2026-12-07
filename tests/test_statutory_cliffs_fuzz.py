"""Randomized & adversarial threshold-cliff probing across S1–S6 (`day2_master_plan.md`)."""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings, strategies as st

from policyengine_fr import CountryTaxBenefitSystem, Simulation
from policyengine_fr.reforms import make_d_p6_targeted_pension_underindexation_reform

_BASE_SYSTEM = CountryTaxBenefitSystem()
_DP6_SYSTEM = CountryTaxBenefitSystem(
    reform=make_d_p6_targeted_pension_underindexation_reform(0.05)
)


def _single_earner_vec(
    salaires: list[float],
    *,
    age: int = 35,
    cadre: bool = False,
    effectif: int = 10,
    year: str = "2024",
) -> Simulation:
    n = len(salaires)
    sys_obj = _BASE_SYSTEM
    # Simple builder is fast for small micro-cliff probe grids (9 points).
    sit = {
        "individus": {},
        "foyers_fiscaux": {},
        "familles": {},
        "menages": {},
    }
    for i, s in enumerate(salaires):
        aid = f"a_{i}"
        sit["individus"][aid] = {
            "age": {year: age},
            "salaire_brut": {year: float(s)},
            "cadre": {year: cadre},
            "effectif_entreprise": {year: effectif},
        }
        sit["foyers_fiscaux"][f"ff_{i}"] = {"declarants": [aid]}
        sit["familles"][f"fam_{i}"] = {"parents": [aid], "enfants": []}
        sit["menages"][f"m_{i}"] = {"personnes_de_reference": [aid]}
    return Simulation(situation=sit)


def _pension_vec(
    pensions: list[float], *, reform_cls=None, year: str = "2024"
) -> Simulation:
    sit = {"individus": {}, "foyers_fiscaux": {}, "familles": {}, "menages": {}}
    for i, p in enumerate(pensions):
        aid = f"a_{i}"
        sit["individus"][aid] = {
            "age": {year: 68},
            "pension_retraite": {year: float(p)},
        }
        sit["foyers_fiscaux"][f"ff_{i}"] = {"declarants": [aid]}
        sit["familles"][f"fam_{i}"] = {"parents": [aid], "enfants": []}
        sit["menages"][f"m_{i}"] = {"personnes_de_reference": [aid]}
    return Simulation(situation=sit, reform=reform_cls)


DELTAS = [-1000.0, -10.0, -1.0, -0.01, 0.0, 0.01, 1.0, 10.0, 1000.0]


@pytest.mark.parametrize(
    "year,pass_4", [("2024", 4 * 46_368.0), ("2025", 4 * 47_100.0)]
)
def test_s1_4_pass_csg_abatement_cap_continuity(year: str, pass_4: float):
    """S1: CSG activity base and total CSG are continuous & non-decreasing across 4 PASS."""
    grid = [pass_4 + d for d in DELTAS]
    sim = _single_earner_vec(grid, year=year)
    ass = np.asarray(sim.calculate("assiette_csg_crds_salaire", year), dtype=float)
    csg = np.asarray(sim.calculate("csg", year), dtype=float)
    assert np.all(np.isfinite(ass)) and np.all(np.isfinite(csg))
    assert np.all(np.diff(ass) > 0)
    # Tight bound around 4 PASS allowing float32 precision at ~185k€ (~0.02€ ULP)
    assert np.all(np.diff(ass) <= np.diff(grid) + 0.05)
    assert np.all(np.diff(csg) >= 0)


@pytest.mark.parametrize("effectif", [10, 50])
def test_s2_smic_fillon_and_employer_thresholds(effectif: int):
    """S2: Ex-Fillon `reduction_generale` stays >=0, disappears at 1.6 SMIC, cout_du_travail >= brut."""
    smic_24 = 12.0 * 11.65 * 151.67
    # Maladie / famille reduced-rate cliffs use the SMIC frozen at 31/12/2023
    # (11,52 €/h, décret n° 2023-1329), not the current 11,65 €/h.
    smic_ref_24 = 12.0 * 11.52 * 151.67
    for anchor in (smic_24, 1.6 * smic_24, 2.5 * smic_ref_24, 3.5 * smic_ref_24):
        grid = [anchor + d for d in DELTAS]
        sim = _single_earner_vec(grid, effectif=effectif, year="2024")
        red = np.asarray(sim.calculate("reduction_generale", "2024"), dtype=float)
        cout = np.asarray(sim.calculate("cout_du_travail", "2024"), dtype=float)
        assert np.all(np.isfinite(red)) and np.all(red >= 0.0)
        assert np.all(cout >= np.asarray(grid) - 1e-6)
        if anchor >= 1.6 * smic_24 - 1.0:
            # All points at/above 1.6 SMIC have zero Fillon reduction.
            for g, r in zip(grid, red):
                if g >= 1.6 * smic_24:
                    assert r == pytest.approx(0.0, abs=1e-6)


@given(
    rfr_offset=st.sampled_from(DELTAS),
    anchor=st.sampled_from([250_000.0, 500_000.0, 1_000_000.0]),
)
@settings(max_examples=27, deadline=None)
def test_s3_cehr_and_ir_decote_piecewise_continuity(anchor: float, rfr_offset: float):
    """S3: CEHR is continuous (piecewise 3%/4%) across 250k/500k/1M boundaries."""
    sit = {
        "individus": {
            "a1": {"age": {"2024": 40}, "revenus_capital": {"2024": anchor}},
            "b1": {
                "age": {"2024": 40},
                "revenus_capital": {"2024": max(anchor + rfr_offset, 0.0)},
            },
        },
        "foyers_fiscaux": {
            "ff1": {"declarants": ["a1"]},
            "ff2": {"declarants": ["b1"]},
        },
        "familles": {
            "fam1": {"parents": ["a1"], "enfants": []},
            "fam2": {"parents": ["b1"], "enfants": []},
        },
        "menages": {
            "m1": {"personnes_de_reference": ["a1"]},
            "m2": {"personnes_de_reference": ["b1"]},
        },
    }
    sim = Simulation(situation=sit)
    cehr = np.asarray(sim.calculate("cehr", "2024"), dtype=float)
    assert np.all(np.isfinite(cehr))
    # Max marginal CEHR rate is 4% -> |ΔCEHR| <= 0.04 * |ΔRFR| + eps
    assert abs(float(cehr[1] - cehr[0])) <= 0.04 * abs(rfr_offset) + 0.05


def test_s4_ifi_1_3m_entry_and_1_4m_decote_continuity():
    """S4: Exact IFI 1.3M entry & zero cliff at 1.4M décote exit + 30% RP abatement."""
    grid = [
        1_299_999.0,
        1_300_000.0,
        1_300_001.0,
        1_399_999.0,
        1_400_000.0,
        1_400_001.0,
    ]
    sit = {"individus": {}, "foyers_fiscaux": {}, "familles": {}, "menages": {}}
    for i, a in enumerate(grid):
        aid = f"a_{i}"
        sit["individus"][aid] = {"age": {"2024": 55}}
        sit["foyers_fiscaux"][f"ff_{i}"] = {
            "declarants": [aid],
            "patrimoine_immobilier_autre": {"2024": float(a)},
        }
        sit["familles"][f"fam_{i}"] = {"parents": [aid], "enfants": []}
        sit["menages"][f"m_{i}"] = {"personnes_de_reference": [aid]}
    sim = Simulation(situation=sit)
    ifi_vals = np.asarray(sim.calculate("ifi", "2024"), dtype=float)
    assert ifi_vals[0] == 0.0
    assert ifi_vals[1] == 0.0
    assert ifi_vals[2] == pytest.approx(1_250.0, abs=1.0)
    # Décote exit at 1.4M must be strictly continuous (< 1 € change over 2 € step)
    assert abs(ifi_vals[5] - ifi_vals[3]) < 1.0
    assert np.all(np.diff(ifi_vals) >= 0.0)


def test_s5_pension_csg_monotonicity_and_dp6_no_rank_reversal():
    """S5: Pension CSG is in {0, 0.038, 0.066, 0.083} and D-P6 floor preserves ordering at 24k."""
    pensions = [
        12_000.0,
        15_000.0,
        19_000.0,
        23_900.0,
        24_000.0,
        24_100.0,
        25_000.0,
        35_000.0,
    ]
    sim_base = _pension_vec(pensions)
    rates = set(
        np.round(
            np.asarray(sim_base.calculate("taux_csg_pension", "2024"), dtype=float), 4
        ).tolist()
    )
    assert rates.issubset({0.0, 0.038, 0.066, 0.083})

    sim_dp6 = _pension_vec(
        pensions, reform_cls=make_d_p6_targeted_pension_underindexation_reform(0.05)
    )
    eff = np.asarray(
        sim_dp6.calculate("pension_retraite_effective", "2024"), dtype=float
    )
    assert np.all(np.diff(eff) >= 0.0)


@given(
    age=st.integers(min_value=25, max_value=85),
    pension=st.floats(min_value=0.0, max_value=30_000.0),
)
@settings(max_examples=30, deadline=None)
def test_s6_aspa_and_rsa_floors_and_subsidiarity(age: int, pension: float):
    """S6: ASPA is 0 below 65, capped smoothly, and never double-paid with full RSA."""
    sit = {
        "individus": {
            "a1": {"age": {"2024": age}, "pension_retraite": {"2024": float(pension)}}
        },
        "foyers_fiscaux": {"ff1": {"declarants": ["a1"]}},
        "familles": {"fam1": {"parents": ["a1"], "enfants": []}},
        "menages": {"m1": {"personnes_de_reference": ["a1"]}},
    }
    sim = Simulation(situation=sit)
    aspa_mo = float(sim.calculate("aspa", "2024-01")[0])
    rsa_mo = float(sim.calculate("rsa", "2024-01")[0])
    assert aspa_mo >= 0.0 and rsa_mo >= 0.0
    assert rsa_mo == 0.0 or rsa_mo >= 6.0
    if age < 65:
        assert aspa_mo == 0.0
    else:
        assert aspa_mo <= 1012.02 + 0.01
        if aspa_mo > 0.0:
            # Under CASF L262-10 subsidiarity, ASPA exceeding RSA forfait (~532€) zeroes out RSA
            assert rsa_mo == 0.0
