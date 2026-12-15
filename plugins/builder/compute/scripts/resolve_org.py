#!/usr/bin/env python3
"""Report the default target org and the authenticated orgs.

Read-only. Replaces the agent running `sf config get target-org` and `sf org list`
itself. Only aliases, usernames and connection status are returned.

Exits 0 when the lookup worked (even if no default org is set), 1 on a CLI failure.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

from _utils import cli_error


def _sf_json(args: list[str]) -> tuple[dict | None, str | None]:
    """Run `sf <args> --json`. Returns (parsed stdout, error)."""
    try:
        proc = subprocess.run(["sf", *args, "--json"], capture_output=True, text=True, timeout=30)
    except FileNotFoundError:
        return None, "sf CLI not found — run compute-setup"
    except subprocess.TimeoutExpired:
        return None, f"sf {' '.join(args)} timed out"
    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return None, f"sf {' '.join(args)} returned invalid JSON"
    if proc.returncode != 0:
        return None, cli_error(proc, f"sf {' '.join(args)} exited {proc.returncode}")
    return data, None


def resolve_orgs() -> dict:
    result: dict = {"ok": False, "default_org": None, "orgs": [], "error": None}

    config, error = _sf_json(["config", "get", "target-org"])
    if error:
        result["error"] = error
        return result
    for entry in config.get("result") or []:
        if entry.get("name") == "target-org" and entry.get("value"):
            result["default_org"] = entry["value"]

    listing, error = _sf_json(["org", "list"])
    if error:
        result["error"] = error
        return result
    orgs = listing.get("result") or {}
    for org in (orgs.get("nonScratchOrgs") or []) + (orgs.get("scratchOrgs") or []):
        result["orgs"].append({
            "alias": org.get("alias"),
            "username": org.get("username"),
            "status": org.get("connectedStatus"),
        })
    result["ok"] = True
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Report the default target org and authenticated orgs.")
    parser.add_argument("--json", dest="json_output", action="store_true",
                        help="Output JSON result to stdout")
    args = parser.parse_args()

    result = resolve_orgs()
    if result["ok"]:
        default = result["default_org"] or "none set"
        print(f"✓ default org: {default}; {len(result['orgs'])} authenticated org(s)", file=sys.stderr)
    else:
        print(f"\n✗ {result['error']}", file=sys.stderr)
    if args.json_output:
        print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
