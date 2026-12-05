"""Extensive (participation) labor-supply margin via Immervoll, Kleven, Kreiner & Saez (2007)."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Literal

import numpy as np
from policyengine_core.reforms import Reform
from policyengine_core.taxbenefitsystems import TaxBenefitSystem

from policyengine_fr.population.archetypes import SyntheticPopulationArrays
from policyengine_fr.population.runner import (
    MicroSimRun,
    SyntheticFrancePopulation,
    _fresh_base_system,
)

from .mpc import load_behavioral_parameters

Band = Literal["low", "central", "high"]
# Lever families whose reforms move the gain from work and so get a participation response.
PARTICIPATION_FAMILIES: tuple[str, ...] = ("ir", "csg", "tva")


@dataclass(frozen=True)
class ParticipationRates:
    """Per-individual participation tax rates and eligibility on the synthetic population.

    Parameters
    ----------
    ptr : np.ndarray
        Participation tax rate per individual (N_ind, float64), clipped to [-0.5, 0.98]
        for eligible workers and 0.0 where not eligible.
    eligible : np.ndarray
        Boolean eligibility mask (N_ind, bool): salaire_brut > 0 and 18 <= age <= 64.
    earnings : np.ndarray
        Individual annual gross salary `salaire_brut` (N_ind, float64).
    """

    ptr: np.ndarray
    eligible: np.ndarray
    earnings: np.ndarray


@dataclass(frozen=True)
class ParticipationResponse:
    """Extensive-margin labor supply response aggregates.

    Parameters
    ----------
    theta_ext : float
        Extensive-margin Laffer revenue offset share in [0.0, 0.92].
    delta_revenue_meur : float
        Fiscal revenue change from participation shifts in M€ (negative when workers exit).
    delta_workers : float
        Weighted headcount change in participating workers (persons).
    """

    theta_ext: float
    delta_revenue_meur: float
    delta_workers: float


def _build_tbs(
    reform: type[Reform] | tuple[type[Reform], ...] | None,
) -> TaxBenefitSystem:
    """Instantiate an isolated tax-benefit system with optional reform applied."""
    base_sys = _fresh_base_system()
    if reform is None:
        return base_sys
    if isinstance(reform, tuple):
        tbs: TaxBenefitSystem = base_sys
        for r_cls in reform:
            tbs = r_cls(tbs)
        return tbs
    return reform(base_sys)


def compute_participation_tax_rates(
    pop_model: SyntheticFrancePopulation,
    reform: type[Reform] | tuple[type[Reform], ...] | None = None,
) -> ParticipationRates:
    """Compute individual participation tax rates (PTR) for observed workers aged 18-64.

    Vectorizes across households: pass k zeroes the salary of the k-th eligible
    worker of every household at once (households are independent), so each
    worker's own gain from work is measured with everyone else in the household
    still working. One in-work simulation plus one simulation per pass, each from
    a fresh tax-benefit system so caches never leak.

    Parameters
    ----------
    pop_model : SyntheticFrancePopulation
        Calibrated synthetic population runner.
    reform : type[Reform] | tuple[type[Reform], ...] | None, optional
        Reform class or tuple of reform classes, or None for baseline.

    Returns
    -------
    ParticipationRates
        Individual PTR array, eligibility mask, and gross earnings array.
    """
    pop: SyntheticPopulationArrays = pop_model.pop
    y_str = str(pop_model.year)

    earnings = np.asarray(pop.salaire_brut, dtype=np.float64)
    age = np.asarray(pop.age, dtype=np.int32)
    eligible = (earnings > 0.0) & (age >= 18) & (age <= 64)

    sim1 = pop_model._build_simulation(_build_tbs(reform))
    y1_hh = np.asarray(sim1.calculate("revenu_disponible", y_str), dtype=np.float64)

    ptr = np.zeros(pop.n_individus, dtype=np.float64)

    # Rank of each eligible worker among the eligible workers of their household
    elig_idx = np.flatnonzero(eligible)
    hh_of_elig = np.asarray(pop.ind_to_hh, dtype=np.int64)[elig_idx]
    order = np.argsort(hh_of_elig, kind="mergesort")
    sorted_hh = hh_of_elig[order]
    group_start = np.searchsorted(sorted_hh, sorted_hh, side="left")
    rank = np.empty(elig_idx.size, dtype=np.int64)
    rank[order] = np.arange(elig_idx.size) - group_start
    n_passes = int(rank.max()) + 1 if rank.size else 0

    for k in range(n_passes):
        role_mask = np.zeros(pop.n_individus, dtype=bool)
        role_mask[elig_idx[rank == k]] = True
        sal_zeroed = pop.salaire_brut.copy()
        sal_zeroed[role_mask] = np.float32(0.0)

        sim0 = pop_model._build_simulation(_build_tbs(reform))
        sim0.set_input("salaire_brut", y_str, sal_zeroed.astype(np.float32))
        y0_hh = np.asarray(sim0.calculate("revenu_disponible", y_str), dtype=np.float64)

        hh_idx = pop.ind_to_hh[role_mask]
        dy = y1_hh[hh_idx] - y0_hh[hh_idx]
        raw_ptr = 1.0 - dy / earnings[role_mask]
        ptr[role_mask] = np.clip(raw_ptr, -0.5, 0.98)

    return ParticipationRates(
        ptr=ptr,
        eligible=eligible,
        earnings=earnings,
    )


def participation_elasticities(
    earnings: np.ndarray,
    eligible: np.ndarray,
    ind_weights: np.ndarray,
    band: Band = "central",
) -> np.ndarray:
    """Assign IKKS (2007) participation elasticities by weighted earnings decile.

    Parameters
    ----------
    earnings : np.ndarray
        Individual annual gross salary (N_ind, float64).
    eligible : np.ndarray
        Eligibility boolean mask (N_ind, bool).
    ind_weights : np.ndarray
        Individual weights derived from household weights (N_ind, float64).
    band : Band, optional
        Uncertainty band ("low", "central", "high"), by default "central".

    Returns
    -------
    np.ndarray
        Per-individual participation elasticity (N_ind, float64), 0.0 where not eligible.
    """
    if band not in ("low", "central", "high"):
        raise ValueError(f"Unknown uncertainty band '{band}'")

    cfg = load_behavioral_parameters()["labor_supply"]["participation"]
    deciles_cfg = cfg.get("deciles", {})
    if band not in deciles_cfg:
        raise ValueError(f"Missing participation deciles for band '{band}'")

    raw_list = deciles_cfg[band]
    if not isinstance(raw_list, (list, tuple)) or len(raw_list) != 10:
        raise ValueError(
            f"Participation deciles for band '{band}' must have exactly 10 values"
        )

    decile_vals = np.asarray(raw_list, dtype=np.float64)
    if not np.all(np.isfinite(decile_vals)) or np.any(decile_vals < 0.0):
        raise ValueError(
            f"Participation deciles for band '{band}' must be finite and non-negative"
        )

    e_arr = np.asarray(earnings, dtype=np.float64)
    elig_mask = np.asarray(eligible, dtype=bool)
    w_arr = np.asarray(ind_weights, dtype=np.float64)

    eps = np.zeros(e_arr.shape[0], dtype=np.float64)
    elig_idx = np.flatnonzero(elig_mask)
    if elig_idx.size == 0:
        return eps

    e_sub = e_arr[elig_idx]
    w_sub = w_arr[elig_idx]
    order = np.argsort(e_sub, kind="mergesort")
    w_sorted = w_sub[order]
    total_w = math.fsum(w_sorted.tolist())
    if total_w <= 0.0:
        return eps

    # Weighted midpoint rank; workers with identical earnings share one rank
    e_sorted = e_sub[order]
    cum_share = np.cumsum(w_sorted) / total_w
    mid_share = cum_share - 0.5 * w_sorted / total_w
    first_of_tie = np.searchsorted(e_sorted, e_sorted, side="left")
    last_of_tie = np.searchsorted(e_sorted, e_sorted, side="right") - 1
    tie_share = 0.5 * (
        cum_share[first_of_tie]
        - w_sorted[first_of_tie] / total_w
        + cum_share[last_of_tie]
    )
    mid_share = np.where(last_of_tie > first_of_tie, tie_share, mid_share)
    decile_idx = np.minimum(np.floor(10.0 * mid_share).astype(np.int64), 9)
    decile_idx = np.maximum(decile_idx, 0)

    eps_sorted = decile_vals[decile_idx]
    eps[elig_idx[order]] = eps_sorted
    return eps


def compute_participation_response(
    *,
    pop_model: SyntheticFrancePopulation,
    base_run: MicroSimRun,
    ref_run: MicroSimRun,
    ptr_base: ParticipationRates,
    ptr_reform: ParticipationRates | None,
    lever_family: str,
    band: Band = "central",
    tot_stat: float,
    r_stat_meur: float | None = None,
) -> ParticipationResponse:
    """Compute extensive-margin worker change, fiscal effect, and Laffer offset share.

    Parameters
    ----------
    pop_model : SyntheticFrancePopulation
        Calibrated synthetic population runner.
    base_run : MicroSimRun
        Baseline microsimulation run.
    ref_run : MicroSimRun
        Reform microsimulation run.
    ptr_base : ParticipationRates
        Baseline participation tax rates.
    ptr_reform : ParticipationRates | None
        Reform participation tax rates (if None, treated as equal to ``ptr_base``).
    lever_family : str
        Policy lever family identifier.
    band : Band, optional
        Uncertainty band ("low", "central", "high"), by default "central".
    tot_stat : float
        Static change in labor taxes on active households (M€); used as the
        denominator only when ``r_stat_meur`` is not given.
    r_stat_meur : float | None, optional
        Full static budget effect of the reform (M€), the base the aggregator
        multiplies by (1 - theta). When given, theta_ext = -ΔRev_ext / r_stat_meur,
        so the offset booked equals the participation revenue change exactly.

    Returns
    -------
    ParticipationResponse
        Extensive-margin offset ``theta_ext``, fiscal impact in M€, and worker change.
    """
    if lever_family not in PARTICIPATION_FAMILIES:
        return ParticipationResponse(
            theta_ext=0.0,
            delta_revenue_meur=0.0,
            delta_workers=0.0,
        )

    pop = pop_model.pop
    cfg = load_behavioral_parameters()["labor_supply"]["participation"]
    floor_keep = float(cfg.get("ptr_floor_keep_share", 0.02))

    elig = ptr_base.eligible
    earnings = ptr_base.earnings
    w_ind = np.asarray(base_run.weights, dtype=np.float64)[pop.ind_to_hh]

    eps = participation_elasticities(
        earnings=earnings,
        eligible=elig,
        ind_weights=w_ind,
        band=band,
    )

    ptr0 = ptr_base.ptr
    if lever_family == "tva" or ptr_reform is None:
        ptr1 = ptr0
    else:
        ptr1 = ptr_reform.ptr

    keep0 = np.maximum(1.0 - ptr0, floor_keep)
    keep1 = np.maximum(1.0 - ptr1, floor_keep)
    x = np.where(elig, np.log(keep1) - np.log(keep0), 0.0)

    v_base = np.asarray(base_run.consumption.effective_vat_rate, dtype=np.float64)
    v_ref = np.asarray(ref_run.consumption.effective_vat_rate, dtype=np.float64)
    # The effective rate also drifts by ~1e-5 with the income mix under pure IR/CSG
    # reforms; only a statutory VAT change moves it by more than 1e-4 (a 1-point
    # normal-rate change moves it by ~3e-3).
    vat_changed = bool(np.any(np.abs(v_ref - v_base) > 1e-4))
    if vat_changed:
        # The effective VAT rate may be a population-wide scalar or a per-household array.
        n_hh = int(pop.n_households)
        v0_hh = np.broadcast_to(
            np.asarray(base_run.consumption.effective_vat_rate, dtype=np.float64),
            (n_hh,),
        )
        v1_hh = np.broadcast_to(
            np.asarray(ref_run.consumption.effective_vat_rate, dtype=np.float64),
            (n_hh,),
        )
        vat_ratio = np.maximum(1.0 - v1_hh, floor_keep) / np.maximum(
            1.0 - v0_hh, floor_keep
        )
        vat_wedge_ind = np.log(vat_ratio)[pop.ind_to_hh]
        x = np.where(elig, x + vat_wedge_ind, 0.0)

    dp = np.where(elig, np.clip(eps * x, -0.5, 0.5), 0.0)

    delta_workers = math.fsum((w_ind * dp).tolist())
    # Fiscal cost of one exit under the reform: taxes and contributions lost plus
    # benefits gained (ptr1 x E), plus the VAT lost on the consumption that the
    # household's lower disposable income ((1 - ptr1) x E) no longer finances.
    n_hh = int(pop.n_households)
    v1_hh = np.broadcast_to(v_ref, (n_hh,))
    ndv1 = np.maximum(
        np.asarray(ref_run.household_arrays["revenu_disponible"], dtype=np.float64), 1.0
    )
    conso1 = np.asarray(ref_run.consumption.household_consumption_eur, dtype=np.float64)
    conso_share = np.clip(conso1 / ndv1, 0.0, 1.5)
    vat_per_eur_ndv = (v1_hh * conso_share)[pop.ind_to_hh]
    fiscal_cost = ptr1 * earnings + vat_per_eur_ndv * (1.0 - ptr1) * earnings
    delta_rev_meur = math.fsum((w_ind * dp * fiscal_cost).tolist()) / 1e6

    # Sign gating as for the intensive margin: theta_ext is an offset share, so a
    # participation change that moves revenue the same way as the static effect
    # (not expected for ir/csg/tva) is not booked as a negative offset.
    denom = float(r_stat_meur) if r_stat_meur is not None else float(tot_stat)
    if (
        abs(denom) >= 1e-3
        and delta_rev_meur != 0.0
        and np.sign(delta_rev_meur) != np.sign(denom)
    ):
        theta_ext = float(np.clip(-delta_rev_meur / denom, 0.0, 0.92))
    else:
        theta_ext = 0.0

    return ParticipationResponse(
        theta_ext=theta_ext,
        delta_revenue_meur=delta_rev_meur,
        delta_workers=delta_workers,
    )
