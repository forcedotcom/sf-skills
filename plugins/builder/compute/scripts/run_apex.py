#!/usr/bin/env python3
"""Run an anonymous Apex file against an org with sf apex run.

compute-invoke calls this after the developer confirms the generated snippet, so the
agent never composes the `sf apex run` command itself. Checks the file and the org
first, then returns the compile or runtime outcome as JSON.

Exits 0 when the Apex compiled and ran, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from _utils import check_org, cli_error, scrub

_LOG_LINE_RE = re.compile(r"^\d{2}:\d{2}:\d{2}\.\d+ \(\d+\)\|")
_KEEP_EVENTS = ("|USER_DEBUG|", "|EXCEPTION_THROWN|", "|FATAL_ERROR|")
MAX_LOG_CHARS = 8000


def _filter_logs(raw: str) -> tuple[str, bool]:
    """Keep what the developer asked the Apex to print (and its failures), scrubbed and capped.

    The full debug log carries internals (SOQL text, callout bodies, headers) that the agent
    has no need to read, so only USER_DEBUG, EXCEPTION_THROWN and FATAL_ERROR events and their
    continuation lines come back. Returns (logs, truncated).
    """
    kept: list[str] = []
    keeping = False
    for line in (raw or "").splitlines():
        if _LOG_LINE_RE.match(line):
            keeping = any(event in line for event in _KEEP_EVENTS)
        if keeping:
            kept.append(line)
    text = scrub("\n".join(kept), limit=MAX_LOG_CHARS)
    return text, len(text) < len("\n".join(kept))


def _run_apex(apex_file: Path, target_org: str) -> dict:
    """Run the file. Returns {ok, error, logs}."""
    try:
        proc = subprocess.run(
            ["sf", "apex", "run", "--file", str(apex_file.resolve()), "--target-org", target_org, "--json"],
            capture_output=True, text=True, timeout=300,
        )
    except FileNotFoundError:
        return {"ok": False, "error": "sf CLI not found — run compute-setup", "logs": ""}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "sf apex run timed out", "logs": ""}

    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        data = {}
    result = data.get("result") if isinstance(data.get("result"), dict) else {}
    logs, truncated = _filter_logs(result.get("logs") or "")

    if result and result.get("compiled") is False:
        where = f" (line {result['line']}, column {result['column']})" if (result.get("line") or -1) > 0 else ""
        return {"ok": False, "error": scrub(f"Compile error{where}: {result.get('compileProblem')}"),
                "logs": logs, "logs_truncated": truncated}
    if result and result.get("success") is False:
        detail = result.get("exceptionMessage") or "the Apex threw an unhandled exception"
        stack = result.get("exceptionStackTrace")
        return {"ok": False, "error": scrub(f"{detail}\n{stack}" if stack else str(detail)),
                "logs": logs, "logs_truncated": truncated}
    if proc.returncode != 0:
        return {"ok": False, "error": cli_error(proc, f"sf apex run exited {proc.returncode}"),
                "logs": logs, "logs_truncated": truncated}
    return {"ok": True, "error": None, "logs": logs, "logs_truncated": truncated}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run an anonymous Apex file against an org.")
    parser.add_argument("--file", required=True, help="Path to the .apex file to run")
    parser.add_argument("--target-org", required=True, help="Org alias or username")
    parser.add_argument("--json", dest="json_output", action="store_true")
    args = parser.parse_args()

    apex_file = Path(args.file)
    result: dict = {"ok": False, "file": str(apex_file), "org": args.target_org,
                    "logs": "", "logs_truncated": False, "error": None}

    if apex_file.suffix != ".apex" or not apex_file.is_file():
        result["error"] = f"'{apex_file}' is not an existing .apex file."
    else:
        org = check_org(args.target_org)
        if not org["ok"]:
            result["error"] = org["error"]
        else:
            result.update(_run_apex(apex_file, args.target_org))

    if result["ok"]:
        print(f"✓ Ran {apex_file} against {args.target_org}", file=sys.stderr)
    else:
        print(f"\n✗ {result['error']}", file=sys.stderr)
    if args.json_output:
        print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
