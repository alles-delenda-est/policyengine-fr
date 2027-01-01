"""France household population: runs the law on it, adjusts its weights, audits it."""

from __future__ import annotations

import copy
from dataclasses import dataclass, replace
from functools import partial
import json
import math
from pathlib import Path
import time
from typing import Any

import numpy as np
from policyengine_core.reforms import Reform
from policyengine_core.simulations import Simulation, SimulationBuilder
from policyengine_core.taxbenefitsystems import TaxBenefitSystem

from policyengine_fr import CountryTaxBenefitSystem
from policyengine_fr.variables.gov.dgfip.patrimoine_et_hauts_revenus import ifi_due

from .calibration import CalibrationResult, rake_weights
from .census import (
    RFR_TWO_YEARS_EARLIER,
    HOUSEHOLD_TYPES,
    PopulationArrays,
    build_population_arrays,
    growth_between,
    load_households,
    weighted_rank,
)
from .consumption import ConsumptionResult, evaluate_consumption_and_vat
from .institutions import build_residents

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _fresh_base_system() -> CountryTaxBenefitSystem:
    """Instantiate a clean CountryTaxBenefitSystem with full internal formula bindings."""
    return CountryTaxBenefitSystem()


def load_calibration_targets() -> dict[str, Any]:
    """Load pinned French household macro targets and disclosed wedges."""
    with (_DATA_DIR / "calibration_targets_fr.json").open("r", encoding="utf-8") as fh:
        return json.load(fh)


@dataclass(frozen=True)
class MicroSimRun:
    """Full microsimulation outputs on the calibrated household population."""

    year: int
    reform_name: str
    elapsed_ms: float
    weights: np.ndarray
    household_arrays: dict[str, np.ndarray]
    aggregates_meur: dict[str, float]
    counts: dict[str, float]
    deciles: list[dict[str, Any]]
    pareto_tail: list[dict[str, Any]]
    inequality: dict[str, float]
    wedges_meur: dict[str, Any]
    # Part of ``aggregates_meur`` that belongs to people the households do not describe (institutions.py)
    outside_households_meur: dict[str, float]
    consumption: ConsumptionResult


def _weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    """Compute exact weighted quantile for arbitrary sorted/unsorted values in float64."""
    v = np.asarray(values, dtype=np.float64)
    w = np.asarray(weights, dtype=np.float64)
    order = np.argsort(v, kind="mergesort")
    v_s = v[order]
    w_s = w[order]
    cum_w = np.cumsum(w_s)
    total_w = cum_w[-1]
    if total_w <= 0.0:
        return 0.0
    target = q * total_w
    idx = int(np.searchsorted(cum_w, target, side="left"))
    idx = min(max(idx, 0), v_s.size - 1)
    return float(v_s[idx])


def _weighted_gini(values: np.ndarray, weights: np.ndarray) -> float:
    """Compute weighted Gini coefficient using float64 cumulative Lorenz integration."""
    v = np.maximum(np.asarray(values, dtype=np.float64), 0.0)
    w = np.asarray(weights, dtype=np.float64)
    order = np.argsort(v, kind="mergesort")
    v_s = v[order]
    w_s = w[order]
    total_w = math.fsum(w_s.tolist())
    total_y = math.fsum((w_s * v_s).tolist())
    if total_w <= 0.0 or total_y <= 0.0:
        return 0.0
    cum_w = np.cumsum(w_s)
    cum_y = np.cumsum(w_s * v_s)
    cum_y_prev = np.concatenate(([0.0], cum_y[:-1]))
    # Exact trapezoidal Lorenz area: sum(w_i * (Y_{i-1} + Y_i)) / (W * Y)
    b_lorenz = math.fsum((w_s * (cum_y_prev + cum_y)).tolist()) / (
        2.0 * total_w * total_y
    )
    return float(max(0.0, min(1.0, 1.0 - 2.0 * b_lorenz)))


def _compute_inequality_metrics(
    ndv_uc: np.ndarray, weights: np.ndarray, persons: np.ndarray
) -> dict[str, float]:
    """Gini index, 60 % poverty rate and D9/D1 between persons, as Insee measures them."""
    w_ind = np.asarray(weights, dtype=np.float64) * persons
    median_ndv = _weighted_quantile(ndv_uc, w_ind, 0.50)
    d1_ceil = _weighted_quantile(ndv_uc, w_ind, 0.10)
    d9_floor = _weighted_quantile(ndv_uc, w_ind, 0.90)
    pov_line = 0.60 * median_ndv
    total_w = math.fsum(w_ind.tolist())
    pov_w = math.fsum(np.where(ndv_uc < pov_line, w_ind, 0.0).tolist())
    gini_val = _weighted_gini(ndv_uc, w_ind)
    return {
        "gini": gini_val,
        "gini_ndv": gini_val,
        "poverty_rate_60pct": float(pov_w / total_w) if total_w > 0.0 else 0.0,
        "poverty_line_60pct_eur": float(pov_line),
        "median_ndv_eur": float(median_ndv),
        "d9_d1_ratio": float(d9_floor / d1_ceil) if d1_ceil > 0.0 else 0.0,
    }


def _aggregate_to_hh(values: np.ndarray, to_hh: np.ndarray, n_hh: int) -> np.ndarray:
    """Aggregate lower-level entity array (individu/foyer/famille) to ménage in float64."""
    return np.bincount(
        to_hh, weights=np.asarray(values, dtype=np.float64), minlength=n_hh
    )


# Income groups whose number of households is held: tenths, then the top 1 % in four parts, down
# to the top 0.001 %, the finest group with its own emigration response.
INCOME_GROUP_EDGES = (
    *(d / 10 for d in range(10)),
    0.99,
    0.999,
    0.9999,
    0.99999,
)


