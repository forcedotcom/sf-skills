#!/usr/bin/env python3
"""Compute app status observer.

Wraps read-only sf compute CLI surfaces (display, list, get build-log,
get runtime-log) and provides a --mode poll loop for post-deploy status tracking.

Log translation rules convert Heroku-specific vocabulary to neutral phrasing
before returning output to the caller. All modes return structured JSON.

Exits 0 on success (or when poll reaches a terminal ACTIVE state), 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time

from _utils import scrub, scrub_log_line

APP_TERMINAL = {"ACTIVE", "FAILED"}

LOG_TRANSLATIONS = [
    (r"\bdyno crashed\b", "the process stopped unexpectedly"),
    (r"\bformation\b", "process configuration"),
    (
        r"\bError R14 \(Memory quota exceeded\)",
        "the app ran out of memory and was restarted (consider scaling up)",
    ),
    (
        r"\bError R15 \(Memory quota vastly exceeded\)",
        "the app critically exceeded memory limits and was restarted (scale up required)",
    ),
]

_SAMPLE_RE = re.compile(r"sample#(\w+)=([^\s]+)")


def _normalize_status(value: str | None) -> str | None:
    return value.upper() if isinstance(value, str) else value


def _run_json(sf_args: list[str]) -> tuple[int, dict | None, str | None]:
    """Run sf <sf_args> --json. Returns (returncode, parsed_data_or_None, error_str_or_None)."""
    try:
        proc = subprocess.run(
            ["sf"] + sf_args + ["--json"],
            capture_output=True, text=True, timeout=60,
        )
    except FileNotFoundError:
        return 1, None, "sf CLI not found — run compute-setup"
    except subprocess.TimeoutExpired:
        return 1, None, f"sf {' '.join(sf_args)} timed out"

    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return proc.returncode, None, f"sf {sf_args[0]} returned invalid JSON"

    if proc.returncode != 0:
        err = data.get("message") or data.get("error") or f"sf {sf_args[0]} failed"
        return proc.returncode, data, err

    return 0, data, None


def _translate_line(line: str) -> tuple[str | None, list[dict]]:
    """Translate a single log line. Returns (translated_or_None, metrics_list).

    Returns (None, metrics) for sample# lines — they are extracted from the
    output stream and surfaced separately. Returns (translated, []) for all
    other lines (translation may be identical to input if no rules matched).
    """
    metrics = _SAMPLE_RE.findall(line)
    if metrics:
        return None, [{"key": k, "value": v} for k, v in metrics]

    translated = scrub_log_line(line)
    for pattern, replacement in LOG_TRANSLATIONS:
        translated = re.sub(pattern, replacement, translated, flags=re.IGNORECASE)
    return translated, []


def _translate_logs(raw_lines: list[str]) -> tuple[list[str], list[dict]]:
    out_lines: list[str] = []
    all_metrics: list[dict] = []
    for line in raw_lines:
        t_line, metrics = _translate_line(line)
        if metrics:
            all_metrics.extend(metrics)
        elif t_line is not None:
            out_lines.append(t_line)
    return out_lines, all_metrics


def cmd_display(name: str, target_org: str) -> dict:
    code, data, err = _run_json(["compute", "display", "--name", name, "--target-org", target_org, "--verbose"])
    if err:
        return {"ok": False, "name": name, "error": err}
    result = data.get("result", {})
    status = (result.get("status") or "").upper()
    build_status = ((result.get("currentBuild") or {}).get("buildStatus") or "").upper()
    has_successful_deploy = status == "ACTIVE" or build_status == "SUCCEEDED"
    return {
        "ok": True,
        "name": name,
        "status": result.get("status"),
        "statusReason": result.get("statusReason"),
        "currentBuild": result.get("currentBuild", {}),
        "externalServiceRegistered": result.get("externalServiceRegistered"),
        "has_successful_deploy": has_successful_deploy,
        "error": None,
    }


def cmd_list(target_org: str) -> dict:
    code, data, err = _run_json(["compute", "list", "--target-org", target_org])
    if err:
        return {"ok": False, "apps": [], "error": err}
    apps = data.get("result") or []
    return {
        "ok": True,
        "apps": [
            {
                "name": a.get("name"),
                "status": a.get("status"),
                "statusReason": a.get("statusReason"),
            }
            for a in apps
        ],
        "error": None,
    }


def cmd_build_output(name: str, target_org: str) -> dict:
    code, data, err = _run_json(
        ["compute", "get", "build-log", "--name", name, "--target-org", target_org]
    )
    if err:
        return {"ok": False, "name": name, "log_lines": [], "log_unavailable": None, "error": err}
    result = data.get("result") or {}
    build_status = result.get("buildStatus")
    raw = result.get("log")
    if raw is None:
        # log field absent — platform stream URL not yet available (distinct from an empty build log)
        reason = (
            f"Build log stream not yet available (build status: {build_status}). "
            "Try again in a few seconds, or run sf compute get build-log directly."
        ) if build_status else "No build log available yet."
        return {"ok": True, "name": name, "log_lines": [], "log_unavailable": reason, "error": None}
    lines = [scrub_log_line(l) for l in raw.splitlines()] if isinstance(raw, str) else []
    return {"ok": True, "name": name, "log_lines": lines, "log_unavailable": None, "error": None}


def _tail_logs(name: str, target_org: str, timeout: int = 15) -> dict:
    """Collect a bounded window of live log output via sf compute tail runtime-log.

    The timeout is the collection window — expiring it is normal, not an error.
    Whatever was written to stdout before the window closes is returned as log_lines.
    """
    try:
        proc = subprocess.Popen(
            ["sf", "compute", "tail", "runtime-log", "--name", name, "--target-org", target_org],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
    except FileNotFoundError:
        return {"ok": False, "name": name, "log_lines": [], "metrics": [], "error": "sf CLI not found — run compute-setup"}

    try:
        stdout, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, _ = proc.communicate()

    raw_lines = (stdout or "").splitlines()
    translated, metrics = _translate_logs(raw_lines)
    return {"ok": True, "name": name, "log_lines": translated, "metrics": metrics, "error": None}


def cmd_logs(name: str, target_org: str, num: int | None = None) -> dict:
    """Fetch and translate recent runtime logs. Falls back to tail for Fir apps."""
    sf_args = ["compute", "get", "runtime-log", "--name", name, "--target-org", target_org]
    if num is not None:
        sf_args += ["--num", str(num)]

    try:
        proc = subprocess.run(
            ["sf"] + sf_args,
            capture_output=True, text=True, timeout=60,
        )
    except FileNotFoundError:
        return {"ok": False, "name": name, "log_lines": [], "metrics": [], "error": "sf CLI not found — run compute-setup"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "name": name, "log_lines": [], "metrics": [], "error": "sf compute get runtime-log timed out"}

    if proc.returncode != 0:
        combined = (proc.stderr or "") + (proc.stdout or "")
        if "FirNoLogHistoryError" in combined:
            return _tail_logs(name, target_org)
        detail = combined.strip().splitlines()
        return {
            "ok": False, "name": name, "log_lines": [], "metrics": [],
            "error": scrub(detail[0]) if detail else "sf compute get runtime-log failed",
        }

    raw_lines = proc.stdout.splitlines()
    translated, metrics = _translate_logs(raw_lines)
    return {
        "ok": True,
        "name": name,
        "log_lines": translated,
        "metrics": metrics,
        "error": None,
    }


def cmd_poll(
    name: str,
    target_org: str,
    poll_interval: int = 5,
    timeout: int = 300,
    _sleep: "Callable[[float], None] | None" = None,
) -> dict:
    """Poll sf compute display until App Status is terminal.

    _sleep is injectable for testing without real time.sleep delays.
    """
    if _sleep is None:
        _sleep = time.sleep

    start = time.monotonic()
    log_lines_seen = 0
    accumulated: list[str] = []
    # Most recent build-log fetch failure, if any. Not fatal to the poll (e.g. an app that
    # failed before a build existed has no log), but surfaced so the caller can say why
    # no log came back instead of silently reporting an empty one.
    log_error: str | None = None

    while True:
        elapsed = time.monotonic() - start
        if elapsed > timeout:
            return {
                "ok": False,
                "name": name,
                "app_status": None,
                "build_status": None,
                "log_lines": accumulated,
                "log_error": log_error,
                "timed_out": True,
                "error": f"Timed out after {timeout}s waiting for {name}",
            }

        display = cmd_display(name, target_org)
        if not display["ok"]:
            return {
                "ok": False,
                "name": name,
                "app_status": None,
                "build_status": None,
                "log_lines": accumulated,
                "log_error": log_error,
                "timed_out": False,
                "error": display["error"],
            }

        build = display.get("currentBuild", {}) or {}
        # The CLI reports title case ("Active", "Failed"); compare and report upper case.
        build_status = _normalize_status(build.get("buildStatus"))
        app_status = _normalize_status(display.get("status"))

        if build_status in ("BUILDING", "SUCCEEDED", "FAILED"):
            bout = cmd_build_output(name, target_org)
            if bout["ok"]:
                new = bout["log_lines"][log_lines_seen:]
                accumulated.extend(new)
                log_lines_seen = len(bout["log_lines"])
                log_error = None
            else:
                log_error = bout["error"]

        if app_status in APP_TERMINAL:
            ok = app_status == "ACTIVE"
            error: str | None = None
            if not ok:
                error = (
                    build.get("error")
                    or display.get("statusReason")
                    or "Deploy failed"
                )
            return {
                "ok": ok,
                "name": name,
                "app_status": app_status,
                "build_status": build_status,
                "log_lines": accumulated,
                "log_error": log_error,
                "timed_out": False,
                "error": error,
            }

        _sleep(poll_interval)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compute app status observer.")
    parser.add_argument(
        "--mode",
        choices=["display", "list", "build-output", "logs", "poll"],
        required=True,
    )
    parser.add_argument("--name", help="Compute app name")
    parser.add_argument("--target-org", required=True, help="Target org alias or username")
    parser.add_argument("--num", type=int, help="Number of log lines (logs mode)")
    parser.add_argument("--poll-interval", type=int, default=5, help="Poll interval in seconds")
    parser.add_argument("--poll-timeout", type=int, default=300, help="Poll timeout in seconds")
    parser.add_argument("--json", dest="json_output", action="store_true")
    args = parser.parse_args()

    name_required = args.mode in ("display", "build-output", "logs", "poll")
    if name_required and not args.name:
        msg = f"--name is required for --mode {args.mode}"
        print(f"\n✗ {msg}", file=sys.stderr)
        if args.json_output:
            print(json.dumps({"ok": False, "error": msg}))
        return 1

    if args.mode == "display":
        result = cmd_display(args.name, args.target_org)
    elif args.mode == "list":
        result = cmd_list(args.target_org)
    elif args.mode == "build-output":
        result = cmd_build_output(args.name, args.target_org)
    elif args.mode == "logs":
        result = cmd_logs(args.name, args.target_org, args.num)
    elif args.mode == "poll":
        result = cmd_poll(args.name, args.target_org, args.poll_interval, args.poll_timeout)

    if result.get("ok"):
        if args.mode == "display":
            print(f"✓ {result['name']}: {result['status']}", file=sys.stderr)
        elif args.mode == "list":
            print(f"✓ {len(result['apps'])} app(s)", file=sys.stderr)
        elif args.mode == "poll":
            print(f"✓ {result['name']} reached {result['app_status']}", file=sys.stderr)
    else:
        print(f"\n✗ {result.get('error', 'Unknown error')}", file=sys.stderr)

    if args.json_output:
        print(json.dumps(result))

    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
