#!/usr/bin/env python3
"""Check sf CLI and @salesforce/plugin-compute are installed and Compute is enabled in the org.

Also reports whether `sf template generate compute` (used to scaffold apps) is available.
That is a warning only: it never changes the exit code, because deploying and observing
apps don't need it.

Shows the Elastic Compute beta disclaimer first, once per session (see claim_beta_disclaimer).

Exits 0 if all checks pass, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys

from _utils import (TEMPLATES_INSTALL, check_template_command as _check_template_command,
                    claim_beta_disclaimer, resolve_session_id, template_unavailable_message)

PLUGIN_NAME = "@salesforce/plugin-compute"
MIN_PLUGIN_VERSION = (0, 5, 0)
CONNECT_COMPUTE_ENDPOINT = "/services/data/v68.0/connect/compute"

SF_INSTALL = "npm install --global @salesforce/cli"
PLUGIN_INSTALL = f"sf plugins install {PLUGIN_NAME}"


def _parse_version(v: str) -> tuple[int, ...] | None:
    """Parse a semver string to a tuple of ints. Returns None if unparseable."""
    try:
        return tuple(int(x) for x in v.split("."))
    except (ValueError, AttributeError):
        return None


def _check_sf() -> bool:
    return shutil.which("sf") is not None


def _check_plugin() -> dict:
    """Return {found, version, version_ok, error}.

    error is set when sf itself failed, not when the plugin is absent.
    """
    try:
        result = subprocess.run(
            ["sf", "plugins", "--json"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        return {"found": False, "version": None, "version_ok": False,
                "error": "sf plugins timed out — sf CLI may be broken"}
    except FileNotFoundError:
        return {"found": False, "version": None, "version_ok": False,
                "error": "sf CLI not found"}

    if result.returncode != 0:
        return {"found": False, "version": None, "version_ok": False,
                "error": f"sf plugins exited {result.returncode} — sf CLI may be broken"}

    try:
        plugins = json.loads(result.stdout)
        match = next((p for p in plugins if p.get("name") == PLUGIN_NAME), None)
        found = match is not None
        version: str | None = match.get("version") if match else None
        parsed = _parse_version(version) if version else None
        version_ok = parsed is not None and parsed >= MIN_PLUGIN_VERSION
        return {"found": found, "version": version, "version_ok": version_ok, "error": None}
    except (json.JSONDecodeError, TypeError):
        return {"found": False, "version": None, "version_ok": False,
                "error": "sf plugins returned invalid JSON — sf CLI may be broken"}


def _check_compute_enabled(target_org: str) -> dict:
    """Check whether Compute is enabled in the org via the Connect API.

    Returns {enabled, error}. error is set when the check itself failed (auth,
    CLI error) — distinct from enabled=False (org doesn't have Compute on).
    """
    try:
        proc = subprocess.run(
            ["sf", "api", "request", "rest", CONNECT_COMPUTE_ENDPOINT,
             "--target-org", target_org, "--json"],
            capture_output=True, text=True, timeout=30,
        )
    except subprocess.TimeoutExpired:
        return {"enabled": False, "error": "sf api request rest timed out checking Compute status"}
    except FileNotFoundError:
        return {"enabled": False, "error": "sf CLI not found"}

    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return {"enabled": False, "error": "Compute status check returned invalid JSON"}

    if proc.returncode != 0:
        msg = (data.get("message") or data.get("name") or
               f"Compute status check failed (exit {proc.returncode})")
        return {"enabled": False, "error": msg}

    # sf api request rest --json returns {"result": {"statusCode", "headers", "body"}};
    # the Compute flags live under body["capabilities"].
    result = data.get("result") or data
    body = result.get("body") or result
    caps = body.get("capabilities") or body
    # computeEnabled is the enablement flag. orgHasCompute is a separate capability
    # and must not turn a computeEnabled=false org into a pass.
    enabled = caps.get("computeEnabled") is True
    return {"enabled": enabled, "error": None}


def main() -> int:
    parser = argparse.ArgumentParser(description="Compute plugin setup checker.")
    parser.add_argument("--target-org", required=True,
                        help="Target org alias or username for Compute enablement check")
    parser.add_argument("--session-id",
                        help="Current session id; the beta disclaimer is shown once per session")
    parser.add_argument("--json", dest="json_output", action="store_true",
                        help="Output JSON result to stdout")
    args = parser.parse_args()

    # First thing, so it shows even when a later check fails.
    beta_disclaimer = claim_beta_disclaimer(resolve_session_id(args.session_id))
    if beta_disclaimer:
        print(f"\n{beta_disclaimer}\n", file=sys.stderr)

    sf_installed = _check_sf()
    plugin_check = (_check_plugin() if sf_installed
                    else {"found": False, "version": None, "version_ok": False, "error": None})
    plugin_installed = plugin_check["found"]
    plugin_version: str | None = plugin_check.get("version")
    plugin_version_ok: bool = plugin_check.get("version_ok", False)
    plugin_error = plugin_check["error"]

    missing: list[str] = []
    install_commands: dict[str, str] = {}
    error: str | None = None
    compute_enabled: bool = False
    compute_error: str | None = None

    if not sf_installed:
        missing.append("sf")
        install_commands["sf"] = SF_INSTALL
        print("\n✗ sf CLI not found.", file=sys.stderr)
        print(f"  Install: {SF_INSTALL}", file=sys.stderr)
    else:
        print("✓ sf CLI", file=sys.stderr)
        if plugin_error:
            error = plugin_error
            print(f"\n✗ Could not check plugin: {plugin_error}", file=sys.stderr)
        elif not plugin_installed:
            missing.append(PLUGIN_NAME)
            install_commands[PLUGIN_NAME] = PLUGIN_INSTALL
            print(f"\n✗ {PLUGIN_NAME} not installed.", file=sys.stderr)
            print(f"  Install: {PLUGIN_INSTALL}", file=sys.stderr)
        else:
            version_str = f" ({plugin_version})" if plugin_version else ""
            print(f"✓ {PLUGIN_NAME}{version_str}", file=sys.stderr)
            if not plugin_version_ok:
                min_str = ".".join(str(x) for x in MIN_PLUGIN_VERSION)
                print(f"  ⚠ Plugin version {plugin_version or 'unknown'} is below minimum "
                      f"{min_str}. Run: sf plugins install {PLUGIN_NAME}", file=sys.stderr)

    # Scaffolding needs this command; a missing one is a warning, not a setup failure.
    template_available: bool | None = None
    template_guidance: str | None = None
    if sf_installed:
        template_check = _check_template_command()
        template_available = template_check["available"]
        if template_available:
            print("✓ sf template generate compute", file=sys.stderr)
        elif template_available is False:
            print("\n⚠ `sf template generate compute` is not available — scaffolding a new app "
                  "needs it.", file=sys.stderr)
            template_guidance = template_unavailable_message()
            print(f"  {template_guidance}", file=sys.stderr)
        else:
            print(f"\n⚠ Could not check `sf template generate compute`: {template_check['error']}",
                  file=sys.stderr)

    # Only check org if tooling is fully present
    if sf_installed and plugin_installed and not plugin_error:
        org_check = _check_compute_enabled(args.target_org)
        compute_enabled = org_check["enabled"]
        compute_error = org_check["error"]
        if compute_error:
            print(f"\n✗ Could not check Compute status: {compute_error}", file=sys.stderr)
        elif not compute_enabled:
            print(f"\n✗ Compute is not enabled in org '{args.target_org}'.", file=sys.stderr)
            print("  To enable: deploy ElasticCompute settings metadata with "
                  "enableElasticCompute set to true.", file=sys.stderr)
        else:
            print(f"✓ Compute enabled in org '{args.target_org}'", file=sys.stderr)

    ok = (sf_installed and plugin_installed and not plugin_error
          and compute_enabled and not compute_error)

    result = {
        "ok": ok,
        "beta_disclaimer": beta_disclaimer,
        "sf_installed": sf_installed,
        "plugin_installed": plugin_installed,
        "plugin_version": plugin_version,
        "plugin_version_ok": plugin_version_ok,
        "compute_enabled": compute_enabled,
        "template_command_available": template_available,
        "template_command_install": (TEMPLATES_INSTALL if template_available is False
                                     else None),
        "template_command_guidance": template_guidance,
        "missing": missing,
        "install_commands": install_commands,
        "error": error or compute_error,
    }

    if args.json_output:
        print(json.dumps(result))

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
