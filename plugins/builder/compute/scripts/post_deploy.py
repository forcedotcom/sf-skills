#!/usr/bin/env python3
"""Post-deploy checklist for a compute app.

After a successful deploy, two things must happen before Apex callers can
invoke the app:
  1. The auto-created invoke PermissionSet must be assigned to every caller.
  2. The ECA App Policies grant (SetupEntityAccess) must exist so callers
     can see the ExternalClientApplication.

This script runs both steps idempotently — safe to re-run.

Exits 0 on success, 1 on error.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

from _utils import validate_name


def _run_sf(sf_args: list[str]) -> tuple[int, dict | None, str | None]:
    """Run sf <sf_args> --json. Returns (returncode, parsed_data, error_str)."""
    try:
        proc = subprocess.run(
            ["sf"] + sf_args + ["--json"],
            capture_output=True, text=True, timeout=60,
        )
    except FileNotFoundError:
        return 1, None, "sf CLI not found — run compute-setup"
    except subprocess.TimeoutExpired:
        return 1, None, f"sf {sf_args[0]} timed out"

    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return proc.returncode, None, f"sf {sf_args[0]} returned invalid JSON"

    if proc.returncode != 0:
        err = data.get("message") or data.get("name") or f"sf {sf_args[0]} failed"
        return proc.returncode, data, err

    return 0, data, None


def _query(soql: str, target_org: str) -> tuple[list[dict], str | None]:
    """Run a SOQL query. Returns (records, error)."""
    code, data, err = _run_sf([
        "data", "query", "--query", soql,
        "--target-org", target_org,
    ])
    if err:
        return [], err
    records = (data.get("result") or {}).get("records") or []
    return records, None


def _assign_permset(name: str, target_org: str) -> dict:
    """Assign the invoke PermissionSet to the current user. Idempotent.

    Returns {ok, already_assigned, error}.
    """
    code, data, err = _run_sf([
        "org", "assign", "permset",
        "--name", name,
        "--target-org", target_org,
    ])
    if err:
        # sf org assign permset exits non-zero when already assigned — treat as success
        if data and "duplicate" in json.dumps(data).lower():
            return {"ok": True, "already_assigned": True, "error": None}
        return {"ok": False, "already_assigned": False, "error": err}
    return {"ok": True, "already_assigned": False, "error": None}


def _grant_eca_policy(name: str, target_org: str) -> dict:
    """Insert SetupEntityAccess linking the invoke PermissionSet to the ECA.

    Returns {ok, already_granted, error}.
    """
    # Step 1: get PermissionSet Id
    ps_records, err = _query(
        f"SELECT Id FROM PermissionSet WHERE Name = '{name}' LIMIT 1",
        target_org,
    )
    if err:
        return {"ok": False, "already_granted": False,
                "error": f"Could not find PermissionSet '{name}': {err}"}
    if not ps_records:
        return {"ok": False, "already_granted": False,
                "error": f"PermissionSet '{name}' not found — has the app been deployed yet?"}
    ps_id = ps_records[0]["Id"]

    # Step 2: get ExternalClientApplication Id
    eca_records, err = _query(
        f"SELECT Id FROM ExternalClientApplication WHERE DeveloperName = '{name}' LIMIT 1",
        target_org,
    )
    if err:
        return {"ok": False, "already_granted": False,
                "error": f"Could not find ExternalClientApplication '{name}': {err}"}
    if not eca_records:
        return {"ok": False, "already_granted": False,
                "error": f"ExternalClientApplication '{name}' not found — has the ECA been deployed yet?"}
    eca_id = eca_records[0]["Id"]

    # Step 3: check if SetupEntityAccess already exists (idempotent)
    sea_records, err = _query(
        f"SELECT Id FROM SetupEntityAccess WHERE ParentId = '{ps_id}' "
        f"AND SetupEntityId = '{eca_id}' AND SetupEntityType = 'ExternalClientApplication' LIMIT 1",
        target_org,
    )
    if err:
        return {"ok": False, "already_granted": False,
                "error": f"Could not check SetupEntityAccess: {err}"}
    if sea_records:
        return {"ok": True, "already_granted": True, "error": None}

    # Step 4: insert SetupEntityAccess
    # SetupEntityType is not createable; Salesforce derives it from SetupEntityId.
    values = f"ParentId={ps_id} SetupEntityId={eca_id}"
    code, data, err = _run_sf([
        "data", "create", "record",
        "--sobject", "SetupEntityAccess",
        "--values", values,
        "--target-org", target_org,
    ])
    if err:
        return {"ok": False, "already_granted": False,
                "error": f"Could not grant ECA App Policies access: {err}"}
    return {"ok": True, "already_granted": False, "error": None}


def _emit(result: dict, json_output: bool) -> None:
    if result["ok"]:
        print(f"✓ Post-deploy checklist complete for '{result['name']}'", file=sys.stderr)
    else:
        print(f"\n✗ {result['error']}", file=sys.stderr)
    if json_output:
        print(json.dumps(result))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Post-deploy checklist: assign PermissionSet and grant ECA App Policies access."
    )
    parser.add_argument("--name", required=True, help="Compute app name")
    parser.add_argument("--target-org", required=True, help="Target org alias or username")
    parser.add_argument("--json", dest="json_output", action="store_true")
    args = parser.parse_args()

    result: dict = {
        "ok": False,
        "name": args.name,
        "org": args.target_org,
        "permset_assigned": False,
        "permset_already_assigned": False,
        "eca_policy_granted": False,
        "eca_policy_already_granted": False,
        "error": None,
    }

    name_err = validate_name(args.name)
    if name_err:
        result["error"] = name_err
        _emit(result, args.json_output)
        return 1

    # Step 1: assign PermissionSet
    ps = _assign_permset(args.name, args.target_org)
    if not ps["ok"]:
        result["error"] = ps["error"]
        _emit(result, args.json_output)
        return 1
    result["permset_assigned"] = True
    result["permset_already_assigned"] = ps["already_assigned"]
    if ps["already_assigned"]:
        print(f"✓ PermissionSet '{args.name}' already assigned", file=sys.stderr)
    else:
        print(f"✓ PermissionSet '{args.name}' assigned", file=sys.stderr)

    # Step 2: grant ECA App Policies
    eca = _grant_eca_policy(args.name, args.target_org)
    if not eca["ok"]:
        result["error"] = eca["error"]
        _emit(result, args.json_output)
        return 1
    result["eca_policy_granted"] = True
    result["eca_policy_already_granted"] = eca["already_granted"]
    if eca["already_granted"]:
        print(f"✓ ECA App Policies grant already present for '{args.name}'", file=sys.stderr)
    else:
        print(f"✓ ECA App Policies grant created for '{args.name}'", file=sys.stderr)

    result["ok"] = True
    _emit(result, args.json_output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
