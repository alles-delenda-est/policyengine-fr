"""Deterministic Day 2b microsimulation snapshot exporter (`microsim-snapshot.json`).

Produces byte-identical JSON across repeated invocations on one machine (no wall-clock timings or
ephemeral metadata inside the snapshot) so downstream SHA-256 verification holds cleanly.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np

from policyengine_fr import CountryTaxBenefitSystem, Simulation
from policyengine_fr.behavioral import (
    BehavioralEvaluation,
    compute_active_emtr,
    compute_participation_tax_rates,
    evaluate_behavioral_reform,
)
from policyengine_fr.population import SyntheticFrancePopulation, audit_calibration
from policyengine_fr.population.runner import _fresh_base_system
from policyengine_fr.reforms import (
    make_are_delta_reform,
    make_cehr_delta_reform,
    make_csg_all_bases_delta_reform,
    make_ifi_delta_reform,
    make_ir_proportional_reform,
    make_lvt_shift_reform,
    make_pension_indexation_reform,
    make_pfu_delta_reform,
    make_tva_delta_reform,
    make_broad_wealth_tax_reform,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = REPO_ROOT / "policyengine_fr" / "data" / "microsim-snapshot.json"


def _round_obj(obj: Any) -> Any:
    """Recursively normalize floats/ints for byte-deterministic JSON serialization."""
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, (int,)):
        return int(obj)
    if isinstance(obj, float):
        return round(obj, 6)
    if isinstance(obj, dict):
        return {str(k): _round_obj(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_round_obj(v) for v in obj]
    return obj


def _pack_eval(
    ev: BehavioralEvaluation, *, extra: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Serialize a BehavioralEvaluation into clean Stage B + macro-coupling payload."""
    out: dict[str, Any] = {
        "lever_family": ev.lever_family,
        "r_stat_meur": round(ev.r_stat_meur, 2),
        "m_effective": ev.m_effective,
        "theta_real_micro": ev.theta_real_micro,
        "theta_eti_micro": ev.theta_eti_micro,
        "theta_participation_micro": ev.theta_participation_micro,
        "participation_change_workers": ev.participation_change_workers,
        "participation_delta_revenue_meur": ev.participation_delta_revenue_meur,
        "theta_emigration": ev.theta_emigration,
        "theta_total_with_emigration": ev.theta_total_with_emigration,
        "r_beh_meur": ev.r_beh_meur,
        "emigration_exits_foyers": ev.emigration_exits_foyers,
        "deciles": ev.deciles,
        "pareto_tail": ev.pareto_tail,
        "inequality_delta": ev.inequality_delta,
    }
    if extra:
        out.update(extra)
    return out


