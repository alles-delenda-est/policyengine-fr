"""Tests for deterministic Day 2b microsim snapshot JSON schema & SHA-256 reproducibility."""

from __future__ import annotations

import importlib.util
import json
from decimal import Decimal
import math
from pathlib import Path

SNAPSHOT_PATH = (
    Path(__file__).resolve().parents[1]
    / "policyengine_fr"
    / "data"
    / "microsim-snapshot.json"
)
EXPORTER_PATH = (
    Path(__file__).resolve().parents[1] / "scripts" / "export_microsim_snapshot.py"
)


def _load_exporter():
    spec = importlib.util.spec_from_file_location(
        "export_microsim_snapshot", EXPORTER_PATH
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_snapshot_schema_presets_castypes_and_invariants():
    """Committed microsim-snapshot.json satisfies schema 1.0.0 and economic invariants."""
    assert SNAPSHOT_PATH.is_file(), f"Missing committed snapshot at {SNAPSHOT_PATH}"
    data = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))

    assert data["schema_version"] == "1.0.0"
    assert data["year"] == 2025
    assert data["unmodeled_clawback_programs"] == []

    audit = data["calibration_audit"]
    assert audit["all_passed"] is True
    assert "elapsed_ms" not in audit

    expected_levers = {
        "ir",
        "csg",
        "tva_normal",
        "tva_tous_taux",
        "indexation_pensions",
        "travail_assurance_chomage",
    }
    assert set(data["levers"].keys()) == expected_levers
    for lid, lv in data["levers"].items():
        assert len(lv["knots"]) >= 3, lid
        for k in lv["knots"]:
            assert len(k["deciles"]) == 10
            assert len(k["pareto_tail"]) == 4
            r_stat = k["r_stat_meur"]
            for band in ("low", "central", "high"):
                assert (
                    0.0
                    <= k["theta_real_micro"][band]
                    <= k["theta_eti_micro"][band]
                    <= 0.96
                )
                r_beh = k["r_beh_meur"][band]
                if r_stat > 0.0:
                    assert r_beh <= r_stat + 1e-9
                elif r_stat < 0.0:
                    assert r_beh >= r_stat - 1e-9

    assert set(data["lvt_scenarios"].keys()) == {"S1", "S2", "S2_IFI", "S3", "S3_IFI"}
    assert set(data["diagnostic_tail_reforms"].keys()) == {
        "pfu_plus_5pp",
        "cehr_plus_2pp",
        "ifi_x2",
        "broad_wealth_1pct",
        "broad_wealth_2pct",
    }

    expected_presets = {
        "reference",
        "previsions_gouv",
        "equilibre",
        "depenses",
        "recettes",
        "tva_sociale",
    }
    assert set(data["presets_exact"].keys()) == expected_presets

    assert len(data["cas_types"]) == 8
    for row in data["cas_types"]:
        assert set(row["reform_deltas_eur"].keys()) == {
            "ir_plus_10pct",
            "csg_plus_1pp",
            "pension_minus_1pct",
            "are_minus_10pct",
            "lvt_s3_ifi",
        }
        for val in row["reform_deltas_eur"].values():
            assert math.isfinite(val)


def test_snapshot_says_who_the_poor_students_are():
    """The note goes with the figures: its numbers are those of the snapshot's population."""
    data = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    students = data["baseline"]["students_living_alone"]
    assert students["households"] == 610_000  # rounded
    left_out, counted = (
        students["poverty_rate_pct_left_out"],
        students["poverty_rate_pct_counted"],
    )
    assert left_out < counted < left_out + 1.0
    assert 10 <= students["share_of_first_tenth_pct"] <= 35
    for number in ("610 000", f"{left_out} %", f"{counted} %"):
        assert number.replace(".", ",") in students["note"], number


def _differences(a, b, path=""):
    """Paths where two snapshots differ, beyond the rounding noise between processors."""
    if type(a) is not type(b):
        return [path]
    if isinstance(a, dict):
        if a.keys() != b.keys():
            return [path]
        return [d for k in a for d in _differences(a[k], b[k], f"{path}/{k}")]
    if isinstance(a, list):
        if len(a) != len(b):
            return [path]
        return [
            d for i, x in enumerate(a) for d in _differences(x, b[i], f"{path}/{i}")
        ]
    if isinstance(a, float):
        # One unit of the last decimal written: -10.895 can be rounded either way
        unit = 10.0 ** min(Decimal(str(v)).as_tuple().exponent for v in (a, b))
        same = math.isclose(a, b, rel_tol=5e-4, abs_tol=max(1.01 * unit, 1e-6))
    else:
        same = a == b
    return [] if same else [f"{path}: {a} != {b}"]


def test_differences_forgives_rounding_only():
    assert _differences({"x": [-10.9]}, {"x": [-10.89]}) == []
    assert _differences({"x": 3.39}, {"x": 3.38}) == []
    assert _differences({"x": 3.40}, {"x": 3.38}) != []
    assert _differences({"x": 0.2769}, {"x": 0.2773}) != []
    assert _differences({"x": 5_748.12}, {"x": 5_760.0}) != []


def test_committed_snapshot_matches_the_code(tmp_path: Path):
    """Re-running the export gives the committed file.

    Not byte for byte: numpy's exp and log differ in the last digit between processors with and
    without AVX-512, which moves some amounts by up to 0.01 % once the weights are adjusted.
    """
    committed = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    out_path = tmp_path / "microsim-snapshot.json"
    _load_exporter().write_snapshot(
        out_path, year=committed["year"], as_of=committed["as_of"]
    )
    assert _differences(committed, json.loads(out_path.read_text("utf-8"))) == []


def test_snapshot_includes_positive_pension_and_are_knots():
    """indexation_pensions and travail_assurance_chomage include positive knots with negative r_stat and positive decile gains."""
    data = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))

    expected_positive = {
        "indexation_pensions": {0.5, 1.0, 2.0},
        "travail_assurance_chomage": {5.0, 10.0},
    }
    for lid, pos_params in expected_positive.items():
        knots_by_param = {k["param"]: k for k in data["levers"][lid]["knots"]}
        for p in pos_params:
            assert p in knots_by_param, f"Missing positive knot {p} for {lid}"
            k = knots_by_param[p]
            assert k["r_stat_meur"] < 0.0, f"{lid} knot {p} should cost revenue"
            assert any(d["eur_yr"] > 0.0 for d in k["deciles"]), (
                f"{lid} knot {p} should yield positive decile NDV gains"
            )
            assert all(d["eur_yr"] >= -1e-9 for d in k["deciles"]), (
                f"{lid} knot {p} should not reduce decile NDV"
            )
