"""Vectorized Pareto-tail France population runner, calibration & audit engine."""

from __future__ import annotations

import copy
from dataclasses import dataclass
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

from .archetypes import ARCHETYPES, SyntheticPopulationArrays, build_population_arrays
from .benefit_proxies import AplProxyEstimate, estimate_apl_proxy
from .calibration import CalibrationResult, rake_weights
from .consumption import ConsumptionResult, evaluate_consumption_and_vat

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
    """Full microsimulation outputs on the 11,800-household calibrated population."""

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


# Income groups whose number of households is a calibration constraint: bottom fifth,
# ninth tenth, next 9 %, next 0.9 %, and the top 0.1 % in three parts down to the top
# 0.001 %, the finest group with its own emigration response. The rest follows from the total.
RAKED_INCOME_GROUPS = (
    (0.0, 0.2),
    (0.8, 0.9),
    (0.9, 0.99),
    (0.99, 0.999),
    (0.999, 0.9999),
    (0.9999, 0.99999),
    (0.99999, 1.01),
)


class SyntheticFrancePopulation:
    """11,800-household Pareto-tail calibrated synthetic France population."""

    def __init__(self, year: int = 2025) -> None:
        self.year = int(year)
        self.targets_doc = load_calibration_targets()
        self.year_targets = self.targets_doc["years"][str(self.year)]
        self.hard_targets = self.year_targets["hard_targets"]
        self.pop = build_population_arrays(
            year=self.year,
            menages_total=float(self.hard_targets["menages_total"]["target"]),
        )
        self._calibration: CalibrationResult | None = None
        self._weights: np.ndarray | None = None
        self._baseline_conso_scale: float | None = None
        self._calibrate()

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
            sim.set_input("recours_aspa", m_str, pop.recours_aspa)

        sim.set_input("salaire_brut", y_str, pop.salaire_brut)
        sim.set_input("pension_retraite", y_str, pop.pension_retraite)
        sim.set_input("allocation_chomage_brute", y_str, pop.allocation_chomage_brute)
        sim.set_input("mois_chomage", y_str, pop.mois_chomage)
        sim.set_input("cadre", y_str, pop.cadre)
        sim.set_input("revenus_capital", y_str, pop.revenus_capital)
        sim.set_input(
            "revenus_capital_exoneres_ir", y_str, pop.revenus_capital_exoneres_ir
        )

        sim.set_input("parent_isole", y_str, pop.parent_isole)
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

        sim.set_input("taxe_fonciere_locale", y_str, pop.taxe_fonciere_locale)
        sim.set_input("thrs_locale", y_str, pop.thrs_locale)
        sim.set_input("valeur_terrain_imposable", y_str, pop.valeur_terrain_imposable)
        sim.set_input("zone_apl", y_str, pop.zone_apl)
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

        af_hh = np.asarray(
            sim.calculate_add("allocations_familiales", y_str), dtype=np.float64
        )
        asf_hh = np.asarray(
            sim.calculate_add("allocation_soutien_familial", y_str), dtype=np.float64
        )
        rsa_hh = np.asarray(sim.calculate_add("rsa", y_str), dtype=np.float64)
        ppa_hh = np.asarray(
            sim.calculate_add("prime_activite", y_str), dtype=np.float64
        )
        aspa_hh = np.asarray(sim.calculate_add("aspa", y_str), dtype=np.float64)
        apl_hh = np.asarray(sim.calculate_add("apl", y_str), dtype=np.float64)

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

        # For Top 0.1% PFU audit/constraint: aggregate PFU inside the top 0.1% slices (p >= 0.999)
        pfu_hh = _aggregate_to_hh(pfu_ff, pop.ff_to_hh, n_hh)

        return {
            "revenu_disponible": ndv,
            "ndv_uc": ndv / pop.uc,
            "impot_revenu": _aggregate_to_hh(ir_ff, pop.ff_to_hh, n_hh),
            "foyers_fiscaux": pop.foyers_per_hh.astype(np.float64),
            "foyers_imposes": foyers_imposes_hh,
            "cehr": _aggregate_to_hh(cehr_ff, pop.ff_to_hh, n_hh),
            "pfu_ir": pfu_hh,
            "pfu_ir_top_0_1": np.where(pop.p_mid >= 0.999, pfu_hh, 0.0),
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
            "allocations_familiales": af_hh,
            "allocation_soutien_familial": asf_hh,
            "rsa": rsa_hh,
            "prime_activite": ppa_hh,
            "aspa": aspa_hh,
            "apl": apl_hh,
            "taxe_fonciere": tf_hh,
            "thrs": thrs_hh,
            "droits_mutation_annualises": dmto_hh,
            "taxe_valeur_sol": lvt_hh,
            "sol_menages": np.asarray(pop.valeur_terrain_imposable, dtype=np.float64),
        }

    def _calibrate(self) -> None:
        """Calibrate household weights against independent macro constraints via bounded-logit raking."""
        tbs = _fresh_base_system()
        sim = self._build_simulation(tbs)
        vecs = self._extract_household_vectors(sim, tbs)
        ht = self.hard_targets
        pop = self.pop
        w0 = pop.prior_weights

        # Orthogonal non-redundant raking matrix across household perimeter constraints
        cols = [
            np.ones(pop.n_households, dtype=np.float64),
            vecs["foyers_fiscaux"],
            vecs["foyers_imposes"],
            vecs["salaires_declares"] / 1e6,
            vecs["pensions_brutes"] / 1e6,
            vecs["csg_retraite"] / 1e6,
            vecs["are_brute"] / 1e6,
            vecs["impot_revenu"] / 1e6,
            vecs["cehr"] / 1e6,
            vecs["pfu_ir"] / 1e6,
            vecs["pfu_ir_top_0_1"] / 1e6,
            vecs["csg_patrimoine"] / 1e6,
            vecs["sol_menages"] / 1e6,
            vecs["ifi"] / 1e6,
        ]
        # Keep each income group at its own size, so that `p_mid` stays a percentile.
        group_masks = [
            (pop.p_mid >= lo) & (pop.p_mid < hi) for lo, hi in RAKED_INCOME_GROUPS
        ]
        cols += [mask.astype(np.float64) for mask in group_masks]
        # Families with three or more children stay at their share in ARCHETYPES, below and
        # above the median: left free, the weights raise them by half, mostly well-off ones.
        large = pop.nb_children >= 3
        large_families = [large & (pop.p_mid < 0.5), large & (pop.p_mid >= 0.5)]
        cols += [mask.astype(np.float64) for mask in large_families]
        targets = np.array(
            [
                float(ht["menages_total"]["target"]),
                float(ht["foyers_fiscaux_total"]["target"]),
                float(ht["foyers_imposes"]["target"]),
                float(ht["salaires_declares_meur"]["target"]),
                float(ht["pensions_brutes_meur"]["target"]),
                float(ht["csg_retraite_meur"]["target"]),
                float(ht["are_brute_meur"]["target"]),
                float(ht["ir_brut_avant_credits_meur"]["target"]),
                float(ht["cehr_meur"]["target"]),
                float(ht["pfu_ir_meur"]["target"]),
                float(ht["pfu_ir_top_0_1_pct_meur"]["target"]),
                float(ht["csg_patrimoine_meur"]["target"]),
                float(ht["sol_menages_meur"]["target"]),
                float(ht["ifi_meur"]["target"]),
                *(float(w0[mask].sum()) for mask in group_masks),
                *(float(w0[mask].sum()) for mask in large_families),
            ],
            dtype=np.float64,
        )
        X = np.column_stack(cols)
        res = rake_weights(
            w0, X, targets, lower=0.25, upper=4.0, tol=1e-6, max_iter=200
        )
        self._calibration = res
        self._weights = res.weights

        # Fix baseline Insee CN consumption perimeter scaling factor
        conso_base = evaluate_consumption_and_vat(
            tbs=tbs,
            year=self.year,
            weights=res.weights,
            revenu_disponible=vecs["revenu_disponible"],
            p_mid=pop.p_mid,
            macro_targets=ht,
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
            "pfu_ir_top_0_1_pct_meur": _sum_meur(vecs["pfu_ir_top_0_1"]),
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
            "rsa_meur": _sum_meur(vecs["rsa"]),
            "prime_activite_meur": _sum_meur(vecs["prime_activite"]),
            "aspa_meur": _sum_meur(vecs["aspa"]),
            "apl_meur": _sum_meur(vecs["apl"]),
            "conso_menages_meur": conso.consumption_meur,
            "tva_menages_meur": conso.vat_households_meur,
        }
        counts = {
            "menages_total": math.fsum(w.tolist()),
            "foyers_fiscaux_total": math.fsum((w * vecs["foyers_fiscaux"]).tolist()),
            "foyers_imposes": math.fsum((w * vecs["foyers_imposes"]).tolist()),
        }
        ineq = _compute_inequality_metrics(
            vecs["ndv_uc"],
            w,
            np.bincount(pop.ind_to_hh, minlength=pop.n_households),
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
            consumption=conso,
        )

    def estimate_opt_in_apl_proxy(
        self, run: MicroSimRun | None = None
    ) -> AplProxyEstimate:
        """Return explicit non-statutory APL proxy (never modifies statutory revenu_disponible)."""
        base_run = run if run is not None else self.evaluate(None)
        return estimate_apl_proxy(
            weights=base_run.weights,
            revenu_disponible=base_run.household_arrays["revenu_disponible"],
            uc=self.pop.uc,
            is_owner=self.pop.is_owner,
            nb_children=self.pop.nb_children,
            has_partner=self.pop.has_partner,
        )


