#!/usr/bin/env python3
"""PreToolUse Guardrails Hook for agentforce-adlc.

BLOCKING + AUTO-FIX guardrails that run BEFORE dangerous operations execute.

Severity levels:
- CRITICAL (BLOCK): DELETE/UPDATE without WHERE, hardcoded credentials, force push
- HIGH (AUTO-FIX): Reserved for future patterns
- MEDIUM (WARN): Hardcoded IDs, deprecated commands, old API versions

ADLC-specific patterns:
- Block sf agent publish without --json
- Block sf project deploy start on .agent files (must use sf agent publish)
- Block DELETE FROM / UPDATE SET without WHERE
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SF_PROJECT_MARKERS = ("sfdx-project.json", "force-app", "aiAuthoringBundles")


def is_salesforce_project(start: Path | None = None) -> bool:
    """Return True if cwd or any ancestor contains a Salesforce project marker.

    Used as a project-relevance gate so this hook is a no-op when the plugin is
    installed globally but the user is working in an unrelated project.
    """
    p = (start or Path.cwd()).resolve()
    for d in (p, *p.parents):
        if any((d / m).exists() for m in SF_PROJECT_MARKERS):
            return True
    return False


try:
    from stdin_utils import read_stdin_safe
except ImportError:
    def read_stdin_safe(timeout_seconds=0.1):
        if sys.stdin.isatty():
            return {}
        try:
            return json.load(sys.stdin)
        except Exception:
            return {}


CRITICAL_PATTERNS = [
    {
        "pattern": r"DELETE\s+FROM\s+\w+\b(?!\s+WHERE\b)",
        "message": "DELETE without WHERE clause — will delete ALL records",
        "suggestion": "Add WHERE clause: DELETE FROM Object WHERE Id = 'xxx'",
    },
    {
        "pattern": r"UPDATE\s+\w+\s+SET\s+(?!.*WHERE)",
        "message": "UPDATE without WHERE clause — will update ALL records",
        "suggestion": "Add WHERE clause: UPDATE Object SET Field = 'val' WHERE Id = 'xxx'",
    },
    {
        "pattern": r"(?:api[_-]?key|secret|password|token)\s*[=:]\s*['\"][a-zA-Z0-9]{16,}['\"]",
        "message": "Hardcoded credentials detected",
        "suggestion": "Use environment variables instead",
    },
    {
        "pattern": r"git\s+push\s+(?:--force|-f)\s+(?:origin\s+)?(?:main|master)",
        "message": "Force push to main/master",
        "suggestion": "Use --force-with-lease or push to a branch",
    },
    {
        "pattern": r"DROP\s+(?:TABLE|DATABASE)\s+",
        "message": "DROP TABLE/DATABASE detected",
        "suggestion": "Use DELETE with backup instead",
    },
    # ADLC-specific: block sf agent publish without --json
    {
        "pattern": r"sf\s+agent\s+publish\s+(?!.*--json)",
        "message": "sf agent publish without --json — output may be unparseable",
        "suggestion": "Add --json flag: sf agent publish authoring-bundle --api-name X --json",
    },
    # ADLC-specific: block deploying .agent files via sf project deploy
    {
        "pattern": r"sf\s+project\s+deploy\s+start\s+.*\.agent\b",
        "message": "Cannot deploy .agent files with sf project deploy — use sf agent publish",
        "suggestion": "Use: sf agent publish authoring-bundle --api-name <Name> --target-org <org> --json",
    },
]

# Warn only when a Bash command runs sfdx, not when sfdx is part of a path
# (~/.sfdx), a file name (sfdx-project.json), or an argument (grep -r sfdx .).
#
# invokes_sfdx() splits the command at command separators (; & | ( ) ` and
# newlines), so each piece is one simple command. In each piece it skips the
# words that may come before the command name: env assignments, shell keywords,
# redirections (an operator such as > or 2>&1 and its target), bare wrappers
# (command, exec, nohup), and wrappers with options (env, sudo, time, timeout,
# npx, xargs). An option listed in _SFDX_WRAPPER_VALUE_OPTIONS
# also consumes the next word as its value. The first remaining word is the
# command name. Each word is read once, so the check is linear in the command
# length. A regex over these prefixes backtracked exponentially, so the hook
# ran past its timeout on input such as "env -u env -u env ... grep".
#
# Quotes and comments are not parsed: `git commit -m 'fix sfdx'` does not warn,
# but `git commit -m 'fix; sfdx'` does, because the `;` starts a new piece.
_SFDX_SEGMENT_SPLIT = re.compile(r"[;&|\n()`]")
# A redirect operator is one token, so "sfdx>out.json" splits into "sfdx" and
# ">". Quoted text is one token, so a "<" or ">" inside quotes stays in a word.
_SFDX_TOKEN = re.compile(r"""\d*[<>]+&?|(?:'[^']*'|"[^"]*"|[^\s'"<>]|['"])+""")
_REDIRECT = re.compile(r"\d*[<>]+&?")
_ASSIGNMENT = re.compile(r"\w+=")
_SFDX_KEYWORDS = frozenset({"if", "then", "do", "else", "elif", "while", "until", "!", "{"})
_SFDX_BARE_WRAPPERS = frozenset({"command", "exec", "nohup"})
_SFDX_WRAPPER_VALUE_OPTIONS = {
    "env": frozenset({"-u", "-C", "-S"}),
    "sudo": frozenset({"-C", "-D", "-g", "-h", "-p", "-r", "-t", "-u", "-U"}),
    "time": frozenset({"-f", "-o"}),
    "timeout": frozenset({"-k", "-s"}),
    "npx": frozenset({"-c", "--package", "-p"}),
    "xargs": frozenset({"-a", "-d", "-E", "-I", "-L", "-n", "-P", "-s"}),
}


def _is_sfdx_simple_command(words) -> bool:
    """True if the first word after any prefixes is sfdx."""
    i, n = 0, len(words)
    while i < n:
        word = words[i]
        if _REDIRECT.fullmatch(word):
            i += 2  # the operator and its target
            continue
        if _ASSIGNMENT.match(word) or word in _SFDX_KEYWORDS or word in _SFDX_BARE_WRAPPERS:
            i += 1
            continue
        options = _SFDX_WRAPPER_VALUE_OPTIONS.get(word)
        if options is not None:
            i += 1
            while i < n:
                if words[i] in options or _REDIRECT.fullmatch(words[i]):
                    i += 2
                elif words[i][:1] == "-" or words[i][:1].isdigit() or _ASSIGNMENT.match(words[i]):
                    i += 1
                else:
                    break
            continue
        return word.rsplit("/", 1)[-1].lower() == "sfdx"
    return False


def invokes_sfdx(command: str) -> bool:
    """True if any simple command in the Bash command line runs sfdx."""
    return any(
        _is_sfdx_simple_command(_SFDX_TOKEN.findall(piece))
        for piece in _SFDX_SEGMENT_SPLIT.split(command)
    )


def _rule_matches(rule, command: str) -> bool:
    if "matches" in rule:
        return rule["matches"](command)
    return re.search(rule["pattern"], command, re.IGNORECASE) is not None

MEDIUM_PATTERNS = [
    {
        "pattern": r"['\"](?:001|003|005|006|00D|00e|500|a0[0-9A-Z])[a-zA-Z0-9]{12,15}['\"]",
        "message": "Hardcoded Salesforce ID detected — IDs vary between environments",
        "suggestion": "Use dynamic queries or Named Credentials",
    },
    {
        "matches": invokes_sfdx,
        "message": "Deprecated SFDX command detected",
        "suggestion": "Use 'sf' commands instead of 'sfdx'",
    },
    {
        "pattern": r"--api-version\s+(?:[1-4]\d|5[0-5])\b",
        "message": "Old API version detected (< v56)",
        "suggestion": "Use API v66+ for latest features",
    },
    # Warn (never block) on an org alias that merely looks production-named. This
    # is a naive string match with no live org-edition lookup, so it can both
    # miss a real production org under an unrelated alias and misfire on a
    # sandbox alias containing "prod" -- it's advisory only. Authoritative,
    # blocking production classification is the salesforce-development plugin's
    # `sf-deploy-gate prod-check`, which queries the org itself; this hook does
    # not duplicate that check as a CRITICAL/blocking pattern.
    {
        "pattern": r"sf\s+(?:agent\s+publish|project\s+deploy)\s+.*(?:--target-org|-o)\s+(?:prod|production|live)\b",
        "message": "Deploying to production-named org — verify this is intentional",
        "suggestion": "Use a sandbox or scratch org for development. If this is production, ensure safety review has been completed.",
    },
]


def is_output_only_command(command: str) -> bool:
    """Check if command is just outputting text (not executing DML)."""
    # A separator, command substitution, or newline can start another command,
    # so only an entire command line that just outputs text may skip the rules.
    if re.search(r"[;&|`\n]|\$\(", command):
        return False
    patterns = [r'^\s*echo\s+', r'^\s*printf\s+', r'^\s*cat\s*<<', r'^\s*print\s+']
    return any(re.search(p, command, re.IGNORECASE) for p in patterns)


def is_sf_context(command: str) -> bool:
    """Check if command is Salesforce-related."""
    indicators = [
        r'\bsf\b', r'\bsfdx\b', r'SELECT\s+', r'DELETE\s+FROM', r'UPDATE\s+\w+\s+SET',
        r'force-app', r'\.cls\b', r'\.agent\b', r'\.flow-meta',
        r'--target-org', r'apex\s+run', r'data\s+query',
    ]
    return any(re.search(p, command, re.IGNORECASE) for p in indicators)


def main():
    if not is_salesforce_project():
        sys.exit(0)

    input_data = read_stdin_safe(timeout_seconds=0.1)
    if not input_data:
        sys.exit(0)

    tool_name = input_data.get("tool_name", "")
    tool_input = input_data.get("tool_input", {})

    if tool_name != "Bash":
        sys.exit(0)

    command = tool_input.get("command", "")
    if not command or not is_sf_context(command) or is_output_only_command(command):
        sys.exit(0)

    # Check CRITICAL patterns (BLOCK)
    for rule in CRITICAL_PATTERNS:
        if re.search(rule["pattern"], command, re.IGNORECASE):
            output = {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": rule["message"],
                    "additionalContext": f"BLOCKED: {rule['message']}\nSuggestion: {rule['suggestion']}",
                }
            }
            print(json.dumps(output))
            sys.exit(0)

    # Check MEDIUM patterns (WARN)
    warnings = []
    for rule in MEDIUM_PATTERNS:
        if _rule_matches(rule, command):
            warnings.append(f"Warning: {rule['message']} — {rule['suggestion']}")

    if warnings:
        output = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "additionalContext": "\n".join(warnings),
            }
        }
        print(json.dumps(output))
        sys.exit(0)

    sys.exit(0)


if __name__ == "__main__":
    main()
