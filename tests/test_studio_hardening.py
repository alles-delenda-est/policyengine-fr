"""Abuse-resistance tests for the public Studio API (`policyengine_fr.studio`).

Covers the 2026-12-03 security review findings: bounded reform cache (memory
exhaustion), per-client rate limiting, bounded queueing on the simulation lock,
NUL-byte static paths, socket timeouts and browser security headers.
"""

from __future__ import annotations

import io
import json
import threading

import pytest
from limits import parse as parse_rate_limit

from policyengine_fr import studio

SMIC_PAYLOAD = json.dumps(
    {
        "year": "2024",
        "household": {"adults": [{"age": 35, "salaire_brut": 21_000}]},
        "reforms": {},
    }
).encode("utf-8")


def _wsgi(
    method: str,
    path: str,
    body: bytes = b"",
    environ_extra: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "wsgi.input": io.BytesIO(body),
        "REMOTE_ADDR": "192.0.2.1",
    }
    if body:
        environ["CONTENT_LENGTH"] = str(len(body))
    environ.update(environ_extra or {})
    captured: dict[str, object] = {}

    def start_response(status_str: str, headers: list[tuple[str, str]]) -> None:
        captured["status"] = int(status_str.split(" ", 1)[0])
        captured["headers"] = {k.lower(): v for k, v in headers}

    chunks = studio.application(environ, start_response)
    return (
        int(captured["status"]),
        dict(captured["headers"]),
        b"".join(chunks),
    )


@pytest.fixture
def tight_rate_limit(monkeypatch):
    """Isolated limiter allowing 2 simulate calls per client per minute."""
    monkeypatch.setattr(studio, "_RATE_LIMIT", parse_rate_limit("2/minute"))
    monkeypatch.setattr(studio, "_RATE_LIMITER", studio._new_rate_limiter())


def test_reform_cache_is_small_enough_for_a_512mb_host():
    # Each reformed CountryTaxBenefitSystem costs ~7 MB; 64 entries let ~60
    # unique requests push RSS past a 512 MB free-tier container.
    assert studio.get_reformed_system.cache_info().maxsize <= 8


def test_simulate_is_rate_limited_per_client(tight_rate_limit):
    client_a = {"REMOTE_ADDR": "203.0.113.7"}
    assert _wsgi("POST", "/api/simulate", SMIC_PAYLOAD, client_a)[0] == 200
    assert _wsgi("POST", "/api/simulate", SMIC_PAYLOAD, client_a)[0] == 200
    status, headers, body = _wsgi("POST", "/api/simulate", SMIC_PAYLOAD, client_a)
    assert status == 429
    assert int(headers["retry-after"]) >= 1
    assert "error" in json.loads(body)

    # Another client is unaffected; cheap endpoints are never limited.
    client_b = {"REMOTE_ADDR": "203.0.113.8"}
    assert _wsgi("POST", "/api/simulate", SMIC_PAYLOAD, client_b)[0] == 200
    assert _wsgi("GET", "/api/health", environ_extra=client_a)[0] == 200


def test_forwarded_headers_are_ignored_unless_configured(tight_rate_limit, monkeypatch):
    # Without opt-in, a spoofed header must not mint fresh rate-limit buckets.
    monkeypatch.setattr(studio, "_CLIENT_IP_HEADER", "")
    for i in range(2):
        env = {"REMOTE_ADDR": "198.51.100.1", "HTTP_TRUE_CLIENT_IP": f"10.0.0.{i}"}
        assert _wsgi("POST", "/api/simulate", SMIC_PAYLOAD, env)[0] == 200
    env = {"REMOTE_ADDR": "198.51.100.1", "HTTP_TRUE_CLIENT_IP": "10.0.0.99"}
    assert _wsgi("POST", "/api/simulate", SMIC_PAYLOAD, env)[0] == 429

    # With opt-in (deployer verified the proxy overwrites it), the header keys buckets.
    monkeypatch.setattr(studio, "_CLIENT_IP_HEADER", "true-client-ip")
    env = {"REMOTE_ADDR": "198.51.100.1", "HTTP_TRUE_CLIENT_IP": "10.0.0.200"}
    assert _wsgi("POST", "/api/simulate", SMIC_PAYLOAD, env)[0] == 200


