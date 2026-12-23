#!/usr/bin/env python3
"""Stream sf compute tail runtime-log for a fixed window after an Apex invocation.

Runs `sf compute tail runtime-log` as a subprocess, captures lines for
--duration seconds (default 30), then exits. Designed to be called
immediately after `sf apex run` so the developer sees the app's response
without having to correlate two disconnected commands manually.

Every line is scrubbed of credential-shaped values before it is printed or returned.

Exits 0 on clean stop (timeout reached or clean EOF), 1 on error.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from _utils import scrub_log_line, validate_name


def _stream(proc: subprocess.Popen, lines: list[str]) -> None:
    """Read stdout from proc line-by-line into lines until EOF."""
    for raw in proc.stdout:
        line = scrub_log_line(raw.rstrip("\n"))
        lines.append(line)
        print(line, file=sys.stderr)


def tail_logs(name: str, target_org: str, duration: int) -> dict:
    """Stream runtime log for duration seconds. Returns {ok, lines, error}."""
    name_error = validate_name(name)
    if name_error:
        return {"ok": False, "lines": [], "error": name_error}
    cmd = [
        "sf", "compute", "tail", "runtime-log",
        "--name", name,
        "--target-org", target_org,
    ]
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
    except FileNotFoundError:
        return {"ok": False, "lines": [], "error": "sf CLI not found — run compute-setup"}

    lines: list[str] = []
    reader = threading.Thread(target=_stream, args=(proc, lines), daemon=True)
    reader.start()

    print(f"  streaming runtime log for {duration}s…", file=sys.stderr)
    time.sleep(duration)

    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()

    reader.join(timeout=2)

    return {"ok": True, "lines": lines, "error": None}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Stream compute app runtime log for a fixed window."
    )
    parser.add_argument("--name", required=True, help="Compute app name")
    parser.add_argument("--target-org", required=True, help="Org alias or username")
    parser.add_argument("--duration", type=int, default=30,
                        help="Seconds to stream (default: 30)")
    parser.add_argument("--json", dest="json_output", action="store_true",
                        help="Output JSON result to stdout")
    args = parser.parse_args()

    result = tail_logs(args.name, args.target_org, args.duration)

    if args.json_output:
        print(json.dumps(result))

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
