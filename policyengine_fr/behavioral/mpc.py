"""Marginal Propensity to Consume (MPC) layer grounded in Insee BDF & HFCS HtM."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import math
from pathlib import Path
from typing import Literal

import numpy as np
import yaml

Band = Literal["low", "central", "high"]
_PARAM_PATH = Path(__file__).resolve().parent / "parameters.yaml"


@lru_cache(maxsize=1)
def load_behavioral_parameters() -> dict:
    """Load cached primary-sourced Day 2b behavioral parameters."""
    with _PARAM_PATH.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


@dataclass(frozen=True)
class DemandResponse:
    """Short-run Keynesian consumption & multiplier response (strictly float64)."""

    delta_consumption_eur: np.ndarray
    total_delta_c_meur: float
    total_delta_y_meur: float
    weighted_mpc: float
    m_effective: float


def household_mpc(
    *,
    p_mid: np.ndarray,
    is_owner: np.ndarray,
    band: Band = "central",
) -> np.ndarray:
    """Compute per-household MPC in [0, 1], non-increasing across income deciles.

    Uses Kaplan–Violante–Weidner liquid-wealth HtM proxy on renters (`~is_owner`) in the
    bottom half of the distribution, decaying cleanly into D10 & the Pareto top 1%.
    """
    if band not in ("low", "central", "high"):
        raise ValueError(f"Unknown uncertainty band '{band}'")

    cfg = load_behavioral_parameters()["mpc"]
    p = np.asarray(p_mid, dtype=np.float64)
    owner = np.asarray(is_owner, dtype=bool)
    non_htm_cfg = cfg["non_htm_taper"]

    base_mpc = np.empty_like(p)
    d12 = p < 0.20
    d35 = (p >= 0.20) & (p < 0.50)
    d68 = (p >= 0.50) & (p < 0.80)
    d9 = (p >= 0.80) & (p < 0.90)
    d10_ex1 = (p >= 0.90) & (p < 0.99)
    top1 = p >= 0.99

    base_mpc[d12] = float(non_htm_cfg["D1_D2"][band])
    base_mpc[d35] = float(non_htm_cfg["D3_D5"][band])
    base_mpc[d68] = float(non_htm_cfg["D6_D8"][band])
    base_mpc[d9] = float(non_htm_cfg["D9"][band])
    base_mpc[d10_ex1] = float(non_htm_cfg["D10_ex_top1"][band])
    base_mpc[top1] = float(non_htm_cfg["Top_1pct"][band])

    # Liquid hand-to-mouth (< 0.5 mo wealth) renters concentrate in lower deciles;
    # share declines smoothly from ~60% in D1-D2 to 0% in D6+ so decile averages are strictly non-increasing.
    htm_val = float(cfg["htm_liquid_constrained"][band])
    htm_mask = (~owner) & (p < 0.50)
    mpc = np.where(htm_mask, np.maximum(base_mpc, htm_val), base_mpc)
    return np.clip(mpc, 0.0, 1.0)


def compute_demand_response(
    *,
    weights: np.ndarray,
    delta_ndv: np.ndarray,
    mpc_arr: np.ndarray,
    reference_broad_mpc: float = 0.365,
    m_anchor: float | None = None,
) -> DemandResponse:
    """Compute |ΔC_i| <= |ΔY_i| consumption change and open-economy Mésange effective multiplier."""
    cfg = load_behavioral_parameters()["mpc"]
    anchor = (
        float(cfg["open_economy_m_anchor"]) if m_anchor is None else float(m_anchor)
    )

    w = np.asarray(weights, dtype=np.float64)
    dy = np.asarray(delta_ndv, dtype=np.float64)
    mpc = np.clip(np.asarray(mpc_arr, dtype=np.float64), 0.0, 1.0)
    dc = dy * mpc

    tot_dy = math.fsum((w * dy).tolist()) / 1e6
    tot_dc = math.fsum((w * dc).tolist()) / 1e6
    w_abs_dy = math.fsum((w * np.abs(dy)).tolist()) / 1e6
    w_abs_dc = math.fsum((w * np.abs(dc)).tolist()) / 1e6
    w_mpc = (
        (w_abs_dc / w_abs_dy) if w_abs_dy > 1e-9 else float(np.average(mpc, weights=w))
    )

    # Scale relative to Mésange open-economy broad household tax multiplier anchor (0.40)
    m_eff = anchor * (w_mpc / max(reference_broad_mpc, 1e-6))
    return DemandResponse(
        delta_consumption_eur=dc,
        total_delta_c_meur=tot_dc,
        total_delta_y_meur=tot_dy,
        weighted_mpc=float(w_mpc),
        m_effective=float(m_eff),
    )
