"""Situs-aware Top 1% / 0.1% / 0.01% / 0.001% international tax emigration model."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Literal

import numpy as np

from policyengine_fr.population.runner import MicroSimRun, SyntheticFrancePopulation

from .mpc import load_behavioral_parameters

Band = Literal["low", "central", "high"]


@dataclass(frozen=True)
class EmigrationResponse:
    """Emigration hazard, departed top-tail foyers, and fiscal externality ratio."""

    pi_mig_tail: np.ndarray
    situs_immunity: float
    emigration_exits_foyers: float
    lost_mobile_revenue_meur: float
    delta_stat_total_meur: float
    theta_emigration: float
    by_bracket: dict[str, dict[str, float]]


def _emigration_elasticities(
    p_mid: np.ndarray, band: Band
) -> tuple[np.ndarray, np.ndarray]:
    """Return slice-specific (eps_atr, eta_wealth) across Top 1% sub-brackets."""
    cfg = load_behavioral_parameters()["emigration"]["slices"]
    eps_atr = np.zeros_like(p_mid, dtype=np.float64)
    eta_w = np.zeros_like(p_mid, dtype=np.float64)

    masks = (
        ("P99_999", (p_mid >= 0.99) & (p_mid < 0.999)),
        ("P999_9999", (p_mid >= 0.999) & (p_mid < 0.9999)),
        ("P9999_99999", (p_mid >= 0.9999) & (p_mid < 0.99999)),
        ("P99999_100", p_mid >= 0.99999),
    )
    for key, mask in masks:
        eps_atr[mask] = float(cfg[key]["atr_elasticity"][band])
        eta_w[mask] = float(cfg[key]["wealth_semi_elasticity"][band])
    return eps_atr, eta_w


def _total_tax_hh(run: MicroSimRun) -> np.ndarray:
    """Compute total modelled household tax burden across direct, patrimonial & VAT."""
    a = run.household_arrays
    return (
        a["impot_revenu"]
        + a["cehr"]
        + a["pfu_ir"]
        + a["ifi"]
        + a["csg_activite"]
        + a["crds_activite"]
        + a["csg_retraite"]
        + a["csg_chomage"]
        + a["ps_patrimoine"]
        + a["taxe_fonciere"]
        + a["taxe_valeur_sol"]
        + a["vat"]
    )


def _mobile_tax_post(run: MicroSimRun, situs_immunity: float) -> np.ndarray:
    """Tax revenue at risk if a household emigrates (excludes French-situs property levies).

    CGI art. 965 & 164 B keep French real estate (IFI, taxe foncière, LVT) and rental income
    taxable in France even when tax residence moves abroad.
    """
    a = run.household_arrays
    purely_mobile = (
        a["impot_revenu"]
        + a["cehr"]
        + a["pfu_ir"]
        + a["csg_activite"]
        + a["csg_patrimoine"] * 0.72
        + a["vat"] * 0.45
    )
    return purely_mobile * (1.0 - 0.15 * situs_immunity)


def compute_emigration_response(
    *,
    pop_model: SyntheticFrancePopulation,
    base_run: MicroSimRun,
    ref_run: MicroSimRun,
    lever_family: str,
    band: Band = "central",
    extra_wealth_rate_pp: float = 0.0,
    extra_atr_delta: float = 0.0,
) -> EmigrationResponse:
    """Compute smooth bounded emigration probability pi_mig and fiscal externality Phi_s."""
    cfg_mig = load_behavioral_parameters()["emigration"]
    situs = float(cfg_mig["situs_immunity"].get(lever_family, 0.0))

    p_mid = pop_model.pop.p_mid
    w = base_run.weights
    a0 = base_run.household_arrays
    a1 = ref_run.household_arrays

    gross_y0 = np.maximum(
        a0["salaires_bruts"]
        + a0["pensions_brutes"]
        + a0["are_brute"]
        + a0["pfu_ir"] / 0.128
        + a0["revenus_capital_exoneres_ir"],
        1.0,
    )
    tax0 = _total_tax_hh(base_run)
    tax1 = _total_tax_hh(ref_run)
    d_tax = tax1 - tax0

    atr0 = tax0 / gross_y0
    atr1 = tax1 / gross_y0
    d_atr = np.maximum((atr1 - atr0) + float(extra_atr_delta), 0.0)
    d_w_pp = max(float(extra_wealth_rate_pp), 0.0)

    eps_atr, eta_w = _emigration_elasticities(p_mid, band)
    hazard = (1.0 - situs) * (eps_atr * d_atr + eta_w * d_w_pp)
    # Zero emigration when statutory tax change <= 0 or outside Top 1%; strictly < 1.0 always
    pi_mig = np.where(
        (p_mid >= 0.99) & ((d_tax > 0.0) | (extra_atr_delta > 0.0) | (d_w_pp > 0.0)),
        1.0 - np.exp(-np.maximum(hazard, 0.0)),
        0.0,
    )
    pi_mig = np.clip(pi_mig, 0.0, 1.0 - 1e-12)

    mobile_post = _mobile_tax_post(ref_run, situs)
    lost_hh = w * pi_mig * mobile_post
    exits_hh = w * pi_mig * base_run.household_arrays["foyers_fiscaux"]

    tot_lost_meur = math.fsum(lost_hh.tolist()) / 1e6
    tot_exits = math.fsum(exits_hh.tolist())
    delta_stat_meur = math.fsum((w * d_tax).tolist()) / 1e6
    if delta_stat_meur <= 1e-6:
        theta_emig = 0.0
    else:
        theta_emig = float(min(max(tot_lost_meur / delta_stat_meur, 0.0), 0.95))

    by_bracket: dict[str, dict[str, float]] = {}
    for label, mask in (
        ("Top 1%–0.1%", (p_mid >= 0.99) & (p_mid < 0.999)),
        ("Top 0.1%–0.01%", (p_mid >= 0.999) & (p_mid < 0.9999)),
        ("Top 0.01%–0.001%", (p_mid >= 0.9999) & (p_mid < 0.99999)),
        ("Top 0.001%", p_mid >= 0.99999),
    ):
        w_m = math.fsum(
            (w[mask] * base_run.household_arrays["foyers_fiscaux"][mask]).tolist()
        )
        ex_m = math.fsum(exits_hh[mask].tolist())
        by_bracket[label] = {
            "foyers": w_m,
            "exits_foyers": ex_m,
            "mean_pi_pct": (100.0 * ex_m / w_m) if w_m > 0 else 0.0,
            "lost_meur": math.fsum(lost_hh[mask].tolist()) / 1e6,
        }

    return EmigrationResponse(
        pi_mig_tail=pi_mig,
        situs_immunity=situs,
        emigration_exits_foyers=tot_exits,
        lost_mobile_revenue_meur=tot_lost_meur,
        delta_stat_total_meur=delta_stat_meur,
        theta_emigration=theta_emig,
        by_bracket=by_bracket,
    )
