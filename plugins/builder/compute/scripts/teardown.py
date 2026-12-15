#!/usr/bin/env python3
"""Teardown a deployed compute app and its associated org artifacts.

Removes org-side artifacts in dependency order so each delete succeeds:
  1. PermissionSetAssignment(s)
  2. PermissionSet
  3. NamedCredentialParameter(s)
  4. ExternalCredential
  5. ExternalServiceRegistration
  6. ComputeApp (via sf project delete source)
  7. ExternalClientApplication + 3 child metadata types (via sf project delete source)

Steps 6 and 7 run from the Salesforce DX project root (`sf project delete source`
refuses to run outside a project) and also delete the matching local source files.
Everything is checked before the first delete: the name, the project, the Compute
deploy-retrieve plugin and the org, so a missing project can't leave the org half
torn down.

PlatformComputeAppBuild records are platform-managed and cannot be deleted
via any API. If they exist the ComputeApp delete will fail — this script
surfaces their IDs so the developer can escalate to the platform team.
The ECA deletion (step 7) runs regardless of whether step 6 succeeded, so
the org is as clean as possible even when the ComputeApp is blocked.

Exits 0 when all artifacts are removed, 1 on any unrecoverable error.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from _utils import (check_compute_plugin, check_org, cli_error, find_project_root, scrub,
                    validate_name)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sf_query(soql: str, target_org: str, tooling: bool = False) -> dict:
    """Run an sf data query and return {ok, records, error}."""
    cmd = [
        "sf", "data", "query",
        "--query", soql,
        "--target-org", target_org,
        "--json",
    ]
    if tooling:
        cmd.append("--use-tooling-api")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except FileNotFoundError:
        return {"ok": False, "records": [], "error": "sf CLI not found — run compute-setup"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "records": [], "error": f"sf data query timed out: {soql}"}
    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return {"ok": False, "records": [],
                "error": f"sf data query returned invalid JSON: {scrub(proc.stdout, limit=200)}"}
    if proc.returncode != 0:
        return {"ok": False, "records": [], "error": cli_error(proc, f"sf data query exited {proc.returncode}")}
    records = data.get("result", {}).get("records", [])
    return {"ok": True, "records": records, "error": None}


def _app_status(name: str, target_org: str) -> dict:
    """Look the app up with `sf compute list`. Returns {ok, found, status, error}; fails closed."""
    try:
        proc = subprocess.run(["sf", "compute", "list", "--target-org", target_org, "--json"],
                              capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        return {"ok": False, "found": False, "status": None, "error": "sf CLI not found — run compute-setup"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "found": False, "status": None, "error": "sf compute list timed out"}
    if proc.returncode != 0:
        return {"ok": False, "found": False, "status": None,
                "error": cli_error(proc, f"sf compute list exited {proc.returncode}")}
    try:
        apps = json.loads(proc.stdout).get("result") or []
    except (json.JSONDecodeError, ValueError, AttributeError):
        return {"ok": False, "found": False, "status": None, "error": "sf compute list returned invalid JSON"}
    match = next((a for a in apps if isinstance(a, dict) and a.get("name") == name), None)
    return {"ok": True, "found": match is not None,
            "status": (match or {}).get("status"), "error": None}


def _sf_delete(sobject: str, record_id: str, target_org: str, tooling: bool = False) -> dict:
    """Delete a single record and return {ok, error}."""
    cmd = [
        "sf", "data", "delete", "record",
        "--sobject", sobject,
        "--record-id", record_id,
        "--target-org", target_org,
        "--json",
    ]
    if tooling:
        cmd.append("--use-tooling-api")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except FileNotFoundError:
        return {"ok": False, "error": "sf CLI not found — run compute-setup"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"sf data delete timed out for {sobject} {record_id}"}
    if proc.returncode != 0:
        return {"ok": False, "error": cli_error(proc, f"sf data delete exited {proc.returncode}")}
    return {"ok": True, "error": None}


# ---------------------------------------------------------------------------
# Teardown steps — each returns {ok, skipped, deleted, error}
# ---------------------------------------------------------------------------

def _revoke_permset_assignments(name: str, target_org: str) -> dict:
    q = _sf_query(
        f"SELECT Id FROM PermissionSetAssignment WHERE PermissionSet.Name='{name}' AND PermissionSet.NamespacePrefix=null",
        target_org,
    )
    if not q["ok"]:
        return {"ok": False, "skipped": False, "deleted": [], "error": q["error"]}
    if not q["records"]:
        return {"ok": True, "skipped": True, "deleted": [], "error": None}
    deleted = []
    for rec in q["records"]:
        d = _sf_delete("PermissionSetAssignment", rec["Id"], target_org)
        if not d["ok"]:
            return {"ok": False, "skipped": False, "deleted": deleted,
                    "error": f"Failed to revoke PermissionSetAssignment {rec['Id']}: {d['error']}"}
        deleted.append(rec["Id"])
    return {"ok": True, "skipped": False, "deleted": deleted, "error": None}


def _delete_permset(name: str, target_org: str) -> dict:
    q = _sf_query(f"SELECT Id FROM PermissionSet WHERE Name='{name}' AND NamespacePrefix=null", target_org)
    if not q["ok"]:
        return {"ok": False, "skipped": False, "deleted": None, "error": q["error"]}
    if not q["records"]:
        return {"ok": True, "skipped": True, "deleted": None, "error": None}
    if len(q["records"]) > 1:
        return {"ok": False, "skipped": False, "deleted": None,
                "error": f"Expected one match for '{name}' but found {len(q['records'])}; refusing to guess."}
    rec_id = q["records"][0]["Id"]
    d = _sf_delete("PermissionSet", rec_id, target_org)
    if not d["ok"]:
        return {"ok": False, "skipped": False, "deleted": None,
                "error": f"Failed to delete PermissionSet {rec_id}: {d['error']}"}
    return {"ok": True, "skipped": False, "deleted": rec_id, "error": None}


def _delete_named_credential_parameters(name: str, target_org: str) -> dict:
    q = _sf_query(
        f"SELECT Id FROM NamedCredentialParameter WHERE ExternalCredential.DeveloperName='{name}'",
        target_org, tooling=True,
    )
    if not q["ok"]:
        return {"ok": False, "skipped": False, "deleted": [], "error": q["error"]}
    if not q["records"]:
        return {"ok": True, "skipped": True, "deleted": [], "error": None}
    deleted = []
    for rec in q["records"]:
        d = _sf_delete("NamedCredentialParameter", rec["Id"], target_org, tooling=True)
        if not d["ok"]:
            return {"ok": False, "skipped": False, "deleted": deleted,
                    "error": f"Failed to delete NamedCredentialParameter {rec['Id']}: {d['error']}"}
        deleted.append(rec["Id"])
    return {"ok": True, "skipped": False, "deleted": deleted, "error": None}


def _delete_external_credential(name: str, target_org: str) -> dict:
    q = _sf_query(
        f"SELECT Id FROM ExternalCredential WHERE DeveloperName='{name}' AND NamespacePrefix=null",
        target_org, tooling=True,
    )
    if not q["ok"]:
        return {"ok": False, "skipped": False, "deleted": None, "error": q["error"]}
    if not q["records"]:
        return {"ok": True, "skipped": True, "deleted": None, "error": None}
    if len(q["records"]) > 1:
        return {"ok": False, "skipped": False, "deleted": None,
                "error": f"Expected one match for '{name}' but found {len(q['records'])}; refusing to guess."}
    rec_id = q["records"][0]["Id"]
    d = _sf_delete("ExternalCredential", rec_id, target_org, tooling=True)
    if not d["ok"]:
        return {"ok": False, "skipped": False, "deleted": None,
                "error": f"Failed to delete ExternalCredential {rec_id}: {d['error']}"}
    return {"ok": True, "skipped": False, "deleted": rec_id, "error": None}


def _delete_external_service_registration(name: str, target_org: str) -> dict:
    q = _sf_query(
        f"SELECT Id FROM ExternalServiceRegistration WHERE DeveloperName='{name}' AND NamespacePrefix=null",
        target_org, tooling=True,
    )
    if not q["ok"]:
        return {"ok": False, "skipped": False, "deleted": None, "error": q["error"]}
    if not q["records"]:
        return {"ok": True, "skipped": True, "deleted": None, "error": None}
    if len(q["records"]) > 1:
        return {"ok": False, "skipped": False, "deleted": None,
                "error": f"Expected one match for '{name}' but found {len(q['records'])}; refusing to guess."}
    rec_id = q["records"][0]["Id"]
    d = _sf_delete("ExternalServiceRegistration", rec_id, target_org, tooling=True)
    if not d["ok"]:
        return {"ok": False, "skipped": False, "deleted": None,
                "error": f"Failed to delete ExternalServiceRegistration {rec_id}: {d['error']}"}
    return {"ok": True, "skipped": False, "deleted": rec_id, "error": None}


def _delete_compute_app(name: str, target_org: str, cwd: Path | None = None) -> dict:
    """Delete the ComputeApp via sf project delete source."""
    cmd = [
        "sf", "project", "delete", "source",
        "--metadata", f"ComputeApp:{name}",
        "--target-org", target_org,
        "--no-prompt",
        "--json",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=cwd)
    except FileNotFoundError:
        return {"ok": False, "skipped": False, "error": "sf CLI not found — run compute-setup"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "skipped": False, "error": "sf project delete source timed out"}

    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        data = {}

    if proc.returncode == 0:
        return {"ok": True, "skipped": False, "error": None}

    # Extract build record IDs from the error message — they are platform-managed
    # and cannot be deleted via any API. Surface them so the developer can escalate.
    failures = (
        data.get("result", {}).get("details", {}).get("componentFailures", [])
        or next(iter(data.get("result", {}).get("deletes", [])), {})
           .get("details", {}).get("componentFailures", [])
    )
    build_ids = []
    for f in failures:
        problem = f.get("problem", "")
        if "Platform Compute App Build" in problem:
            for part in problem.split("Platform Compute App Build - "):
                candidate = part.split(".")[0].strip()
                if candidate and candidate != problem:
                    build_ids.append(candidate)

    if build_ids:
        return {
            "ok": False,
            "skipped": False,
            "error": (
                f"ComputeApp '{name}' has platform-managed build records that cannot be "
                f"deleted via API: {build_ids}. "
                "Escalate to the platform team to clear these records, then retry teardown."
            ),
            "build_record_ids": build_ids,
        }

    return {"ok": False, "skipped": False,
            "error": cli_error(proc, f"sf project delete source exited {proc.returncode}")}


def _delete_eca(name: str, target_org: str, cwd: Path | None = None) -> dict:
    """Delete the ExternalClientApplication and its three child metadata types."""
    cmd = [
        "sf", "project", "delete", "source",
        "--metadata", f"ExternalClientApplication:{name}",
        "--metadata", f"ExtlClntAppGlobalOauthSettings:{name}",
        "--metadata", f"ExtlClntAppOauthSettings:{name}_oauth",
        "--metadata", f"ExtlClntAppOauthConfigurablePolicies:{name}_oauthPlcy",
        "--target-org", target_org,
        "--no-prompt",
        "--json",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=cwd)
    except FileNotFoundError:
        return {"ok": False, "skipped": False, "error": "sf CLI not found — run compute-setup"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "skipped": False,
                "error": "sf project delete source timed out deleting ECA"}

    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        data = {}

    if proc.returncode == 0:
        return {"ok": True, "skipped": False, "error": None}

    # A "Component Not Found" error means the ECA was never deployed or was
    # already removed — treat as skipped, not a failure.
    failures = (
        data.get("result", {}).get("details", {}).get("componentFailures", [])
        or next(iter(data.get("result", {}).get("deletes", [])), {})
           .get("details", {}).get("componentFailures", [])
    )
    not_found = all(
        "No source backed components" in (f.get("problem") or "")
        or "Component Not Found" in (f.get("problem") or "")
        for f in failures
    ) if failures else False

    if not_found:
        return {"ok": True, "skipped": True, "error": None}

    return {"ok": False, "skipped": False,
            "error": cli_error(proc, f"sf project delete source (ECA) exited {proc.returncode}")}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Tear down a deployed compute app and its org artifacts."
    )
    parser.add_argument("--name", required=True, help="Compute app name (e.g. DealScorer)")
    parser.add_argument("--target-org", required=True, help="Org alias or username")
    parser.add_argument("--project-dir", default=".",
                        help="Directory inside the Salesforce DX project (default: cwd). "
                             "The ComputeApp and ECA deletes run from its root.")
    parser.add_argument("--confirm", default=None, metavar="APP_NAME",
                        help="Required: repeat the app name, after the developer has agreed to the teardown")
    parser.add_argument("--allow-missing-app", action="store_true",
                        help="Finish a partial teardown whose ComputeApp is already gone; "
                             "otherwise teardown refuses when the app isn't in the org")
    parser.add_argument("--json", dest="json_output", action="store_true",
                        help="Output JSON result to stdout")
    args = parser.parse_args()

    result: dict = {
        "ok": False,
        "name": args.name,
        "target_org": args.target_org,
        "project_root": None,
        "app_status": None,
        "steps": {},
        "error": None,
    }

    def _emit():
        if args.json_output:
            print(json.dumps(result))

    def _fail(msg: str):
        result["error"] = msg
        print(f"\n✗ {msg}", file=sys.stderr)
        _emit()

    name_err = validate_name(args.name)
    if name_err:
        _fail(name_err)
        return 1

    if args.confirm != args.name:
        _fail("Teardown permanently deletes the app, its org artifacts and its local source. "
              f"Get the developer's agreement, then re-run with --confirm {args.name}.")
        return 1

    project_root = find_project_root(Path(args.project_dir))
    if project_root is None:
        _fail(
            f"No Salesforce DX project found: no sfdx-project.json in "
            f"'{Path(args.project_dir).resolve()}' or any parent directory. "
            "Run this from your DX project, or pass --project-dir."
        )
        return 1
    result["project_root"] = str(project_root)

    plugin_error = check_compute_plugin()
    if plugin_error:
        _fail(plugin_error)
        return 1

    org_check = check_org(args.target_org)
    if not org_check["ok"]:
        _fail(org_check["error"])
        return 1

    app = _app_status(args.name, args.target_org)
    if not app["ok"]:
        _fail(f"Couldn't confirm the app exists before deleting: {app['error']}")
        return 1
    result["app_status"] = app["status"]
    if not app["found"] and not args.allow_missing_app:
        _fail(f"No compute app named '{args.name}' in {args.target_org}, so nothing was deleted. "
              "Check the name with compute-observe. To finish a partial teardown whose app is "
              "already gone, re-run with --allow-missing-app.")
        return 1

    steps = [
        ("permset_assignments",          _revoke_permset_assignments),
        ("permset",                      _delete_permset),
        ("named_credential_parameters",  _delete_named_credential_parameters),
        ("external_credential",          _delete_external_credential),
        ("external_service_registration", _delete_external_service_registration),
        ("compute_app",                  lambda n, o: _delete_compute_app(n, o, project_root)),
        ("eca",                          lambda n, o: _delete_eca(n, o, project_root)),
    ]

    compute_app_blocked = False

    for step_key, fn in steps:
        print(f"  {step_key}...", file=sys.stderr)
        step = fn(args.name, args.target_org)
        result["steps"][step_key] = step
        if step.get("skipped"):
            print(f"    ↳ skipped (not found)", file=sys.stderr)
        elif step["ok"]:
            print(f"    ↳ done", file=sys.stderr)
        elif step_key == "compute_app" and step.get("build_record_ids"):
            # Platform-managed build records block the ComputeApp delete.
            # Continue to the ECA step so the org is as clean as possible,
            # then report the partial failure at the end.
            compute_app_blocked = True
            print(f"    ↳ blocked (platform build records) — continuing to ECA cleanup",
                  file=sys.stderr)
        else:
            _fail(step["error"])
            return 1

    if compute_app_blocked:
        ca_step = result["steps"]["compute_app"]
        result["error"] = ca_step["error"]
        result["build_record_ids"] = ca_step.get("build_record_ids", [])
        print(f"\n⚠ {args.name} partially torn down — ComputeApp blocked by build records.",
              file=sys.stderr)
        _emit()
        return 1

    result["ok"] = True
    print(f"\n✓ {args.name} torn down from {args.target_org}", file=sys.stderr)
    _emit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
