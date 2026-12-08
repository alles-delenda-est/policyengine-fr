"""Tests for `policyengine_fr.studio` microsimulation API & HTTP server."""

from __future__ import annotations

import io
import json
import threading
import urllib.error
import urllib.request

import pytest

from policyengine_fr.studio import (
    MAX_REQUEST_BYTES,
    application,
    create_server,
    get_metadata,
    simulate_household,
)


def test_studio_metadata_exposes_policies_variables_and_lvt():
    meta = get_metadata()
    assert meta["years"] == ["2024", "2025"]
    for section in ("modelled", "not_modelled", "simplifications"):
        assert all(isinstance(item, str) for item in meta["policies"][section])
    assert len(meta["policies"]["simplifications"]) == 20
    assert "revenu_disponible" in meta["variables"]
    assert "droits_mutation_annualises" in meta["variables"]
    assert "apl" in meta["variables"]
    assert "prime_activite" in meta["variables"]
    assert len(meta["lvt"]["variants"]) == 5


def test_studio_simulate_smic_worker_and_curve():
    res = simulate_household(
        {
            "year": "2024",
            "household": {
                "couple": False,
                "adults": [{"age": 30, "salaire_brut": 21_203, "cadre": False}],
                "children": [],
            },
        }
    )
    assert res["reform_active"] is False
    base = res["baseline"]
    assert base["reduction_generale"] == pytest.approx(6_772.24, abs=1.0)
    assert base["prime_activite"] > 1_800.0
    assert base["revenu_disponible"] > base["salaire_net"]
    assert len(res["curve"]["points"]) == 61
    assert res["curve"]["points"][0]["rsa"] == pytest.approx(6_639.28, abs=1.0)


def test_studio_combined_lvt_and_dp6_reform_over_http():
    server = create_server("127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/api/health", timeout=5
        ) as resp:
            assert json.loads(resp.read())["status"] == "ok"

        payload = {
            "year": "2025",
            "household": {
                "couple": False,
                "adults": [{"age": 68, "pension_retraite": 48_000}],
                "children": [],
                "patrimoine": {
                    "taxe_fonciere_locale": 2_000,
                    "valeur_terrain_imposable": 100_000,
                },
            },
            "reforms": {
                "lvt_scenario": "S1",
                "ir_freeze_2024": True,
                "dp6_underindex_pct": 2.0,
                "dp6_threshold_annual": 24_000,
            },
            "include_curve": False,
        }
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/simulate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            out = json.loads(resp.read())

        assert out["reform_active"] is True
        assert out["baseline"]["taxe_fonciere"] == pytest.approx(2_060.0)
        assert out["reform"]["taxe_fonciere"] == 0.0
        assert out["reform"]["taxe_valeur_sol"] == pytest.approx(1_100.0)
        assert out["dp6_clawback_share"] is not None

        # Invalid JSON returns sanitized 400 error without internal exception leak
        bad_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/simulate",
            data=b"{not-valid-json",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_bad:
            urllib.request.urlopen(bad_req, timeout=5)
        assert exc_bad.value.code == 400
        assert json.loads(exc_bad.value.read())["error"] == "Invalid simulation request"

        # Oversized body (> 64 KiB) is rejected with 413
        big_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/simulate",
            data=b"{" + b" " * 70_000 + b"}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc_big:
            urllib.request.urlopen(big_req, timeout=5)
        assert exc_big.value.code == 413
    finally:
        server.shutdown()
        server.server_close()


def _call_wsgi(
    method: str,
    path: str,
    body: bytes = b"",
    headers: dict[str, str] | None = None,
    include_content_length: bool = True,
) -> tuple[str, dict[str, str], bytes]:
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "wsgi.input": io.BytesIO(body),
    }
    if include_content_length and body:
        environ["CONTENT_LENGTH"] = str(len(body))
    for k, v in (headers or {}).items():
        lk = k.lower()
        if lk == "origin":
            environ["HTTP_ORIGIN"] = v
        elif lk == "host":
            environ["HTTP_HOST"] = v
        elif lk == "content-length":
            environ["CONTENT_LENGTH"] = v

    captured: dict[str, object] = {}

    def start_response(status_str: str, resp_headers: list[tuple[str, str]]) -> None:
        captured["status"] = status_str
        captured["headers"] = {k.lower(): v for k, v in resp_headers}

    chunks = application(environ, start_response)
    return str(captured["status"]), dict(captured["headers"]), b"".join(chunks)