def income_group(p_mid: np.ndarray) -> np.ndarray:
    """Index of each household's group in ``INCOME_GROUP_EDGES``."""
    return np.searchsorted(INCOME_GROUP_EDGES, p_mid, side="right") - 1


# In each of these tenths the weights also hold each type of household, children, people at work, owners
# and households without any income of their own.
# Left free, they corrected a surplus of income tax by taking poor families for poor people alone:
# child poverty 18 % instead of 22 in the file (docs/ASSUMPTIONS.md §4.24). The top tenth stays free:
# its records are many and it must still absorb the corrections of taxes on high incomes.
TENTHS_HELD = 9


# Yearly totals (M€) and numbers of tax units the weights are adjusted to
RAKED_AMOUNTS = {
    "salaires_declares": "salaires_declares_meur",
    "pensions_brutes": "pensions_brutes_meur",
    "are_brute": "are_brute_meur",
    "impot_revenu": "ir_brut_avant_credits_meur",
    "cehr": "cehr_meur",
    "pfu_ir": "pfu_ir_meur",
    "csg_patrimoine": "csg_patrimoine_meur",
    "sol_menages": "sol_menages_meur",
    "ifi": "ifi_meur",
}
FLAT_TAX_AT_THE_TOP = (
    (0.99, "pfu_ir_top_1_pct_meur"),
    (0.999, "pfu_ir_top_0_1_pct_meur"),
)
RAKED_TAX_UNITS = (
    "foyers_tranche_30_plus",
    "foyers_tranche_41_plus",
    "foyers_tranche_45",
)


_AMOUNT_NAMES = {"impot_revenu": "ir_brut_avant_credits_meur"}


