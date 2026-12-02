"""CLI for synthetic France population audit, latency benchmarking, and reform evaluation."""

from __future__ import annotations

import argparse
import json
import statistics
import sys

from policyengine_fr.reforms import (
    make_are_delta_reform,
    make_csg_all_bases_delta_reform,
    make_d_p6_targeted_pension_underindexation_reform,
    make_ir_proportional_reform,
    make_lvt_shift_reform,
    make_tva_delta_reform,
)

from .runner import SyntheticFrancePopulation, audit_calibration


def _resolve_reform(spec: str | None):
    if not spec or spec == "baseline":
        return None
    mapping = {
        "lvt_s1": lambda: make_lvt_shift_reform("S1"),
        "lvt_s3": lambda: make_lvt_shift_reform("S3_IFI"),
        "d_p6": lambda: make_d_p6_targeted_pension_underindexation_reform(0.02),
        "csg_plus_1pp": lambda: make_csg_all_bases_delta_reform(0.01),
        "ir_plus_10pct": lambda: make_ir_proportional_reform(1.10),
        "tva_plus_1pp": lambda: make_tva_delta_reform(delta_normal=0.01),
        "are_minus_10pct": lambda: make_are_delta_reform(-0.10),
    }
    if spec not in mapping:
        raise ValueError(
            f"Unknown reform preset '{spec}'. Choices: {', '.join(mapping)}"
        )
    return mapping[spec]()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="policyengine-fr-pop")
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser(
        "audit", help="Run macro calibration & distributional audit"
    )
    p_audit.add_argument("--year", type=int, default=2025)
    p_audit.add_argument("--strict", action="store_true")

    p_bench = sub.add_parser(
        "benchmark", help="Benchmark warm vectorized reform latency"
    )
    p_bench.add_argument("--year", type=int, default=2025)
    p_bench.add_argument("--runs", type=int, default=5)

    p_sim = sub.add_parser(
        "simulate", help="Evaluate baseline or named reform on France population"
    )
    p_sim.add_argument("--year", type=int, default=2025)
    p_sim.add_argument("--reform", type=str, default="baseline")

    args = parser.parse_args(argv)

    if args.command == "audit":
        rep = audit_calibration(year=args.year)
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0 if (not args.strict or rep["all_passed"]) else 1

    if args.command == "benchmark":
        pop = SyntheticFrancePopulation(year=args.year)
        ref = make_csg_all_bases_delta_reform(0.01)
        # 1 warm-up pass then measure runs
        _ = pop.evaluate(ref)
        timings = [pop.evaluate(ref).elapsed_ms for _ in range(args.runs)]
        out = {
            "year": args.year,
            "n_households": pop.pop.n_households,
            "n_individus": pop.pop.n_individus,
            "runs_ms": [round(t, 2) for t in timings],
            "median_ms": round(statistics.median(timings), 2),
        }
        print(json.dumps(out, indent=2))
        return 0

    if args.command == "simulate":
        pop = SyntheticFrancePopulation(year=args.year)
        base = pop.evaluate(None)
        ref_cls = _resolve_reform(args.reform)
        run = pop.evaluate(ref_cls) if ref_cls is not None else base
        deltas = {
            k: round(run.aggregates_meur[k] - base.aggregates_meur[k], 2)
            for k in base.aggregates_meur
        }
        print(
            json.dumps(
                {
                    "year": args.year,
                    "reform": run.reform_name,
                    "elapsed_ms": round(run.elapsed_ms, 2),
                    "inequality": run.inequality,
                    "aggregates_meur": {
                        k: round(v, 2) for k, v in run.aggregates_meur.items()
                    },
                    "deltas_meur": deltas,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
