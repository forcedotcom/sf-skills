#!/usr/bin/env python3
"""Build and test a compute app source directory before deploying.

Detects the language from the source directory structure, runs the
appropriate build and test commands, and reports the result as JSON.
For Node apps it first runs `npm install --ignore-scripts` when node_modules/ is missing (a fresh
scaffold has none) and fails the run when test coverage is below 90%.
Does NOT deploy — this is a pre-deploy quality gate only.

Exits 0 when build and tests pass (or --skip-tests is set and build passes),
1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def detect_language(source_dir: Path) -> str | None:
    """Detect language from source dir structure. Returns 'node', 'python', or None."""
    if (source_dir / "package.json").exists():
        return "node"
    if (source_dir / "requirements.txt").exists() or (source_dir / "pyproject.toml").exists():
        return "python"
    return None


def _run_step(cmd: list[str], cwd: Path) -> dict:
    """Run a command and return {ok, output, error}."""
    try:
        proc = subprocess.run(
            cmd, cwd=str(cwd), capture_output=True, text=True, timeout=300,
        )
    except FileNotFoundError:
        return {"ok": False, "output": "", "error": f"Command not found: {cmd[0]}"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "output": "", "error": f"{' '.join(cmd)} timed out after 300s"}

    combined = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        return {"ok": False, "output": combined, "error": combined.strip().splitlines()[-1] if combined.strip() else f"{cmd[0]} exited {proc.returncode}"}
    return {"ok": True, "output": combined, "error": None}


COVERAGE_THRESHOLD = 90
COVERAGE_METRICS = ("lines", "statements", "functions", "branches")
COVERAGE_SUMMARY = Path(".tap") / "report" / "coverage-summary.json"


def _check_coverage(source_dir: Path) -> tuple[bool, dict, str | None]:
    """Read tap's json-summary report and enforce COVERAGE_THRESHOLD on every metric.

    The scaffold sets tap's allow-incomplete-coverage and tap 21 can only demand 100%
    or nothing (https://tapjs.github.io/tapjs/), so the 90% bar is enforced here. A metric with nothing to cover
    (total 0, which tap reports as an "Unknown" percentage) passes.
    Returns (ok, percent_by_metric, error).
    """
    try:
        total = json.loads((source_dir / COVERAGE_SUMMARY).read_text())["total"]
        metrics = {m: (total[m]["pct"], total[m]["total"]) for m in COVERAGE_METRICS}
    except (OSError, ValueError, KeyError, TypeError):
        return False, {}, (
            f"Coverage summary not found or unreadable at {COVERAGE_SUMMARY}. "
            "Run tests through build_and_test.py so tap writes it."
        )
    coverage = {m: pct for m, (pct, _) in metrics.items()}
    low = [f"{m} {pct}%" for m, (pct, count) in metrics.items()
           if count != 0 and (not isinstance(pct, (int, float)) or pct < COVERAGE_THRESHOLD)]
    if low:
        return False, coverage, f"Coverage below {COVERAGE_THRESHOLD}%: {', '.join(low)}"
    return True, coverage, None


def _needs_install(source_dir: Path) -> bool:
    """A fresh scaffold has no node_modules, so tap isn't available until npm install runs."""
    return not (source_dir / "node_modules").exists()


LANGUAGE_COMMANDS: dict[str, dict[str, list[str] | None]] = {
    "node": {
        "build": ["npm", "run", "build", "--if-present"],
        "test": ["npm", "test", "--", "--coverage-report=json-summary", "--coverage-report=text"],
    },
    "python": {
        "build": None,  # Python has no compile step
        "test": ["python3", "-m", "pytest", "--tb=short", "-q"],
    },
}


def build_and_test(source_dir: Path, language: str, skip_tests: bool) -> dict:
    """Run build and test for the given language. Returns {ok, language, build_output, test_output, error}."""
    commands = LANGUAGE_COMMANDS.get(language)
    if commands is None:
        return {
            "ok": False,
            "language": language,
            "build_output": "",
            "test_output": "",
            "error": f"Unsupported language '{language}'. Supported: {', '.join(LANGUAGE_COMMANDS)}.",
        }

    build_output = ""
    test_output = ""
    coverage: dict | None = None

    if language == "node" and _needs_install(source_dir):
        install = _run_step(["npm", "install", "--no-audit", "--no-fund", "--ignore-scripts"], source_dir)
        if not install["ok"]:
            return {
                "ok": False,
                "language": language,
                "build_output": install["output"],
                "test_output": "",
                "error": f"Dependency install failed: {install['error']}",
            }

    build_cmd = commands["build"]
    if build_cmd is not None:
        build_result = _run_step(build_cmd, source_dir)
        build_output = build_result["output"]
        if not build_result["ok"]:
            return {
                "ok": False,
                "language": language,
                "build_output": build_output,
                "test_output": "",
                "error": f"Build failed: {build_result['error']}",
            }

    if not skip_tests:
        test_cmd = commands["test"]
        if test_cmd is not None:
            if language == "node":
                # A summary left by an earlier run must not satisfy this run's gate.
                (source_dir / COVERAGE_SUMMARY).unlink(missing_ok=True)
            test_result = _run_step(test_cmd, source_dir)
            test_output = test_result["output"]
            if not test_result["ok"]:
                return {
                    "ok": False,
                    "language": language,
                    "build_output": build_output,
                    "test_output": test_output,
                    "error": f"Tests failed: {test_result['error']}",
                }

            if language == "node":
                coverage_ok, coverage, coverage_error = _check_coverage(source_dir)
                if not coverage_ok:
                    return {
                        "ok": False,
                        "language": language,
                        "build_output": build_output,
                        "test_output": test_output,
                        "coverage": coverage,
                        "error": coverage_error,
                    }

    result = {
        "ok": True,
        "language": language,
        "build_output": build_output,
        "test_output": test_output,
        "skipped_tests": skip_tests,
        "error": None,
    }
    if coverage is not None:
        result["coverage"] = coverage
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Build and test a compute app before deploying.")
    parser.add_argument("--source-dir", required=True, help="Path to the compute app source directory")
    parser.add_argument("--language", help="Language override (node or python). Auto-detected if omitted.")
    parser.add_argument("--skip-tests", action="store_true", help="Run build only, skip tests")
    parser.add_argument("--json", dest="json_output", action="store_true")
    args = parser.parse_args()

    source_dir = Path(args.source_dir).resolve()
    if not source_dir.is_dir():
        error = f"Source directory not found: {source_dir}"
        if args.json_output:
            print(json.dumps({"ok": False, "error": error}))
        else:
            print(f"\n✗ {error}", file=sys.stderr)
        return 1

    language = args.language or detect_language(source_dir)
    if language is None:
        error = (
            f"Could not detect language in {source_dir}. "
            "Expected package.json (Node.js) or requirements.txt/pyproject.toml (Python). "
            "Pass --language to override."
        )
        if args.json_output:
            print(json.dumps({"ok": False, "error": error}))
        else:
            print(f"\n✗ {error}", file=sys.stderr)
        return 1

    result = build_and_test(source_dir, language, args.skip_tests)

    if args.json_output:
        print(json.dumps(result))
    else:
        if result["ok"]:
            tests_note = " (tests skipped)" if args.skip_tests else ""
            print(f"✓ {language} build and test passed{tests_note}", file=sys.stderr)
        else:
            print(f"\n✗ {result['error']}", file=sys.stderr)

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
