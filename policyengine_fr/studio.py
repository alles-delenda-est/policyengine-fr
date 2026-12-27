"""Interactive Studio API & static UI server for `policyengine-fr`.

Exposes a zero-extra-dependency HTTP server (`ThreadingHTTPServer`) with:
- ``GET /api/metadata`` — live variable documentation/references, `modelled_policies.yaml`,
  and pinned `LVTShift` provenance + equal-yield scenario rates.
- ``POST /api/simulate`` — single-household baseline vs. counterfactual reform breakdown
  PLUS a vectorised 61-point earnings sweep (`salaire_brut` -> `revenu_disponible`,
  benefits, taxes, and effective marginal rate EMTR) in one numpy pass.
- Static serving of ``ui/dist`` when built (for 1-command ``python -m policyengine_fr.studio``).
"""

from __future__ import annotations

import argparse
import functools
import json
import logging
import mimetypes
import os
import signal
import sys
import threading
import time
import uuid
import webbrowser
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import numpy as np
import yaml
from limits import parse as parse_rate_limit
from limits.storage import MemoryStorage
from limits.strategies import FixedWindowRateLimiter
from policyengine_core.errors import SituationParsingError
from policyengine_core.simulations import SimulationBuilder

from policyengine_fr import CountryTaxBenefitSystem
from policyengine_fr.reforms import (
    load_lvt_yields,
    make_csg_delta_reform,
    make_d_p6_targeted_pension_underindexation_reform,
    make_ir_freeze_brackets_reform,
    make_ir_proportional_reform,
    make_lvt_shift_reform,
)

logger = logging.getLogger("policyengine_fr.studio")

# Errors are classified by *where* they happen, not by their type: anything
# raised while reading/normalising the request is the client's fault (400);
# anything raised while simulating is a server bug (500, traceback logged,
# never sent to the client) -- even a KeyError or TypeError.
_INPUT_ERRORS: tuple[type[BaseException], ...] = (
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
    OverflowError,
    RecursionError,
)


class InvalidSimulationRequest(ValueError):
    """The `/api/simulate` payload could not be read or normalised."""


PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent
UI_DIST_DIR = REPO_ROOT / "ui" / "dist"
POLICIES_YAML_PATH = PACKAGE_DIR / "modelled_policies.yaml"

BASE_SYSTEM = CountryTaxBenefitSystem()
# Keep an untouched base system exclusively for Reform cloning (guards against
# `policyengine_core` cached ParameterNodeAtInstant bleed on queried systems).
_PRISTINE_BASE_SYSTEM = CountryTaxBenefitSystem()
# `policyengine_core.simulations` mutates process-global `np.random.seed(0)` and
# installs a process-wide `randomness_guard` during formula evaluation, so
# concurrent worker threads in `ThreadingHTTPServer` / WSGI must serialize simulation runs.
_SIM_LOCK = threading.RLock()

# --- Abuse resistance (security review 2026-12-03) ---------------------------
# Each reformed CountryTaxBenefitSystem costs ~7 MB; a large cache lets anyone
# exhaust a 512 MB host by sending many distinct reform values. Rebuilding a
# system only costs ~20 ms, so a small cache loses almost nothing.
REFORM_CACHE_SIZE = 8
# Simulations run one at a time. Rather than letting requests pile up behind the
# lock (tying up every worker thread), give up after this many seconds with 503.
SIM_LOCK_TIMEOUT_S = float(os.environ.get("STUDIO_SIM_LOCK_TIMEOUT_S", "8"))
# Per-client budget for POST /api/simulate. The UI debounces inputs by 220 ms,
# so one person dragging a slider sends at most ~4-5 requests per second.
_RATE_LIMIT = parse_rate_limit(os.environ.get("STUDIO_RATE_LIMIT", "300/minute"))
# Header holding the real client IP, e.g. "true-client-ip". Only set this once
# you have verified that your proxy *overwrites* it: client-supplied values are
# otherwise trivially spoofable. Empty (default) = key on the TCP peer address.
_CLIENT_IP_HEADER = os.environ.get("STUDIO_CLIENT_IP_HEADER", "").strip().lower()


def _new_rate_limiter() -> FixedWindowRateLimiter:
    return FixedWindowRateLimiter(MemoryStorage())


_RATE_LIMITER = _new_rate_limiter()


class StudioBusyError(RuntimeError):
    """Raised when the simulation lock cannot be acquired in time."""


# Header *names* (never values) reported once per process, so an operator can
# see from the host logs which client-IP header their proxy chain provides and
# then set STUDIO_CLIENT_IP_HEADER accordingly (see render.yaml / fly.toml).
_FORWARDING_HEADER_NAMES = (
    "x-forwarded-for",
    "x-real-ip",
    "true-client-ip",
    "cf-connecting-ip",
    "fly-client-ip",
    "x-vercel-forwarded-for",
    "forwarded",
)
_forwarding_headers_logged = threading.Event()


def _log_forwarding_headers_once(present: list[str]) -> None:
    if _forwarding_headers_logged.is_set():
        return
    _forwarding_headers_logged.set()
    names = ", ".join(present) if present else "none"
    print(
        f"[studio] forwarding headers seen on first request: {names}; "
        f"rate-limit key = {_CLIENT_IP_HEADER or 'REMOTE_ADDR'}",
        file=sys.stderr,
        flush=True,
    )


def _client_id(headers: dict[str, str], remote_addr: str) -> str:
    if _CLIENT_IP_HEADER:
        forwarded = (headers.get(_CLIENT_IP_HEADER) or "").split(",")[0].strip()
        if forwarded:
            return forwarded[:64]
    return (remote_addr or "unknown")[:64]


