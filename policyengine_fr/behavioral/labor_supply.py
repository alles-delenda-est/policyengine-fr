"""Active-earner EMTR, real labor supply elasticity (e_L), and ETI layer."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Literal

import numpy as np
from policyengine_core.reforms import Reform

from policyengine_fr.population.census import PopulationArrays
from policyengine_fr.population.runner import (
    MicroSimRun,
    SyntheticFrancePopulation,
    _fresh_base_system,
)

from .mpc import load_behavioral_parameters
from .participation import (
    PARTICIPATION_FAMILIES,
    ParticipationRates,
    compute_participation_response,
)

Band = Literal["low", "central", "high"]


@dataclass(frozen=True)
class LaborSupplyResponse:
    """Micro-derived real labor supply (theta_real) & taxable income (theta_eti) offsets."""

    theta_real_micro: float
    theta_eti_micro: float
    delta_labor_stat_meur: float
    delta_labor_beh_meur: float
    active_mean_emtr_base: float
    active_mean_emtr_reform: float
    theta_ext_micro: float = 0.0
    theta_real_intensive_micro: float = 0.0
    delta_participation_workers: float = 0.0
    delta_participation_meur: float = 0.0


def main_earners(pop: PopulationArrays) -> np.ndarray:
    """The person with the highest wage in each household that has one (first on ties)."""
    wage = np.asarray(pop.salaire_brut, dtype=np.float64)
    order = np.lexsort((-wage, pop.ind_to_hh))
    hh = pop.ind_to_hh[order]
    first = order[np.concatenate([[True], hh[1:] != hh[:-1]])]
    out = np.zeros(wage.size, dtype=bool)
    out[first[wage[first] > 0.0]] = True
    return out


def compute_active_emtr(
    pop_model: SyntheticFrancePopulation,
    reform: type[Reform] | tuple[type[Reform], ...] | None = None,
    *,
    delta_wage: float = 500.0,
) -> np.ndarray:
    """Compute exact finite-difference statutory EMTR on each household's main earner.

    Inactive / retired / non-working households have EMTR = 0.0 for the intensive margin.
    """
    pop: PopulationArrays = pop_model.pop
    base_sys = _fresh_base_system()
    if reform is None:
        tbs_base = base_sys
    elif isinstance(reform, tuple):
        tbs_base = base_sys
        for r_cls in reform:
            tbs_base = r_cls(tbs_base)
    else:
        tbs_base = reform(base_sys)

    sim0 = pop_model._build_simulation(tbs_base)
    y_str = str(pop_model.year)
    ndv0 = np.asarray(sim0.calculate("revenu_disponible", y_str), dtype=np.float64)

    # Fresh TBS for perturbed run so holders/caches stay 100% isolated
    base_sys2 = _fresh_base_system()
    if reform is None:
        tbs_pert = base_sys2
    elif isinstance(reform, tuple):
        tbs_pert = base_sys2
        for r_cls in reform:
            tbs_pert = r_cls(tbs_pert)
    else:
        tbs_pert = reform(base_sys2)

    sim1 = pop_model._build_simulation(tbs_pert)
    sal_pert = pop.salaire_brut.copy()
    is_main_earner = main_earners(pop)
    sal_pert[is_main_earner] += float(delta_wage)
    sim1.set_input("salaire_brut", y_str, sal_pert.astype(np.float32))
    ndv1 = np.asarray(sim1.calculate("revenu_disponible", y_str), dtype=np.float64)

    # Aggregate worker flag onto household level
    hh_has_worker = (
        np.bincount(
            pop.ind_to_hh,
            weights=is_main_earner.astype(np.int32),
            minlength=pop.n_households,
        )
        > 0
    )
    emtr = np.where(hh_has_worker, 1.0 - (ndv1 - ndv0) / float(delta_wage), 0.0)
    return np.clip(emtr, 0.0, 0.92)


def _bracket_elasticities(
    sal_hh: np.ndarray,
    p_mid: np.ndarray,
    band: Band,
) -> tuple[np.ndarray, np.ndarray]:
    """Map households into statutory IR/Pareto elasticity regimes (Cabannes et al. / PSS 2014)."""
    cfg = load_behavioral_parameters()["labor_supply"]["brackets"]
    eti = np.zeros_like(sal_hh, dtype=np.float64)
    e_l = np.zeros_like(sal_hh, dtype=np.float64)

    # Approximate household taxable salary brackets aligned to IR tranches + Top 1%
    b0 = sal_hh < 22_000.0
    b11 = (sal_hh >= 22_000.0) & (sal_hh < 45_000.0)
    b30 = (sal_hh >= 45_000.0) & (sal_hh < 95_000.0)
    b41 = (sal_hh >= 95_000.0) & (p_mid < 0.99)
    top1 = p_mid >= 0.99

    for mask, key in (
        (b0, "tmi_0"),
        (b11, "tmi_11"),
        (b30, "tmi_30"),
        (b41, "tmi_41_45_ex_top1"),
        (top1, "top_1pct"),
    ):
        eti[mask] = float(cfg[key]["eti"][band])
        e_l[mask] = float(cfg[key]["e_L"][band])

    return eti, e_l


def compute_labor_and_eti_offsets(
    *,
    pop_model: SyntheticFrancePopulation,
    base_run: MicroSimRun,
    ref_run: MicroSimRun,
    emtr_base: np.ndarray,
    emtr_reform: np.ndarray,
    lever_family: str,
    band: Band = "central",
    extra_tax_rate_delta: np.ndarray | float = 0.0,
    ptr_base: ParticipationRates | None = None,
    ptr_reform: ParticipationRates | None = None,
    r_stat_meur: float | None = None,
) -> LaborSupplyResponse:
    """Compute Saez-consistent domestic Laffer offsets (theta_real <= theta_eti).

    Offsets are shares of ``r_stat_meur`` (full static yield, all households) when it
    is given: the aggregator multiplies that same yield by (1 - theta), so the euros
    booked equal the euros lost on workers. Exception: reforms that combine measures of
    opposite signs, where the caps on theta (0 to 0.95) can bind and book less. Without
    ``r_stat_meur``, shares of the static change in labour taxes on working households.
    """
    w = base_run.weights
    arr0 = base_run.household_arrays
    arr1 = ref_run.household_arrays
    sal_hh = arr0["salaires_bruts"]
    active = sal_hh > 0.0

    # Zero intensive labor supply margin for pure pension / ARE / IFI / LVT shocks if EMTR unaffected
    eti_vec, e_l_vec = _bracket_elasticities(sal_hh, pop_model.pop.p_mid, band)
    e_l_vec = np.minimum(
        e_l_vec, eti_vec
    )  # Guarantee real labor <= total taxable income elasticity

    tau0 = np.clip(emtr_base, 0.0, 0.92)
    tau1_raw = np.asarray(emtr_reform, dtype=np.float64) + np.asarray(
        extra_tax_rate_delta, dtype=np.float64
    )
    tau1 = np.clip(tau1_raw, 0.0, 0.999)

    keep0 = np.maximum(1.0 - tau0, 0.05)
    keep1 = np.maximum(1.0 - tau1, 1e-4)
    ratio = keep1 / keep0

    # Continuous bounded Laffer response on active earners: Y1 = Y0 * (keep1 / keep0)**eps
    # Tax revenue per active household under static vs behavioral:
    tax0 = np.where(
        active,
        arr0["impot_revenu"] + arr0["csg_activite"] + arr0["cotisations_salariales"],
        0.0,
    )
    d_tax_stat = np.where(
        active,
        (arr1["impot_revenu"] + arr1["csg_activite"] + arr1["cotisations_salariales"])
        - tax0,
        0.0,
    )
    if lever_family in ("tva",):
        # VAT acts as a broad consumption wedge shifting net real take-home wage (1 - tau_c)
        d_eff_rate = (
            ref_run.consumption.effective_vat_rate
            - base_run.consumption.effective_vat_rate
        )
        d_tax_stat = d_tax_stat + np.where(
            active, d_eff_rate * ref_run.consumption.household_consumption_eur, 0.0
        )

    # Smooth log-linear revenue erosion/feedback weighted on active earners
    y_base = np.where(active, sal_hh, 0.0)
    # Leakage relative to static tax change:
    dy_real = np.where(active, y_base * (np.power(ratio, e_l_vec) - 1.0), 0.0)
    dy_eti = np.where(active, y_base * (np.power(ratio, eti_vec) - 1.0), 0.0)

    tax_change_real_lost = np.where(active, tau1 * dy_real, 0.0)
    tax_change_eti_lost = np.where(active, tau1 * dy_eti, 0.0)

    tot_stat = math.fsum((w * d_tax_stat).tolist()) / 1e6
    tot_lost_real = math.fsum((w * tax_change_real_lost).tolist()) / 1e6
    tot_lost_eti = math.fsum((w * tax_change_eti_lost).tolist()) / 1e6

    # Losses arise on working households only, but the share must refer to the base it
    # will be applied to (pensioners' and capital-income tax included).
    denom = float(r_stat_meur) if r_stat_meur is not None else tot_stat

    if abs(denom) < 1e-3:
        theta_real_intensive = 0.0
        theta_eti_intensive = 0.0
    else:
        # Opposite sign when tax hike shrinks taxable base -> offset = -lost / denom >= 0
        theta_real_intensive = (
            float(max(0.0, min(-tot_lost_real / denom, 0.92)))
            if np.sign(denom) != np.sign(tot_lost_real)
            else 0.0
        )
        theta_eti_intensive = (
            float(max(theta_real_intensive, min(-tot_lost_eti / denom, 0.95)))
            if np.sign(denom) != np.sign(tot_lost_eti)
            else 0.0
        )

    theta_ext = 0.0
    delta_part_workers = 0.0
    delta_part_meur = 0.0

    if ptr_base is not None and lever_family in PARTICIPATION_FAMILIES:
        part_res = compute_participation_response(
            pop_model=pop_model,
            base_run=base_run,
            ref_run=ref_run,
            ptr_base=ptr_base,
            ptr_reform=ptr_reform,
            lever_family=lever_family,
            band=band,
            tot_stat=tot_stat,
            r_stat_meur=r_stat_meur,
        )
        theta_ext = part_res.theta_ext
        delta_part_workers = part_res.delta_workers
        delta_part_meur = part_res.delta_revenue_meur

    theta_real = min(theta_real_intensive + theta_ext, 0.92)
    theta_eti = max(theta_real, min(theta_eti_intensive + theta_ext, 0.95))

    # Ensure inactive retirees/ARE reforms with near-zero active EMTR delta return clean ~0
    if lever_family in ("pensions", "are", "lvt", "ifi"):
        theta_real = min(theta_real, 0.05)
        theta_eti = max(theta_real, min(theta_eti, 0.08))

    active_w = np.where(active, w, 0.0)
    w_sum = math.fsum(active_w.tolist())
    emtr_b_mean = math.fsum((active_w * tau0).tolist()) / w_sum if w_sum > 0 else 0.0
    emtr_r_mean = math.fsum((active_w * tau1).tolist()) / w_sum if w_sum > 0 else 0.0

    return LaborSupplyResponse(
        theta_real_micro=theta_real,
        theta_eti_micro=theta_eti,
        delta_labor_stat_meur=tot_stat,
        delta_labor_beh_meur=tot_stat - denom * theta_eti,
        active_mean_emtr_base=emtr_b_mean,
        active_mean_emtr_reform=emtr_r_mean,
        theta_ext_micro=theta_ext,
        theta_real_intensive_micro=theta_real_intensive,
        delta_participation_workers=delta_part_workers,
        delta_participation_meur=delta_part_meur,
    )