def audit_calibration(year: int = 2025) -> dict[str, Any]:
    """Run full baseline evaluation and audit every target, gate, weight bound, and wedge.

    Interpretation: ``hard_checks`` are the aggregates the weights are *raked to*
    (IR, CSG, CEHR, IFI, PFU top tail, land…), so near-zero error there only shows
    the raking converged — it is not out-of-sample validation. The
    ``distributional_checks`` (Gini, poverty, D9/D1) are not raked to, but three
    settings of the population were chosen to approach them (docs/ASSUMPTIONS.md
    §4.11). Only the other aggregates test the model against independent data.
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

    dist_checks = []
    for key, spec in dg.items():
        actual = run.inequality[key]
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
        "n_slices": pop_model.pop.grid.n_slices,
        "n_archetypes": len(ARCHETYPES),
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
        "soft_benefits_meur": {
            "allocations_familiales": round(
                run.aggregates_meur["allocations_familiales_meur"], 1
            ),
            "allocation_soutien_familial": round(
                run.aggregates_meur["allocation_soutien_familial_meur"], 1
            ),
            "rsa": round(run.aggregates_meur["rsa_meur"], 1),
            "prime_activite": round(run.aggregates_meur["prime_activite_meur"], 1),
            "aspa": round(run.aggregates_meur["aspa_meur"], 1),
            "apl_statutory": round(run.aggregates_meur["apl_meur"], 1),
            "apl_proxy_non_statutory": round(
                pop_model.estimate_opt_in_apl_proxy(run).aggregate_meur, 1
            ),
        },
        "wedges_meur": run.wedges_meur,
        "all_passed": all_passed,
    }
