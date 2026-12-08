"""Offline tests for scripts/check_lvt_yields.py (the LVTShift yields.json watch)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "check_lvt_yields", ROOT / "scripts" / "check_lvt_yields.py"
)
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)

PINNED = check.YIELDS_PATH.read_bytes()
SOURCE = json.loads(check.SOURCE_PATH.read_text(encoding="utf-8"))


def test_vendored_file_matches_its_provenance():
    assert check.lf_sha256(PINNED) == SOURCE["sha256"]


def test_identical_bytes_pass_even_with_crlf():
    same, message = check.compare(PINNED.replace(b"\n", b"\r\n"), SOURCE["sha256"])
    assert same, message


def test_changed_yields_are_flagged():
    data = json.loads(PINNED)
    data["variants"][0]["total_meur"] += 1
    same, message = check.compare(json.dumps(data).encode(), SOURCE["sha256"])
    assert not same
    assert "differs" in message


@pytest.mark.parametrize(
    "payload", [b"not json", b"[]", b'{"as_of": "2026-10-29"}', b"\xff\xfe"]
)
def test_malformed_upstream_is_flagged(payload):
    same, _ = check.compare(payload, SOURCE["sha256"])
    assert not same


@pytest.mark.parametrize("ref", ["main", "de85827497fff66108d84f775f1e58f8a729dc1d"])
def test_safe_refs_accepted(ref):
    assert check._safe(ref, check._REF_RE, "ref") == ref


@pytest.mark.parametrize(
    "ref", ["--upload-pack=x", "-x", "a..b", "/etc", "main; rm -rf", "a b", ""]
)
def test_unsafe_refs_rejected(ref):
    with pytest.raises(ValueError):
        check._safe(ref, check._REF_RE, "ref")


def test_main_rejects_bad_ref_without_fetching(capsys):
    assert check.main(["--upload-pack=evil"]) == 2
    assert "invalid ref" in capsys.readouterr().err


def test_main_identical_upstream_exits_0(monkeypatch):
    monkeypatch.setattr(check, "fetch_upstream", lambda *a: (PINNED, "a" * 40))
    assert check.main([]) == 0


def test_main_drift_exits_10(monkeypatch):
    monkeypatch.setattr(
        check, "fetch_upstream", lambda *a: (b'{"variants": []}', "b" * 40)
    )
    assert check.main(["main"]) == check.EXIT_DRIFT == 10


def test_variant_missing_read_keys_is_flagged():
    data = json.loads(PINNED)
    del data["variants"][0]["rate_pct"]
    same, message = check.compare(json.dumps(data).encode(), SOURCE["sha256"])
    assert not same
    assert "rate_pct" in message


def test_short_sha_rejected_without_fetching(monkeypatch, capsys):
    monkeypatch.setattr(check, "fetch_upstream", lambda *a: pytest.fail("no fetch"))
    assert check.main(["de85827"]) == 2
    assert "full 40-character SHA" in capsys.readouterr().err


def test_unexpected_crash_is_not_drift(monkeypatch):
    def crash(*a):
        raise RuntimeError("boom")

    monkeypatch.setattr(check, "fetch_upstream", crash)
    assert check.main([]) == 2


def test_null_commit_in_source_does_not_crash(monkeypatch, tmp_path):
    p = tmp_path / "src.json"
    p.write_text(json.dumps(dict(SOURCE, commit=None)), encoding="utf-8")
    monkeypatch.setattr(check, "SOURCE_PATH", p)
    monkeypatch.setattr(check, "fetch_upstream", lambda *a: (PINNED, "a" * 40))
    assert check.main([]) == 0


def test_main_fetch_failure_exits_2(monkeypatch):
    import subprocess

    def boom(*a):
        raise subprocess.CalledProcessError(128, ["git"], stderr=b"not found")

    monkeypatch.setattr(check, "fetch_upstream", boom)
    assert check.main(["some-branch"]) == 2


def test_main_local_provenance_mismatch_exits_3(monkeypatch, tmp_path):
    bad = tmp_path / "lvt_yields.json"
    bad.write_bytes(PINNED + b" ")
    monkeypatch.setattr(check, "YIELDS_PATH", bad)
    monkeypatch.setattr(
        check, "fetch_upstream", lambda *a: pytest.fail("must not fetch")
    )
    assert check.main([]) == 3
