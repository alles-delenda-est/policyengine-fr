#!/usr/bin/env python3
"""Compare LVTShift's live yields.json with the pinned copy in this package.

Watches for drift between ``alles-delenda-est/LVTShift``
(``lvtshift-fr/site/public/data/yields.json``, branch ``main`` by default) and
``policyengine_fr/data/lvt_yields.json``, whose provenance (commit, LF-normalised
SHA-256) is in ``policyengine_fr/data/lvt_yields.source.json``. Read-only: it
never writes the pinned files. Updating the pin stays a reviewed PR.

Fetching uses git (``git fetch --depth 1 <repo> <ref>`` then
``git show FETCH_HEAD:<path>``) in a temporary repository, so it works without
raw.githubusercontent.com and needs no token for the public repository.

Usage::

    python scripts/check_lvt_yields.py            # compare with LVTShift main
    python scripts/check_lvt_yields.py <ref>      # a branch or a full 40-char SHA

Exit codes: 0 = identical bytes (LF-normalised); 10 = upstream drift or changed
structure (deliberately not 1, which Python uses for an uncaught exception, so a
crash is never mistaken for drift); 2 = usage, fetch or unexpected error; 3 = the
vendored file no longer matches its own provenance (a local problem).

Refs: a branch name or a full 40-character commit SHA. GitHub does not serve
abbreviated SHAs to ``git fetch``, so a short hex ref is rejected up front.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "policyengine_fr" / "data"
YIELDS_PATH = DATA_DIR / "lvt_yields.json"
SOURCE_PATH = DATA_DIR / "lvt_yields.source.json"

# Conservative allow-lists: these values reach a git command line.
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_PATH_RE = re.compile(r"^[A-Za-z0-9_./-]+$")
_REF_RE = re.compile(r"^[A-Za-z0-9_./-]+$")
_SHORT_SHA_RE = re.compile(r"^[0-9a-f]{4,39}$")
# Fields of each variant that policyengine_fr.reforms.lvt_shift reads.
VARIANT_KEYS = ("scenario", "include_ifi", "rate_pct")

EXIT_SAME, EXIT_ERROR, EXIT_LOCAL, EXIT_DRIFT = 0, 2, 3, 10


def lf_sha256(raw: bytes) -> str:
    """SHA-256 of ``raw`` after CRLF -> LF normalisation (as ``load_lvt_yields``)."""
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def _safe(value: str, pattern: re.Pattern[str], what: str) -> str:
    """Return ``value`` if it is a safe git argument, else raise ``ValueError``."""
    if (
        not isinstance(value, str)
        or not pattern.match(value)
        or value.startswith(("-", "/"))
        or ".." in value
    ):
        raise ValueError(f"invalid {what}: {value!r}")
    return value


def compare(upstream: bytes, pinned_sha: str) -> tuple[bool, str]:
    """Compare upstream bytes with the pinned SHA-256.

    Returns ``(same, message)``. ``same`` is False when the bytes differ or the
    upstream file is not a JSON object with the keys the reform reads.
    """
    upstream_sha = lf_sha256(upstream)
    try:
        data = json.loads(upstream.replace(b"\r\n", b"\n").decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return False, f"upstream yields.json is not valid JSON: {exc}"
    if not isinstance(data, dict) or not isinstance(data.get("variants"), list):
        return False, "upstream yields.json has no 'variants' list (structure changed)"
    for i, v in enumerate(data["variants"]):
        missing = [k for k in VARIANT_KEYS if not isinstance(v, dict) or k not in v]
        if missing:
            return False, (
                f"upstream variants[{i}] lacks {missing} read by lvt_shift "
                "(structure changed: do not copy verbatim without updating the reform)"
            )
    if upstream_sha == pinned_sha:
        return True, f"identical (sha256 {upstream_sha}, as_of {data.get('as_of')})"
    return False, (
        f"differs: upstream sha256 {upstream_sha} (as_of {data.get('as_of')}) "
        f"vs pinned {pinned_sha}"
    )


def fetch_upstream(repo: str, ref: str, path: str) -> tuple[bytes, str]:
    """Fetch ``path`` at ``ref`` from the public GitHub ``repo``; return (bytes, commit)."""
    url = f"https://github.com/{repo}.git"
    with tempfile.TemporaryDirectory(prefix="lvtshift-") as tmp:

        def git(*args: str) -> bytes:
            return subprocess.run(
                ["git", "-C", tmp, *args],
                check=True,
                capture_output=True,
                timeout=180,
            ).stdout

        git("init", "-q")
        git("fetch", "-q", "--depth", "1", "--", url, ref)
        commit = git("rev-parse", "FETCH_HEAD").decode().strip()
        raw = git("show", f"FETCH_HEAD:{path}")
    return raw, commit


def main(argv: list[str]) -> int:
    """Run the check; never lets an exception escape (see exit codes)."""
    try:
        return _run(argv)
    except Exception as exc:  # noqa: BLE001 - any crash must not read as drift
        print(f"check_lvt_yields: unexpected error: {exc!r}", file=sys.stderr)
        return EXIT_ERROR


def _run(argv: list[str]) -> int:
    if len(argv) > 1:
        print("usage: check_lvt_yields.py [ref]", file=sys.stderr)
        return EXIT_ERROR
    if argv and _SHORT_SHA_RE.match(argv[0]):
        print(
            f"check_lvt_yields: {argv[0]!r} looks like an abbreviated SHA; "
            "give a branch name or the full 40-character SHA",
            file=sys.stderr,
        )
        return EXIT_ERROR
    try:
        source = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
        repo = _safe(source["repo"], _REPO_RE, "repo")
        path = _safe(source["path"], _PATH_RE, "path")
        ref = _safe(argv[0] if argv else "main", _REF_RE, "ref")
        pinned_sha = source["sha256"]
    except (OSError, KeyError, TypeError, ValueError) as exc:
        print(f"check_lvt_yields: {exc}", file=sys.stderr)
        return EXIT_ERROR

    # The vendored file must itself still match its provenance.
    local_sha = lf_sha256(YIELDS_PATH.read_bytes())
    if local_sha != pinned_sha:
        print(
            f"check_lvt_yields: vendored lvt_yields.json sha256 {local_sha} "
            f"does not match lvt_yields.source.json {pinned_sha}",
            file=sys.stderr,
        )
        return EXIT_LOCAL

    try:
        raw, commit = fetch_upstream(repo, ref, path)
    except (subprocess.SubprocessError, OSError) as exc:
        detail = getattr(exc, "stderr", b"") or b""
        print(
            f"check_lvt_yields: fetch of {repo}@{ref} failed: {exc} "
            f"{detail.decode(errors='replace').strip()}",
            file=sys.stderr,
        )
        return EXIT_ERROR

    same, message = compare(raw, pinned_sha)
    print(f"LVTShift {repo}@{ref} ({commit[:7]}), {path}: {message}")
    print(
        f"Pinned: commit {str(source.get('commit') or '?')[:7]} "
        f"({source.get('commitDate') or '?'})"
    )
    return EXIT_SAME if same else EXIT_DRIFT


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