def _rate_limit_retry_after(client: str) -> int | None:
    """Consume one unit for `client`; return seconds to wait if over budget."""
    if _RATE_LIMITER.hit(_RATE_LIMIT, "simulate", client):
        return None
    reset_time = _RATE_LIMITER.get_window_stats(_RATE_LIMIT, "simulate", client)[0]
    return max(1, int(reset_time - time.time()) + 1)


INDIVIDU_VARS = (
    "salaire_brut",
    "cotisations_salariales",
    "csg",
    "csg_deductible",
    "crds",
    "salaire_declare",
    "salaire_imposable",
    "salaire_net",
    "cotisations_patronales",
    "reduction_generale",
    "cout_du_travail",
    "pension_retraite",
    "pension_retraite_declaree",
    "csg_retraite",
    "crds_retraite",
    "casa_retraite",
    "pension_retraite_nette",
)

FOYER_VARS = (
    "nombre_parts",
    "pensions_imposables",
    "revenus_fonciers_nets",
    "revenu_net_imposable",
    "revenu_fiscal_de_reference",
    "impot_brut",
    "plafonnement_quotient_familial",
    "decote",
    "impot_revenu",
    "taux_csg_pension",
    "cehr",
    "pfu_ir",
    "impot_plus_values_immobilieres",
    "prelevements_sociaux_patrimoine",
    "ifi",
)

PRESTATIONS_FAMILIALES = (
    "allocations_familiales",
    "allocation_soutien_familial",
    "complement_familial",
    "paje_base",
    "allocation_rentree_scolaire",
)

FAMILLE_MONTH_SUM_VARS = (
    *PRESTATIONS_FAMILIALES,
    "aspa",
    "rsa",
    "prime_activite",
    "apl",
)

MENAGE_VARS = (
    "taxe_fonciere",
    "taxe_habitation_residence_secondaire",
    "droits_mutation_annualises",
    "taxe_valeur_sol",
    "revenu_disponible",
)


def _clamp_float(
    val: Any, default: float = 0.0, lo: float = 0.0, hi: float = 1e9
) -> float:
    try:
        x = float(val)
    except (TypeError, ValueError):
        return default
    if not np.isfinite(x):
        return default
    return float(min(max(x, lo), hi))


def _clamp_int(val: Any, default: int = 35, lo: int = 0, hi: int = 115) -> int:
    try:
        x = int(round(float(val)))
    except (TypeError, ValueError, OverflowError):
        return default
    return max(lo, min(hi, x))


def normalize_reforms(raw: dict[str, Any] | None) -> tuple[Any, ...]:
    """Canonical hashable reform tuple; returns all-neutral tuple when inactive."""
    r = raw or {}
    lvt_scenario = str(r.get("lvt_scenario") or "OFF").upper()
    if lvt_scenario not in {"OFF", "S1", "S2", "S2_IFI", "S3", "S3_IFI"}:
        lvt_scenario = "OFF"
    custom_raw = r.get("lvt_custom_rate")
    lvt_custom = (
        None
        if custom_raw in (None, "", False)
        else round(_clamp_float(custom_raw, 0.0, 0.0, 0.10), 6)
    )
    ir_pct = round(_clamp_float(r.get("ir_rate_change_pct"), 0.0, -50.0, 50.0), 2)
    ir_freeze = bool(r.get("ir_freeze_2024", False))
    csg_delta_pts = round(_clamp_float(r.get("csg_delta_pts"), 0.0, -5.0, 5.0), 2)
    dp6_pct = round(_clamp_float(r.get("dp6_underindex_pct"), 0.0, 0.0, 20.0), 2)
    dp6_thresh = round(
        _clamp_float(r.get("dp6_threshold_annual"), 24_000.0, 0.0, 200_000.0), 0
    )
    return (
        lvt_scenario,
        lvt_custom,
        ir_pct,
        ir_freeze,
        csg_delta_pts,
        dp6_pct,
        dp6_thresh,
    )


def is_reform_active(norm: tuple[Any, ...]) -> bool:
    lvt_sc, _, ir_pct, ir_freeze, csg_pts, dp6_pct, _ = norm
    return (
        lvt_sc != "OFF"
        or abs(ir_pct) > 1e-6
        or ir_freeze
        or abs(csg_pts) > 1e-6
        or dp6_pct > 1e-6
    )


@functools.lru_cache(maxsize=REFORM_CACHE_SIZE)
def get_reformed_system(norm: tuple[Any, ...]) -> CountryTaxBenefitSystem:
    """Build and cache a composite `CountryTaxBenefitSystem` for the given reform tuple."""
    if not is_reform_active(norm):
        return BASE_SYSTEM

    lvt_sc, lvt_custom, ir_pct, ir_freeze, csg_pts, dp6_pct, dp6_thresh = norm
    sub_reforms: list[Callable[[CountryTaxBenefitSystem], CountryTaxBenefitSystem]] = []
    if ir_freeze:
        sub_reforms.append(make_ir_freeze_brackets_reform())
    if abs(ir_pct) > 1e-6:
        sub_reforms.append(make_ir_proportional_reform(1.0 + ir_pct / 100.0))
    if abs(csg_pts) > 1e-6:
        sub_reforms.append(make_csg_delta_reform(csg_pts / 100.0))
    if dp6_pct > 1e-6:
        sub_reforms.append(
            make_d_p6_targeted_pension_underindexation_reform(
                dp6_pct / 100.0, threshold_annual=dp6_thresh
            )
        )
    if lvt_sc != "OFF":
        sub_reforms.append(make_lvt_shift_reform(lvt_sc, custom_rate=lvt_custom))

    # Chain each reform onto the previous system sequentially rather than calling
    # `cls.apply(self)` on a single composite class: `Reform.modify_parameters()`
    # clones `self.baseline.parameters`, so sharing one `self` caused later reforms
    # (IR proportional, CSG, LVT) to overwrite earlier parameter modifications.
    system: CountryTaxBenefitSystem = _PRISTINE_BASE_SYSTEM
    for cls in sub_reforms:
        system = cls(system)
    return system