def test_studio_wsgi_application_endpoints_and_headers():
    status, hdrs, body = _call_wsgi("GET", "/api/health")
    assert status.startswith("200")
    assert json.loads(body)["status"] == "ok"
    assert hdrs["x-content-type-options"] == "nosniff"
    assert hdrs["x-frame-options"] == "DENY"

    h_status, h_hdrs, h_body = _call_wsgi("HEAD", "/api/health")
    assert h_status.startswith("200")
    assert h_body == b""
    assert int(h_hdrs["content-length"]) == len(body)

    nf_status, _, _ = _call_wsgi("GET", "/api/unknown")
    assert nf_status.startswith("404")

    sim_payload = json.dumps(
        {
            "year": "2024",
            "household": {
                "couple": False,
                "adults": [{"age": 32, "salaire_brut": 30_000}],
            },
            "include_curve": False,
        }
    ).encode("utf-8")
    ok_status, ok_hdrs, ok_body = _call_wsgi("POST", "/api/simulate", body=sim_payload)
    assert ok_status.startswith("200")
    assert ok_hdrs["x-content-type-options"] == "nosniff"
    assert "revenu_disponible" in json.loads(ok_body)["baseline"]

    big_status, _, _ = _call_wsgi(
        "POST",
        "/api/simulate",
        body=b"{" + b" " * (MAX_REQUEST_BYTES + 10) + b"}",
        include_content_length=False,
    )
    assert big_status.startswith("413")


def test_studio_static_ui_dist_and_cache_headers(tmp_path, monkeypatch):
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text(
        "<!doctype html><div id='root'></div>", encoding="utf-8"
    )
    (assets_dir / "app-abc123.js").write_text("console.log('ok');", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("TOP_SECRET", encoding="utf-8")

    monkeypatch.setenv("STUDIO_UI_DIST", str(dist_dir))

    status_root, hdrs_root, body_root = _call_wsgi("GET", "/")
    assert status_root.startswith("200")
    assert hdrs_root["cache-control"] == "no-cache"
    assert b"<div id='root'></div>" in body_root

    status_js, hdrs_js, body_js = _call_wsgi("GET", "/assets/app-abc123.js")
    assert status_js.startswith("200")
    assert hdrs_js["cache-control"] == "public, max-age=31536000, immutable"
    assert b"console.log('ok');" in body_js

    status_spa, _, body_spa = _call_wsgi("GET", "/share/demo")
    assert status_spa.startswith("200")
    assert b"<div id='root'></div>" in body_spa

    status_trav, _, body_trav = _call_wsgi("GET", "/../secret.txt")
    assert status_trav.startswith("200")
    assert b"TOP_SECRET" not in body_trav
    assert b"<div id='root'></div>" in body_trav


def test_studio_cors_same_origin_and_allowed_origins(monkeypatch):
    monkeypatch.delenv("STUDIO_ALLOWED_ORIGINS", raising=False)

    _, hdrs_local, _ = _call_wsgi(
        "OPTIONS", "/api/simulate", headers={"Origin": "http://localhost:5173"}
    )
    assert hdrs_local.get("access-control-allow-origin") == "http://localhost:5173"

    _, hdrs_same, _ = _call_wsgi(
        "OPTIONS",
        "/api/simulate",
        headers={
            "Origin": "https://demo-tunnel.trycloudflare.com",
            "Host": "demo-tunnel.trycloudflare.com",
        },
    )
    assert (
        hdrs_same.get("access-control-allow-origin")
        == "https://demo-tunnel.trycloudflare.com"
    )

    _, hdrs_other, _ = _call_wsgi(
        "OPTIONS",
        "/api/simulate",
        headers={"Origin": "https://evil.example", "Host": "studio.example"},
    )
    assert "access-control-allow-origin" not in hdrs_other

    monkeypatch.setenv("STUDIO_ALLOWED_ORIGINS", "https://trusted.example")
    _, hdrs_cfg, _ = _call_wsgi(
        "OPTIONS",
        "/api/simulate",
        headers={"Origin": "https://trusted.example", "Host": "studio.example"},
    )
    assert hdrs_cfg.get("access-control-allow-origin") == "https://trusted.example"


def test_studio_concurrent_simulations_thread_safe():
    """Concurrent Studio requests must not trip policyengine-core randomness_guard races."""
    from concurrent.futures import ThreadPoolExecutor
    import math

    payloads = [
        {
            "year": "2025",
            "include_curve": True,
            "household": {
                "couple": True,
                "adults": [
                    {"age": 69, "pension_retraite": 32_000},
                    {"age": 67, "pension_retraite": 16_000},
                ],
                "children": [],
            },
            "reforms": {"dp6_underindex_pct": 2.0, "dp6_threshold_annual": 24_000},
        },
        {
            "year": "2025",
            "include_curve": True,
            "household": {
                "couple": False,
                "adults": [{"age": 32, "salaire_brut": 28_000}],
                "children": [],
            },
            "reforms": {"ir_freeze_2024": True},
        },
    ] * 6

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(simulate_household, payloads))

    assert len(results) == 12
    for res in results:
        assert math.isfinite(res["baseline"]["revenu_disponible"])
        assert res["reform_active"] is True
        assert math.isfinite(res["reform"]["revenu_disponible"])


