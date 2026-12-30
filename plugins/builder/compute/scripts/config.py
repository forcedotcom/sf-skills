#!/usr/bin/env python3
"""List, read, set and unset a compute app's config vars with sf compute.

Wraps `sf compute list|get|set|unset config` so the agent never composes the commands, and
keeps secrets out of what it sees: values of keys that look like credentials (KEY, SECRET,
TOKEN, PASSWORD, ...) or values that look like credentials are masked in every result, including the echo that `set` prints, and
`set` can read a value from an environment variable instead of the command line.

`set` and `unset` change a live app and restart it, so they only run with --confirm, after
the developer has agreed.

Exits 0 on success, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

from _utils import check_org, scrub, validate_name

MASK = "********"
_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_ENVVAR_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
# A key looks like a credential when a credential word is a whole `_`-separated segment (camelCase is
# split first). KEY, PASS and the like only count as the last segment, so CACHE_KEY_PREFIX, KEYSPACE and
# PASSTHROUGH_MODE stay readable; values that look like credentials are masked by value in _mask.
_SECRET_RE = re.compile(
    r"(?:^|_)(?:SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIALS?|BEARER|JWT|PRIVATE|CONNECTION_STRING)(?:_|$)"
    r"|(?:^|_)(?:KEY|APIKEY|PASS|PWD|DSN|CERT|AUTH|SIGNATURE)$",
    re.I)
# --from-env only reads variables the developer exported for this purpose, so it can't be used to read
# the rest of their shell environment (cloud, CI and CLI credentials) into an app's config.
ENV_PREFIX = "COMPUTE_"


def _looks_secret(key: str) -> bool:
    return bool(_SECRET_RE.search(re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key)))


def _mask(key: str, value: str) -> str:
    """Mask a value when its key looks like a credential or the value itself is credential-shaped."""
    if _looks_secret(key) or scrub(value, limit=len(value) + 1) != value:
        return MASK
    return value


def _sf(args: list[str], target_org: str, name: str,
        secrets: tuple[str, ...] = ()) -> tuple[dict, str | None]:
    """Run `sf compute <args> --name --target-org --json`. Returns (result, error)."""
    cmd = ["sf", "compute", *args, "--name", name, "--target-org", target_org, "--json"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except FileNotFoundError:
        return {}, "sf CLI not found — run compute-setup"
    except subprocess.TimeoutExpired:
        return {}, f"sf compute {' '.join(args[:2])} timed out"
    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        data = {}
    if proc.returncode != 0:
        msg = (data.get("message") or data.get("name") or proc.stderr.strip()
               or f"sf compute {' '.join(args[:2])} exited {proc.returncode}")
        # The CLI can repeat a value it was given; never relay one.
        return {}, scrub(re.sub(r"=\S+", f"={MASK}", msg), secrets)
    return data.get("result") or {}, None


def _parse_pairs(pairs: list[str], from_env: list[str]) -> tuple[dict[str, str], str | None]:
    updates: dict[str, str] = {}
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep or not _KEY_RE.match(key):
            return {}, f"'{key}' is not a valid KEY=VALUE pair (key: letters, digits, underscores)."
        if _looks_secret(key):
            return {}, (f"'{key}' looks like a credential. Don't pass its value on the command line: "
                        f"ask the developer to export it as an environment variable named "
                        f"{ENV_PREFIX}<NAME>, then use --from-env {key}={ENV_PREFIX}<NAME>.")
        updates[key] = value
    for entry in from_env:
        key, sep, var = entry.partition("=")
        if not sep or not _KEY_RE.match(key) or not var:
            return {}, f"'{entry}' is not a valid KEY=ENVVAR pair."
        if not _ENVVAR_RE.match(var) or not var.startswith(ENV_PREFIX) or var == ENV_PREFIX:
            return {}, (f"Environment variable {var} can't be used as a config source: --from-env only "
                        f"reads variables named {ENV_PREFIX}<NAME>.")
        if var not in os.environ:
            return {}, f"Environment variable {var} is not set."
        updates[key] = os.environ[var]
    return updates, None


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage a compute app's config vars.")
    parser.add_argument("action", choices=["list", "get", "set", "unset"])
    parser.add_argument("items", nargs="*", help="get/unset: KEYs. set: KEY=VALUE pairs.")
    parser.add_argument("--name", required=True, help="Compute app DeveloperName")
    parser.add_argument("--target-org", required=True, help="Org alias or username")
    parser.add_argument("--from-env", action="append", default=[], metavar="KEY=ENVVAR",
                        help="set: read KEY's value from an environment variable")
    parser.add_argument("--confirm", action="store_true",
                        help="set/unset: required; pass only after the developer has agreed")
    parser.add_argument("--json", dest="json_output", action="store_true")
    args = parser.parse_args()

    result: dict = {"ok": False, "name": args.name, "org": args.target_org,
                    "action": args.action, "keys": [], "values": {}, "error": None}

    def finish(error: str | None = None) -> int:
        result["error"] = error
        result["ok"] = error is None
        if error:
            print(f"\n✗ {error}", file=sys.stderr)
        else:
            print(f"✓ config {args.action} for '{args.name}'", file=sys.stderr)
        if args.json_output:
            print(json.dumps(result))
        return 0 if result["ok"] else 1

    name_error = validate_name(args.name)
    if name_error:
        return finish(name_error)

    mutating = args.action in ("set", "unset")
    updates: dict[str, str] = {}
    if args.action == "set":
        updates, pair_error = _parse_pairs(args.items, args.from_env)
        if pair_error or not updates:
            return finish(pair_error or "set needs at least one KEY=VALUE pair.")
        keys = list(updates)
    else:
        keys = list(dict.fromkeys(args.items))
        bad = [k for k in keys if not _KEY_RE.match(k)]
        if bad:
            return finish(f"Invalid key(s): {', '.join(bad)}.")
        if args.action in ("get", "unset") and not keys:
            return finish(f"{args.action} needs at least one KEY.")
    if mutating and not args.confirm:
        return finish(f"{args.action} changes the live app and restarts it. "
                      "Get the developer's agreement, then re-run with --confirm.")

    org = check_org(args.target_org)
    if not org["ok"]:
        return finish(org["error"])

    if args.action == "list":
        data, error = _sf(["list", "config"], args.target_org, args.name)
        values = data.get("configVars")
    elif args.action == "get":
        data, error = _sf(["get", "config", *keys], args.target_org, args.name)
        values = data.get("values")
    elif args.action == "set":
        data, error = _sf(["set", "config", *(f"{k}={v}" for k, v in updates.items())],
                          args.target_org, args.name, tuple(updates.values()))
        values = {}
    else:
        data, error = _sf(["unset", "config", *keys], args.target_org, args.name)
        values = {}
    if error:
        return finish(error)
    if args.action in ("list", "get") and not isinstance(values, dict):
        # Don't read a changed response shape as "no config vars set".
        field = "configVars" if args.action == "list" else "values"
        return finish(f"Unexpected response from `sf compute {args.action} config`: no `{field}` "
                      "object. The Compute plugin's output may have changed.")

    result["keys"] = sorted(values) if args.action in ("list", "get") else keys
    # list answers "what is set", so it carries names only; get carries values, masked.
    result["values"] = ({k: _mask(k, str(v)) for k, v in values.items()}
                        if args.action == "get" else {})
    if data.get("release") is not None:
        result["release"] = data["release"]
    return finish()


if __name__ == "__main__":
    sys.exit(main())