def build_situation(household: dict[str, Any], year: str) -> dict[str, Any]:
    """Translate clean UI household JSON into a PolicyEngine entity situation."""
    is_couple = bool(household.get("couple", False))
    adults_in = household.get("adults") or [{}]
    a1 = adults_in[0] if len(adults_in) >= 1 else {}
    a2 = adults_in[1] if (is_couple and len(adults_in) >= 2) else None

    children_in = household.get("children") or []
    pat = household.get("patrimoine") or {}
    # Logement (APL): monthly rent excluding charges and APL zone 1/2/3.
    logement = household.get("logement") or {}
    loyer_mensuel = _clamp_float(logement.get("loyer_mensuel"), 0.0, 0.0, 10_000.0)
    # Same rule as the `zone_apl` variable: anything outside {1, 2, 3} -> zone 2.
    zone_raw = _clamp_int(logement.get("zone_apl"), 2, -1, 99)
    zone_apl = zone_raw if zone_raw in (1, 2, 3) else 2

    cap_total = _clamp_float(pat.get("revenus_capital"), 0.0)
    alim_percues = _clamp_float(pat.get("pensions_alimentaires_percues"), 0.0)

    individus: dict[str, Any] = {
        "adulte_1": {
            "age": {year: _clamp_int(a1.get("age"), 35, 18, 110)},
            "salaire_brut": {year: _clamp_float(a1.get("salaire_brut"), 0.0)},
            "cadre": {year: bool(a1.get("cadre", False))},
            "effectif_entreprise": {
                year: _clamp_int(a1.get("effectif_entreprise"), 10, 1, 100_000)
            },
            "pension_retraite": {year: _clamp_float(a1.get("pension_retraite"), 0.0)},
            "revenus_capital": {year: cap_total},
            "pensions_alimentaires_percues": {year: alim_percues},
        }
    }

    declarants = ["adulte_1"]
    parents = ["adulte_1"]
    conjoints: list[str] = []

    if a2 is not None:
        individus["adulte_2"] = {
            "age": {year: _clamp_int(a2.get("age"), 35, 18, 110)},
            "salaire_brut": {year: _clamp_float(a2.get("salaire_brut"), 0.0)},
            "cadre": {year: bool(a2.get("cadre", False))},
            "effectif_entreprise": {
                year: _clamp_int(a2.get("effectif_entreprise"), 10, 1, 100_000)
            },
            "pension_retraite": {year: _clamp_float(a2.get("pension_retraite"), 0.0)},
            "revenus_capital": {year: 0.0},
            "pensions_alimentaires_percues": {year: 0.0},
        }
        declarants.append("adulte_2")
        parents.append("adulte_2")
        conjoints.append("adulte_2")

    enfant_ids: list[str] = []
    for idx, ch in enumerate(children_in[:8]):
        cid = f"enfant_{idx + 1}"
        c_age = _clamp_int(ch.get("age") if isinstance(ch, dict) else ch, 8, 0, 24)
        individus[cid] = {"age": {year: c_age}}
        enfant_ids.append(cid)

    parent_isole = bool(
        (not is_couple) and len(enfant_ids) >= 1 and household.get("parent_isole", True)
    )

    foyers_fiscaux = {
        "foyer_1": {
            "declarants": declarants,
            "personnes_a_charge": enfant_ids,
            "parent_isole": {year: parent_isole},
            "pensions_alimentaires_versees": {
                year: _clamp_float(pat.get("pensions_alimentaires_versees"), 0.0)
            },
            "revenus_fonciers_bruts": {
                year: _clamp_float(pat.get("revenus_fonciers_bruts"), 0.0)
            },
            "charges_foncieres_reelles": {
                year: _clamp_float(pat.get("charges_foncieres_reelles"), 0.0)
            },
            "regime_micro_foncier": {year: bool(pat.get("regime_micro_foncier", True))},
            "plus_values_immobilieres": {
                year: _clamp_float(pat.get("plus_values_immobilieres"), 0.0)
            },
            "patrimoine_immobilier_residence_principale": {
                year: _clamp_float(
                    pat.get("patrimoine_immobilier_residence_principale"), 0.0
                )
            },
            "patrimoine_immobilier_autre": {
                year: _clamp_float(pat.get("patrimoine_immobilier_autre"), 0.0)
            },
        }
    }

    familles = {
        "famille_1": {
            "parents": parents,
            "enfants": enfant_ids,
        }
    }

    menages = {
        "menage_1": {
            "personnes_de_reference": ["adulte_1"],
            "conjoints": conjoints,
            "enfants": enfant_ids,
            "taxe_fonciere_locale": {
                year: _clamp_float(pat.get("taxe_fonciere_locale"), 0.0)
            },
            "thrs_locale": {year: _clamp_float(pat.get("thrs_locale"), 0.0)},
            "valeur_terrain_imposable": {
                year: _clamp_float(pat.get("valeur_terrain_imposable"), 0.0)
            },
            # `loyer` is monthly; a yearly input is dispatched to every month.
            "loyer": {year: loyer_mensuel},
            "zone_apl": {year: zone_apl},
        }
    }

    return {
        "individus": individus,
        "foyers_fiscaux": foyers_fiscaux,
        "familles": familles,
        "menages": menages,
    }


