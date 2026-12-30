#!/usr/bin/env python3
"""Shared utilities for compute scripts."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

_NAME_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_]*$')


def validate_name(name: str) -> str | None:
    """Return None if name is safe for SOQL embedding, else an error message."""
    if not _NAME_RE.fullmatch(name):
        return (
            f"Invalid app name '{name}': must start with a letter and contain "
            "only letters, digits, and underscores."
        )
    return None


_REDACT = "********"
_TOKEN_RES = (
    re.compile(r"(?i)\b(bearer)\s+[^\s\"']+"),
    re.compile(r"(?i)\b(authorization:)\s*(?:\w+\s+)?[^\s\"']+"),
    re.compile(r"://[^/\s:@]+:[^/\s@]+@"),
    re.compile(r"\b00D\w{12,15}![\w.]{20,}"),
    re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+"),
    # One shape per vendor, so ordinary words that start with sk/pk/rk aren't redacted.
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{8,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
)


def scrub(text: str | None, secrets: tuple[str, ...] | list[str] = (), limit: int = 2000) -> str:
    """Make CLI output safe to relay to the agent.

    Removes each known secret value verbatim, redacts credential-shaped strings (bearer
    tokens, URL userinfo, session ids, JWTs, common API-key prefixes) and caps the length.
    """
    out = text or ""
    for secret in sorted({s for s in secrets if s}, key=len, reverse=True):
        out = out.replace(secret, _REDACT)
    for pattern in _TOKEN_RES:
        if pattern.groups == 0 and pattern.pattern.startswith("://"):
            out = pattern.sub(f"://{_REDACT}@", out)
        elif pattern.groups:
            out = pattern.sub(lambda m: f"{m.group(1)} {_REDACT}", out)
        else:
            out = pattern.sub(_REDACT, out)
    if len(out) > limit:
        out = out[:limit] + f"… [truncated {len(out) - limit} chars]"
    return out


# A credential-named key, optionally quoted (JSON, or JSON escaped inside a string), then `=` or
# `:` and its value: a quoted string, an escaped-quote string, or a bare token.
_LOG_KV_RE = re.compile(
    r"(?i)\b([\w.-]*(?:key|secret|token|passw(?:or)?d|passwd|pwd|credential|session|cookie|signature|bearer)[\w.-]*)"
    r"((?:\\?[\"'])?\s*[=:]\s*)"
    r"(?:\"(?:[^\"\\]|\\.)*\"|\\\"[^\"]*\"|'[^']*'|[^\s,;&}\]]+)"
)


def scrub_log_line(line: str | None, limit: int = 2000) -> str:
    """Scrub one runtime/build log line before it reaches the agent.

    Applies `scrub` (bearer tokens, session ids, JWTs, key prefixes, URL userinfo) and also
    redacts the value of credential-named `key=value` / `key: value` pairs, which app logs
    often contain.
    """
    out = scrub(line, limit=limit)
    return _LOG_KV_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{_REDACT}", out)


def cli_error(proc, fallback: str, secrets: tuple[str, ...] | list[str] = ()) -> str:
    """Best error message from a failed `sf ... --json` process, scrubbed for relay."""
    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError, TypeError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    msg = data.get("message") or data.get("name") or (proc.stderr or "").strip() or fallback
    return scrub(str(msg), secrets)


def find_project_root(start: Path) -> Path | None:
    """Return the nearest directory at or above start that holds sfdx-project.json."""
    here = start.resolve()
    for directory in [here, *here.parents]:
        if (directory / "sfdx-project.json").is_file():
            return directory
    return None


def check_org(target_org: str) -> dict:
    """Validate the org is authenticated. Returns {ok, error}."""
    if not isinstance(target_org, str) or not target_org.strip():
        return {"ok": False, "error": "A target org is required (alias or username)."}
    try:
        proc = subprocess.run(
            ["sf", "org", "list", "--json"],
            capture_output=True, text=True, timeout=30,
        )
    except FileNotFoundError:
        return {"ok": False, "error": "sf CLI not found — run compute-setup"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "sf org list timed out"}

    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return {"ok": False, "error": "sf org list returned invalid JSON"}

    if proc.returncode != 0:
        return {"ok": False, "error": cli_error(proc, f"sf org list exited {proc.returncode}")}

    result = data.get("result", {})
    all_orgs = result.get("scratchOrgs", []) + result.get("nonScratchOrgs", [])

    for org in all_orgs:
        if target_org in (org.get("alias", ""), org.get("username", "")):
            status = org.get("connectedStatus", "")
            if status == "Connected":
                return {"ok": True, "error": None}
            return {
                "ok": False,
                "error": (
                    f"'{target_org}' is not connected (status: {status}). "
                    f"Run: sf org login web --alias {target_org}"
                ),
            }

    return {
        "ok": False,
        "error": (
            f"Org '{target_org}' not found. "
            f"Run: sf org login web --alias {target_org}"
        ),
    }


def check_compute_plugin() -> str | None:
    """Return an error if the Compute build of deploy-retrieve isn't installed, else None."""
    try:
        proc = subprocess.run(["sf", "plugins", "--json"], capture_output=True, text=True, timeout=60)
        plugins = json.loads(proc.stdout)
    except FileNotFoundError:
        return "sf CLI not found — run compute-setup"
    except subprocess.TimeoutExpired:
        return "sf plugins timed out"
    except (json.JSONDecodeError, ValueError):
        return "sf plugins returned invalid JSON"
    for plugin in plugins if isinstance(plugins, list) else []:
        if plugin.get("name") == "@salesforce/plugin-deploy-retrieve" and "compute" in str(plugin.get("version", "")):
            return None
    return (
        "The Compute build of the deploy-retrieve plugin isn't installed. "
        "Run: sf plugins install @salesforce/plugin-deploy-retrieve@compute"
    )


