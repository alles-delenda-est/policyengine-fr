"""Joint Day 2b aggregator: non-double-counting revenue, Stage B incidence, and bands."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Literal

import numpy as np
from policyengine_core.reforms import Reform

from policyengine_fr.population.runner import MicroSimRun, SyntheticFrancePopulation

from .emigration import compute_emigration_response
from .labor_supply import compute_active_emtr, compute_labor_and_eti_offsets
from .mpc import compute_demand_response, household_mpc
from .participation import (
    PARTICIPATION_FAMILIES,
    ParticipationRates,
    compute_participation_tax_rates,
)

Band = Literal["low", "central", "high"]


@dataclass(frozen=True)
class BehavioralEvaluation:
    """Complete Day 2b statutory + behavioral evaluation with low/central/high bands."""

    lever_family: str
    reform_name: str
    r_stat_meur: float
    m_effective: dict[str, float]
    theta_real_micro: dict[str, float]
    theta_eti_micro: dict[str, float]
    theta_emigration: dict[str, float]
    theta_total_with_emigration: dict[str, float]
    r_beh_meur: dict[str, float]
    emigration_exits_foyers: dict[str, float]
    deciles: list[dict[str, Any]]
    pareto_tail: list[dict[str, Any]]
    inequality_delta: dict[str, float]
    theta_participation_micro: dict[str, float] = field(default_factory=dict)
    participation_change_workers: dict[str, float] = field(default_factory=dict)
    participation_delta_revenue_meur: dict[str, float] = field(default_factory=dict)


def combine_non_double_counting(theta_dom: float, theta_emig: float) -> float:
    """Combine domestic & emigration leakages cleanly: 1 - (1 - theta_dom)*(1 - theta_emig)."""
    td = min(max(float(theta_dom), 0.0), 0.95)
    te = min(max(float(theta_emig), 0.0), 0.95)
    return float(1.0 - (1.0 - td) * (1.0 - te))


def _statutory_vat_delta(base_run: MicroSimRun, ref_run: MicroSimRun) -> np.ndarray:
    """First-round statutory VAT-rate burden change holding consumption at baseline C_0.

    Strictly zero for reforms that leave statutory VAT rates unchanged (IR, CSG,
    pensions, ARE, LVT, IFI), avoiding double-counting second-round consumption
    responses via APC * conso_scale in static `r_stat` and decile incidence.
    """
    return base_run.consumption.household_consumption_eur * (
        ref_run.consumption.household_effective_vat_rate
        - base_run.consumption.household_effective_vat_rate
    )


def _distributional_impacts(
    base_run: MicroSimRun,
    ref_run: MicroSimRun,
    p_mid: np.ndarray,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute D1–D10 and nested Pareto tail static incidence per household & % NDV."""
    w = base_run.weights
    # Net household gain/loss: change in revenu_disponible minus first-round statutory VAT shift
    d_ndv = (
        ref_run.household_arrays["revenu_disponible"]
        - base_run.household_arrays["revenu_disponible"]
    )
    d_vat_stat = _statutory_vat_delta(base_run, ref_run)
    delta_hh = d_ndv - d_vat_stat
    b_ndv = np.maximum(base_run.household_arrays["revenu_disponible"], 1.0)

    def _agg(label: str, mask: np.ndarray) -> dict[str, Any]:
        w_s = w[mask]
        w_sum = math.fsum(w_s.tolist())
        tot_d = math.fsum((w_s * delta_hh[mask]).tolist())
        tot_b = math.fsum((w_s * b_ndv[mask]).tolist())
        eur_yr = (tot_d / w_sum) if w_sum > 0 else 0.0
        pct_ndv = (100.0 * tot_d / tot_b) if tot_b > 0 else 0.0
        return {
            "id": label,
            "eur_yr": round(eur_yr, 2),
            "eur_mo": round(eur_yr / 12.0, 2),
            "pct_ndv": round(pct_ndv, 3),
            "households": round(w_sum, 0),
            "total_meur": round(tot_d / 1e6, 2),
        }

    deciles = [
        _agg(
            f"D{d + 1}",
            (p_mid >= d * 0.1) & (p_mid < (d + 1) * 0.1 if d < 9 else p_mid <= 1.0),
        )
        for d in range(10)
    ]
    tail = [
        _agg("Top 1%", p_mid >= 0.99),
        _agg("Top 0.1%", p_mid >= 0.999),
        _agg("Top 0.01%", p_mid >= 0.9999),
        _agg("Top 0.001%", p_mid >= 0.99999),
    ]
    return deciles, tail


