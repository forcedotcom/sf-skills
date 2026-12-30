#!/usr/bin/env python3
"""Pre-flight validation and command builder for sf compute scale.

Validates a proposed scale target against the app's actual current
formation (process types and sizes), verifies the target process type
exists, validates the proposed size against the known Fir dyno table,
and caps the instance count at the Fir limit (255). Also exposes a
helper for computing a recommended count from a load multiplier.

Does NOT run sf compute scale unless asked: the SKILL validates, gets the
developer's confirmation, then calls this script again with --execute, which runs
`sf compute scale` itself. The agent never composes that command.

Exits 0 when validation passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys

from _utils import check_org, cli_error, scrub, validate_name

# Fir dyno size catalogue.  Key: identifier string the CLI accepts.
# Value: (vcpus, ram_gb, family)
DYNO_SIZES: dict[str, tuple[int, int, str]] = {
    # Classic
    "dyno-1c-0.5gb": (1, 0, "Classic"),   # stored as 0 to sort below 1
    "dyno-2c-1gb":   (2, 1, "Classic"),
    # General Purpose
    "dyno-1c-4gb":   (1, 4,  "General Purpose"),
    "dyno-2c-8gb":   (2, 8,  "General Purpose"),
    "dyno-4c-16gb":  (4, 16, "General Purpose"),
    "dyno-8c-32gb":  (8, 32, "General Purpose"),
    "dyno-16c-64gb": (16, 64, "General Purpose"),
    # Compute (dyno family — higher vCPU:RAM ratio)
    "dyno-2c-4gb":   (2, 4,  "Compute"),
    "dyno-4c-8gb":   (4, 8,  "Compute"),
    "dyno-8c-16gb":  (8, 16, "Compute"),
    "dyno-16c-32gb": (16, 32, "Compute"),
    "dyno-32c-64gb": (32, 64, "Compute"),
    # Memory (higher RAM:vCPU ratio)
    "dyno-1c-8gb":   (1, 8,   "Memory"),
    "dyno-2c-16gb":  (2, 16,  "Memory"),
    "dyno-4c-32gb":  (4, 32,  "Memory"),
    "dyno-8c-64gb":  (8, 64,  "Memory"),
    "dyno-16c-128gb": (16, 128, "Memory"),
}

MAX_DYNO_COUNT = 255


def _get_formation(name: str, target_org: str) -> dict:
    """Fetch the app's current formation via sf compute display --json.

    Returns {ok, process_types: [{type, size, count}], error}.
    """
    try:
        proc = subprocess.run(
            ["sf", "compute", "display", "--name", name, "--target-org", target_org, "--verbose", "--json"],
            capture_output=True, text=True, timeout=60,
        )
    except FileNotFoundError:
        return {"ok": False, "process_types": [], "error": "sf CLI not found — run compute-setup"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "process_types": [], "error": "sf compute display timed out"}

    try:
        data = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return {"ok": False, "process_types": [], "error": "sf compute display returned invalid JSON"}

    if proc.returncode != 0:
        err = data.get("message") or data.get("error") or "sf compute display failed"
        return {"ok": False, "process_types": [], "error": scrub(str(err))}

    result = data.get("result") or {}
    # formation is a list of {type, dynoSize, quantity} objects (dynoSize is the canonical field;
    # fall back to size for forward-compatibility if the shape ever changes)
    raw_formation = result.get("formation") or []
    process_types = [
        {
            "type": entry.get("type", "web"),
            "size": entry.get("dynoSize") or entry.get("size") or "",
            "count": entry.get("quantity", 1),
        }
        for entry in raw_formation
    ]
    return {"ok": True, "process_types": process_types, "error": None}


def _run_scale(name: str, org: str, process_type: str, count: int | None, size: str | None) -> str | None:
    """Run `sf compute scale` as an argv list (no shell). Returns an error message or None."""
    cmd = ["sf", "compute", "scale", "--process-type", process_type]
    if count is not None:
        cmd += ["--quantity", str(count)]
    if size is not None:
        cmd += ["--size", size]
    cmd += ["--name", name, "--target-org", org, "--json"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except FileNotFoundError:
        return "sf CLI not found — run compute-setup"
    except subprocess.TimeoutExpired:
        return "sf compute scale timed out"
    if proc.returncode == 0:
        return None
    return cli_error(proc, f"sf compute scale exited {proc.returncode}")


def _validate_size(size: str) -> str | None:
    """Return error message if size is unknown, else None."""
    if size not in DYNO_SIZES:
        valid = ", ".join(sorted(DYNO_SIZES))
        return (
            f"'{size}' is not a known Fir dyno size. "
            f"Valid sizes: {valid}. "
            "Note: the CLI's own error message is authoritative if this list is stale."
        )
    return None


def _validate_count(count: int) -> str | None:
    """Return error message if count is out of range, else None."""
    if count < 1:
        return "Count must be at least 1."
    if count > MAX_DYNO_COUNT:
        return (
            f"Count {count} exceeds the Fir per-process-type limit of {MAX_DYNO_COUNT}. "
            f"Use {MAX_DYNO_COUNT} as the maximum."
        )
    return None


SYMPTOMS = ("memory-pressure", "cpu-pressure", "volume-increase", "generic-slow")


def recommended_count(current_count: int, multiplier: float) -> int:
    """Return ceil(current_count * multiplier), capped at MAX_DYNO_COUNT."""
    raw = math.ceil(current_count * multiplier)
    return min(raw, MAX_DYNO_COUNT)


def _next_size_in_family(current_size: str, target_family: str) -> str | None:
    """Return the smallest size in target_family with >= RAM and >= vCPU as current_size.

    Returns None if current_size is unknown or no larger size exists in the family.
    """
    if current_size not in DYNO_SIZES:
        return None
    cur_vcpu, cur_ram, _ = DYNO_SIZES[current_size]
    candidates = [
        (vcpu, ram, key)
        for key, (vcpu, ram, fam) in DYNO_SIZES.items()
        if fam == target_family and ram >= cur_ram and vcpu >= cur_vcpu and key != current_size
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda t: (t[1], t[0]))  # smallest RAM first, then vCPU
    return candidates[0][2]


def _step_up_within_family(current_size: str) -> str | None:
    """Return the next larger size within the same family, or None if already at max."""
    if current_size not in DYNO_SIZES:
        return None
    cur_vcpu, cur_ram, cur_family = DYNO_SIZES[current_size]
    candidates = [
        (vcpu, ram, key)
        for key, (vcpu, ram, fam) in DYNO_SIZES.items()
        if fam == cur_family and (ram > cur_ram or vcpu > cur_vcpu)
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda t: (t[1], t[0]))
    return candidates[0][2]


def _metrics_confirm_memory_pressure(metrics: list[dict]) -> bool:
    """Return True if metrics show memory usage near or over the current dyno's RAM."""
    for m in metrics:
        key = m.get("key", "")
        if key in ("memory_rss", "memory_total"):
            try:
                val_mb = float(m.get("value", 0))
                # Flag if any sample is above 750MB (conservative signal before OOM)
                if val_mb > 750:
                    return True
            except (TypeError, ValueError):
                pass
    return False