TEMPLATE_COMMAND = ["sf", "template", "generate", "compute"]
TEMPLATES_INSTALL = "sf plugins install @salesforce/plugin-templates"
# What sf prints for an unknown command: bare invocation vs --help.
TEMPLATE_MISSING_MARKERS = ("is not a sf command", "command template:generate:compute not found")
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def check_template_command() -> dict:
    """Check that `sf template generate compute` exists, via its --help.

    Returns {available, error}. available=False with error=None means sf ran and doesn't
    know the command; error is set (available=None) when the check itself failed, so the
    answer is unknown rather than "missing".
    """
    try:
        proc = subprocess.run(
            [*TEMPLATE_COMMAND, "--help"], capture_output=True, text=True, timeout=30,
            encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return {"available": None, "error": "sf template generate compute --help timed out"}
    except FileNotFoundError:
        return {"available": None, "error": "sf CLI not found"}
    except OSError as exc:
        return {"available": None, "error": f"sf template generate compute --help could not run: {exc.strerror or exc}"}

    if proc.returncode == 0:
        return {"available": True, "error": None}
    output = strip_ansi(f"{proc.stdout}\n{proc.stderr}").lower()
    if any(marker in output for marker in TEMPLATE_MISSING_MARKERS):
        return {"available": False, "error": None}
    return {"available": None,
            "error": f"sf template generate compute --help exited {proc.returncode}"}


# First sf release that bundles plugin-templates with `template generate compute`.
MIN_SF_WITH_TEMPLATE = (2, 162, 6)
# A row of `sf update --available` for the stable channel: │ 2.161.16 │ stable │ ...
_STABLE_ROW_RE = re.compile(r"│\s*(\d+)\.(\d+)\.(\d+)\s*│\s*stable\s*│")


# First line of `sf --version`: @salesforce/cli/2.160.6 darwin-arm64 node-v22.1.0
_INSTALLED_RE = re.compile(r"@salesforce/cli/(\d+)\.(\d+)\.(\d+)")


def installed_sf_version() -> tuple[int, int, int] | None:
    """The installed sf version, or None when it can't be determined."""
    try:
        proc = subprocess.run(["sf", "--version"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=10,
                              stdin=subprocess.DEVNULL)
    except (subprocess.TimeoutExpired, OSError):
        return None
    if proc.returncode != 0:
        return None
    match = _INSTALLED_RE.search(strip_ansi(proc.stdout))
    return tuple(int(part) for part in match.groups()) if match else None


def stable_sf_version() -> tuple[int, int, int] | None:
    """The version the sf `stable` channel points at, or None when it can't be determined."""
    try:
        proc = subprocess.run(["sf", "update", "--available"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=10,
                              stdin=subprocess.DEVNULL)
    except (subprocess.TimeoutExpired, OSError):
        return None
    if proc.returncode != 0:
        return None
    match = _STABLE_ROW_RE.search(strip_ansi(proc.stdout))
    return tuple(int(part) for part in match.groups()) if match else None


def template_unavailable_message() -> str:
    """Guidance for a missing `sf template generate compute`, based on what the user can get.

    The plugin install works on every sf channel, so it is always offered. Updating sf is
    suggested only when the installed sf is older than the first release that bundles the
    command and the stable channel already has one. An sf that is new enough needs only the
    plugin, so the stable lookup is skipped.
    """
    base = "`sf template generate compute` is not available in this sf install."
    installed = installed_sf_version()
    if installed is not None and installed >= MIN_SF_WITH_TEMPLATE:
        return f"{base} Run `{TEMPLATES_INSTALL}`."
    stable = stable_sf_version()
    if stable is not None and stable >= MIN_SF_WITH_TEMPLATE:
        version = ".".join(str(part) for part in stable)
        return (f"{base} Update sf to {version} or later (`sf update`, or "
                f"`npm install --global @salesforce/cli` if you installed sf with npm), "
                f"or run `{TEMPLATES_INSTALL}`.")
    return f"{base} Run `{TEMPLATES_INSTALL}`."


# Shown to the developer once per session, from the preflight, before any other check.
BETA_DISCLAIMER = (
    "Elastic Compute is a beta service that is subject to the Beta Services Terms at "
    "[Agreements - Salesforce.com](https://www.salesforce.com/company/legal/customer-agreements/) or a written "
    "Unified Pilot Agreement if executed by Customer. The Non-GA Services are used in "
    "conjunction with GA Services which consume paid credits or entitlements "
    "(\u201centitlements\u201d). Any corresponding consumption of entitlements arising from "
    "Customer\u2019s use of the Non-GA Services shall not give rise to any refund or credit "
    "rights. Use of this pilot or beta service is at the Customer\u2019s sole discretion."
)
# Claude Code sets this for the commands it runs; the skills also pass the documented
# ${CLAUDE_SESSION_ID} substitution as --session-id.
SESSION_ID_ENV = "CLAUDE_CODE_SESSION_ID"
# A real id (UUID-like). An unexpanded "${CLAUDE_SESSION_ID}" or anything odd is not one.
_SESSION_ID_RE = re.compile(r"[A-Za-z0-9_-]{8,128}")


def resolve_session_id(flag_value: str | None) -> str | None:
    """The session id from --session-id, else the environment; None when neither is a real id."""
    for candidate in (flag_value, os.environ.get(SESSION_ID_ENV)):
        if candidate and _SESSION_ID_RE.fullmatch(candidate):
            return candidate
    return None


def claim_beta_disclaimer(session_id: str | None) -> str | None:
    """The disclaimer text if it hasn't been shown in this session yet, else None.

    The first call for a session creates an empty marker file in the temp directory and
    returns the text; later calls find it and return None. The file name is a hash of the
    id, so the id never appears in a path. Without a usable id, or when the marker can't be
    written, the text is returned every time: showing it twice is safe, never showing it isn't.
    """
    if session_id is None:
        return BETA_DISCLAIMER
    digest = hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:32]
    marker = Path(tempfile.gettempdir()) / f"compute-beta-disclaimer-{digest}"
    try:
        # O_EXCL makes creation atomic and refuses to follow a symlink planted at the path.
        os.close(os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        return None
    except OSError:
        pass
    return BETA_DISCLAIMER