class SyntheticFrancePopulation:
    """Simulated households of France, with weights adjusted to published totals."""

    def __init__(
        self,
        year: int = 2025,
        *,
        households: dict[str, np.ndarray] | None = None,
        start: SyntheticFrancePopulation | None = None,
    ) -> None:
        """``households`` alone: another file for the base year, in the format of the household file.

        With ``start``, ``households`` is the same population some years later, for example from
        ``france-2040-sim``. The law stays that of ``year``, so amounts must be given net of the growth
        that thresholds and benefits are assumed to follow. ``start`` is the population of the base
        year, whose published totals are carried forward by the
        growth found between the two files, tax by tax (docs/ASSUMPTIONS.md §4.20)."""
        if start is not None and households is None:
            raise ValueError("start needs the households of the later year")
        if start is not None and start.year != int(year):
            raise ValueError(f"start is for {start.year}, not {year}")
        if start is None:
            standard = load_households()
            columns = set(standard)
            households = base_file = standard if households is None else households
        else:
            if start._file is None:
                raise ValueError("start is itself a later year: give the base year")
            base_file = start._file
            columns = set(base_file)
        missing = sorted(columns - set(households))
        if missing:
            raise ValueError(f"households lack {', '.join(missing)}")
        # Kept by the base year only, to measure the growth of later ones
        self._file = households if start is None else None
        self.growth = growth_between(base_file, households)
        self.year = int(year)
        self.targets_doc = load_calibration_targets()
        self.year_targets = self.targets_doc["years"][str(self.year)]
        self.hard_targets = self.year_targets["hard_targets"]
        goal = {k: float(v["target"]) for k, v in self.hard_targets.items()}
        parameters = _fresh_base_system().parameters(f"{self.year}-01-01")
        allowance = parameters.gov.dgfip.ir.abattement_salaires
        wealth_tax = parameters.gov.dgfip.ifi
        self.residents = build_residents(self.year)
        self.pop: PopulationArrays = build_population_arrays(
            year=self.year,
            households=households,
            growth=self.growth,
            menages_total=goal["menages_total"],
            declared_wages_meur=goal["salaires_declares_meur"],
            pensions_meur=goal["pensions_brutes_meur"]
            - float(np.sum(self.residents.weight * self.residents.pension)) / 1e6,
            unemployment_benefits_meur=goal["are_brute_meur"],
            land_meur=goal["sol_menages_meur"],
            work_expense_allowance=(
                float(allowance.taux),
                float(allowance.plancher),
                float(allowance.plafond),
            ),
            aspa_ceilings=(
                float(parameters.gov.cnav.aspa.plafond_seul),
                float(parameters.gov.cnav.aspa.plafond_couple),
            ),
            wealth_tax_brackets=self.year_targets["ifi_brackets"],
            wealth_tax_due=partial(ifi_due, p=wealth_tax),
            main_home_abatement=float(wealth_tax.abattement_residence_principale),
        )
        self._calibration: CalibrationResult | None = None
        self._weights: np.ndarray | None = None
        self._baseline_conso_scale: float | None = None
        self._calibrate(start)

    def _build_simulation(self, tbs: TaxBenefitSystem) -> Simulation:
        """Instantiate entities cleanly and populate contiguous NumPy inputs."""
        pop = self.pop
        sb = SimulationBuilder()
        sb.create_entities(tbs)
        sb.declare_person_entity("individu", np.arange(pop.n_individus, dtype=np.int32))
        sb.declare_entity("foyer_fiscal", np.arange(pop.n_foyers, dtype=np.int32))
        sb.join_with_persons(sb.populations["foyer_fiscal"], pop.ind_to_ff, pop.role_ff)
        sb.declare_entity("famille", np.arange(pop.n_familles, dtype=np.int32))
        sb.join_with_persons(sb.populations["famille"], pop.ind_to_fam, pop.role_fam)
        sb.declare_entity("menage", np.arange(pop.n_households, dtype=np.int32))
        sb.join_with_persons(sb.populations["menage"], pop.ind_to_men, pop.role_men)

        sim = sb.build(tbs)
        y_str = str(self.year)
        for m in range(1, 13):
            m_str = f"{self.year}-{m:02d}"
            sim.set_input("age", m_str, pop.age)
            for name in (
                "recours_asf",
                "recours_aspa",
                "recours_rsa",
                "recours_prime_activite",
            ):
                sim.set_input(name, m_str, getattr(pop, name))

        sim.set_input("salaire_brut", y_str, pop.salaire_brut)
        sim.set_input("pension_retraite", y_str, pop.pension_retraite)
        sim.set_input("pension_invalidite", y_str, pop.pension_invalidite)
        sim.set_input("handicap_aah", y_str, pop.handicap_aah)
        sim.set_input("incapacite_80_pour_cent", y_str, pop.incapacite_80)
        sim.set_input("allocation_chomage_brute", y_str, pop.allocation_chomage_brute)
        sim.set_input("mois_chomage", y_str, pop.mois_chomage)
        sim.set_input("mois_travailles", y_str, pop.mois_travailles)
        sim.set_input("cadre", y_str, pop.cadre)
        sim.set_input("revenus_capital", y_str, pop.revenus_capital)
        sim.set_input(
            "revenus_capital_exoneres_ir", y_str, pop.revenus_capital_exoneres_ir
        )
        sim.set_input(
            "pensions_alimentaires_percues", y_str, pop.pensions_alimentaires_percues
        )

        for name in (
            "heures_supplementaires",
            "remunerations_exonerees_ir",
            "frais_reels",
            "versements_epargne_retraite",
            "pensions_alimentaires_versees",
            "parent_isole",
            "rapport_rfr_n_2",
        ):
            sim.set_input(name, y_str, getattr(pop, name))
        sim.set_input("revenus_fonciers_bruts", y_str, pop.revenus_fonciers_bruts)
        sim.set_input("regime_micro_foncier", y_str, pop.regime_micro_foncier)
        sim.set_input("charges_foncieres_reelles", y_str, pop.charges_foncieres_reelles)
        sim.set_input("plus_values_immobilieres", y_str, pop.plus_values_immobilieres)
        sim.set_input(
            "patrimoine_immobilier_residence_principale",
            y_str,
            pop.patrimoine_immobilier_rp,
        )
        sim.set_input(
            "patrimoine_immobilier_autre", y_str, pop.patrimoine_immobilier_autre
        )

        sim.set_input("dettes_immobilieres", y_str, pop.dettes_immobilieres)
        sim.set_input("ecart_assiette_ifi", y_str, pop.ecart_assiette_ifi)
        sim.set_input("taxe_fonciere_locale", y_str, pop.taxe_fonciere_locale)
        sim.set_input("thrs_locale", y_str, pop.thrs_locale)
        sim.set_input("valeur_terrain_imposable", y_str, pop.valeur_terrain_imposable)
        sim.set_input("zone_apl", y_str, pop.zone_apl)
        sim.set_input("proprietaire_accedant", y_str, pop.proprietaire_accedant)
        for m in range(1, 13):
            sim.set_input("loyer", f"{self.year}-{m:02d}", pop.loyer)
        return sim

    def _extract_household_vectors(
        self, sim: Simulation, tbs: TaxBenefitSystem
    ) -> dict[str, np.ndarray]:
        """Run model graph and aggregate all entity arrays onto ménages in float64."""
        pop = self.pop
        y_str = str(self.year)
        n_hh = pop.n_households

        ndv = np.asarray(sim.calculate("revenu_disponible", y_str), dtype=np.float64)
        ir_ff = np.asarray(sim.calculate("impot_revenu", y_str), dtype=np.float64)
        cehr_ff = np.asarray(sim.calculate("cehr", y_str), dtype=np.float64)
        pfu_ff = np.asarray(sim.calculate("pfu_ir", y_str), dtype=np.float64)
        ifi_ff = np.asarray(sim.calculate("ifi", y_str), dtype=np.float64)
        ps_pat_ff = np.asarray(
            sim.calculate("prelevements_sociaux_patrimoine", y_str), dtype=np.float64
        )

        sal_decl_ind = np.asarray(
            sim.calculate("salaire_declare", y_str), dtype=np.float64
        )
        sal_brut_ind = np.asarray(pop.salaire_brut, dtype=np.float64)
        pen_brut_ind = np.asarray(pop.pension_retraite, dtype=np.float64)
        are_brut_ind = np.asarray(pop.allocation_chomage_brute, dtype=np.float64)
        csg_act_ind = np.asarray(sim.calculate("csg", y_str), dtype=np.float64)
        crds_act_ind = np.asarray(sim.calculate("crds", y_str), dtype=np.float64)
        cotis_sal_ind = np.asarray(
            sim.calculate("cotisations_salariales", y_str), dtype=np.float64
        )
        cotis_pat_ind = np.asarray(
            sim.calculate("cotisations_patronales", y_str), dtype=np.float64
        )
        rg_ind = np.asarray(
            sim.calculate("reduction_generale", y_str), dtype=np.float64
        )
        cotis_pat_net_ind = np.maximum(cotis_pat_ind - rg_ind, 0.0)
        cout_travail_ind = np.asarray(
            sim.calculate("cout_du_travail", y_str), dtype=np.float64
        )
        csg_ret_ind = np.asarray(sim.calculate("csg_retraite", y_str), dtype=np.float64)
        csg_are_ind = np.asarray(sim.calculate("csg_chomage", y_str), dtype=np.float64)

        def by_family(name: str) -> np.ndarray:
            return _aggregate_to_hh(sim.calculate_add(name, y_str), pop.fam_to_hh, n_hh)

        tf_hh = np.asarray(sim.calculate("taxe_fonciere", y_str), dtype=np.float64)
        thrs_hh = np.asarray(
            sim.calculate("taxe_habitation_residence_secondaire", y_str),
            dtype=np.float64,
        )
        dmto_hh = np.asarray(
            sim.calculate("droits_mutation_annualises", y_str), dtype=np.float64
        )
        lvt_hh = np.asarray(sim.calculate("taxe_valeur_sol", y_str), dtype=np.float64)

        # CSG fraction of patrimoine PS (9.2% CSG vs 17.2% total, scaling proportionally with parameter)
        p_pat = tbs.parameters(f"{self.year}-01-01").gov.urssaf.patrimoine
        pat_csg_share = 0.092 / max(float(p_pat.taux_global), 1e-6)

        foyers_imposes_hh = np.bincount(
            pop.ff_to_hh,
            weights=(ir_ff > 0.0).astype(np.float64),
            minlength=n_hh,
        )

        pfu_hh = _aggregate_to_hh(pfu_ff, pop.ff_to_hh, n_hh)

        # Tax units by marginal rate: taxable income per share against the scale's thresholds
        scale = tbs.parameters(f"{self.year}-01-01").gov.dgfip.ir.bareme
        per_share = np.asarray(
            sim.calculate("revenu_net_imposable", y_str), dtype=np.float64
        ) / np.asarray(sim.calculate("nombre_parts", y_str), dtype=np.float64)
        bracket = np.searchsorted(scale.thresholds, per_share, side="right") - 1

        def units_from(first: int) -> np.ndarray:
            return _aggregate_to_hh(bracket >= first, pop.ff_to_hh, n_hh)

        return {
            "revenu_disponible": ndv,
            "ndv_uc": ndv / pop.uc,
            "impot_revenu": _aggregate_to_hh(ir_ff, pop.ff_to_hh, n_hh),
            "foyers_fiscaux": pop.foyers_per_hh.astype(np.float64),
            "foyers_imposes": foyers_imposes_hh,
            "cehr": _aggregate_to_hh(cehr_ff, pop.ff_to_hh, n_hh),
            "pfu_ir": pfu_hh,
            "foyers_tranche_30_plus": units_from(2),
            "foyers_tranche_41_plus": units_from(3),
            "foyers_tranche_45": units_from(4),
            "revenus_capital_exoneres_ir": _aggregate_to_hh(
                np.asarray(pop.revenus_capital_exoneres_ir, dtype=np.float64),
                pop.ind_to_hh,
                n_hh,
            ),
            "ifi": _aggregate_to_hh(ifi_ff, pop.ff_to_hh, n_hh),
            "ps_patrimoine": _aggregate_to_hh(ps_pat_ff, pop.ff_to_hh, n_hh),
            "csg_patrimoine": _aggregate_to_hh(
                ps_pat_ff * pat_csg_share, pop.ff_to_hh, n_hh
            ),
            "salaires_bruts": _aggregate_to_hh(sal_brut_ind, pop.ind_to_hh, n_hh),
            "salaires_declares": _aggregate_to_hh(sal_decl_ind, pop.ind_to_hh, n_hh),
            "pensions_brutes": _aggregate_to_hh(pen_brut_ind, pop.ind_to_hh, n_hh),
            "are_brute": _aggregate_to_hh(are_brut_ind, pop.ind_to_hh, n_hh),
            "csg_activite": _aggregate_to_hh(csg_act_ind, pop.ind_to_hh, n_hh),
            "crds_activite": _aggregate_to_hh(crds_act_ind, pop.ind_to_hh, n_hh),
            "cotisations_salariales": _aggregate_to_hh(
                cotis_sal_ind, pop.ind_to_hh, n_hh
            ),
            "cotisations_patronales": _aggregate_to_hh(
                cotis_pat_ind, pop.ind_to_hh, n_hh
            ),
            "reduction_generale": _aggregate_to_hh(rg_ind, pop.ind_to_hh, n_hh),
            "cotisations_patronales_nettes": _aggregate_to_hh(
                cotis_pat_net_ind, pop.ind_to_hh, n_hh
            ),
            "cout_du_travail": _aggregate_to_hh(cout_travail_ind, pop.ind_to_hh, n_hh),
            "csg_retraite": _aggregate_to_hh(csg_ret_ind, pop.ind_to_hh, n_hh),
            "csg_chomage": _aggregate_to_hh(csg_are_ind, pop.ind_to_hh, n_hh),
            "allocations_familiales": by_family("allocations_familiales"),
            "allocation_soutien_familial": by_family("allocation_soutien_familial"),
            "complement_familial": by_family("complement_familial"),
            "paje_base": by_family("paje_base"),
            "allocation_rentree_scolaire": by_family("allocation_rentree_scolaire"),
            "rsa": by_family("rsa"),
            "prime_activite": by_family("prime_activite"),
            "aspa": by_family("aspa"),
            "aah": _aggregate_to_hh(
                sim.calculate_add("aah", y_str)
                + sim.calculate_add("majoration_vie_autonome", y_str),
                pop.ind_to_hh,
                n_hh,
            ),
            "pensions_invalidite": _aggregate_to_hh(
                pop.pension_invalidite, pop.ind_to_hh, n_hh
            ),
            "apl": by_family("apl"),
            "taxe_fonciere": tf_hh,
            "thrs": thrs_hh,
            "droits_mutation_annualises": dmto_hh,
            "taxe_valeur_sol": lvt_hh,
            "sol_menages": np.asarray(pop.valeur_terrain_imposable, dtype=np.float64),
        }

    def _residents_vectors(self, tbs: TaxBenefitSystem) -> dict[str, np.ndarray]:
        """The law applied to people outside ordinary households, each on their own."""
        r = self.residents
        n = r.weight.size
        sb = SimulationBuilder()
        sb.create_entities(tbs)
        ids = np.arange(n, dtype=np.int32)
        sb.declare_person_entity("individu", ids)
        for entity, role in (
            ("foyer_fiscal", "declarant"),
            ("famille", "parent"),
            ("menage", "personne_de_reference"),
        ):
            sb.declare_entity(entity, ids)
            sb.join_with_persons(sb.populations[entity], ids, np.repeat(role, n))
        sim = sb.build(tbs)
        y = str(self.year)
        for m in range(1, 13):
            month = f"{self.year}-{m:02d}"
            sim.set_input("age", month, r.age)
            sim.set_input("recours_aspa", month, r.claims_aspa)
            sim.set_input("recours_rsa", month, r.claims_rsa)
        sim.set_input("pension_retraite", y, r.pension.astype(np.float32))
        # As for other pensioners, CSG on pensions follows income two years earlier
        earlier = RFR_TWO_YEARS_EARLIER[2024 if self.year <= 2024 else 2025]
        sim.set_input("rapport_rfr_n_2", y, np.where(r.pension > 0.0, earlier, 1.0))
        sim.set_input("handicap_aah", y, r.disabled)
        sim.set_input("en_etablissement_60_jours", y, r.reduced_benefit)

        def yearly(name: str) -> np.ndarray:
            return np.asarray(sim.calculate_add(name, y), dtype=np.float64)

        return {
            "revenu_disponible": yearly("revenu_disponible"),
            "pensions_brutes": r.pension,
            "impot_revenu": yearly("impot_revenu"),
            "cehr": yearly("cehr"),
            "csg_retraite": yearly("csg_retraite"),
            "aspa": yearly("aspa"),
            "aah": yearly("aah"),
            "rsa": yearly("rsa"),
        }

    def _held_counts(self, group: np.ndarray) -> list[np.ndarray]:
        """What the weights must not change: counts from the census tables, in all and in each tenth
        of living standard (``group``) but the top, and amounts already set on published totals (M€)."""
        pop = self.pop

        def people(mask: np.ndarray) -> np.ndarray:
            return _aggregate_to_hh(mask, pop.ind_to_hh, pop.n_households)

        def amount(values: np.ndarray, to_hh: np.ndarray) -> np.ndarray:
            return _aggregate_to_hh(values, to_hh, pop.n_households) / 1e6

        def wealth_tax_units(bracket: int) -> np.ndarray:
            units = pop.wealth_tax_bracket == bracket
            return _aggregate_to_hh(units, pop.ff_to_hh, pop.n_households)

        # One type is left out: it follows from the others and the number of households.
        types = [pop.household_type == t for t in range(1, len(HOUSEHOLD_TYPES))]
        children, workers = people(pop.age < 18), people(pop.salaire_brut > 0.0)
        owners = pop.is_owner.astype(np.float64)
        # Nobody works or has a pension, unemployment benefit or disability benefit; students left out
        income = (
            (pop.salaire_brut > 0.0)
            | pop.is_retired
            | (pop.allocation_chomage_brute > 0.0)
            | (pop.pension_invalidite > 0.0)
            | pop.handicap_aah
        )
        no_income = ((people(income) == 0) & ~pop.is_student).astype(np.float64)
        by_tenth = [
            (group == t) * x
            for t in range(TENTHS_HELD)
            for x in (*types, children, workers, owners, no_income)
        ]
        return [
            *(mask.astype(np.float64) for mask in types),
            *(x.astype(np.float64) for x in by_tenth if np.any(x)),
            children,
            people((pop.age >= 18) & (pop.age < 30)),
            people(pop.age >= 75),
            people(pop.is_retired),
            workers,
            people(pop.allocation_chomage_brute > 0.0),
            people(pop.handicap_aah),
            people(pop.pension_invalidite > 0.0),
            pop.is_owner.astype(np.float64),
            pop.is_student.astype(np.float64),
            pop.is_student * people(pop.age >= 25),
            *(
                wealth_tax_units(b)
                for b in range(1, 1 + int(pop.wealth_tax_bracket.max()))
            ),
            amount(pop.pension_invalidite, pop.ind_to_hh),
            amount(pop.heures_supplementaires, pop.ind_to_hh),
            amount(pop.frais_reels, pop.ind_to_hh),
            amount(pop.versements_epargne_retraite, pop.ff_to_hh),
            amount(pop.pensions_alimentaires_versees, pop.ff_to_hh),
        ]

    def _calibrate(self, start: SyntheticFrancePopulation | None = None) -> None:
        """Adjust the weights to published totals, keeping families and income groups as they are.

        Poverty, the Gini index and D9/D1 are not among the targets. They test the population, mostly
        the household file: types of household do not move between tenths.
        """
        tbs = _fresh_base_system()
        sim = self._build_simulation(tbs)
        vecs = self._extract_household_vectors(sim, tbs)
        w0 = self.pop.prior_weights

        # Income groups are read on living standards (disposable income per consumption unit).
        group = income_group(weighted_rank(vecs["ndv_uc"], w0))
        n_groups = len(INCOME_GROUP_EDGES)
        # Weights of households above the median move less, in proportion to their income.
        standard = vecs["ndv_uc"]
        median = _weighted_quantile(standard, w0, 0.5)
        sizes = np.diff([*INCOME_GROUP_EDGES, 1.0]) * w0.sum()

        residents = self._residents_vectors(tbs)
        elsewhere = {
            RAKED_AMOUNTS[k]: float(np.sum(self.residents.weight * v)) / 1e6
            for k, v in residents.items()
            if k in RAKED_AMOUNTS
        }

        # Totals before any adjustment: a later year's targets are the published ones, moved as
        # these totals move
        self._unadjusted = {k: float(np.sum(w0 * v)) for k, v in vecs.items()}
        for edge, name in FLAT_TAX_AT_THE_TOP:
            top = group >= INCOME_GROUP_EDGES.index(edge)
            self._unadjusted[name] = float(np.sum(w0 * vecs["pfu_ir"] * top))

        def goal(name: str, vector: str) -> float:
            target = float(self.hard_targets[name]["target"])
            if start is None:
                return target - elsewhere.get(name, 0.0)
            before = start._unadjusted[vector]
            if before <= 0.0:
                raise ValueError(f"{vector}: nothing at the start, growth unknown")
            moved = self._unadjusted[vector] / before
            return (target - elsewhere.get(name, 0.0)) * moved

        cols = [(group == g).astype(np.float64) for g in range(n_groups)]
        targets = [float(x) for x in sizes]
        for column in self._held_counts(group):
            cols.append(column)
            targets.append(float(np.sum(w0 * column)))
        # Wealth tax of the top bracket: a few hundred records with very unequal amounts
        top = self.pop.wealth_tax_bracket == self.pop.wealth_tax_bracket.max()
        top = _aggregate_to_hh(top, self.pop.ff_to_hh, self.pop.n_households) > 0
        cols.append(np.where(top, vecs["ifi"], 0.0) / 1e6)
        targets.append(float(np.sum(w0 * cols[-1])))
        for name, target in RAKED_AMOUNTS.items():
            cols.append(vecs[name] / 1e6)
            targets.append(goal(target, name))
        for edge, name in FLAT_TAX_AT_THE_TOP:
            top = group >= INCOME_GROUP_EDGES.index(edge)
            cols.append(np.where(top, vecs["pfu_ir"], 0.0) / 1e6)
            targets.append(goal(name, name))
        for name in RAKED_TAX_UNITS:
            cols.append(vecs[name])
            targets.append(goal(name, name))

        res = rake_weights(
            w0,
            np.column_stack(cols),
            np.array(targets),
            lower=0.25,
            upper=4.0,
            tol=1e-6,
            max_iter=200,
            mobility=1.0 / np.maximum(standard / median, 1.0),
        )
        self._calibration = res
        self._weights = res.weights
        # The groups keep their size, so this only settles ranks inside each group.
        self.pop = replace(self.pop, p_mid=weighted_rank(vecs["ndv_uc"], res.weights))

        if start is not None:
            # Households spend the same share of income as in the base year
            self._baseline_conso_scale = start._baseline_conso_scale
            return
        # Fix baseline Insee CN consumption perimeter scaling factor
        conso_base = evaluate_consumption_and_vat(
            tbs=tbs,
            year=self.year,
            weights=res.weights,
            revenu_disponible=vecs["revenu_disponible"],
            p_mid=self.pop.p_mid,
            macro_targets=self.hard_targets,
            conso_scale=None,
        )
        self._baseline_conso_scale = conso_base.conso_scale

    @property
    def weights(self) -> np.ndarray:
        if self._weights is None:
            self._calibrate()
        assert self._weights is not None
        return self._weights

    @property
    def calibration_result(self) -> CalibrationResult:
        if self._calibration is None:
            self._calibrate()
        assert self._calibration is not None
        return self._calibration

    def evaluate(
        self,
        reform: type[Reform] | tuple[type[Reform], ...] | None = None,
    ) -> MicroSimRun:
        """Evaluate baseline or an arbitrary PolicyEngineFR Reform in contiguous vectorized mode."""
        t0 = time.perf_counter()
        base_sys = _fresh_base_system()
        if reform is None:
            tbs: TaxBenefitSystem = base_sys
            reform_name = "baseline"
        elif isinstance(reform, tuple):
            tbs = base_sys
            names = []
            for r_cls in reform:
                tbs = r_cls(tbs)
                names.append(getattr(r_cls, "name", r_cls.__name__))
            reform_name = " + ".join(names)
        else:
            tbs = reform(base_sys)
            reform_name = getattr(reform, "name", reform.__name__)

        sim = self._build_simulation(tbs)
        vecs = self._extract_household_vectors(sim, tbs)
        w = self.weights
        pop = self.pop

        conso = evaluate_consumption_and_vat(
            tbs=tbs,
            year=self.year,
            weights=w,
            revenu_disponible=vecs["revenu_disponible"],
            p_mid=pop.p_mid,
            macro_targets=self.hard_targets,
            conso_scale=self._baseline_conso_scale,
        )
        vecs["consumption"] = conso.household_consumption_eur
        vecs["vat"] = conso.household_vat_eur

        def _sum_meur(arr: np.ndarray) -> float:
            return math.fsum((w * arr).tolist()) / 1e6

        aggs = {
            "revenu_disponible_meur": _sum_meur(vecs["revenu_disponible"]),
            "salaires_bruts_meur": _sum_meur(vecs["salaires_bruts"]),
            "salaires_declares_meur": _sum_meur(vecs["salaires_declares"]),
            "pensions_brutes_meur": _sum_meur(vecs["pensions_brutes"]),
            "are_brute_meur": _sum_meur(vecs["are_brute"]),
            "ir_brut_avant_credits_meur": _sum_meur(vecs["impot_revenu"]),
            "cehr_meur": _sum_meur(vecs["cehr"]),
            "pfu_ir_meur": _sum_meur(vecs["pfu_ir"]),
            **{
                name: _sum_meur(np.where(pop.p_mid >= edge, vecs["pfu_ir"], 0.0))
                for edge, name in FLAT_TAX_AT_THE_TOP
            },
            "ifi_meur": _sum_meur(vecs["ifi"]),
            "csg_activite_meur": _sum_meur(vecs["csg_activite"]),
            "csg_retraite_meur": _sum_meur(vecs["csg_retraite"]),
            "csg_chomage_meur": _sum_meur(vecs["csg_chomage"]),
            "csg_patrimoine_meur": _sum_meur(vecs["csg_patrimoine"]),
            "csg_totale_modeled_meur": _sum_meur(
                vecs["csg_activite"]
                + vecs["csg_retraite"]
                + vecs["csg_chomage"]
                + vecs["csg_patrimoine"]
            ),
            "cotisations_salariales_meur": _sum_meur(vecs["cotisations_salariales"]),
            "cotisations_patronales_meur": _sum_meur(vecs["cotisations_patronales"]),
            "reduction_generale_meur": _sum_meur(vecs["reduction_generale"]),
            "cotisations_patronales_nettes_meur": _sum_meur(
                vecs["cotisations_patronales_nettes"]
            ),
            "cout_du_travail_meur": _sum_meur(vecs["cout_du_travail"]),
            "taxe_fonciere_meur": _sum_meur(vecs["taxe_fonciere"]),
            "thrs_meur": _sum_meur(vecs["thrs"]),
            "droits_mutation_annualises_meur": _sum_meur(
                vecs["droits_mutation_annualises"]
            ),
            "taxe_valeur_sol_meur": _sum_meur(vecs["taxe_valeur_sol"]),
            "sol_menages_meur": _sum_meur(vecs["sol_menages"]),
            "allocations_familiales_meur": _sum_meur(vecs["allocations_familiales"]),
            "allocation_soutien_familial_meur": _sum_meur(
                vecs["allocation_soutien_familial"]
            ),
            **{
                f"{name}_meur": _sum_meur(vecs[name])
                for name in (
                    "complement_familial",
                    "paje_base",
                    "allocation_rentree_scolaire",
                )
            },
            "rsa_meur": _sum_meur(vecs["rsa"]),
            "prime_activite_meur": _sum_meur(vecs["prime_activite"]),
            "aspa_meur": _sum_meur(vecs["aspa"]),
            "aah_meur": _sum_meur(vecs["aah"]),
            "pensions_invalidite_meur": _sum_meur(vecs["pensions_invalidite"]),
            "apl_meur": _sum_meur(vecs["apl"]),
            "conso_menages_meur": conso.consumption_meur,
            "tva_menages_meur": conso.vat_households_meur,
        }
        # People the households do not describe: part of national totals, not of any household figure
        outside = {
            _AMOUNT_NAMES.get(k, f"{k}_meur"): math.fsum(
                (self.residents.weight * v).tolist()
            )
            / 1e6
            for k, v in self._residents_vectors(tbs).items()
        }
        for name, amount in outside.items():
            aggs[name] += amount
        aggs["csg_totale_modeled_meur"] += outside["csg_retraite_meur"]

        counts = {
            "menages_total": math.fsum(w.tolist()),
            "foyers_fiscaux_total": math.fsum((w * vecs["foyers_fiscaux"]).tolist()),
            "foyers_imposes": math.fsum((w * vecs["foyers_imposes"]).tolist()),
            **{k: math.fsum((w * vecs[k]).tolist()) for k in RAKED_TAX_UNITS},
        }
        # As Insee: students living alone are left out
        ineq = _compute_inequality_metrics(
            vecs["ndv_uc"], w * ~pop.is_student, pop.persons
        )

        # Build D1..D10 deciles and Top 1% / 0.1% / 0.01% / 0.001% nested Pareto tail
        def _slice_summary(label: str, mask: np.ndarray) -> dict[str, Any]:
            w_sub = w[mask]
            w_sum = math.fsum(w_sub.tolist())
            return {
                "id": label,
                "households": w_sum,
                "mean_ndv_eur": (
                    math.fsum((w_sub * vecs["revenu_disponible"][mask]).tolist())
                    / w_sum
                )
                if w_sum > 0
                else 0.0,
                "mean_ndv_uc_eur": (
                    math.fsum((w_sub * vecs["ndv_uc"][mask]).tolist()) / w_sum
                )
                if w_sum > 0
                else 0.0,
                "total_ndv_meur": math.fsum(
                    (w_sub * vecs["revenu_disponible"][mask]).tolist()
                )
                / 1e6,
                "ir_meur": math.fsum((w_sub * vecs["impot_revenu"][mask]).tolist())
                / 1e6,
                "vat_meur": math.fsum((w_sub * vecs["vat"][mask]).tolist()) / 1e6,
            }

        deciles = [
            _slice_summary(
                f"D{d + 1}",
                (pop.p_mid >= d * 0.1)
                & (pop.p_mid < (d + 1) * 0.1 if d < 9 else pop.p_mid <= 1.0),
            )
            for d in range(10)
        ]
        pareto_tail = [
            _slice_summary("Top 1%", pop.p_mid >= 0.99),
            _slice_summary("Top 0.1%", pop.p_mid >= 0.999),
            _slice_summary("Top 0.01%", pop.p_mid >= 0.9999),
            _slice_summary("Top 0.001%", pop.p_mid >= 0.99999),
        ]

        wedges = dict(self.targets_doc["explicit_macro_wedges"])
        wedges["non_household_vat_meur"] = conso.non_household_vat_wedge_meur
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        return MicroSimRun(
            year=self.year,
            reform_name=reform_name,
            elapsed_ms=elapsed_ms,
            weights=w,
            household_arrays=vecs,
            aggregates_meur=aggs,
            counts=counts,
            deciles=deciles,
            pareto_tail=pareto_tail,
            inequality=ineq,
            wedges_meur=wedges,
            outside_households_meur=outside,
            consumption=conso,
        )

    def insee_measures(
        self, run: MicroSimRun, *, with_students: bool = False
    ) -> dict[str, Any]:
        """Inequality as Insee publishes it: living standards before property taxes, students
        living alone left out, and without the pay that is not on tax returns (placed
        profit-sharing and the like), since Insee starts from tax returns.
        ``MicroSimRun.inequality`` counts property taxes, so that reforms of them show.

        Students living alone all look poor here, because neither help from their parents nor grants are
        in the model: ``with_students`` counts them anyway (docs/ASSUMPTIONS.md §4.18)."""
        pop, arrays = self.pop, run.household_arrays
        property_taxes = (
            arrays["taxe_fonciere"]
            + arrays["thrs"]
            + arrays["droits_mutation_annualises"]
            + arrays["taxe_valeur_sol"]
            + arrays["ifi"]
        )
        unseen = _aggregate_to_hh(
            pop.remunerations_exonerees_ir, pop.ind_to_hh, pop.n_households
        )
        standard = arrays["ndv_uc"] + (property_taxes - unseen) / pop.uc
        w = run.weights * (with_students | ~pop.is_student)
        out: dict[str, Any] = _compute_inequality_metrics(standard, w, pop.persons)
        poor = standard < out["poverty_line_60pct_eur"]
        people = w * pop.persons
        by_group = {
            name: (pop.household_type == t, people)
            for t, name in enumerate(HOUSEHOLD_TYPES)
        }
        rates = {k: _share(m & poor, m, weight) for k, (m, weight) in by_group.items()}
        w_ind, poor_ind = w[pop.ind_to_hh], poor[pop.ind_to_hh]
        rates["retraites"] = _share(pop.is_retired & poor_ind, pop.is_retired, w_ind)
        child = pop.age < 18
        rates["moins_de_18_ans"] = _share(child & poor_ind, child, w_ind)
        out["poverty_by_group"] = rates
        return out