def test_studio_combined_reforms_preserve_all_parameter_levers():
    """Combining parameter-modifying reforms in Studio must chain rather than overwrite."""
    import math

    household = {
        "couple": True,
        "parent_isole": False,
        "adults": [
            {
                "age": 45,
                "salaire_brut": 55_000,
                "pension_retraite": 0,
                "cadre": True,
                "effectif_entreprise": 50,
            },
            {
                "age": 68,
                "salaire_brut": 0,
                "pension_retraite": 35_000,
                "cadre": False,
                "effectif_entreprise": 10,
            },
        ],
        "children": [],
        "patrimoine": {
            "valeur_terrain_imposable": 200_000,
            "taxe_fonciere_locale": 1_800,
            "revenus_fonciers_bruts": 12_000,
        },
    }

    def run(reforms):
        return simulate_household(
            {
                "year": "2025",
                "include_curve": False,
                "household": household,
                "reforms": reforms,
            }
        )

    res_ir_only = run({"ir_rate_change_pct": -12})
    res_freeze_only = run({"ir_freeze_2024": True})
    res_freeze_and_ir = run({"ir_freeze_2024": True, "ir_rate_change_pct": -12})

    ir_ir_only = res_ir_only["reform"]["impot_revenu"]
    ir_freeze_only = res_freeze_only["reform"]["impot_revenu"]
    ir_freeze_and_ir = res_freeze_and_ir["reform"]["impot_revenu"]
    assert ir_ir_only < ir_freeze_and_ir < ir_freeze_only

    res_csg_only = run({"csg_delta_pts": 1.0})
    res_ir_and_csg = run({"ir_rate_change_pct": -12, "csg_delta_pts": 1.0})
    assert (
        res_ir_and_csg["reform"]["impot_revenu"]
        < res_csg_only["reform"]["impot_revenu"]
    )
    assert res_ir_and_csg["reform"]["csg"] > res_ir_only["reform"]["csg"]

    res_lvt_only = run({"lvt_scenario": "S1"})
    res_lvt_and_plf = run(
        {
            "lvt_scenario": "S1",
            "ir_rate_change_pct": -12,
            "ir_freeze_2024": True,
            "csg_delta_pts": 1.0,
        }
    )
    assert (
        res_lvt_and_plf["reform"]["impot_revenu"]
        != res_lvt_only["reform"]["impot_revenu"]
    )
    assert res_lvt_and_plf["reform"]["csg"] != res_lvt_only["reform"]["csg"]

    res_s3_only = run({"lvt_scenario": "S3_IFI"})
    res_all_five = run(
        {
            "lvt_scenario": "S3_IFI",
            "ir_freeze_2024": True,
            "ir_rate_change_pct": -12,
            "csg_delta_pts": 1.0,
            "dp6_underindex_pct": 2.0,
            "dp6_threshold_annual": 24_000,
        }
    )
    assert math.isfinite(res_all_five["reform"]["revenu_disponible"])
    assert (
        res_all_five["reform"]["impot_revenu"] != res_s3_only["reform"]["impot_revenu"]
    )
    assert res_all_five["reform"]["csg"] != res_s3_only["reform"]["csg"]
    assert (
        res_all_five["reform"]["pension_retraite_effective"]
        < res_s3_only["reform"]["pension_retraite_effective"]
    )

    # Pristine base system remains completely unpolluted after chained reforms
    res_base_after = run({})
    assert res_base_after["reform_active"] is False
    assert (
        res_base_after["baseline"]["impot_revenu"]
        == res_ir_only["baseline"]["impot_revenu"]
    )
    assert (
        res_base_after["baseline"]["revenu_disponible"]
        == res_ir_only["baseline"]["revenu_disponible"]
    )


def _single_renter(loyer=None, zone=None, salaire=12_000):
    household = {
        "couple": False,
        "adults": [{"age": 30, "salaire_brut": salaire}],
        "children": [],
    }
    if loyer is not None or zone is not None:
        household["logement"] = {"loyer_mensuel": loyer, "zone_apl": zone}
    return {"year": "2025", "household": household, "reforms": {}}