def _extract_metrics(
    system: CountryTaxBenefitSystem, situation: dict[str, Any], year: str
) -> dict[str, Any]:
    sim = SimulationBuilder().build_from_entities(system, situation)
    n_adults = 2 if "adulte_2" in situation["individus"] else 1

    ind_totals: dict[str, float] = {}
    adults_detail: list[dict[str, float]] = [{} for _ in range(n_adults)]
    for v in INDIVIDU_VARS:
        arr = np.asarray(sim.calculate(v, year), dtype=float)
        ind_totals[v] = round(float(arr.sum()), 2)
        for idx in range(n_adults):
            adults_detail[idx][v] = round(float(arr[idx]), 2)

    # If D-P6 targeted pension under-indexation is active, expose effective gross pension too
    if "pension_retraite_effective" in system.variables:
        arr_eff = np.asarray(
            sim.calculate("pension_retraite_effective", year), dtype=float
        )
        ind_totals["pension_retraite_effective"] = round(float(arr_eff.sum()), 2)
    else:
        ind_totals["pension_retraite_effective"] = ind_totals["pension_retraite"]

    foyer_vals: dict[str, float] = {}
    for v in FOYER_VARS:
        foyer_vals[v] = round(
            float(np.asarray(sim.calculate(v, year)).sum()),
            4 if v == "taux_csg_pension" else 2,
        )

    fam_vals: dict[str, float] = {}
    for v in FAMILLE_MONTH_SUM_VARS:
        fam_vals[v] = round(float(np.asarray(sim.calculate_add(v, year)).sum()), 2)

    men_vals: dict[str, float] = {}
    for v in MENAGE_VARS:
        men_vals[v] = round(float(np.asarray(sim.calculate(v, year)).sum()), 2)

    pat = situation["foyers_fiscaux"]["foyer_1"]
    loyers_eco = max(
        float(pat["revenus_fonciers_bruts"][year])
        - float(pat["charges_foncieres_reelles"][year]),
        0.0,
    )
    revenus_capital = float(situation["individus"]["adulte_1"]["revenus_capital"][year])
    plus_values = float(pat["plus_values_immobilieres"][year])
    pensions_alim_percues = float(
        situation["individus"]["adulte_1"]["pensions_alimentaires_percues"][year]
    )
    pensions_alim_versees = float(pat["pensions_alimentaires_versees"][year])

    prestations_totales = round(
        sum(fam_vals[v] for v in PRESTATIONS_FAMILIALES)
        + fam_vals["aspa"]
        + fam_vals["rsa"]
        + fam_vals["prime_activite"],
        2,
    )
    cotisations_et_ps_activite = round(
        ind_totals["cotisations_salariales"] + ind_totals["csg"] + ind_totals["crds"],
        2,
    )
    ps_retraite = round(
        ind_totals["csg_retraite"]
        + ind_totals["crds_retraite"]
        + ind_totals["casa_retraite"],
        2,
    )
    impots_directs_et_locaux = round(
        foyer_vals["impot_revenu"]
        + foyer_vals["cehr"]
        + foyer_vals["pfu_ir"]
        + foyer_vals["impot_plus_values_immobilieres"]
        + foyer_vals["prelevements_sociaux_patrimoine"]
        + foyer_vals["ifi"]
        + men_vals["taxe_fonciere"]
        + men_vals["taxe_habitation_residence_secondaire"]
        + men_vals["droits_mutation_annualises"]
        + men_vals["taxe_valeur_sol"],
        2,
    )
    prelevements_totaux = round(
        cotisations_et_ps_activite + ps_retraite + impots_directs_et_locaux, 2
    )
    cotisations_patronales_nettes = round(
        max(
            ind_totals["cotisations_patronales"] - ind_totals["reduction_generale"], 0.0
        ),
        2,
    )
    cout_employeur_net = round(
        ind_totals["salaire_brut"] + cotisations_patronales_nettes, 2
    )

    revenu_primaire_brut = round(
        ind_totals["salaire_brut"]
        + ind_totals["pension_retraite_effective"]
        + pensions_alim_percues
        + revenus_capital
        + loyers_eco
        + plus_values,
        2,
    )
    taux_prelevement_effectif = (
        round(100.0 * prelevements_totaux / revenu_primaire_brut, 2)
        if revenu_primaire_brut > 0
        else 0.0
    )

    return {
        **ind_totals,
        **foyer_vals,
        **fam_vals,
        **men_vals,
        "adults": adults_detail,
        "revenus_capital": round(revenus_capital, 2),
        "loyers_economiques": round(loyers_eco, 2),
        "plus_values_immobilieres": round(plus_values, 2),
        "pensions_alimentaires_percues": round(pensions_alim_percues, 2),
        "pensions_alimentaires_versees": round(pensions_alim_versees, 2),
        "revenu_primaire_brut": revenu_primaire_brut,
        "prestations_totales": prestations_totales,
        "cotisations_et_ps_activite": cotisations_et_ps_activite,
        "ps_retraite": ps_retraite,
        "impots_directs_et_locaux": impots_directs_et_locaux,
        "prelevements_totaux": prelevements_totaux,
        "cotisations_patronales_nettes": cotisations_patronales_nettes,
        "cout_employeur_net": cout_employeur_net,
        "taux_prelevement_effectif": taux_prelevement_effectif,
    }