def _cas_types_situations(year: str) -> list[dict[str, Any]]:
    """8 French reference cas-types: 7 Studio presets + ARE jobseeker."""
    return [
        {
            "id": "smic_seul",
            "label": "Salarié seul au SMIC",
            "subtitle": "29 ans · 21 203 €/an",
            "situation": {
                "individus": {
                    "a1": {"age": {year: 29}, "salaire_brut": {year: 21_203}}
                },
                "foyers_fiscaux": {"ff": {"declarants": ["a1"]}},
                "familles": {"fam": {"parents": ["a1"], "enfants": []}},
                "menages": {"m": {"personnes_de_reference": ["a1"]}},
            },
        },
        {
            "id": "parent_isole_modeste",
            "label": "Parent isolé, 1 enfant",
            "subtitle": "34 ans · 12 000 €/an + RSA/ASF/PPA",
            "situation": {
                "individus": {
                    "a1": {"age": {year: 34}, "salaire_brut": {year: 12_000}},
                    "e1": {"age": {year: 6}},
                },
                "foyers_fiscaux": {
                    "ff": {
                        "declarants": ["a1"],
                        "personnes_a_charge": ["e1"],
                        "parent_isole": {year: True},
                    }
                },
                "familles": {"fam": {"parents": ["a1"], "enfants": ["e1"]}},
                "menages": {"m": {"personnes_de_reference": ["a1"], "enfants": ["e1"]}},
            },
        },
        {
            "id": "couple_classe_moyenne",
            "label": "Couple, 2 enfants",
            "subtitle": "39 & 37 ans · 42 000 + 28 000 €/an",
            "situation": {
                "individus": {
                    "a1": {"age": {year: 39}, "salaire_brut": {year: 42_000}},
                    "a2": {"age": {year: 37}, "salaire_brut": {year: 28_000}},
                    "e1": {"age": {year: 8}},
                    "e2": {"age": {year: 14}},
                },
                "foyers_fiscaux": {
                    "ff": {
                        "declarants": ["a1", "a2"],
                        "personnes_a_charge": ["e1", "e2"],
                    }
                },
                "familles": {"fam": {"parents": ["a1", "a2"], "enfants": ["e1", "e2"]}},
                "menages": {
                    "m": {
                        "personnes_de_reference": ["a1"],
                        "conjoints": ["a2"],
                        "enfants": ["e1", "e2"],
                    }
                },
            },
        },
        {
            "id": "cadre_sup",
            "label": "Cadre supérieur, 2 enfants",
            "subtitle": "44 & 42 ans · 95 000 €/an",
            "situation": {
                "individus": {
                    "a1": {
                        "age": {year: 44},
                        "salaire_brut": {year: 95_000},
                        "cadre": {year: True},
                    },
                    "a2": {"age": {year: 42}},
                    "e1": {"age": {year: 10}},
                    "e2": {"age": {year: 16}},
                },
                "foyers_fiscaux": {
                    "ff": {
                        "declarants": ["a1", "a2"],
                        "personnes_a_charge": ["e1", "e2"],
                    }
                },
                "familles": {"fam": {"parents": ["a1", "a2"], "enfants": ["e1", "e2"]}},
                "menages": {
                    "m": {
                        "personnes_de_reference": ["a1"],
                        "conjoints": ["a2"],
                        "enfants": ["e1", "e2"],
                    }
                },
            },
        },
        {
            "id": "couple_retraites",
            "label": "Couple de retraités",
            "subtitle": "69 & 67 ans · 32 000 + 16 000 €/an",
            "situation": {
                "individus": {
                    "a1": {"age": {year: 69}, "pension_retraite": {year: 32_000}},
                    "a2": {"age": {year: 67}, "pension_retraite": {year: 16_000}},
                },
                "foyers_fiscaux": {"ff": {"declarants": ["a1", "a2"]}},
                "familles": {"fam": {"parents": ["a1", "a2"], "enfants": []}},
                "menages": {
                    "m": {"personnes_de_reference": ["a1"], "conjoints": ["a2"]}
                },
            },
        },
        {
            "id": "proprietaire_bailleur",
            "label": "Propriétaire bailleur",
            "subtitle": "46 ans · 54 000 € + loyers + foncier",
            "situation": {
                "individus": {
                    "a1": {
                        "age": {year: 46},
                        "salaire_brut": {year: 54_000},
                        "cadre": {year: True},
                        "revenus_capital": {year: 6_000},
                    }
                },
                "foyers_fiscaux": {
                    "ff": {
                        "declarants": ["a1"],
                        "revenus_fonciers_bruts": {year: 12_000},
                        "regime_micro_foncier": {year: True},
                    }
                },
                "familles": {"fam": {"parents": ["a1"], "enfants": []}},
                "menages": {
                    "m": {
                        "personnes_de_reference": ["a1"],
                        "taxe_fonciere_locale": {year: 2_200},
                        "thrs_locale": {year: 600},
                        "valeur_terrain_imposable": {year: 140_000},
                    }
                },
            },
        },
        {
            "id": "haut_patrimoine_ifi",
            "label": "Haut patrimoine (IFI & CEHR)",
            "subtitle": "54 & 52 ans · 270 000 € + 3,0 M€ immo.",
            "situation": {
                "individus": {
                    "a1": {
                        "age": {year: 54},
                        "salaire_brut": {year: 180_000},
                        "cadre": {year: True},
                        "revenus_capital": {year: 80_000},
                    },
                    "a2": {
                        "age": {year: 52},
                        "salaire_brut": {year: 90_000},
                        "cadre": {year: True},
                    },
                    "e1": {"age": {year: 17}},
                },
                "foyers_fiscaux": {
                    "ff": {
                        "declarants": ["a1", "a2"],
                        "personnes_a_charge": ["e1"],
                        "revenus_fonciers_bruts": {year: 36_000},
                        "charges_foncieres_reelles": {year: 9_000},
                        "regime_micro_foncier": {year: False},
                        "patrimoine_immobilier_residence_principale": {year: 1_800_000},
                        "patrimoine_immobilier_autre": {year: 1_200_000},
                    }
                },
                "familles": {"fam": {"parents": ["a1", "a2"], "enfants": ["e1"]}},
                "menages": {
                    "m": {
                        "personnes_de_reference": ["a1"],
                        "conjoints": ["a2"],
                        "enfants": ["e1"],
                        "taxe_fonciere_locale": {year: 5_500},
                        "thrs_locale": {year: 1_800},
                        "valeur_terrain_imposable": {year: 850_000},
                    }
                },
            },
        },
        {
            "id": "chomeur_are",
            "label": "Demandeur d'emploi (ARE)",
            "subtitle": "38 ans · 26 000 € ARE brute (12 mois)",
            "situation": {
                "individus": {
                    "a1": {
                        "age": {year: 38},
                        "allocation_chomage_brute": {year: 26_000},
                        "mois_chomage": {year: 12},
                    }
                },
                "foyers_fiscaux": {"ff": {"declarants": ["a1"]}},
                "familles": {"fam": {"parents": ["a1"], "enfants": []}},
                "menages": {"m": {"personnes_de_reference": ["a1"]}},
            },
        },
    ]