def recommend(
    symptom: str,
    process_type: str,
    current_size: str,
    current_count: int,
    load_multiplier: float | None,
    metrics: list[dict],
) -> dict:
    """Derive a concrete scale recommendation from symptom + current state.

    Returns {ok, recommended_size, recommended_count, reason, proposed_command}.
    recommended_size and recommended_count are each None when not being changed.
    """
    if symptom not in SYMPTOMS:
        return {"ok": False, "error": f"Unknown symptom '{symptom}'. Valid: {', '.join(SYMPTOMS)}"}

    rec_size: str | None = None
    rec_count: int | None = None
    reason: str = ""

    if symptom == "memory-pressure":
        target = _next_size_in_family(current_size, "Memory")
        if target is None:
            return {
                "ok": False,
                "error": (
                    f"'{current_size}' is already at the top of the Memory family or is unknown. "
                    "Consider optimizing memory usage or contact the platform team."
                ),
            }
        rec_size = target
        reason = (
            f"Memory pressure detected. Moving to the Memory dyno family ({target}) "
            f"provides more RAM relative to vCPU than the current size ({current_size})."
        )

    elif symptom == "cpu-pressure":
        target = _next_size_in_family(current_size, "Compute")
        if target is None:
            return {
                "ok": False,
                "error": (
                    f"'{current_size}' is already at the top of the Compute dyno family or is unknown. "
                    "Consider optimizing CPU-bound code paths."
                ),
            }
        rec_size = target
        reason = (
            f"CPU pressure detected (slow even when idle). Moving to the Compute dyno family ({target}) "
            f"provides a higher vCPU:RAM ratio than the current size ({current_size})."
        )

    elif symptom == "volume-increase":
        if load_multiplier is None or load_multiplier <= 0:
            return {"ok": False, "error": "volume-increase symptom requires --load-multiplier > 0"}
        rec_count = recommended_count(current_count, load_multiplier)
        reason = (
            f"Volume increased by {load_multiplier}x. "
            f"Scaling from {current_count} to {rec_count} instance(s) of '{process_type}'."
        )

    elif symptom == "generic-slow":
        target = _step_up_within_family(current_size)
        if target is None:
            return {
                "ok": False,
                "error": (
                    f"'{current_size}' is already at the top of its family or is unknown. "
                    "Try specifying a symptom — memory-pressure or cpu-pressure — for a targeted recommendation."
                ),
            }
        rec_size = target
        mem_signal = _metrics_confirm_memory_pressure(metrics)
        reason = (
            f"No specific pressure signal identified{' (though metrics suggest memory usage is elevated)' if mem_signal else ''}. "
            f"Stepping up one size within the current family to {target}."
        )

    proposed = _build_scale_target(process_type, rec_count, rec_size)
    return {
        "ok": True,
        "recommended_size": rec_size,
        "recommended_count": rec_count,
        "reason": reason,
        "proposed_command": proposed,
        "error": None,
    }