def simulate_earnings_curve(
    household: dict[str, Any],
    year: str,
    ref_system: CountryTaxBenefitSystem | None = None,
    n_points: int = 61,
) -> dict[str, Any]:
    """Vectorised N-point sweep over Adult 1's gross salary in a single Simulation."""
    adults_in = household.get("adults") or [{}]
    a1_brut = _clamp_float((adults_in[0] if adults_in else {}).get("salaire_brut"), 0.0)
    max_x = float(
        max(90_000, int(np.ceil((a1_brut * 1.4 + 10_000) / 10_000.0) * 10_000))
    )
    grid = np.linspace(0.0, max_x, n_points)

    base_sit = build_situation(household, year)
    individus: dict[str, Any] = {}
    foyers_fiscaux: dict[str, Any] = {}
    familles: dict[str, Any] = {}
    menages: dict[str, Any] = {}

    base_foyer = base_sit["foyers_fiscaux"]["foyer_1"]
    base_menage = base_sit["menages"]["menage_1"]
    has_a2 = "adulte_2" in base_sit["individus"]
    child_keys = [k for k in base_sit["individus"] if k.startswith("enfant_")]

    for i, x in enumerate(grid):
        a1_id = f"a1_{i}"
        src_a1 = base_sit["individus"]["adulte_1"]
        individus[a1_id] = {
            **src_a1,
            "salaire_brut": {year: float(x)},
        }
        decls = [a1_id]
        pars = [a1_id]
        conjs: list[str] = []
        if has_a2:
            a2_id = f"a2_{i}"
            individus[a2_id] = dict(base_sit["individus"]["adulte_2"])
            decls.append(a2_id)
            pars.append(a2_id)
            conjs.append(a2_id)

        c_ids: list[str] = []
        for ck in child_keys:
            cid = f"{ck}_{i}"
            individus[cid] = dict(base_sit["individus"][ck])
            c_ids.append(cid)

        foyers_fiscaux[f"ff_{i}"] = {
            **base_foyer,
            "declarants": decls,
            "personnes_a_charge": c_ids,
        }
        familles[f"fam_{i}"] = {"parents": pars, "enfants": c_ids}
        menages[f"m_{i}"] = {
            **base_menage,
            "personnes_de_reference": [a1_id],
            "conjoints": conjs,
            "enfants": c_ids,
        }

    vec_sit = {
        "individus": individus,
        "foyers_fiscaux": foyers_fiscaux,
        "familles": familles,
        "menages": menages,
    }

    sim_b = SimulationBuilder().build_from_entities(BASE_SYSTEM, vec_sit)
    rd_b = np.asarray(sim_b.calculate("revenu_disponible", year), dtype=float)
    rsa_b = np.asarray(sim_b.calculate_add("rsa", year), dtype=float)
    ppa_b = np.asarray(sim_b.calculate_add("prime_activite", year), dtype=float)
    af_b = sum(
        np.asarray(sim_b.calculate_add(v, year), dtype=float)
        for v in PRESTATIONS_FAMILIALES
    )
    ir_b = np.asarray(sim_b.calculate("impot_revenu", year), dtype=float)

    # Entity-indexed net wages summed cleanly over each simulated ménage
    menage_pop = sim_b.populations["menage"]
    snet_b = np.asarray(
        menage_pop.sum(menage_pop.members("salaire_net", year)), dtype=float
    )

    dx = np.diff(grid)
    drd_b = np.diff(rd_b)
    emtr_raw = 100.0 * (1.0 - drd_b / np.maximum(dx, 1.0))
    emtr_b = np.concatenate([emtr_raw, emtr_raw[-1:]])
    emtr_b = np.clip(emtr_b, -50.0, 120.0)

    rd_r: np.ndarray | None = None
    emtr_r: np.ndarray | None = None
    if ref_system is not None and ref_system is not BASE_SYSTEM:
        sim_r = SimulationBuilder().build_from_entities(ref_system, vec_sit)
        rd_r = np.asarray(sim_r.calculate("revenu_disponible", year), dtype=float)
        drd_r = np.diff(rd_r)
        emtr_r_raw = 100.0 * (1.0 - drd_r / np.maximum(dx, 1.0))
        emtr_r = np.clip(np.concatenate([emtr_r_raw, emtr_r_raw[-1:]]), -50.0, 120.0)

    points = []
    for i in range(n_points):
        pt: dict[str, float] = {
            "salaire_brut": round(float(grid[i]), 0),
            "salaire_net": round(float(snet_b[i]), 2),
            "rsa": round(float(rsa_b[i]), 2),
            "prime_activite": round(float(ppa_b[i]), 2),
            "af_asf": round(float(af_b[i]), 2),
            "impot_revenu": round(float(ir_b[i]), 2),
            "revenu_disponible": round(float(rd_b[i]), 2),
            "emtr_pct": round(float(emtr_b[i]), 1),
        }
        if rd_r is not None and emtr_r is not None:
            pt["revenu_disponible_reforme"] = round(float(rd_r[i]), 2)
            pt["emtr_reforme_pct"] = round(float(emtr_r[i]), 1)
        points.append(pt)

    return {
        "current_salaire_brut": round(a1_brut, 2),
        "max_salaire_brut": max_x,
        "points": points,
    }


def _parse_request(
    payload: Any,
) -> tuple[str, dict[str, Any], tuple[Any, ...], dict[str, Any], bool]:
    """Read and normalise a simulate payload; any failure -> InvalidSimulationRequest."""
    try:
        if not isinstance(payload, dict):
            raise TypeError("payload must be a JSON object")
        year = str(payload.get("year") or "2024")
        if year not in {"2024", "2025"}:
            year = "2024"
        household = payload.get("household") or {}
        if not isinstance(household, dict):
            raise TypeError("household must be an object")
        norm_ref = normalize_reforms(payload.get("reforms"))
        situation = build_situation(household, year)
        include_curve = bool(payload.get("include_curve", True))
    except _INPUT_ERRORS as exc:
        raise InvalidSimulationRequest(type(exc).__name__) from exc
    return year, household, norm_ref, situation, include_curve


def simulate_household(payload: dict[str, Any]) -> dict[str, Any]:
    """Top-level simulation entrypoint used by `/api/simulate` and unit tests.

    Raises `InvalidSimulationRequest` for malformed input, `StudioBusyError` if
    another simulation holds the lock for longer than `SIM_LOCK_TIMEOUT_S`, or
    any unexpected server error.
    """
    year, household, norm_ref, situation, include_curve = _parse_request(payload)
    if not _SIM_LOCK.acquire(timeout=SIM_LOCK_TIMEOUT_S):
        raise StudioBusyError("Simulation engine busy")
    try:
        return _simulate_household_locked(
            year, household, norm_ref, situation, include_curve
        )
    finally:
        _SIM_LOCK.release()


