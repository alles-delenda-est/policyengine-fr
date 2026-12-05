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
_ROLES = ("personne_de_reference", "conjoint", "enfant")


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

    Vectorizes across households by running one in-work simulation and up to three
    zeroed-salary simulations (one per household role: ``personne_de_reference``,
    ``conjoint``, ``enfant``) from fresh tax-benefit systems so caches never leak.
    If a household has multiple eligible individuals sharing the same role, they are
    zeroed jointly in that role pass.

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

    for role in _ROLES:
        role_mask = eligible & (pop.role_men == role)
        if not np.any(role_mask):
            continue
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

    cum_share = np.cumsum(w_sorted) / total_w
    decile_idx = np.minimum(np.floor(10.0 * cum_share).astype(np.int64), 9)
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
        Static change in labor taxes on active households (M€).

    Returns
    -------
    ParticipationResponse
        Extensive-margin offset ``theta_ext``, fiscal impact in M€, and worker change.
    """
    if lever_family not in ("ir", "csg", "tva"):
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

    if lever_family == "tva":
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
    delta_rev_meur = math.fsum((w_ind * dp * ptr1 * earnings).tolist()) / 1e6

    if (
        abs(tot_stat) >= 1e-3
        and delta_rev_meur != 0.0
        and np.sign(delta_rev_meur) != np.sign(tot_stat)
    ):
        theta_ext = float(np.clip(-delta_rev_meur / tot_stat, 0.0, 0.92))
    else:
        theta_ext = 0.0

    return ParticipationResponse(
        theta_ext=theta_ext,
        delta_revenue_meur=delta_rev_meur,
        delta_workers=delta_workers,
    )
