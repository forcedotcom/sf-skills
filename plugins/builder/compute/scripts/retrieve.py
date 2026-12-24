#!/usr/bin/env python3
"""Pre-flight validation for retrieving a compute app with sf project retrieve start.

Validates the app name format, finds the Salesforce DX project, works out where
`sf project retrieve start` will write the app, reports whether that location
already holds files the retrieve will replace, and checks org authentication.
Does NOT run the retrieve unless asked: the SKILL runs this pre-flight, confirms the
write with the developer, then calls it again with --execute, which runs
`sf project retrieve start` itself and verifies the result in the same call. With --verify
it only checks, after a retrieve, that the app's metadata and source files landed (and, with
--since, that the retrieve actually rewrote them).

`sf project retrieve start` picks the destination itself (the default package
directory, or wherever the component already lives) and overwrites files that
exist in the org without conflict detection. Files that exist only locally are
left alone. The destination reported here is where the CLI is expected to write;
the retrieve output lists the files it actually wrote.

Exits 0 when all checks pass, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from _utils import check_compute_plugin as _check_retrieve_plugin
from _utils import check_org as _check_org
from _utils import cli_error

SF_PROJECT_FILE = "sfdx-project.json"
COMPUTE_APPS_SUBPATH = Path("main") / "default" / "computeApps"
# Directories a retrieve never writes into; counting them would overstate the overwrite.
_UNTOUCHED_DIRS = frozenset({"node_modules", ".git"})

# What a deployable compute app must contain (the same files deploy.py requires).
_REQUIRED_FILES = ("Procfile", "api-spec.yaml")
_META_SUFFIX = ".computeApp-meta.xml"
_META_GLOB = f"*{_META_SUFFIX}"

# DeveloperName: starts with letter, alphanumeric + underscore.
# Namespaced: <namespace>__<DeveloperName> (double underscore separator).
_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(__[A-Za-z][A-Za-z0-9_]*)?$")


def _validate_name(name: str) -> str | None:
    """Return an error message if name is invalid, else None."""
    if not name.strip():
        return "App name is required."
    if not _NAME_RE.match(name):
        return (
            f"'{name}' is not a valid compute app name. "
            "Use a DeveloperName (e.g. CreditRatingScorer) or "
            "<namespace>__<DeveloperName> if namespaced."
        )
    return None


def _find_project_root(start: Path) -> Path | None:
    """Return the nearest directory at or above start that holds sfdx-project.json."""
    here = start.resolve()
    for directory in [here, *here.parents]:
        if (directory / SF_PROJECT_FILE).is_file():
            return directory
    return None


def _package_dirs(project_root: Path) -> tuple[list[Path] | None, str | None]:
    """Return (package directories with the default first, error)."""
    try:
        data = json.loads((project_root / SF_PROJECT_FILE).read_text())
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"Could not read {SF_PROJECT_FILE} in {project_root}: {exc}"

    entries = data.get("packageDirectories") if isinstance(data, dict) else None
    paths = [
        (e.get("path"), bool(e.get("default")))
        for e in entries or []
        if isinstance(e, dict) and isinstance(e.get("path"), str) and e["path"]
    ]
    if not paths:
        return None, f"{SF_PROJECT_FILE} in {project_root} has no packageDirectories."

    paths.sort(key=lambda p: not p[1])  # stable: default first, declared order otherwise
    root = project_root.resolve()
    outside = [path for path, _ in paths if not (root / path).resolve().is_relative_to(root)]
    if outside:
        # sf retrieves into the directories in sfdx-project.json as written, so a destination
        # reported from the inside ones would hide where files really land. Refuse instead.
        return None, (f"{SF_PROJECT_FILE} lists packageDirectories outside the project "
                      f"({', '.join(outside)}); refusing to retrieve, because sf could write there. "
                      "Fix or remove those entries and retry.")
    return [project_root / path for path, _ in paths], None


def _resolve_destination(name: str, package_dirs: list[Path]) -> Path:
    """Where the retrieve is expected to write the app.

    An app that already exists in a package directory is retrieved in place, wherever
    in that directory it lives (generate.py --output-dir and deploy.py --source-dir
    allow any layout), so look for its metadata file. Otherwise it lands in the
    default package directory.
    """
    meta_name = f"{name}{_META_SUFFIX}"
    for pkg in package_dirs:
        for dirpath, dirnames, filenames in os.walk(pkg):
            dirnames[:] = [d for d in dirnames if d not in _UNTOUCHED_DIRS]
            if meta_name in filenames:
                return Path(dirpath)
    return package_dirs[0] / COMPUTE_APPS_SUBPATH / name


def _count_existing_files(destination: Path) -> int:
    """Count files under destination, skipping directories a retrieve never touches."""
    count = 0
    for _, dirnames, filenames in os.walk(destination):
        dirnames[:] = [d for d in dirnames if d not in _UNTOUCHED_DIRS]
        count += len(filenames)
    return count


# File mtimes come from a coarser clock than time.time() (kernel tick, or 1-2 s on some
# filesystems), so a file written right after `since` can carry an earlier mtime. Leftovers
# are minutes to days old, so a small allowance still tells them apart.
_MTIME_SLACK_SECONDS = 2.0


def _verify_destination(destination: Path, since: float | None = None) -> tuple[list[str], list[str]]:
    """Return (missing, stale) required app files at destination.

    With since (epoch seconds), a file last modified before it is stale: the retrieve
    didn't write it, so it is a leftover local copy rather than the org's version.
    """
    if not destination.is_dir():
        return [_META_GLOB, *_REQUIRED_FILES], []
    missing: list[str] = []
    stale: list[str] = []

    def check(label: str, paths: list[Path]) -> None:
        if not paths:
            missing.append(label)
        elif since is not None and all(p.stat().st_mtime < since - _MTIME_SLACK_SECONDS for p in paths):
            stale.append(label)

    check(_META_GLOB, list(destination.glob(_META_GLOB)))
    for f in _REQUIRED_FILES:
        check(f, [destination / f] if (destination / f).is_file() else [])
    return missing, stale


def _run_retrieve(name: str, target_org: str, project_root: Path) -> tuple[list[dict], str | None]:
    """Run sf project retrieve start for the app. Returns (files written, error)."""
    try:
        proc = subprocess.run(
            ["sf", "project", "retrieve", "start", "--metadata", f"ComputeApp:{name}",
             "--target-org", target_org, "--json"],
            capture_output=True, text=True, timeout=600, cwd=project_root,
        )
    except FileNotFoundError:
        return [], "sf CLI not found — run compute-setup"
    except subprocess.TimeoutExpired:
        return [], "sf project retrieve start timed out"
    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        data = {}
    if proc.returncode != 0:
        return [], cli_error(proc, f"sf project retrieve start exited {proc.returncode}")
    files = (data.get("result") or {}).get("files") or []
    return [
        {"filePath": f.get("filePath"), "state": f.get("state")}
        for f in files if isinstance(f, dict) and f.get("filePath")
    ], None


def _incomplete_message(name: str, destination: Path, result: dict) -> str:
    problems = []
    if result["missing"]:
        problems.append(f"is missing {', '.join(result['missing'])}")
    if result["stale"]:
        problems.append(
            f"still has {', '.join(result['stale'])} from before the retrieve (not rewritten)"
        )
    return f"Retrieve of '{name}' is incomplete: {destination} {' and '.join(problems)}."


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pre-flight validation for sf project retrieve start of a compute app."
    )
    parser.add_argument("--name", required=True, help="Compute app DeveloperName")
    parser.add_argument(
        "--target-org", required=True,
        help="Org alias or username to retrieve from",
    )
    parser.add_argument(
        "--project-dir", default=".",
        help="Directory to start looking for sfdx-project.json from (default: current directory)",
    )
    parser.add_argument("--json", dest="json_output", action="store_true")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Skip org authentication check",
    )
    parser.add_argument(
        "--verify", action="store_true",
        help="Run after the retrieve: check the app's files landed (skips the org check)",
    )
    parser.add_argument(
        "--since", type=float,
        help="With --verify: epoch seconds taken before the retrieve; files not modified "
             "since then are reported as stale (left over, not retrieved)",
    )
    parser.add_argument(
        "--execute", action="store_true",
        help="After the pre-flight passes, run sf project retrieve start and verify what "
             "landed. Use only after the developer has confirmed the write.",
    )
    args = parser.parse_args()
    if args.execute and args.verify:
        parser.error("--execute already verifies; don't combine it with --verify")

    result: dict = {
        "ok": False,
        "name": args.name,
        "org": args.target_org,
        "project_root": None,
        "destination": None,
        "will_overwrite": False,
        "existing_file_count": 0,
        "missing": [],
        "stale": [],
        "files": [],
        "error": None,
    }

    # Validate app name format
    name_error = _validate_name(args.name)
    if name_error:
        result["error"] = name_error
        _emit(result, args.json_output)
        return 1

    # Find the DX project the retrieve will run in
    project_root = _find_project_root(Path(args.project_dir))
    if project_root is None:
        result["error"] = (
            f"No Salesforce DX project found: no {SF_PROJECT_FILE} in "
            f"'{Path(args.project_dir).resolve()}' or any parent directory. "
            "Run this from your DX project, or pass --project-dir."
        )
        _emit(result, args.json_output)
        return 1
    result["project_root"] = str(project_root)

    package_dirs, pkg_error = _package_dirs(project_root)
    if pkg_error:
        result["error"] = pkg_error
        _emit(result, args.json_output)
        return 1

    # Report where the app lands and whether existing files will be replaced
    destination = _resolve_destination(args.name, package_dirs)
    result["destination"] = str(destination)
    if destination.is_dir():
        result["existing_file_count"] = _count_existing_files(destination)
        result["will_overwrite"] = result["existing_file_count"] > 0

    if args.verify:
        result["missing"], result["stale"] = _verify_destination(destination, args.since)
        if result["missing"] or result["stale"]:
            result["error"] = _incomplete_message(args.name, destination, result)
            _emit(result, args.json_output)
            return 1
        result["ok"] = True
        _emit(result, args.json_output, verified=True)
        return 0

    # Check org authentication
    if not args.dry_run:
        org = _check_org(args.target_org)
        if not org["ok"]:
            result["error"] = org["error"]
            _emit(result, args.json_output)
            return 1

    if args.execute:
        plugin_error = _check_retrieve_plugin()
        if plugin_error:
            result["error"] = plugin_error
            _emit(result, args.json_output)
            return 1
        # Taken before the retrieve so --verify can tell files it wrote from leftovers.
        since = time.time()
        result["files"], retrieve_error = _run_retrieve(args.name, args.target_org, project_root)
        if retrieve_error:
            result["error"] = (
                f"Retrieve of '{args.name}' failed: {retrieve_error} "
                f"Files may be partly written at {destination}."
            )
            _emit(result, args.json_output)
            return 1
        result["missing"], result["stale"] = _verify_destination(destination, since)
        if result["missing"] or result["stale"]:
            result["error"] = _incomplete_message(args.name, destination, result)
            _emit(result, args.json_output)
            return 1
        result["ok"] = True
        _emit(result, args.json_output, verified=True)
        return 0

    result["ok"] = True
    _emit(result, args.json_output)
    return 0


def _emit(result: dict, json_output: bool, verified: bool = False) -> None:
    if result["ok"] and verified:
        print(f"✓ '{result['name']}' retrieved into {result['destination']}", file=sys.stderr)
    elif result["ok"]:
        print(
            f"✓ Ready to retrieve '{result['name']}' from {result['org']} "
            f"into {result['destination']}",
            file=sys.stderr,
        )
        if result["will_overwrite"]:
            print(
                f"  ⚠ {result['existing_file_count']} existing file(s) there will be "
                "replaced with the org's version.",
                file=sys.stderr,
            )
    else:
        print(f"\n✗ {result['error']}", file=sys.stderr)
    if json_output:
        print(json.dumps(result))


if __name__ == "__main__":
    sys.exit(main())