def _simulate_household_locked(
    year: str,
    household: dict[str, Any],
    norm_ref: tuple[Any, ...],
    situation: dict[str, Any],
    include_curve: bool,
) -> dict[str, Any]:
    reform_active = is_reform_active(norm_ref)
    baseline = _extract_metrics(BASE_SYSTEM, situation, year)

    ref_system = get_reformed_system(norm_ref) if reform_active else None
    reform_metrics: dict[str, Any] | None = None
    deltas: dict[str, float] | None = None
    dp6_clawback_share: float | None = None

    if reform_active and ref_system is not None:
        reform_metrics = _extract_metrics(ref_system, situation, year)
        # Note: in D-P6, `revenu_disponible` automatically reflects `pension_retraite_nette`!
        deltas = {}
        for k, v in baseline.items():
            if isinstance(v, (int, float)) and k in reform_metrics:
                deltas[k] = round(float(reform_metrics[k]) - float(v), 2)

        gross_pen_cut = (
            baseline["pension_retraite"] - reform_metrics["pension_retraite_effective"]
        )
        if gross_pen_cut > 1.0:
            net_loss = (
                baseline["revenu_disponible"] - reform_metrics["revenu_disponible"]
            )
            dp6_clawback_share = round(1.0 - (net_loss / gross_pen_cut), 4)

    curve = (
        simulate_earnings_curve(household, year, ref_system=ref_system)
        if include_curve
        else None
    )

    return {
        "year": year,
        "reform_active": reform_active,
        "baseline": baseline,
        "reform": reform_metrics,
        "deltas": deltas,
        "dp6_clawback_share": dp6_clawback_share,
        "curve": curve,
    }


@functools.lru_cache(maxsize=1)
def get_metadata() -> dict[str, Any]:
    """Return package coverage, variable dictionary, and LVTShift provenance."""
    policies = yaml.safe_load(POLICIES_YAML_PATH.read_text(encoding="utf-8"))
    yields_data, lvt_source = load_lvt_yields()

    tracked_vars = (
        list(INDIVIDU_VARS)
        + list(FOYER_VARS)
        + list(FAMILLE_MONTH_SUM_VARS)
        + list(MENAGE_VARS)
    )
    variables_meta: dict[str, dict[str, str]] = {}
    for name in tracked_vars:
        var = BASE_SYSTEM.variables.get(name)
        if var is None:
            continue
        ref = getattr(var, "reference", None)
        if isinstance(ref, (list, tuple)):
            ref_str = str(ref[0]) if ref else ""
        else:
            ref_str = str(ref or "")
        variables_meta[name] = {
            "label": str(getattr(var, "label", name) or name),
            "documentation": str(getattr(var, "documentation", "") or ""),
            "reference": ref_str,
            "entity": str(getattr(getattr(var, "entity", None), "key", "")),
            "unit": str(getattr(var, "unit", "") or ""),
        }

    return {
        "years": ["2024", "2025"],
        "policies": policies.get("core", {}),
        "variables": variables_meta,
        "lvt": {
            "source": lvt_source,
            "land_base": yields_data.get("land_base", {}),
            "variants": yields_data.get("variants", []),
        },
    }


MAX_REQUEST_BYTES = 65_536

# Keep in sync with the `headers` block in `ui/vercel.json` (the public UI is
# served by Vercel; this copy covers the Python-served UI on Render/locally).
# 'unsafe-inline' for styles is required by React/Recharts inline style attributes.
# If VITE_SUPABASE_URL or VITE_API_BASE ever point elsewhere, add them to connect-src.
CONTENT_SECURITY_POLICY = "; ".join(
    (
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com",
        "img-src 'self' data:",
        "connect-src 'self' https://sqsqkspbwlvplbrypgpe.supabase.co",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    )
)

_SECURITY_HEADERS: tuple[tuple[str, str], ...] = (
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "strict-origin-when-cross-origin"),
    ("X-Frame-Options", "DENY"),
    ("Content-Security-Policy", CONTENT_SECURITY_POLICY),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
)

_TEXT_MIME_PREFIXES = (
    "text/html",
    "text/css",
    "application/javascript",
    "text/javascript",
)


def resolve_ui_dist_dir() -> Path | None:
    """Resolve built Vite static directory from env override, repo root, or CWD."""
    env_dist = (os.environ.get("STUDIO_UI_DIST") or "").strip()
    if env_dist:
        env_path = Path(env_dist)
        if env_path.is_dir():
            return env_path
    for candidate in (UI_DIST_DIR, Path.cwd() / "ui" / "dist"):
        if candidate.is_dir():
            return candidate
    return None


def _cors_headers(origin: str, host: str) -> list[tuple[str, str]]:
    clean_origin = origin.strip()
    if not clean_origin:
        return []

    allowed_raw = os.environ.get("STUDIO_ALLOWED_ORIGINS", "")
    allowed_set = {item.strip() for item in allowed_raw.split(",") if item.strip()}
    origin_netloc = urlparse(clean_origin).netloc.lower()
    host_clean = host.strip().lower()

    is_localhost = clean_origin.startswith(
        ("http://localhost:", "http://127.0.0.1:")
    ) or clean_origin in {"http://localhost", "http://127.0.0.1"}
    is_same_host = bool(host_clean and origin_netloc and origin_netloc == host_clean)

    if is_localhost or clean_origin in allowed_set or is_same_host:
        return [
            ("Access-Control-Allow-Origin", clean_origin),
            ("Vary", "Origin"),
            ("Access-Control-Allow-Headers", "Content-Type"),
            ("Access-Control-Allow-Methods", "GET, HEAD, POST, OPTIONS"),
            ("Access-Control-Expose-Headers", "Retry-After"),
        ]
    return [("Vary", "Origin")]


