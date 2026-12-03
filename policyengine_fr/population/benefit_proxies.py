"""Opt-in non-statutory benefit proxies (explicitly outside the tax-benefit core).

Statutory ``apl`` (ordinary metropolitan rental sector, CCH art. D823-16) is now
modelled and included in ``revenu_disponible`` whenever ``loyer > 0``. This module
retains the explicit opt-in aggregate proxy (``is_statutory=False``) for synthetic
runs without rental housing inputs; never add it on top of ``revenu_disponible``
when statutory ``apl`` is active (``loyer > 0``).
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np


@dataclass(frozen=True)
class AplProxyEstimate:
    """Explicit non-statutory APL proxy summary."""

    household_annual_eur: np.ndarray
    aggregate_meur: float
    beneficiary_households: float
    is_statutory: bool = False
    note: str = (
        "Proxy non statutaire d'APL (CNAF/DREES ~16 Md€) hors noyau PolicyEngineFR ; "
        "non intégré au revenu disponible statutaire."
    )


def estimate_apl_proxy(
    *,
    weights: np.ndarray,
    revenu_disponible: np.ndarray,
    uc: np.ndarray,
    is_owner: np.ndarray,
    nb_children: np.ndarray,
    has_partner: np.ndarray,
    macro_target_meur: float = 16_000.0,
) -> AplProxyEstimate:
    """Compute opt-in non-statutory renter housing allowance proxy (``is_statutory=False``).

    Targets low-income tenant households scaled gently around CNAF/DREES 16 Md€
    envelope without modifying core statutory ``revenu_disponible``.
    """
    w = np.asarray(weights, dtype=np.float64)
    ndv = np.maximum(np.asarray(revenu_disponible, dtype=np.float64), 0.0) / np.maximum(
        np.asarray(uc, dtype=np.float64), 1.0
    )
    tenant = ~np.asarray(is_owner, dtype=bool)
    kids = np.asarray(nb_children, dtype=np.float64)
    couple = np.asarray(has_partner, dtype=np.float64)

    # Means-tested smooth taper from ~10,000 €/UC (max) to 0 at ~21,500 €/UC
    eligibility_taper = np.clip((21_500.0 - ndv) / 11_500.0, 0.0, 1.0) ** 1.4
    raw_eur = np.where(
        tenant,
        (2_400.0 + 480.0 * couple + 780.0 * kids) * eligibility_taper,
        0.0,
    )
    raw_meur = math.fsum((w * raw_eur).tolist()) / 1e6
    scale = (macro_target_meur / raw_meur) if raw_meur > 0.0 else 0.0
    scaled_eur = raw_eur * scale
    total_meur = math.fsum((w * scaled_eur).tolist()) / 1e6
    beneficiaries = math.fsum(np.where(scaled_eur > 120.0, w, 0.0).tolist())

    return AplProxyEstimate(
        household_annual_eur=scaled_eur,
        aggregate_meur=total_meur,
        beneficiary_households=beneficiaries,
        is_statutory=False,
    )