def _evaluate_cas_types(year: int) -> list[dict[str, Any]]:
    """Compute baseline + key reform deltas across all 8 reference profiles."""
    y_str = str(year)
    presets = _cas_types_situations(y_str)
    reforms = {
        "ir_plus_10pct": make_ir_proportional_reform(1.10),
        "csg_plus_1pp": make_csg_all_bases_delta_reform(0.01),
        "pension_minus_1pct": make_pension_indexation_reform(-0.01),
        "are_minus_10pct": make_are_delta_reform(-0.10),
        "lvt_s3_ifi": make_lvt_shift_reform("S3_IFI"),
    }
    rows: list[dict[str, Any]] = []
    for p in presets:
        sim_b = Simulation(
            tax_benefit_system=_fresh_base_system(), situation=p["situation"]
        )
        b_ndv = float(sim_b.calculate("revenu_disponible", y_str)[0])
        b_ir = float(sim_b.calculate("impot_revenu", y_str).sum())
        b_ifi = float(sim_b.calculate("ifi", y_str).sum())
        deltas: dict[str, float] = {}
        for rk, rcls in reforms.items():
            sim_r = Simulation(
                tax_benefit_system=rcls(_fresh_base_system()), situation=p["situation"]
            )
            r_ndv = float(sim_r.calculate("revenu_disponible", y_str)[0])
            deltas[rk] = round(r_ndv - b_ndv, 2)
        rows.append(
            {
                "id": p["id"],
                "label": p["label"],
                "subtitle": p["subtitle"],
                "baseline_ndv_eur": round(b_ndv, 2),
                "baseline_ir_eur": round(b_ir, 2),
                "baseline_ifi_eur": round(b_ifi, 2),
                "reform_deltas_eur": deltas,
            }
        )
    return rows