def evaluate_behavioral_reform(
    *,
    pop_model: SyntheticFrancePopulation,
    base_run: MicroSimRun,
    reform: type[Reform] | tuple[type[Reform], ...] | None,
    lever_family: str,
    emtr_base: np.ndarray | None = None,
    compute_reform_emtr: bool = True,
    extra_wealth_rate_pp: float = 0.0,
    ptr_base: ParticipationRates | None = None,
    include_participation: bool = True,
) -> BehavioralEvaluation:
    """Evaluate reform + full low/central/high MPC, EMTR/ETI/e_L, & Top-tail emigration."""
    ref_run = pop_model.evaluate(reform)
    base_emtr = compute_active_emtr(pop_model, None) if emtr_base is None else emtr_base
    if compute_reform_emtr and reform is not None and lever_family in ("ir", "csg"):
        ref_emtr = compute_active_emtr(pop_model, reform)
    else:
        ref_emtr = base_emtr

    # PTRs only where the margin applies; reform PTRs follow the reform-EMTR switch
    if include_participation and lever_family in PARTICIPATION_FAMILIES:
        base_ptr: ParticipationRates | None = (
            compute_participation_tax_rates(pop_model, None)
            if ptr_base is None
            else ptr_base
        )
        if compute_reform_emtr and reform is not None and lever_family in ("ir", "csg"):
            ref_ptr: ParticipationRates | None = compute_participation_tax_rates(
                pop_model, reform
            )
        else:
            ref_ptr = base_ptr
    else:
        base_ptr = None
        ref_ptr = None

    w = base_run.weights
    # Net fiscal yield (+ = revenue gain / deficit improvement for government)
    d_ndv = (
        ref_run.household_arrays["revenu_disponible"]
        - base_run.household_arrays["revenu_disponible"]
    )
    d_vat_stat = _statutory_vat_delta(base_run, ref_run)
    # Static budget balance impact across direct taxes, benefits & statutory VAT rate changes
    r_stat = math.fsum((w * (-d_ndv + d_vat_stat)).tolist()) / 1e6
    # and on people in care homes and the like
    r_stat -= (
        ref_run.outside_households_meur["revenu_disponible_meur"]
        - base_run.outside_households_meur["revenu_disponible_meur"]
    )

    m_eff: dict[str, float] = {}
    t_real: dict[str, float] = {}
    t_eti: dict[str, float] = {}
    t_emig: dict[str, float] = {}
    t_tot: dict[str, float] = {}
    r_beh: dict[str, float] = {}
    exits: dict[str, float] = {}
    t_part: dict[str, float] = {}
    d_part_rev: dict[str, float] = {}
    d_workers: dict[str, float] = {}

    for band in ("low", "central", "high"):
        mpc_arr = household_mpc(
            p_mid=pop_model.pop.p_mid,
            is_owner=pop_model.pop.is_owner,
            band=band,  # type: ignore[arg-type]
        )
        dem = compute_demand_response(
            weights=w,
            delta_ndv=d_ndv - d_vat_stat,
            mpc_arr=mpc_arr,
        )
        lab = compute_labor_and_eti_offsets(
            pop_model=pop_model,
            base_run=base_run,
            ref_run=ref_run,
            emtr_base=base_emtr,
            emtr_reform=ref_emtr,
            lever_family=lever_family,
            band=band,  # type: ignore[arg-type]
            ptr_base=base_ptr,
            ptr_reform=ref_ptr,
            r_stat_meur=r_stat,
        )
        emig = compute_emigration_response(
            pop_model=pop_model,
            base_run=base_run,
            ref_run=ref_run,
            lever_family=lever_family,
            band=band,  # type: ignore[arg-type]
            extra_wealth_rate_pp=extra_wealth_rate_pp,
        )
        comb = combine_non_double_counting(lab.theta_eti_micro, emig.theta_emigration)
        # Saez (2004) revenue offset: R_beh = R_stat * (1 - theta); on cuts emig=0 so supply partially self-finances
        r_b = r_stat * (1.0 - comb)

        m_eff[band] = round(dem.m_effective, 4)
        t_real[band] = round(lab.theta_real_micro, 4)
        t_eti[band] = round(lab.theta_eti_micro, 4)
        t_emig[band] = round(emig.theta_emigration, 4)
        t_tot[band] = round(comb, 4)
        r_beh[band] = round(r_b, 2)
        exits[band] = round(emig.emigration_exits_foyers, 1)
        t_part[band] = round(lab.theta_ext_micro, 4)
        d_workers[band] = round(lab.delta_participation_workers, 0)
        d_part_rev[band] = round(lab.delta_participation_meur, 2)

    deciles, tail = _distributional_impacts(base_run, ref_run, pop_model.pop.p_mid)
    ineq_delta = {
        "gini_delta": round(
            ref_run.inequality["gini"] - base_run.inequality["gini"], 5
        ),
        "poverty_pp_delta": round(
            100.0
            * (
                ref_run.inequality["poverty_rate_60pct"]
                - base_run.inequality["poverty_rate_60pct"]
            ),
            3,
        ),
        "d9_d1_delta": round(
            ref_run.inequality["d9_d1_ratio"] - base_run.inequality["d9_d1_ratio"], 4
        ),
    }

    return BehavioralEvaluation(
        lever_family=lever_family,
        reform_name=ref_run.reform_name,
        r_stat_meur=round(r_stat, 2),
        m_effective=m_eff,
        theta_real_micro=t_real,
        theta_eti_micro=t_eti,
        theta_emigration=t_emig,
        theta_total_with_emigration=t_tot,
        r_beh_meur=r_beh,
        emigration_exits_foyers=exits,
        deciles=deciles,
        pareto_tail=tail,
        inequality_delta=ineq_delta,
        theta_participation_micro=t_part,
        participation_change_workers=d_workers,
        participation_delta_revenue_meur=d_part_rev,
    )
