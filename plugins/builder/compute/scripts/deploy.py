#!/usr/bin/env python3
"""Pre-flight validation for deploying a compute app.

Validates the source directory is a deploy-ready compute app and that
the target org is authenticated. Does NOT deploy unless asked: the SKILL runs this
pre-flight, gets the developer's confirmation, then calls it again with --execute, which
deploys the app's ExternalClientApplication (when the project has one) and then the app with
`sf project deploy start`. Polling the build and post-deploy steps stay separate.

Exits 0 when all checks pass, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from _utils import check_compute_plugin, cli_error, validate_name
from _utils import check_org as _check_org


def _find_meta_xml(directory: Path) -> Path | str:
    """Return the single *.computeApp-meta.xml in directory, or an error string."""
    matches = list(directory.glob("*.computeApp-meta.xml"))
    if len(matches) == 1:
        return matches[0]
    if len(matches) == 0:
        return f"No *.computeApp-meta.xml found in {directory}"
    names = ", ".join(m.name for m in matches)
    return f"Multiple *.computeApp-meta.xml files found in {directory}: {names} — expected exactly one"


def _app_name(meta_path: Path) -> str:
    return meta_path.name.replace(".computeApp-meta.xml", "")


def _check_name_available(name: str, target_org: str, strict: bool = False) -> dict:
    """Check whether a compute app with this name already exists in the org.

    Fails open on list errors — a list failure should not block a pre-flight — unless
    strict (used with --execute), where an unverifiable name fails closed.
    Returns {ok, warning, error}.

    Status-aware:
    - ACTIVE  → ok:true, warning:None (redeploy of an existing app is supported)
    - DEPLOYING → ok:false (wait for it to finish)
    - FAILED / other → ok:false (tear down first)
    - Not found → ok:true, warning:None
    """
    unverified = {"ok": not strict, "warning": None,
                  "error": (f"Couldn't check whether '{name}' already exists in {target_org}; "
                            "not deploying until that can be verified.") if strict else None}
    try:
        proc = subprocess.run(
            ["sf", "compute", "list", "--target-org", target_org, "--json"],
            capture_output=True, text=True, timeout=30,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return unverified

    if proc.returncode != 0:
        return unverified

    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return unverified

    apps = data.get("result", [])
    match = next((app for app in apps if app.get("name") == name), None)
    if match is None:
        return {"ok": True, "warning": None, "error": None}

    status = (match.get("status") or "").upper()
    if status == "ACTIVE":
        return {"ok": True, "warning": None, "error": None}
    if status == "DEPLOYING":
        return {
            "ok": False,
            "warning": None,
            "error": (
                f"A compute app named '{name}' is currently deploying to {target_org}. "
                "Wait for it to finish, then try again."
            ),
        }
    return {
        "ok": False,
        "warning": None,
        "error": (
            f"A compute app named '{name}' already exists in {target_org} with status {status or 'UNKNOWN'}. "
            "Run compute-teardown to remove it before deploying."
        ),
    }




SF_PROJECT_FILE = "sfdx-project.json"
_SKIP_DIRS = frozenset({"node_modules", ".git"})


def _find_project_root(start: Path) -> Path | None:
    for directory in [start, *start.parents]:
        if (directory / SF_PROJECT_FILE).is_file():
            return directory
    return None


def _has_eca(project_root: Path, name: str) -> bool:
    """True if the project holds <name>.eca-meta.xml (the app's ExternalClientApplication)."""
    for dirpath, dirnames, filenames in os.walk(project_root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        if f"{name}.eca-meta.xml" in filenames:
            return True
    return False


def _sf_deploy(args: list[str], project_root: Path) -> str | None:
    """Run `sf project deploy start <args> --json` from the project root. Returns an error or None."""
    try:
        proc = subprocess.run(
            ["sf", "project", "deploy", "start", *args, "--json"],
            capture_output=True, text=True, timeout=900, cwd=project_root,
        )
    except FileNotFoundError:
        return "sf CLI not found — run compute-setup"
    except subprocess.TimeoutExpired:
        return "sf project deploy start timed out"
    if proc.returncode == 0:
        return None
    return cli_error(proc, f"sf project deploy start exited {proc.returncode}")


def _execute_deploy(name: str, source_dir: Path, target_org: str, result: dict) -> str | None:
    """Deploy the ECA (if any), then the app. Returns an error message or None.

    Never passes --dry-run: without a metadata filter it silently skips the ComputeApp type
    and reports success without checking anything.
    """
    plugin_error = check_compute_plugin()
    if plugin_error:
        return plugin_error
    project_root = _find_project_root(source_dir)
    if project_root is None:
        return (f"No Salesforce DX project found: no {SF_PROJECT_FILE} in '{source_dir}' "
                "or any parent directory.")
    if _has_eca(project_root, name):
        # The three child types must be listed or Apex callouts fail with
        # "External Client App not found".
        error = _sf_deploy([
            "--metadata", f"ExternalClientApplication:{name}",
            "--metadata", f"ExtlClntAppGlobalOauthSettings:{name}",
            "--metadata", f"ExtlClntAppOauthSettings:{name}_oauth",
            "--metadata", f"ExtlClntAppOauthConfigurablePolicies:{name}_oauthPlcy",
            "--target-org", target_org,
        ], project_root)
        if error:
            return f"ExternalClientApplication deploy for '{name}' failed: {error}"
        result["eca_deployed"] = True
    error = _sf_deploy(["-d", str(source_dir), "--target-org", target_org], project_root)
    if error:
        return f"Deploy of '{name}' failed: {error}"
    result["deployed"] = True
    return None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pre-flight validation for deploying a compute app."
    )
    parser.add_argument(
        "--source-dir", default=".",
        help="Compute app directory (default: cwd)",
    )
    parser.add_argument(
        "--target-org", required=True,
        help="Target org alias or username",
    )
    parser.add_argument(
        "--json", dest="json_output", action="store_true",
        help="Output JSON result to stdout",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Skip org authentication check",
    )
    parser.add_argument(
        "--execute", action="store_true",
        help="After the pre-flight passes, deploy the ExternalClientApplication (if any) and "
             "the app. Use only after the developer has confirmed the deploy.",
    )
    args = parser.parse_args()
    if args.execute and args.dry_run:
        parser.error("--execute deploys for real; don't combine it with --dry-run")

    result: dict = {
        "ok": False,
        "name": None,
        "source_dir": args.source_dir,
        "org": args.target_org,
        "missing": [],
        "warning": None,
        "eca_deployed": False,
        "deployed": False,
        "error": None,
    }

    source_dir = Path(args.source_dir).resolve()
    result["source_dir"] = str(source_dir)

    if not source_dir.is_dir():
        result["error"] = f"Directory not found: {source_dir}"
        _emit(result, args.json_output)
        return 1

    meta = _find_meta_xml(source_dir)
    if isinstance(meta, str):
        result["error"] = meta
        _emit(result, args.json_output)
        return 1

    result["name"] = _app_name(meta)

    name_error = validate_name(result["name"])
    if name_error:
        result["error"] = name_error
        _emit(result, args.json_output)
        return 1

    if not args.dry_run:
        org = _check_org(args.target_org)
        if not org["ok"]:
            result["error"] = org["error"]
            _emit(result, args.json_output)
            return 1

    name_check = _check_name_available(result["name"], args.target_org, strict=args.execute)
    if not name_check["ok"]:
        result["error"] = name_check["error"]
        _emit(result, args.json_output)
        return 1
    result["warning"] = name_check.get("warning")

    missing = [f for f in ("Procfile", "api-spec.yaml") if not (source_dir / f).exists()]
    if missing:
        result["missing"] = missing
        result["error"] = (
            f"{result['name']} is missing: {', '.join(missing)}. "
            "A compute app needs these files to deploy."
        )
        _emit(result, args.json_output)
        return 1

    if args.execute:
        error = _execute_deploy(result["name"], source_dir, args.target_org, result)
        if error:
            result["error"] = error
            _emit(result, args.json_output)
            return 1
        result["ok"] = True
        _emit(result, args.json_output)
        return 0

    result["ok"] = True
    _emit(result, args.json_output)
    return 0


def _emit(result: dict, json_output: bool) -> None:
    if result["ok"] and result["deployed"]:
        print(f"✓ {result['name']} uploaded to {result['org']} — the build runs next", file=sys.stderr)
    elif result["ok"]:
        print(f"✓ {result['name']} ready to deploy to {result['org']}", file=sys.stderr)
    else:
        print(f"\n✗ {result['error']}", file=sys.stderr)
    if json_output:
        print(json.dumps(result))


if __name__ == "__main__":
    sys.exit(main())