def _build_scale_target(process_type: str, count: int | None, size: str | None) -> str:
    """Build the TYPE[=COUNT][:SIZE] display token for confirmation step."""
    token = process_type
    if count is not None:
        token += f"={count}"
    if size is not None:
        token += f":{size}"
    return token


def _build_scale_cmd(name: str, org: str, process_type: str, count: int | None, size: str | None) -> str:
    """Build the full sf compute scale command string with proper flags."""
    parts = ["sf", "compute", "scale", "--process-type", process_type]
    if count is not None:
        parts += ["--quantity", str(count)]
    if size is not None:
        parts += ["--size", size]
    parts += ["--name", name, "--target-org", org]
    return " ".join(parts)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pre-flight validation and recommendation engine for sf compute scale."
    )
    parser.add_argument("--name", required=True, help="Compute app name")
    parser.add_argument("--target-org", required=True, help="Target org alias or username")
    parser.add_argument("--type", dest="process_type", required=True, help="Process type to scale (e.g. web)")
    parser.add_argument("--size", help="Proposed dyno size (e.g. dyno-2c-8gb)")
    parser.add_argument("--count", type=int, help="Proposed instance count (1–255)")
    parser.add_argument("--json", dest="json_output", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Skip formation lookup via sf")
    # Recommendation mode
    parser.add_argument(
        "--recommend",
        metavar="SYMPTOM",
        help=(
            f"Derive a recommendation from a symptom rather than validating a proposed change. "
            f"Valid symptoms: {', '.join(SYMPTOMS)}."
        ),
    )
    parser.add_argument(
        "--execute", action="store_true",
        help="After validation passes, run the scale. Use only after the developer has confirmed "
             "the change. Needs --size and/or --count; not valid with --recommend or --dry-run.",
    )
    parser.add_argument("--load-multiplier", type=float, help="Load multiplier for volume-increase symptom")
    parser.add_argument("--metrics-json", help="JSON array of {key, value} metrics from observe.py --mode logs")
    args = parser.parse_args()
    if args.execute and (args.recommend or args.dry_run):
        parser.error("--execute scales for real; don't combine it with --recommend or --dry-run")

    name_error = validate_name(args.name)
    if name_error:
        if args.json_output:
            print(json.dumps({"ok": False, "error": name_error}))
        else:
            print(f"\n✗ {name_error}", file=sys.stderr)
        return 1

    # --- Recommend mode ---
    if args.recommend:
        formation = _get_formation(args.name, args.target_org)
        if not formation["ok"]:
            if args.json_output:
                print(json.dumps({"ok": False, "error": formation["error"]}))
            else:
                print(f"\n✗ {formation['error']}", file=sys.stderr)
            return 1

        types = {pt["type"]: pt for pt in formation["process_types"]}
        if args.process_type not in types:
            known = list(types.keys()) or ["(none found)"]
            err = (
                f"Process type '{args.process_type}' not found on '{args.name}'. "
                f"Known process types: {', '.join(known)}."
            )
            if args.json_output:
                print(json.dumps({"ok": False, "error": err}))
            else:
                print(f"\n✗ {err}", file=sys.stderr)
            return 1

        current = types[args.process_type]
        metrics: list[dict] = []
        if args.metrics_json:
            try:
                metrics = json.loads(args.metrics_json)
            except (json.JSONDecodeError, ValueError):
                pass

        rec = recommend(
            symptom=args.recommend,
            process_type=args.process_type,
            current_size=current["size"],
            current_count=current["count"],
            load_multiplier=args.load_multiplier,
            metrics=metrics,
        )
        rec["name"] = args.name
        rec["current"] = current
        if rec["ok"]:
            rec["scale_cmd"] = _build_scale_cmd(
                args.name, args.target_org, args.process_type,
                rec.get("recommended_count"), rec.get("recommended_size"),
            )
        if args.json_output:
            print(json.dumps(rec))
        else:
            if rec["ok"]:
                print(f"✓ Recommendation: {rec['proposed_command']}\n  {rec['reason']}", file=sys.stderr)
            else:
                print(f"\n✗ {rec['error']}", file=sys.stderr)
        return 0 if rec["ok"] else 1

    # --- Validate mode ---
    if args.size is None and args.count is None:
        print("\n✗ At least one of --size or --count is required.", file=sys.stderr)
        if args.json_output:
            print(json.dumps({"ok": False, "error": "At least one of --size or --count is required."}))
        return 1

    result: dict = {
        "ok": False,
        "name": args.name,
        "org": args.target_org,
        "process_type": args.process_type,
        "current": None,
        "proposed_command": None,
        "scale_cmd": None,
        "scaled": False,
        "error": None,
    }

    # Validate proposed size against the known table
    if args.size is not None:
        size_error = _validate_size(args.size)
        if size_error:
            result["error"] = size_error
            _emit(result, args.json_output)
            return 1

    # Validate proposed count
    if args.count is not None:
        count_error = _validate_count(args.count)
        if count_error:
            result["error"] = count_error
            _emit(result, args.json_output)
            return 1

    # Fetch current formation and validate the process type exists
    if not args.dry_run:
        formation = _get_formation(args.name, args.target_org)
        if not formation["ok"]:
            result["error"] = formation["error"]
            _emit(result, args.json_output)
            return 1

        types = {pt["type"]: pt for pt in formation["process_types"]}
        if args.process_type not in types:
            known = list(types.keys()) or ["(none found)"]
            result["error"] = (
                f"Process type '{args.process_type}' not found on '{args.name}'. "
                f"Known process types: {', '.join(known)}."
            )
            _emit(result, args.json_output)
            return 1

        result["current"] = types[args.process_type]

    result["proposed_command"] = _build_scale_target(args.process_type, args.count, args.size)
    result["scale_cmd"] = _build_scale_cmd(args.name, args.target_org, args.process_type, args.count, args.size)
    if args.execute:
        org = check_org(args.target_org)
        if not org["ok"]:
            result["error"] = org["error"]
            _emit(result, args.json_output)
            return 1
        error = _run_scale(args.name, args.target_org, args.process_type, args.count, args.size)
        if error:
            result["error"] = f"Scale of '{args.process_type}' failed: {error}"
            _emit(result, args.json_output)
            return 1
        result["scaled"] = True

    result["ok"] = True
    _emit(result, args.json_output)
    return 0


def _emit(result: dict, json_output: bool) -> None:
    if result["ok"]:
        current = result.get("current")
        current_str = (
            f" (currently {current['count']}x {current['size']})"
            if current else ""
        )
        verb = "Scaled" if result.get("scaled") else "Ready to scale"
        print(
            f"✓ {verb} '{result['process_type']}'{current_str} "
            f"→ {result['proposed_command']}",
            file=sys.stderr,
        )
    else:
        print(f"\n✗ {result['error']}", file=sys.stderr)
    if json_output:
        print(json.dumps(result))


if __name__ == "__main__":
    sys.exit(main())