def _students_note(model: SyntheticFrancePopulation, run: Any) -> dict[str, Any]:
    """Who the "poor students" are, for any page that shows poverty or results by tenth."""
    student, w = model.pop.is_student, run.weights
    first = model.pop.p_mid < 0.1
    left_out, counted = (
        round(
            100.0 * model.insee_measures(run, with_students=x)["poverty_rate_60pct"], 1
        )
        for x in (False, True)
    )
    share = round(100.0 * float(np.sum(w[first & student]) / np.sum(w[first])))
    number = int(round(float(np.sum(w[student])), -4))

    def fr(x: float) -> str:
        return f"{x:,}".replace(",", " ").replace(".", ",")

    return {
        "households": number,
        "poverty_rate_pct_left_out": left_out,
        "poverty_rate_pct_counted": counted,
        "share_of_first_tenth_pct": share,
        "note": (
            f"Environ {fr(number)} étudiants vivant seuls ont ici un très faible revenu, car le "
            "modèle ne voit ni l'aide de leurs parents ni les bourses : ils paraissent tous pauvres, "
            "ce qui ne dit rien de leur situation réelle. L'Insee n'inclut pas les ménages étudiants "
            "dans ses chiffres de pauvreté et d'inégalité ; nous faisons de même. Mesuré ainsi, le "
            "taux de pauvreté est de "
            f"{fr(left_out)} %, et de {fr(counted)} % avec eux. Les étudiants restent dans les "
            "totaux nationaux et dans les résultats par dixième de revenu, où ils forment environ "
            f"{share} % du premier dixième. Leur nombre est une hypothèse : l'enquête de l'Insee en "
            "écarte moins, le recensement en compte un peu plus."
        ),
    }


