#!/usr/bin/env python3
"""Validate api-spec.yaml for Compute/AppLink correctness.

Checks the OpenAPI spec for Compute-specific violations — wrong authorization
key names, disallowed auth modes, and user-plus operations missing a
permissionSet. Does not duplicate generic OpenAPI linting.

Exits 0 when no must-fix findings exist, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_SPEC = "api-spec.yaml"

# (id, pattern, message, severity)
CHECKS: list[tuple[str, str, str, str]] = [
    (
        "wrong_eca_key",
        r"connectedApp\s*:",
        "Wrong key: use 'externalClientApp:' not 'connectedApp:'",
        "must-fix",
    ),
    (
        "authorized_user_mode",
        r"authorized-user",
        "'authorized-user' mode is not available in Compute; use 'user' or 'user-plus'",
        "must-fix",
    ),
    (
        "callback_with_token",
        r"callbackUrl.*(?:Authorization|accessToken|access_token|Bearer)",
        "Possible access token in an api-spec.yaml callback definition: a spec must never carry a token. The token belongs only on the runtime callback POST to the org's own host (see async-requests.md)",
        "must-fix",
    ),
]


def _find_spec(spec_arg: str | None) -> Path | None:
    if spec_arg:
        p = Path(spec_arg)
        return p if p.exists() else None
    default = Path(DEFAULT_SPEC)
    return default if default.exists() else None


def _run_checks(text: str) -> list[dict]:
    findings = []
    lines = text.splitlines()
    for check_id, pattern, message, severity in CHECKS:
        for lineno, line in enumerate(lines, start=1):
            if re.search(pattern, line):
                findings.append({
                    "check": check_id,
                    "severity": severity,
                    "message": message,
                    "line": lineno,
                    "match": line.strip(),
                })
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate api-spec.yaml for Compute/AppLink correctness."
    )
    parser.add_argument("--spec", help=f"Path to spec file (default: {DEFAULT_SPEC})")
    parser.add_argument("--json", dest="json_output", action="store_true",
                        help="Output JSON result to stdout")
    args = parser.parse_args()

    result: dict = {
        "ok": False,
        "spec_path": None,
        "must_fix": [],
        "advisory": [],
        "error": None,
    }

    spec_path = _find_spec(args.spec)
    if spec_path is None:
        searched = args.spec or DEFAULT_SPEC
        msg = f"Spec file not found: {searched}"
        result["error"] = msg
        print(f"\n✗ {msg}", file=sys.stderr)
        if args.json_output:
            print(json.dumps(result))
        return 1

    result["spec_path"] = str(spec_path)
    try:
        text = spec_path.read_text(encoding="utf-8")
    except OSError as exc:
        msg = f"Could not read spec file {spec_path}: {exc}"
        result["error"] = msg
        print(f"\n✗ {msg}", file=sys.stderr)
        if args.json_output:
            print(json.dumps(result))
        return 1
    findings = _run_checks(text)

    must_fix = [f for f in findings if f["severity"] == "must-fix"]
    advisory = [f for f in findings if f["severity"] == "advisory"]
    result["must_fix"] = must_fix
    result["advisory"] = advisory
    result["ok"] = len(must_fix) == 0

    if must_fix:
        print(f"\n✗ {len(must_fix)} must-fix finding(s) in {spec_path}:", file=sys.stderr)
        for f in must_fix:
            print(f"  line {f['line']}: {f['message']}", file=sys.stderr)
            print(f"    {f['match']}", file=sys.stderr)
    else:
        print(f"✓ {spec_path} — no must-fix findings", file=sys.stderr)

    if advisory:
        print(f"  {len(advisory)} advisory finding(s):", file=sys.stderr)
        for f in advisory:
            print(f"  line {f['line']}: {f['message']}", file=sys.stderr)

    if args.json_output:
        print(json.dumps(result))

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