def _json_response(
    base_headers: list[tuple[str, str]],
    data: Any,
    status: HTTPStatus = HTTPStatus.OK,
    cache_control: str = "no-store",
) -> tuple[HTTPStatus, list[tuple[str, str]], bytes]:
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    resp_headers = [
        *base_headers,
        ("Content-Type", "application/json; charset=utf-8"),
        ("Content-Length", str(len(body))),
        ("Cache-Control", cache_control),
    ]
    return status, resp_headers, body


def _dispatch_request(
    method: str,
    path: str,
    headers: dict[str, str],
    read_body: Callable[[int | None], bytes],
    remote_addr: str = "",
) -> tuple[HTTPStatus, list[tuple[str, str]], bytes]:
    """Transport-agnostic HTTP router shared by stdlib HTTP server and WSGI."""
    verb = method.upper()
    clean_path = path.split("?", 1)[0]
    norm_headers = {k.lower(): v for k, v in headers.items()}
    base_headers = list(_SECURITY_HEADERS) + _cors_headers(
        norm_headers.get("origin", ""),
        norm_headers.get("host", ""),
    )

    if verb == "OPTIONS":
        return HTTPStatus.NO_CONTENT, base_headers, b""

    if verb in {"GET", "HEAD"}:
        if clean_path == "/api/health":
            status, resp_headers, body = _json_response(base_headers, {"status": "ok"})
            return status, resp_headers, b"" if verb == "HEAD" else body
        if clean_path == "/api/metadata":
            status, resp_headers, body = _json_response(
                base_headers, get_metadata(), cache_control="public, max-age=300"
            )
            return status, resp_headers, b"" if verb == "HEAD" else body
        if clean_path.startswith("/api/"):
            status, resp_headers, body = _json_response(
                base_headers, {"error": "Not found"}, status=HTTPStatus.NOT_FOUND
            )
            return status, resp_headers, b"" if verb == "HEAD" else body

        dist_dir = resolve_ui_dist_dir()
        if dist_dir is not None:
            dist_resolved = dist_dir.resolve()
            rel = clean_path.lstrip("/") or "index.html"
            try:
                candidate = (dist_resolved / rel).resolve()
                is_servable = (
                    candidate.is_relative_to(dist_resolved) and candidate.is_file()
                )
            except (ValueError, OSError):
                # e.g. embedded NUL byte (ValueError on Python 3.12 resolve()).
                is_servable = False
            target = candidate if is_servable else dist_resolved / "index.html"
            if target.is_file():
                raw = target.read_bytes()
                mime, _ = mimetypes.guess_type(str(target))
                content_type = mime or "application/octet-stream"
                if content_type.startswith(_TEXT_MIME_PREFIXES):
                    content_type = f"{content_type}; charset=utf-8"
                rel_target = target.resolve().relative_to(dist_resolved).as_posix()
                cache_control = (
                    "public, max-age=31536000, immutable"
                    if target.parent.name == "assets"
                    or rel_target.startswith("assets/")
                    else "no-cache"
                )
                resp_headers = [
                    *base_headers,
                    ("Content-Type", content_type),
                    ("Content-Length", str(len(raw))),
                    ("Cache-Control", cache_control),
                ]
                return HTTPStatus.OK, resp_headers, b"" if verb == "HEAD" else raw

        status, resp_headers, body = _json_response(
            base_headers,
            {
                "message": "PolicyEngine France Studio API active.",
                "endpoints": ["/api/health", "/api/metadata", "/api/simulate"],
            },
        )
        return status, resp_headers, b"" if verb == "HEAD" else body

    if verb == "POST":
        if clean_path != "/api/simulate":
            return _json_response(
                base_headers, {"error": "Not found"}, status=HTTPStatus.NOT_FOUND
            )
        retry_after = _rate_limit_retry_after(_client_id(norm_headers, remote_addr))
        if retry_after is not None:
            status, resp_headers, body = _json_response(
                base_headers,
                {"error": "Too many requests, please retry shortly"},
                status=HTTPStatus.TOO_MANY_REQUESTS,
            )
            resp_headers.append(("Retry-After", str(retry_after)))
            return status, resp_headers, body
        cl_raw = (norm_headers.get("content-length") or "").strip()
        if cl_raw:
            try:
                length = int(cl_raw)
            except ValueError:
                return _json_response(
                    base_headers,
                    {"error": "Invalid Content-Length header"},
                    status=HTTPStatus.BAD_REQUEST,
                )
            if length < 0 or length > MAX_REQUEST_BYTES:
                return _json_response(
                    base_headers,
                    {"error": "Request body exceeds maximum allowed size"},
                    status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                )
            raw = read_body(length) if length > 0 else b"{}"
        else:
            raw = read_body(MAX_REQUEST_BYTES + 1)
            if len(raw) > MAX_REQUEST_BYTES:
                return _json_response(
                    base_headers,
                    {"error": "Request body exceeds maximum allowed size"},
                    status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                )
            if not raw:
                raw = b"{}"

        try:
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (ValueError, RecursionError) as exc:
                # Bad UTF-8/JSON, or nesting deep enough to exhaust the parser.
                raise InvalidSimulationRequest(type(exc).__name__) from exc
            result = simulate_household(payload)
            return _json_response(base_headers, result)
        except StudioBusyError:
            status, resp_headers, body = _json_response(
                base_headers,
                {"error": "Simulation engine busy, please retry shortly"},
                status=HTTPStatus.SERVICE_UNAVAILABLE,
            )
            resp_headers.append(("Retry-After", "2"))
            return status, resp_headers, body
        except (InvalidSimulationRequest, SituationParsingError):
            return _json_response(
                base_headers,
                {"error": "Invalid simulation request"},
                status=HTTPStatus.BAD_REQUEST,
            )
        except Exception:
            # Unexpected: log the traceback with a short id the user can quote.
            error_id = uuid.uuid4().hex[:12]
            logger.exception("Unhandled error in /api/simulate (error_id=%s)", error_id)
            return _json_response(
                base_headers,
                {"error": "Internal error", "error_id": error_id},
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    status, resp_headers, body = _json_response(
        base_headers,
        {"error": "Method not allowed"},
        status=HTTPStatus.METHOD_NOT_ALLOWED,
    )
    resp_headers.append(("Allow", "GET, HEAD, POST, OPTIONS"))
    return status, resp_headers, body


def application(environ: dict[str, Any], start_response: Any) -> list[bytes]:
    """PEP 3333 WSGI callable for production deployment (e.g. gunicorn)."""
    method = str(environ.get("REQUEST_METHOD") or "GET")
    path = str(environ.get("PATH_INFO") or "/")
    headers: dict[str, str] = {}
    if "HTTP_ORIGIN" in environ:
        headers["origin"] = str(environ["HTTP_ORIGIN"])
    if "HTTP_HOST" in environ:
        headers["host"] = str(environ["HTTP_HOST"])
    if "CONTENT_LENGTH" in environ:
        headers["content-length"] = str(environ["CONTENT_LENGTH"])
    if _CLIENT_IP_HEADER:
        wsgi_key = "HTTP_" + _CLIENT_IP_HEADER.upper().replace("-", "_")
        if wsgi_key in environ:
            headers[_CLIENT_IP_HEADER] = str(environ[wsgi_key])
    remote_addr = str(environ.get("REMOTE_ADDR") or "")
    if method.upper() == "POST":
        _log_forwarding_headers_once(
            [
                n
                for n in _FORWARDING_HEADER_NAMES
                if "HTTP_" + n.upper().replace("-", "_") in environ
            ]
        )

    stream = environ.get("wsgi.input")

    def _read_body(limit: int | None) -> bytes:
        if stream is None:
            return b""
        if limit is None:
            return stream.read()
        return stream.read(limit)

    status, resp_headers, body = _dispatch_request(
        method, path, headers, _read_body, remote_addr
    )
    start_response(f"{status.value} {status.phrase}", resp_headers)
    return [body]


# Responses sent before the request body is read: close the connection and drain
# a small unread remainder so Windows TCP does not RST before the client reads it.
_CLOSE_AND_DRAIN_STATUSES = (
    HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
    HTTPStatus.TOO_MANY_REQUESTS,
)


class StudioRequestHandler(BaseHTTPRequestHandler):
    """HTTP handler serving `/api/*` and static Vite assets from `ui/dist`."""

    # Socket timeout (seconds): drop clients that stall mid-request (e.g. a
    # Content-Length larger than the bytes actually sent) instead of pinning a thread.
    timeout = 15

    def log_message(self, fmt: str, *args: Any) -> None:
        return  # Keep console clean during rapid 60fps slider requests

    def _handle(self) -> None:
        headers = {k.lower(): v for k, v in self.headers.items()}
        if self.command == "POST":
            _log_forwarding_headers_once(
                [n for n in _FORWARDING_HEADER_NAMES if n in headers]
            )
        status, resp_headers, body = _dispatch_request(
            self.command,
            self.path,
            headers,
            lambda n: self.rfile.read(n) if n is not None else self.rfile.read(),
            self.client_address[0] if self.client_address else "",
        )
        self.send_response(status)
        if status in _CLOSE_AND_DRAIN_STATUSES:
            self.close_connection = True
            self.send_header("Connection", "close")
        for name, val in resp_headers:
            self.send_header(name, val)
        self.end_headers()
        if body:
            self.wfile.write(body)
        self.wfile.flush()
        if status in _CLOSE_AND_DRAIN_STATUSES:
            # Drain small remainder (< 256 KiB) so Windows TCP does not send RST before client reads 413.
            try:
                rem = int(headers.get("content-length") or 0)
                if 0 < rem <= 262_144:
                    self.rfile.read(rem)
            except Exception:
                pass

    def do_OPTIONS(self) -> None:
        self._handle()

    def do_GET(self) -> None:
        self._handle()

    def do_HEAD(self) -> None:
        self._handle()

    def do_POST(self) -> None:
        self._handle()


class StudioHTTPServer(ThreadingHTTPServer):
    """Threaded stdlib server with fast socket reuse for local restarts."""

    allow_reuse_address = True
    daemon_threads = True


def create_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    return StudioHTTPServer((host, port), StudioRequestHandler)


def main(argv: list[str] | None = None) -> int:
    default_host = os.environ.get("STUDIO_HOST", "127.0.0.1")
    default_port = int(os.environ.get("PORT", "8765"))

    parser = argparse.ArgumentParser(
        description="Launch the PolicyEngine France Interactive Studio server."
    )
    parser.add_argument(
        "--host",
        default=default_host,
        help=f"Bind host (default: {default_host})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=default_port,
        help=f"Bind port (default: {default_port})",
    )
    parser.add_argument(
        "--open", action="store_true", help="Open the Studio URL in the default browser"
    )
    args = parser.parse_args(argv)

    server = create_server(args.host, args.port)
    if hasattr(signal, "SIGTERM"):

        def _handle_sigterm(_signum: int, _frame: Any) -> None:
            threading.Thread(target=server.shutdown, daemon=True).start()

        signal.signal(signal.SIGTERM, _handle_sigterm)

    url = f"http://{args.host}:{args.port}"
    print(f"PolicyEngine France Studio listening on {url}")
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
