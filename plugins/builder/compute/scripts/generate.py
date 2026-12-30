#!/usr/bin/env python3
"""Wrapper for sf template generate compute.

Validates --name, --language and --contact-email, finds sfdx-project.json in the
working tree (creating a project with sf template generate project when there is
none), verifies the target directory does not already exist, then runs
sf template generate compute and reports the result as JSON. That one command
writes the app, its External Client App metadata and the .forceignore entries;
this script writes no files itself.

Exits 0 on success, 1 on any failure.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

from _utils import (TEMPLATE_MISSING_MARKERS, TEMPLATES_INSTALL, check_template_command,
                    strip_ansi, template_unavailable_message, validate_name)

SF_PROJECT_FILE = "sfdx-project.json"
# Directory-safe project name: no path separators, no leading dot, so it can't escape cwd.
_PROJECT_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# Deliberately simple: one @, no whitespace, no characters that are special in XML (<, >, &,
# quotes), and no leading '-' so the value can't be read as a flag by sf. It still accepts
# shell metacharacters such as ; | $ and backticks; that's safe because sf runs with list argv.
_EMAIL_RE = re.compile(r"(?!-)[^@\s<>&\"']+@[^@\s<>&\"']+\.[^@\s<>&\"']+")
SUPPORTED_LANGUAGES = ("node", "python")
COMPUTE_APPS_FOLDER = "computeApps"
DEFAULT_OUTPUT_BASE = Path("force-app/main/default") / COMPUTE_APPS_FOLDER
MAX_NAME_LENGTH = 80


# Where `sf template generate compute` writes the External Client App files, relative to
# the project's source folder (the parent of computeApps/).
ECA_FILES = {
    "eca": ("externalClientApps", "{name}.eca-meta.xml"),
    "global_oauth": ("extlClntAppGlobalOauthSets", "{name}.ecaGlblOauth-meta.xml"),
    "oauth_settings": ("extlClntAppOauthSettings", "{name}_oauth.ecaOauth-meta.xml"),
    "oauth_policies": ("extlClntAppOauthPolicies", "{name}_oauthPlcy.ecaOauthPlcy-meta.xml"),
}


def _eca_file_paths(out_dir: Path, name: str) -> dict[str, Path]:
    """Expected ECA file locations for an app at <source>/computeApps/<name>."""
    # A bare name or a ".."-style parent (--output-dir . or ..) has no real computeApps
    # component to step over, so resolve it before taking the parents.
    if out_dir.parent.name in ("", ".", ".."):
        out_dir = Path(os.path.abspath(out_dir))
    source_dir = out_dir.parent.parent
    return {key: source_dir / folder / pattern.format(name=name)
            for key, (folder, pattern) in ECA_FILES.items()}


def _template_name_error(name: str) -> str | None:
    """Name rules sf template generate compute adds to validate_name; None when the name passes."""
    if len(name) > MAX_NAME_LENGTH:
        return f"Invalid --name '{name}': {len(name)} characters; the limit is {MAX_NAME_LENGTH}."
    if "__" in name:
        return (f"Invalid --name '{name}': names with '__' (namespaced names) aren't supported. "
                "Use letters, digits and single underscores.")
    if name.endswith("_"):
        return f"Invalid --name '{name}': a name can't end with an underscore."
    return None


def _output_dir_error(output_dir: str | None) -> str | None:
    """sf template generate compute only writes ECA files when its folder is named computeApps."""
    if output_dir is None or Path(os.path.abspath(output_dir)).name == COMPUTE_APPS_FOLDER:
        return None
    return (f"Invalid --output-dir '{output_dir}': it must be the {COMPUTE_APPS_FOLDER} folder "
            f"(for example force-app/main/default/{COMPUTE_APPS_FOLDER}); the app is created inside it.")


def _failure_message(proc: subprocess.CompletedProcess) -> str:
    """Best error text from a failed sf run: the --json message, else stderr, else the exit code."""
    try:
        message = json.loads(proc.stdout).get("message")
    except (json.JSONDecodeError, ValueError, AttributeError, TypeError):
        message = None
    text = strip_ansi(message or proc.stderr or "").strip()
    return text or f"sf template generate compute exited {proc.returncode}"


def _find_sfdx_project(start: Path | None = None) -> Path | None:
    here = (start or Path.cwd()).resolve()
    for directory in [here, *here.parents]:
        candidate = directory / SF_PROJECT_FILE
        if candidate.exists():
            return candidate
        if directory == directory.parent:
            break
    return None


def _create_project(project_name: str, base_dir: Path) -> dict:
    """Run sf template generate project to create <base_dir>/<project_name>.

    Returns {ok, project_dir, sfdx_project, error}.
    """
    project_dir = base_dir / project_name
    if project_dir.exists():
        return {"ok": False, "project_dir": str(project_dir), "sfdx_project": None,
                "error": (f"No sfdx-project.json found, and {project_dir} already exists so a "
                          "project can't be created there. Run from your Salesforce DX project, "
                          "or pass --project-name to pick a different project directory.")}
    cmd = ["sf", "template", "generate", "project", "--name", project_name, "--output-dir", str(base_dir)]
    print(f"  No {SF_PROJECT_FILE} found — running: {shlex.join(cmd)}", file=sys.stderr)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60,
                              stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return {"ok": False, "project_dir": str(project_dir), "sfdx_project": None,
                "error": "sf CLI not found. Run compute-setup to verify your environment."}
    except subprocess.TimeoutExpired:
        return {"ok": False, "project_dir": str(project_dir), "sfdx_project": None,
                "error": "sf template generate project timed out after 60 seconds."}
    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip() or f"exited {proc.returncode}"
        return {"ok": False, "project_dir": str(project_dir), "sfdx_project": None,
                "error": f"sf template generate project failed: {detail}"}
    sfdx_project = project_dir / SF_PROJECT_FILE
    if not sfdx_project.exists():
        return {"ok": False, "project_dir": str(project_dir), "sfdx_project": None,
                "error": f"sf template generate project succeeded but {sfdx_project} was not created."}
    return {"ok": True, "project_dir": str(project_dir), "sfdx_project": str(sfdx_project),
            "error": None}


def _output_dir(name: str, output_base: Path | None = None) -> Path:
    return (output_base or DEFAULT_OUTPUT_BASE) / name


def check_eca_exists(name: str, target_org: str) -> dict:
    """Query the org for an ExternalClientApplication with this name.

    Returns {ok, exists, error}.
    ok=False means the query itself failed (auth error, sf not found, etc.)
    ok=True, exists=True means the ECA already exists in the org.
    ok=True, exists=False means it does not exist and safe to create.
    """
    name_err = validate_name(name)
    if name_err:
        return {"ok": False, "exists": False, "error": name_err}

    soql = f"SELECT DeveloperName FROM ExternalClientApplication WHERE DeveloperName='{name}'"
    cmd = [
        "sf", "data", "query",
        "--query", soql,
        "--target-org", target_org,
        "--json",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except FileNotFoundError:
        return {"ok": False, "exists": False,
                "error": "sf CLI not found — run compute-setup"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "exists": False,
                "error": "sf data query timed out checking for existing ECA"}
    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return {"ok": False, "exists": False,
                "error": f"sf data query returned invalid JSON: {proc.stdout[:200]}"}
    if proc.returncode != 0:
        msg = (data.get("message") or data.get("name") or
               proc.stderr.strip() or f"sf data query exited {proc.returncode}")
        return {"ok": False, "exists": False, "error": msg}
    records = data.get("result", {}).get("records", [])
    return {"ok": True, "exists": bool(records), "error": None}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Scaffold a new Compute service via sf template generate compute."
    )
    parser.add_argument("--name", required=True, help="Service name (PascalCase)")
    parser.add_argument(
        "--language",
        required=True,
        choices=list(SUPPORTED_LANGUAGES),
        help="Service language: node or python",
    )
    parser.add_argument("--output-dir",
                        help=f"Override the {COMPUTE_APPS_FOLDER} folder the app is created in")
    parser.add_argument("--project-name",
                        help="Name for the Salesforce DX project created when none is found "
                             "(default: --name)")
    parser.add_argument("--contact-email", required=True,
                        help="Contact email for the External Client App metadata")
    parser.add_argument("--target-org",
                        help="Org alias or username — required when --check-eca is set")
    parser.add_argument("--check-eca", action="store_true",
                        help="Query --target-org for an existing ECA before scaffolding; "
                             "fail if one already exists")
    parser.add_argument("--json", dest="json_output", action="store_true",
                        help="Output JSON result to stdout")
    parser.add_argument("--dry-run", action="store_true",
                        help="Validate inputs without running sf template generate compute")
    args = parser.parse_args()

    result: dict = {
        "ok": False,
        "name": args.name,
        "language": args.language,
        "output_dir": None,
        "sfdx_project": None,
        "created_project": False,
        "eca_files": None,
        "error": None,
    }

    name_err = (validate_name(args.name) or _template_name_error(args.name)
                or _output_dir_error(args.output_dir))
    if name_err:
        result["error"] = name_err
        print(f"\n✗ {name_err}", file=sys.stderr)
        if args.json_output:
            print(json.dumps(result))
        return 1

    if not _EMAIL_RE.fullmatch(args.contact_email):
        msg = (f"Invalid --contact-email '{args.contact_email}': expected an address like "
               "name@example.com.")
        result["error"] = msg
        print(f"\n✗ {msg}", file=sys.stderr)
        if args.json_output:
            print(json.dumps(result))
        return 1

    if args.check_eca and not args.target_org:
        msg = "--check-eca requires --target-org"
        result["error"] = msg
        print(f"\n✗ {msg}", file=sys.stderr)
        if args.json_output:
            print(json.dumps(result))
        return 1

    # Fail before any side effect (org query, project creation) when sf can't scaffold at all.
    # An inconclusive check (available is None) doesn't block; the real run reports its own error.
    if check_template_command()["available"] is False:
        result["error"] = template_unavailable_message()
        print(f"\n✗ {result['error']}", file=sys.stderr)
        if args.json_output:
            print(json.dumps(result))
        return 1

    if args.check_eca:
        print(f"  Checking for existing ECA '{args.name}' in {args.target_org}…",
              file=sys.stderr)
        eca_check = check_eca_exists(args.name, args.target_org)
        if not eca_check["ok"]:
            msg = f"ECA check failed: {eca_check['error']}"
            result["error"] = msg
            print(f"\n✗ {msg}", file=sys.stderr)
            if args.json_output:
                print(json.dumps(result))
            return 1
        if eca_check["exists"]:
            msg = (
                f"An ExternalClientApplication named '{args.name}' already exists in "
                f"{args.target_org}. Use the existing ECA or choose a different app name."
            )
            result["error"] = msg
            result["eca_exists"] = True
            print(f"\n✗ {msg}", file=sys.stderr)
            if args.json_output:
                print(json.dumps(result))
            return 1
        print(f"✓ No existing ECA found — safe to scaffold", file=sys.stderr)

    # Find the project, or create one. Creating is skipped under --dry-run.
    sfdx_project = _find_sfdx_project()
    project_root = sfdx_project.parent if sfdx_project else None
    # True when the project is a subdirectory of the cwd (created or reused below), so
    # paths and the sf template generate compute cwd must resolve against it.
    project_below_cwd = False
    if sfdx_project is None:
        project_name = args.project_name or args.name
        if not _PROJECT_NAME_RE.fullmatch(project_name) or ".." in project_name:
            result["error"] = (
                f"Invalid --project-name '{project_name}': use letters, digits, '.', '_' or '-', "
                "starting with a letter or digit."
            )
            print(f"\n✗ {result['error']}", file=sys.stderr)
            if args.json_output:
                print(json.dumps(result))
            return 1
        # A previous run that failed after creating the project leaves it here; reuse it
        # so a retry doesn't need a second project.
        leftover = Path.cwd() / project_name / SF_PROJECT_FILE
        if leftover.exists():
            sfdx_project = leftover
            project_root = leftover.parent
            project_below_cwd = True
            print(f"✓ Reusing the project from an earlier run at {project_root}", file=sys.stderr)
    if sfdx_project is None:
        if args.dry_run:
            result["ok"] = True
            print(
                f"✓ dry-run: no {SF_PROJECT_FILE} found — would run sf template generate project "
                f"--name {project_name}, then sf template generate compute "
                f"--name {args.name} --language {args.language}",
                file=sys.stderr,
            )
            if args.json_output:
                print(json.dumps(result))
            return 0
        created = _create_project(project_name, Path.cwd())
        if not created["ok"]:
            result["error"] = created["error"]
            print(f"\n✗ {created['error']}", file=sys.stderr)
            if args.json_output:
                print(json.dumps(result))
            return 1
        sfdx_project = Path(created["sfdx_project"])
        project_root = sfdx_project.parent
        result["created_project"] = True
        project_below_cwd = True
        print(f"✓ Created Salesforce DX project at {project_root}", file=sys.stderr)

    result["sfdx_project"] = str(sfdx_project)
    print(f"✓ sfdx-project.json found ({sfdx_project.parent})", file=sys.stderr)

    custom_base = Path(args.output_dir) if args.output_dir else None
    out_dir = _output_dir(args.name, custom_base)
    # A project created or reused above is not the cwd, and a project found in a parent of
    # the cwd isn't either, so the default folder resolves against the project root; a
    # custom relative --output-dir resolves against the cwd, as the developer typed it.
    project_is_elsewhere = project_below_cwd or (
        custom_base is None and project_root.resolve() != Path.cwd().resolve())
    run_in_project_root = not out_dir.is_absolute() and project_is_elsewhere
    if run_in_project_root:
        out_dir = project_root / out_dir
    result["output_dir"] = str(out_dir)

    if out_dir.exists():
        msg = (
            f"Directory {out_dir} already exists. "
            "sf template generate compute does not overwrite an existing app. "
            "Choose a different name or remove the existing directory first."
        )
        result["error"] = msg
        print(f"\n✗ {msg}", file=sys.stderr)
        if args.json_output:
            print(json.dumps(result))
        return 1

    if args.dry_run:
        result["ok"] = True
        print(
            f"✓ dry-run: would run sf template generate compute "
            f"--name {args.name} --language {args.language}",
            file=sys.stderr,
        )
        if args.json_output:
            print(json.dumps(result))
        return 0

    cmd = [
        "sf", "template", "generate", "compute",
        "--name", args.name,
        "--compute-language", args.language,
        "--compute-contact-email", args.contact_email,
        # The command takes the computeApps folder; it appends the app name itself.
        "--output-dir", str(out_dir.parent),
        "--json",
    ]

    print(f"  Running: {shlex.join(cmd)}", file=sys.stderr)

    def fail(msg: str) -> int:
        result["error"] = msg
        print(f"\n✗ {msg}", file=sys.stderr)
        if args.json_output:
            print(json.dumps(result))
        return 1

    def fail_with_leftovers(msg: str, timed_out: bool = False) -> int:
        # sf may have created part of the app before it failed, and the retry would then stop
        # at the "already exists" check above. After a timeout sf can still be running (only
        # its direct child is killed), so the directory may not exist yet.
        target = shlex.quote(str(out_dir))
        if timed_out:
            hint = f"sf may still be running; once it stops, remove {target} if it exists before retrying."
        elif out_dir.exists():
            hint = f"{target} was left behind; remove it before retrying."
        else:
            return fail(msg)
        msg = msg.rstrip()
        return fail(msg + ("" if msg.endswith((".", "!", "?")) else ".") + " " + hint)

    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
            cwd=project_root if run_in_project_root else None,
        )
    except FileNotFoundError:
        return fail("sf CLI not found. Run compute-setup to verify your environment.")
    except subprocess.TimeoutExpired:
        return fail_with_leftovers("sf template generate compute timed out after 60 seconds.",
                                   timed_out=True)

    if proc.returncode != 0:
        # The early check normally catches a missing command; this is the fallback for when
        # --help passed but the real run still reports it missing.
        seen = strip_ansi(f"{proc.stdout}\n{proc.stderr}").lower()
        if any(marker in seen for marker in TEMPLATE_MISSING_MARKERS):
            return fail(template_unavailable_message())
        return fail_with_leftovers(_failure_message(proc))

    eca_paths = _eca_file_paths(out_dir, args.name)
    missing = [str(p) for p in eca_paths.values() if not p.is_file()]
    if missing:
        return fail("sf template generate compute succeeded but did not write the External "
                    "Client App files: " + ", ".join(missing) + f". Remove {out_dir}, update the "
                    f"templates plugin (`{TEMPLATES_INSTALL}`) and retry.")

    result["eca_files"] = {key: str(path) for key, path in eca_paths.items()}
    result["ok"] = True
    print(f"✓ {args.name} scaffolded at {out_dir}", file=sys.stderr)
    print(f"✓ ECA metadata written under {out_dir.parent.parent}", file=sys.stderr)
    if args.json_output:
        print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
