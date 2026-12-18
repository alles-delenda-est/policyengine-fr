"""Tests for deterministic Day 2b microsim snapshot JSON schema & SHA-256 reproducibility."""

from __future__ import annotations

import hashlib
import importlib.util
import json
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


def test_snapshot_export_sha256_deterministic(tmp_path: Path):
    """Re-running export_microsim_snapshot.py produces byte-identical SHA-256 output."""
    committed_bytes = SNAPSHOT_PATH.read_bytes()
    committed_data = json.loads(committed_bytes.decode("utf-8"))

    mod = _load_exporter()
    out_path = tmp_path / "microsim-snapshot.json"
    mod.write_snapshot(
        out_path, year=committed_data["year"], as_of=committed_data["as_of"]
    )

    repro_bytes = out_path.read_bytes()
    sha_committed = hashlib.sha256(committed_bytes).hexdigest()
    sha_repro = hashlib.sha256(repro_bytes).hexdigest()
    assert sha_repro == sha_committed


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
