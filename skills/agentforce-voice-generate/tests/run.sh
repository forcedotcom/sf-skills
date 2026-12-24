#!/usr/bin/env bash
# tests/run.sh — surface every fixture as an input/expected/notes triple for human review.
#
# Why this isn't an automated diff:
#   The skill's rewrite step is LLM-driven, not deterministic. Two runs against
#   the same input produce semantically equivalent but lexically different output
#   ("Tuesday the fifth at five-thirty" vs "Tuesday at five-thirty in the
#   afternoon"). A literal diff would fail constantly and prove nothing.
#
# What this script does instead:
#   - Lists every fixture
#   - For each, prints the input, the expected output, and the notes
#   - Surfaces them so a reviewer can run the skill manually against the input
#     and compare the result against expected by eye (or against a saved
#     "produced" output from a prior run).
#
# Usage:
#   bash tests/run.sh                  # list all fixtures
#   bash tests/run.sh 01-numbered-list # show one fixture
#   bash tests/run.sh --check          # structure + Python suites + compiler oracle
#
# --check runs, in order: the fixture structure check; the pattern library
# lint (scripts/lint-patterns.py); the unit tests (python3 -m unittest
# discover tests, which include fixture 14's lint expectations); then the
# compiler oracle. PYTHON overrides the python3 binary.
#
# The oracle compiles every `modality voice:` block in the docs and every
# fixture's voice block against a local salesforce/agentscript build
# (AGENTSCRIPT_HOME, default ~/dev/agentscript; see
# references/offline-validator-setup.md). NODE overrides the node binary
# (the build needs Node 22). No build found: the oracle is skipped with a
# warning, unless REQUIRE_ORACLE=1.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FIXTURES_DIR="$SCRIPT_DIR/fixtures"
SKILL_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

if [[ ! -d "$FIXTURES_DIR" ]]; then
    echo "ERROR: fixtures directory not found at $FIXTURES_DIR" >&2
    exit 1
fi

show_fixture() {
    local fixture_dir="$1"
    local name
    name="$(basename "$fixture_dir")"

    echo
    echo "=========================================================================="
    echo "Fixture: $name"
    echo "=========================================================================="
    echo

    if [[ -f "$fixture_dir/input-requirements.md" ]]; then
        for f in input-requirements.md expected-dialogs.md notes.md; do
            echo "----- $f -----"
            cat "$fixture_dir/$f"
            echo
        done
        return
    fi

    if [[ ! -f "$fixture_dir/input.agent" ]]; then
        echo "  WARN: input.agent missing"
    else
        echo "----- input.agent -----"
        cat "$fixture_dir/input.agent"
        echo
    fi

    if [[ ! -f "$fixture_dir/expected-output.agent" ]]; then
        echo "  WARN: expected-output.agent missing"
    else
        echo "----- expected-output.agent -----"
        cat "$fixture_dir/expected-output.agent"
        echo
    fi

    if [[ ! -f "$fixture_dir/notes.md" ]]; then
        echo "  WARN: notes.md missing"
    else
        echo "----- notes.md -----"
        cat "$fixture_dir/notes.md"
        echo
    fi
}

run_check_mode() {
    # 1. Structure: each fixture has its three files. 2. Compiler oracle:
    # every voice block compiles and keeps its settings. Rewrites themselves
    # are LLM-driven, so behavioral checks stay manual.
    local missing=0
    local total=0
    for fixture_dir in "$FIXTURES_DIR"/*/; do
        total=$((total + 1))
        local name
        name="$(basename "$fixture_dir")"
        # Design-mode fixtures start from requirements, not a .agent.
        local pair="input.agent expected-output.agent"
        if [[ -f "$fixture_dir/input-requirements.md" ]]; then
            pair="input-requirements.md expected-dialogs.md"
        fi
        for required in $pair notes.md; do
            if [[ ! -f "$fixture_dir/$required" ]]; then
                echo "MISSING: $name/$required"
                missing=$((missing + 1))
            fi
        done
    done
    if [[ "$missing" -gt 0 ]]; then
        echo
        echo "run.sh: FAIL, $missing missing files across $total fixtures"
        exit 1
    fi
    echo "OK: $total fixtures structurally valid (input + expected + notes.md present)"

    # Summary lines are prefixed with the tool name: a stdout line that
    # starts with "FAIL:" counts as a hard fail in the eval aggregator.
    local python="${PYTHON:-python3}"
    (cd "$SKILL_DIR" && "$python" scripts/lint-patterns.py) || { echo "run.sh: FAIL, lint-patterns.py"; exit 1; }
    (cd "$SKILL_DIR" && "$python" -m unittest discover tests) || { echo "run.sh: FAIL, unit tests"; exit 1; }

    local node="${NODE:-node}"
    local home="${AGENTSCRIPT_HOME:-$HOME/dev/agentscript}"
    if [[ ! -f "$home/packages/agentforce/dist/index.js" ]]; then
        if [[ "${REQUIRE_ORACLE:-0}" == "1" ]]; then
            echo "run.sh: FAIL, no agentscript build at $home (REQUIRE_ORACLE=1)"
            exit 1
        fi
        echo "SKIP: compiler oracle (no agentscript build at $home; set AGENTSCRIPT_HOME)"
        return
    fi
    AGENTSCRIPT_HOME="$home" "$node" "$SKILL_DIR/scripts/check-voice-blocks.mjs"
}

case "${1:-}" in
    --check|-c)
        run_check_mode
        ;;
    "")
        echo "Fixtures in $FIXTURES_DIR:"
        for fixture_dir in "$FIXTURES_DIR"/*/; do
            echo "  $(basename "$fixture_dir")"
        done
        echo
        echo "Usage: bash tests/run.sh <fixture-name>   # show one"
        echo "       bash tests/run.sh --check          # structure + Python suites + compiler oracle"
        ;;
    *)
        target_dir="$FIXTURES_DIR/$1"
        if [[ ! -d "$target_dir" ]]; then
            echo "ERROR: fixture '$1' not found at $target_dir" >&2
            echo "Available:"
            for fixture_dir in "$FIXTURES_DIR"/*/; do
                echo "  $(basename "$fixture_dir")"
            done
            exit 1
        fi
        show_fixture "$target_dir"
        ;;
esac