def test_studio_rent_input_drives_apl_and_disposable_income():
    owner = simulate_household(_single_renter())
    renter = simulate_household(_single_renter(loyer=500, zone=2))
    assert owner["baseline"]["apl"] == 0
    assert renter["baseline"]["apl"] > 0
    # APL flows into disposable income (same household otherwise).
    assert renter["baseline"]["revenu_disponible"] == pytest.approx(
        owner["baseline"]["revenu_disponible"] + renter["baseline"]["apl"], abs=1.0
    )
    # Zone 1 (Paris) has higher rent ceilings than zone 3 for the same rent.
    z1 = simulate_household(_single_renter(loyer=700, zone=1))
    z3 = simulate_household(_single_renter(loyer=700, zone=3))
    assert z1["baseline"]["apl"] > z3["baseline"]["apl"]


def test_studio_rent_input_is_validated():
    bad_zone = simulate_household(_single_renter(loyer=500, zone=9))
    zone2 = simulate_household(_single_renter(loyer=500, zone=2))
    assert bad_zone["baseline"]["apl"] == zone2["baseline"]["apl"]  # falls back to 2
    inf_zone = simulate_household(_single_renter(loyer=500, zone=float("inf")))
    assert inf_zone["baseline"]["apl"] == zone2["baseline"]["apl"]
    for junk in (-500, "abc", float("nan"), 1e12):
        res = simulate_household(_single_renter(loyer=junk, zone=2))
        assert res["baseline"]["apl"] >= 0


def _post_wsgi(body: bytes):
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": "/api/simulate",
        "wsgi.input": io.BytesIO(body),
        "CONTENT_LENGTH": str(len(body)),
    }
    captured = {}

    def start_response(status, headers):
        captured["status"] = int(status.split(" ", 1)[0])

    out = b"".join(application(environ, start_response))
    return captured["status"], json.loads(out)


def test_studio_malformed_requests_stay_400():
    deep = b"[" * 20_000 + b"]" * 20_000  # ~40 KB, exhausts the JSON parser
    nested = b'{"household": ' + deep + b"}"
    for body in (b"{not json", b"[1, 2]", b'{"household": [1, 2]}', deep, nested):
        status, data = _post_wsgi(body)
        assert status == 400
        assert data == {"error": "Invalid simulation request"}


def test_studio_unexpected_errors_are_500_and_logged(monkeypatch, caplog):
    import policyengine_fr.studio as studio_mod

    def boom(_payload):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(studio_mod, "simulate_household", boom)
    with caplog.at_level("ERROR", logger="policyengine_fr.studio"):
        status, data = _post_wsgi(b"{}")
    assert status == 500
    assert data["error"] == "Internal error"
    assert len(data["error_id"]) == 12
    assert "secret" not in json.dumps(data)  # nothing internal leaks to the client
    assert data["error_id"] in caplog.text
    assert "RuntimeError: secret internal detail" in caplog.text  # traceback logged


def test_studio_internal_type_errors_are_500_not_silent_400(monkeypatch, caplog):
    """A KeyError/TypeError raised while *simulating* is a server bug."""
    import policyengine_fr.studio as studio_mod

    for exc in (KeyError("revenu_disponible"), TypeError("bad operand")):

        def boom(*_args, _exc=exc, **_kwargs):
            raise _exc

        monkeypatch.setattr(studio_mod, "_extract_metrics", boom)
        caplog.clear()
        with caplog.at_level("ERROR", logger="policyengine_fr.studio"):
            status, data = _post_wsgi(b"{}")
        assert status == 500, exc
        assert data["error_id"] in caplog.text


def test_studio_dmto_annualises_in_baseline_and_neutralized_in_lvt_s1():
    out = simulate_household(
        {
            "year": "2025",
            "include_curve": False,
            "household": {
                "couple": False,
                "adults": [{"age": 45, "salaire_brut": 50_000}],
                "children": [],
                "patrimoine": {
                    "patrimoine_immobilier_residence_principale": 300_000,
                    "taxe_fonciere_locale": 1_500,
                    "valeur_terrain_imposable": 120_000,
                },
            },
            "reforms": {"lvt_scenario": "S1"},
        }
    )
    base = out["baseline"]
    ref = out["reform"]
    assert base["droits_mutation_annualises"] == pytest.approx(540.02, abs=0.1)
    assert ref["droits_mutation_annualises"] == 0.0
    # Studio ledger accounting identity holds with annualised DMTO included
    assert base["revenu_disponible"] == pytest.approx(
        base["revenu_primaire_brut"]
        - base["prelevements_totaux"]
        + base["prestations_totales"],
        abs=0.05,
    )
    assert ref["revenu_disponible"] == pytest.approx(
        ref["revenu_primaire_brut"]
        - ref["prelevements_totaux"]
        + ref["prestations_totales"],
        abs=0.05,
    )
