"""Insee Enquête Budget de Famille (BDF) household consumption & statutory VAT layer."""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
import numpy as np

from policyengine_core.taxbenefitsystems import TaxBenefitSystem

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class ConsumptionResult:
    """Household consumption expenditure and VAT aggregates (strictly float64)."""

    household_consumption_eur: np.ndarray
    household_vat_eur: np.ndarray
    household_effective_vat_rate: np.ndarray
    consumption_meur: float
    vat_households_meur: float
    non_household_vat_wedge_meur: float
    effective_vat_rate: float
    conso_scale: float


def load_bdf_vat_config() -> dict:
    """Load pinned Insee BDF decile APC & VAT basket shares."""
    with (_DATA_DIR / "insee_bdf_vat_shares.json").open("r", encoding="utf-8") as fh:
        return json.load(fh)


def evaluate_consumption_and_vat(
    *,
    tbs: TaxBenefitSystem,
    year: int,
    weights: np.ndarray,
    revenu_disponible: np.ndarray,
    p_mid: np.ndarray,
    macro_targets: dict,
    conso_scale: float | None = None,
) -> ConsumptionResult:
    """Compute household consumption & live statutory TVA yield in float64.

    Reads ``gov.dgfip.tva.{taux_normal,taux_intermediaire,taux_reduit,taux_super_reduit}``
    from ``tbs`` at ``f"{year}-01-01"`` so ``make_tva_delta_reform`` flows through live.
    """
    bdf = load_bdf_vat_config()
    p_tva = tbs.parameters(f"{year}-01-01").gov.dgfip.tva
    rate_vec = np.array(
        [
            float(p_tva.taux_normal),
            float(p_tva.taux_intermediaire),
            float(p_tva.taux_reduit),
            float(p_tva.taux_super_reduit),
            0.0,  # exempt_or_imputed
        ],
        dtype=np.float64,
    )

    brackets = bdf["brackets"]
    apc_hh = np.zeros(p_mid.size, dtype=np.float64)
    eff_tva_hh = np.zeros(p_mid.size, dtype=np.float64)

    for br in brackets:
        p0 = float(br["p_min"])
        p1 = float(br["p_max"])
        if p1 >= 1.0:
            mask = p_mid >= p0
        else:
            mask = (p_mid >= p0) & (p_mid < p1)
        if not np.any(mask):
            continue
        shares = br["shares"]
        w_vec = np.array(
            [
                float(shares["normal"]),
                float(shares["intermediaire"]),
                float(shares["reduit"]),
                float(shares["super_reduit"]),
                float(shares["exempt_or_imputed"]),
            ],
            dtype=np.float64,
        )
        # Statutory VAT fraction inside TTC expenditure: sum_b share_b * (tau_b / (1 + tau_b))
        # plus direct pass-through relative to statutory parameter rates (tau / (1 + tau)).
        vat_ttc_rate = float(np.sum(w_vec * (rate_vec / (1.0 + rate_vec))))
        apc_hh[mask] = float(br["apc"])
        eff_tva_hh[mask] = vat_ttc_rate

    w_f = np.asarray(weights, dtype=np.float64)
    disp_f = np.maximum(np.asarray(revenu_disponible, dtype=np.float64), 0.0)
    raw_conso = disp_f * apc_hh
    raw_conso_meur = math.fsum((w_f * raw_conso).tolist()) / 1e6

    # Reconcile baseline cash `revenu_disponible` perimeter to Insee CN Dépense de consommation finale
    # des ménages once on baseline; hold fixed during reform runs so tax shocks feed into consumption.
    cn_target = float(macro_targets["conso_menages_meur"]["target"])
    if conso_scale is None:
        scale = (cn_target / raw_conso_meur) if raw_conso_meur > 0.0 else 1.0
    else:
        scale = float(conso_scale)
    hh_conso = raw_conso * scale
    hh_vat = hh_conso * eff_tva_hh

    conso_meur = math.fsum((w_f * hh_conso).tolist()) / 1e6
    vat_hh_meur = math.fsum((w_f * hh_vat).tolist()) / 1e6
    non_hh_wedge = float(bdf["macro_vat_anchor"]["non_household_vat_meur"]) * (
        conso_meur / float(bdf["macro_vat_anchor"]["conso_menages_2025_meur"])
    )
    eff_rate = (vat_hh_meur / conso_meur) if conso_meur > 0.0 else 0.0

    return ConsumptionResult(
        household_consumption_eur=hh_conso,
        household_vat_eur=hh_vat,
        household_effective_vat_rate=eff_tva_hh,
        consumption_meur=conso_meur,
        vat_households_meur=vat_hh_meur,
        non_household_vat_wedge_meur=non_hh_wedge,
        effective_vat_rate=eff_rate,
        conso_scale=scale,
    )