def build_snapshot_dict(
    *, year: int = 2025, as_of: str = "2026-12-02"
) -> dict[str, Any]:
    """Generate full deterministic snapshot dictionary."""
    pop_model = SyntheticFrancePopulation(year=year)
    base_run = pop_model.evaluate(None)
    emtr_base = compute_active_emtr(pop_model, None)
    ptr_base = compute_participation_tax_rates(pop_model, None)

    audit = audit_calibration(year=year)
    # Remove runtime wall-clock field so snapshot SHA-256 is 100% deterministic
    audit_det = {k: v for k, v in audit.items() if k != "elapsed_ms"}

    # Single-lever knot evaluations
    lever_specs: dict[str, tuple[str, list[float], Any]] = {
        "ir": (
            "ir",
            [-20.0, -10.0, 5.0, 10.0, 20.0, 30.0],
            lambda k: make_ir_proportional_reform(1.0 + k / 100.0),
        ),
        "csg": (
            "csg",
            [-1.0, 0.5, 1.0, 2.0],
            lambda k: make_csg_all_bases_delta_reform(k / 100.0),
        ),
        "tva_normal": (
            "tva",
            [-2.0, 1.0, 2.0, 3.0],
            lambda k: make_tva_delta_reform(delta_normal=k / 100.0),
        ),
        "tva_tous_taux": (
            "tva",
            [-1.0, 1.0, 2.0],
            lambda k: make_tva_delta_reform(k / 100.0, k / 100.0, k / 100.0, k / 100.0),
        ),
        "indexation_pensions": (
            "pensions",
            [-2.0, -1.5, -1.0, -0.5, 0.5, 1.0, 2.0],
            lambda k: make_pension_indexation_reform(k / 100.0),
        ),
        "travail_assurance_chomage": (
            "are",
            [-15.0, -10.0, -5.0, 5.0, 10.0],
            lambda k: make_are_delta_reform(k / 100.0),
        ),
    }
    levers_out: dict[str, dict[str, Any]] = {}
    for lid, (fam, knots, mk) in lever_specs.items():
        knot_entries = []
        for k in knots:
            ev = evaluate_behavioral_reform(
                pop_model=pop_model,
                base_run=base_run,
                reform=mk(k),
                lever_family=fam,
                emtr_base=emtr_base,
                compute_reform_emtr=(fam in ("ir", "csg")),
                ptr_base=ptr_base,
            )
            knot_entries.append(_pack_eval(ev, extra={"param": k}))
        levers_out[lid] = {
            "lever_family": fam,
            "knots": knot_entries,
        }

    # LVT Shift scenarios
    lvt_out: dict[str, Any] = {}
    for sc in ("S1", "S2", "S2_IFI", "S3", "S3_IFI"):
        ev = evaluate_behavioral_reform(
            pop_model=pop_model,
            base_run=base_run,
            reform=make_lvt_shift_reform(sc),
            lever_family="lvt",
            emtr_base=emtr_base,
            compute_reform_emtr=False,
            ptr_base=ptr_base,
        )
        lvt_out[sc] = _pack_eval(ev)

    # Diagnostic tail capital/wealth reforms (illustrating Top 0.1%/0.01%/0.001% & situs rules)
    diag_specs = {
        "pfu_plus_5pp": ("pfu", make_pfu_delta_reform(0.05), 0.0),
        "cehr_plus_2pp": ("cehr", make_cehr_delta_reform(0.02), 0.0),
        "ifi_x2": ("ifi", make_ifi_delta_reform(2.0), 0.0),
        "broad_wealth_1pct": ("broad_wealth", make_broad_wealth_tax_reform(0.01), 0.01),
        "broad_wealth_2pct": ("broad_wealth", make_broad_wealth_tax_reform(0.02), 0.02),
    }
    diag_out = {
        dk: _pack_eval(
            evaluate_behavioral_reform(
                pop_model=pop_model,
                base_run=base_run,
                reform=rcls,
                lever_family=fam,
                emtr_base=emtr_base,
                compute_reform_emtr=False,
                extra_wealth_rate_pp=w_pp,
                ptr_base=ptr_base,
            )
        )
        for dk, (fam, rcls, w_pp) in diag_specs.items()
    }

    # Exact joint evaluations of all 6 neutral presets in budget_fr_sim_test/app/src/pages/budget/presets.js
    preset_defs = {
        "reference": ("ir", None, []),
        "previsions_gouv": ("ir", None, ["macro:gouv_resf_2027"]),
        "equilibre": (
            "csg",
            (
                make_tva_delta_reform(delta_normal=0.02),
                make_csg_all_bases_delta_reform(0.005),
                make_pension_indexation_reform(-0.01),
            ),
            ["dep_affaires_eco", "ondam", "age_legal"],
        ),
        "depenses": (
            "pensions",
            (
                make_pension_indexation_reform(-0.015),
                make_are_delta_reform(-0.10),
            ),
            [
                "dep_affaires_eco",
                "dep_enseignement",
                "dep_ordre_securite",
                "ondam",
                "age_legal",
            ],
        ),
        "recettes": (
            "ir",
            (
                make_tva_delta_reform(delta_normal=0.02),
                make_csg_all_bases_delta_reform(0.01),
                make_ir_proportional_reform(1.10),
            ),
            ["is"],
        ),
        "tva_sociale": (
            "tva",
            make_tva_delta_reform(0.01, 0.01, 0.01, 0.01),
            ["cotis_patronales"],
        ),
    }
    presets_out: dict[str, Any] = {}
    for pid, (fam, ref_cls, macro_only) in preset_defs.items():
        if ref_cls is None:
            zero_dec = [
                {
                    "id": f"D{d + 1}",
                    "eur_yr": 0.0,
                    "eur_mo": 0.0,
                    "pct_ndv": 0.0,
                    "households": round(base_run.deciles[d]["households"], 0),
                    "total_meur": 0.0,
                }
                for d in range(10)
            ]
            zero_tail = [
                {
                    "id": t["id"],
                    "eur_yr": 0.0,
                    "eur_mo": 0.0,
                    "pct_ndv": 0.0,
                    "households": round(t["households"], 0),
                    "total_meur": 0.0,
                }
                for t in base_run.pareto_tail
            ]
            presets_out[pid] = {
                "lever_family": fam,
                "macro_only_levers": macro_only,
                "r_stat_meur": 0.0,
                "m_effective": {"low": 0.4, "central": 0.4, "high": 0.4},
                "theta_real_micro": {"low": 0.0, "central": 0.0, "high": 0.0},
                "theta_eti_micro": {"low": 0.0, "central": 0.0, "high": 0.0},
                "theta_participation_micro": {"low": 0.0, "central": 0.0, "high": 0.0},
                "participation_change_workers": {
                    "low": 0.0,
                    "central": 0.0,
                    "high": 0.0,
                },
                "participation_delta_revenue_meur": {
                    "low": 0.0,
                    "central": 0.0,
                    "high": 0.0,
                },
                "theta_emigration": {"low": 0.0, "central": 0.0, "high": 0.0},
                "theta_total_with_emigration": {
                    "low": 0.0,
                    "central": 0.0,
                    "high": 0.0,
                },
                "r_beh_meur": {"low": 0.0, "central": 0.0, "high": 0.0},
                "emigration_exits_foyers": {"low": 0.0, "central": 0.0, "high": 0.0},
                "deciles": zero_dec,
                "pareto_tail": zero_tail,
                "inequality_delta": {
                    "gini_delta": 0.0,
                    "poverty_pp_delta": 0.0,
                    "d9_d1_delta": 0.0,
                },
            }
        else:
            ev = evaluate_behavioral_reform(
                pop_model=pop_model,
                base_run=base_run,
                reform=ref_cls,
                lever_family=fam,
                emtr_base=emtr_base,
                compute_reform_emtr=(fam in ("ir", "csg")),
                ptr_base=ptr_base,
            )
            presets_out[pid] = _pack_eval(ev, extra={"macro_only_levers": macro_only})

    # Clean behavioral summary lookup (1 canonical moderate hike knot per lever)
    canonical_idx = {
        "ir": 3,  # +10%
        "csg": 2,  # +1.0 pp
        "tva_normal": 2,  # +2.0 pp
        "tva_tous_taux": 1,  # +1.0 pp
        "indexation_pensions": 2,  # -1.0%
        "travail_assurance_chomage": 1,  # -10%
    }
    behavioral_summary = {}
    for lid, k_idx in canonical_idx.items():
        knot = levers_out[lid]["knots"][k_idx]
        behavioral_summary[lid] = {
            "reference_param": knot["param"],
            "m_effective": knot["m_effective"],
            "theta_real_micro": knot["theta_real_micro"],
            "theta_eti_micro": knot["theta_eti_micro"],
            "theta_participation_micro": knot["theta_participation_micro"],
            "theta_emigration": knot["theta_emigration"],
            "theta_total_with_emigration": knot["theta_total_with_emigration"],
        }

    snapshot = {
        "schema_version": "1.0.0",
        "as_of": as_of,
        "year": year,
        "unmodeled_clawback_programs": [],
        "calibration_audit": audit_det,
        "baseline": {
            "aggregates_meur": {
                k: round(v, 2) for k, v in base_run.aggregates_meur.items()
            },
            "counts": {k: round(v, 1) for k, v in base_run.counts.items()},
            "inequality": {k: round(v, 5) for k, v in base_run.inequality.items()},
            "deciles": [
                {k: (round(v, 2) if isinstance(v, float) else v) for k, v in d.items()}
                for d in base_run.deciles
            ],
            "pareto_tail": [
                {k: (round(v, 2) if isinstance(v, float) else v) for k, v in t.items()}
                for t in base_run.pareto_tail
            ],
            "wedges_meur": base_run.wedges_meur,
            "students_living_alone": _students_note(pop_model, base_run),
        },
        "behavioral_summary": behavioral_summary,
        "levers": levers_out,
        "lvt_scenarios": lvt_out,
        "diagnostic_tail_reforms": diag_out,
        "presets_exact": presets_out,
        "cas_types": _evaluate_cas_types(year),
    }
    return _round_obj(snapshot)


def write_snapshot(
    output_path: Path, *, year: int = 2025, as_of: str = "2026-12-03"
) -> Path:
    """Export deterministic snapshot JSON with sorted keys and LF newlines."""
    payload = build_snapshot_dict(year=year, as_of=as_of)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    with output_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(raw)
    return output_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export deterministic Day 2b microsim snapshot"
    )
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--as-of", type=str, default="2026-12-03")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    out = write_snapshot(args.output, year=args.year, as_of=args.as_of)
    print(f"Wrote {out} ({out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