def test_busy_simulation_lock_returns_503_instead_of_queueing(monkeypatch):
    monkeypatch.setattr(studio, "SIM_LOCK_TIMEOUT_S", 0.05)
    held = threading.Event()
    release = threading.Event()

    def hold_lock() -> None:
        with studio._SIM_LOCK:
            held.set()
            release.wait(5)

    holder = threading.Thread(target=hold_lock, daemon=True)
    holder.start()
    try:
        assert held.wait(5)
        env = {"REMOTE_ADDR": "203.0.113.50"}
        status, headers, body = _wsgi("POST", "/api/simulate", SMIC_PAYLOAD, env)
        assert status == 503
        assert int(headers["retry-after"]) >= 1
        assert "error" in json.loads(body)
    finally:
        release.set()
        holder.join(5)


def test_direct_simulate_household_still_works_without_contention():
    result = studio.simulate_household(json.loads(SMIC_PAYLOAD))
    assert result["baseline"]["revenu_disponible"] > 0


@pytest.mark.parametrize("path", ["/\x00", "/assets/\x00.js", "/a\x00b/../index.html"])
def test_nul_byte_static_paths_fall_back_to_index(path, tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<html>ok</html>", encoding="utf-8")
    monkeypatch.setattr(studio, "resolve_ui_dist_dir", lambda: tmp_path)
    status, _, body = _wsgi("GET", path)
    assert status == 200
    assert b"ok" in body


def test_security_headers_present_on_ui_and_api(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<html>ok</html>", encoding="utf-8")
    monkeypatch.setattr(studio, "resolve_ui_dist_dir", lambda: tmp_path)
    for path in ("/", "/api/health"):
        _, headers, _ = _wsgi("GET", path)
        csp = headers["content-security-policy"]
        assert "default-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp
        assert "object-src 'none'" in csp
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["x-frame-options"] == "DENY"


def test_stdlib_handler_times_out_slow_clients():
    assert studio.StudioRequestHandler.timeout is not None
    assert 0 < studio.StudioRequestHandler.timeout <= 30


def test_vercel_security_headers_match_python_policy():
    # The public UI is served by Vercel, so its CSP must not drift from ours.
    from pathlib import Path

    cfg = json.loads(
        (Path(studio.REPO_ROOT) / "ui" / "vercel.json").read_text(encoding="utf-8")
    )
    rule = next(h for h in cfg["headers"] if h["source"] == "/(.*)")
    hdrs = {h["key"].lower(): h["value"] for h in rule["headers"]}
    assert hdrs["content-security-policy"] == studio.CONTENT_SECURITY_POLICY
    assert hdrs["x-frame-options"] == "DENY"
    assert hdrs["x-content-type-options"] == "nosniff"
    assert "max-age=" in hdrs["strict-transport-security"]


def test_cors_exposes_retry_after_to_the_ui():
    env = {"HTTP_ORIGIN": "http://localhost:5173"}
    _, headers, _ = _wsgi("GET", "/api/health", environ_extra=env)
    assert headers["access-control-expose-headers"] == "Retry-After"


def test_forwarding_header_names_logged_once_without_values(monkeypatch, capsys):
    monkeypatch.setattr(studio, "_forwarding_headers_logged", threading.Event())
    env = {
        "REMOTE_ADDR": "203.0.113.90",
        "HTTP_X_FORWARDED_FOR": "198.51.100.23, 10.0.0.1",
        "HTTP_CF_CONNECTING_IP": "198.51.100.23",
    }
    _wsgi("POST", "/api/simulate", SMIC_PAYLOAD, env)
    _wsgi("POST", "/api/simulate", SMIC_PAYLOAD, env)
    err = capsys.readouterr().err
    assert err.count("[studio] forwarding headers seen") == 1
    assert "x-forwarded-for" in err and "cf-connecting-ip" in err
    assert "198.51.100.23" not in err  # names only: never log client IPs


def test_stdlib_server_returns_429_cleanly(tight_rate_limit):
    import urllib.error
    import urllib.request

    server = studio.create_server("127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{port}/api/simulate"
        statuses = []
        for _ in range(3):
            req = urllib.request.Request(url, data=SMIC_PAYLOAD, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    statuses.append(resp.status)
            except urllib.error.HTTPError as exc:
                statuses.append(exc.code)
                assert int(exc.headers["Retry-After"]) >= 1
                # Rejected before the body is read: connection must be closed
                # (and the unread body drained) rather than kept alive.
                assert exc.headers["Connection"].lower() == "close"
        assert statuses == [200, 200, 429]
    finally:
        server.shutdown()
        server.server_close()