def _share(part: np.ndarray, whole: np.ndarray, w: np.ndarray) -> float:
    return float(np.sum(w[part]) / np.sum(w[whole]))


def audit_calibration(year: int = 2025) -> dict[str, Any]:
    """Baseline against published figures.

    ``hard_checks``: most are totals the weights are adjusted to, so a small error there only
    shows that the adjustment converged. ``distributional_checks`` (Gini, poverty, D9/D1,
    measured as Insee does) and most ``comparisons`` are not targets: they test the population.
    Exceptions: property tax and second-home tax, whose rates were set on their yield
    (docs/ASSUMPTIONS.md §4.7).
    """
    pop_model = SyntheticFrancePopulation(year=year)
    run = pop_model.evaluate(None)
    cal = pop_model.calibration_result
    ht = pop_model.hard_targets
    dg = pop_model.year_targets["distributional_gates"]

    checks: list[dict[str, Any]] = []
    for key, spec in ht.items():
        actual = run.counts[key] if key in run.counts else run.aggregates_meur[key]
        target = float(spec["target"])
        tol = float(spec["tolerance"])
        rel_err = abs(actual - target) / target if target > 0 else 0.0
        checks.append(
            {
                "metric": key,
                "actual": round(actual, 2),
                "target": target,
                "rel_err_pct": round(rel_err * 100.0, 3),
                "tol_pct": round(tol * 100.0, 2),
                "passed": rel_err <= tol,
            }
        )

    insee = pop_model.insee_measures(run)
    dist_checks = []
    for key, spec in dg.items():
        actual = insee[key]
        target = float(spec["target"])
        tol_abs = float(spec["tolerance_abs"])
        abs_err = abs(actual - target)
        dist_checks.append(
            {
                "metric": key,
                "actual": round(actual, 4),
                "target": target,
                "abs_err": round(abs_err, 4),
                "tol_abs": tol_abs,
                "passed": abs_err <= tol_abs,
            }
        )

    ratios = cal.ratios
    all_passed = (
        cal.converged
        and all(c["passed"] for c in checks)
        and all(c["passed"] for c in dist_checks)
    )
    return {
        "year": year,
        "n_households": pop_model.pop.n_households,
        "n_individus": pop_model.pop.n_individus,
        "raking_converged": cal.converged,
        "raking_iterations": cal.iterations,
        "raking_max_rel_error": cal.max_rel_error,
        "weight_ratio_min": float(np.min(ratios)),
        "weight_ratio_max": float(np.max(ratios)),
        "elapsed_ms": round(run.elapsed_ms, 2),
        "hard_checks": checks,
        "distributional_checks": dist_checks,
        "comparisons": {
            "poverty_by_group": {
                k: {"model": round(insee["poverty_by_group"][k], 3), "published": v}
                for k, v in pop_model.year_targets["poverty_by_group"].items()
            },
            "amounts_meur": {
                k: {"model": round(run.aggregates_meur[k], 1), "published": v}
                for k, v in pop_model.year_targets["audit_benchmarks"].items()
                if k in run.aggregates_meur
            },
        },
        "wedges_meur": run.wedges_meur,
        "all_passed": all_passed,
    }
