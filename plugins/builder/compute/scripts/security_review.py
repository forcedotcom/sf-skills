#!/usr/bin/env python3
"""Compute/AppLink-specific security review.

Greps service source files for known high-risk patterns specific to how
compute apps integrate with Salesforce via AppLink. Does not duplicate
generic security scanning (injection, XSS, CVEs) — run /security-review
or the repo's GitHub Action for those.

Exits 0 when no must-fix findings exist, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SOURCE_EXTENSIONS = {".js", ".ts", ".py", ".rb", ".go", ".java", ".php"}

# (id, pattern, message, severity)
CHECKS: list[tuple[str, str, str, str]] = [
    # getAuthorization / authorized-user — not available in Compute
    (
        "no_get_authorization",
        r"getAuthorization\s*\(",
        "getAuthorization() is not available in Compute — remove this call",
        "must-fix",
    ),
    (
        "no_authorized_user_mode",
        r"['\"]authorized-user['\"]|authorizedUser",
        "'authorized-user' mode is not available in Compute",
        "must-fix",
    ),
    # Token / context in log statements
    (
        "token_in_log",
        r"(?:console\.log|console\.error|console\.warn|print|logger\.\w+|log\.\w+)\s*\(.*"
        r"(?:token|accessToken|access_token|x_client_context|clientContext|sdkContext)",
        "Possible access token or context object in a log statement",
        "must-fix",
    ),
    # Callback URL carrying the access token
    (
        "token_in_callback",
        r"callbackUrl.*(?:Authorization|accessToken|access_token|Bearer)|"
        r"(?:Authorization|accessToken|access_token).*callbackUrl|"
        r"callback_url.*(?:Authorization|accessToken|access_token|Bearer)|"
        r"(?:Authorization|accessToken|access_token).*callback_url|"
        r"\.request\(\s*\w*[cC]allback",
        "Token may be sent with a callback URL. Action required: open the code and confirm the URL "
        "passed the callback URL check in async-requests.md before this call; if not, this is must-fix",
        "advisory",
    ),
    # Composite Graph without allOrNone (hand-assembled payloads only)
    (
        "composite_missing_all_or_none",
        r"compositeRequest|compositeRequest\b",
        "Hand-assembled Composite Graph payload — verify allOrNone: true is set",
        "advisory",
    ),
]


# Findings that are advisory in the JSON but still need the reviewer to open the code.
ACTION_REQUIRED = {"token_in_callback"}

# A file that handles a callback URL and sends credentials with no URL parser at all.
_CALLBACK_REF = re.compile(r"callbackUrl|callback_url")
_CREDENTIALED_SEND = re.compile(r"\.request\(|Authorization|Bearer")
_URL_PARSER = re.compile(r"new\s+URL\s*\(|\burlparse\s*\(|\burlsplit\s*\(|\bURL\.parse\s*\(|\burl\.Parse\s*\(|\bURI\s*\(|\bURI\.(?:parse|create)\s*\(|\bparse_url\s*\(|\burl\.ParseRequestURI\s*\(|\burl\.parse\s*\(|\bURL\.canParse\s*\(")


# A local parse must take the callback URL itself, not just any URL in the file.
_CALLBACK_PARSE = re.compile(
    r"(?:\bnew\s+(?:java\.net\.)?URL|\bnew\s+(?:java\.net\.)?URI|\burlparse|\burlsplit|\bURL\.parse|\bURL\.canParse"
    r"|\burl\.Parse(?:RequestURI)?|\burl\.parse|\bURI\.(?:parse|create)|\bparse_url)\s*\(\s*[^)\n]*callback_?url",
    re.IGNORECASE)


# Function definitions (JS/TS, Python, Go, PHP, Java/C#-style methods), to find same-file validators.
_FUNC_DEF = re.compile(
    r"(?:\bfunction\s+(\w+)|\bdef\s+(\w+)|\bfunc\s+(?:\([^)]*\)\s*)?(\w+)"
    r"|\b(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:function\b|\([^)]*\)\s*=>|\w+\s*=>)"
    r"|\b(?:public|private|protected|static)\b[\w\s<>\[\]]*?\b(\w+)\s*\()")


def _local_validator_called(text: str) -> bool:
    """True if a function defined in this file parses a URL and is called with the callback URL."""
    defs = [(m.start(), next(g for g in m.groups() if g)) for m in _FUNC_DEF.finditer(text)]
    for i, (start, name) in enumerate(defs):
        end = defs[i + 1][0] if i + 1 < len(defs) else len(text)
        if not _URL_PARSER.search(text[start:end]):
            continue
        call = rf"(?<!def )(?<!function )(?<!func )\b{re.escape(name)}\s*\(\s*[^)\n]*callback_?url"
        if re.search(call, text, re.IGNORECASE):
            return True
    return False


def _source_files(directory: Path) -> list[Path]:
    return [
        p for p in directory.rglob("*")
        if p.is_file() and p.suffix in SOURCE_EXTENSIONS
        and not any(part.startswith(".") or part in ("node_modules", "__pycache__", "vendor")
                    for part in p.parts)
    ]


def _read(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return text if isinstance(text, str) else ""


def _parser_helpers(files: list[Path]) -> frozenset[str]:
    """Stems of service files that parse a URL (candidate validation helpers)."""
    return frozenset(f.stem for f in files if _URL_PARSER.search(_read(f)))


def _import_patterns(stem: str) -> list[re.Pattern]:
    q = re.escape(stem)
    return [re.compile(p, re.MULTILINE) for p in (
        # JS/TS/Ruby: require('./x'), require_relative 'x'; import ... from './x'; import './x'
        rf"^\s*[^\n/#]*\brequire(?:_relative)?\s*\(?\s*['\"][^'\"]*\b{q}['\"]",
        rf"^\s*(?:\}}|import|export)\b[^\n]*\bfrom\s+['\"][^'\"]*\b{q}['\"]",
        rf"^\s*import\s+['\"][^'\"]*\b{q}['\"]",
        # Python/Java: from x import y; import x
        rf"^\s*from\s+[\w.]*\b{q}\b[\w.]*\s+import\b",
        rf"^\s*import\s+[\w.,\s]*\b{q}\b",
        # Go: "path/x" in an import block or import line
        rf"^\s*(?:import\s+)?(?:\w+\s+)?\"[^\"]*\b{q}\"\s*$",
        # PHP: use A\\x; require/include 'x.php'
        rf"^\s*use\s+[\w\\]*\b{q}\b",
        rf"^\s*(?:require|include)(?:_once)?\b[^;\n]*\b{q}\b",
    )]


def _imports_helper(text: str, own_stem: str, helpers: frozenset[str]) -> bool:
    """True if the file really imports (not merely mentions) a URL-parsing helper file."""
    return any(p.search(text) for stem in helpers - {own_stem} for p in _import_patterns(stem))


def _check_file(path: Path, parser_helpers: frozenset[str] = frozenset()) -> list[dict]:
    findings = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return findings
    for check_id, pattern, message, severity in CHECKS:
        for lineno, line in enumerate(lines, start=1):
            if re.search(pattern, line):
                findings.append({
                    "check": check_id,
                    "severity": severity,
                    "message": message,
                    "file": str(path),
                    "line": lineno,
                    "match": line.strip(),
                    **({"action_required": True} if check_id in ACTION_REQUIRED else {}),
                })
    text = "\n".join(lines)
    if _CALLBACK_REF.search(text) and _CREDENTIALED_SEND.search(text) and not _CALLBACK_PARSE.search(text) and not _local_validator_called(text) \
            and not _imports_helper(text, path.stem, parser_helpers):
        findings.append({
            "check": "callback_url_unvalidated",
            "severity": "must-fix",
            "message": "File uses a callback URL and sends credentials, but neither it nor a helper it imports parses a URL. "
                       "Validate the callback URL (https, org host) before the callback POST; "
                       "see async-requests.md",
            "file": str(path),
            "line": 1,
            "match": "",
        })
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compute/AppLink-specific security review."
    )
    parser.add_argument("--dir", default=".", help="Service directory to review (default: cwd)")
    parser.add_argument("--json", dest="json_output", action="store_true",
                        help="Output JSON result to stdout")
    args = parser.parse_args()

    result: dict = {
        "ok": False,
        "dir": args.dir,
        "files_checked": 0,
        "must_fix": [],
        "advisory": [],
        "error": None,
    }

    service_dir = Path(args.dir).resolve()
    if not service_dir.is_dir():
        msg = f"Directory not found: {service_dir}"
        result["error"] = msg
        print(f"\n✗ {msg}", file=sys.stderr)
        if args.json_output:
            print(json.dumps(result))
        return 1

    files = _source_files(service_dir)
    result["files_checked"] = len(files)

    # The check may live in an imported helper: only a file the flagged file imports counts.
    helpers = _parser_helpers(files)

    all_findings: list[dict] = []
    for f in files:
        all_findings.extend(_check_file(f, helpers))

    must_fix = [f for f in all_findings if f["severity"] == "must-fix"]
    advisory = [f for f in all_findings if f["severity"] == "advisory"]
    result["must_fix"] = must_fix
    result["advisory"] = advisory
    result["ok"] = len(must_fix) == 0

    print(
        f"  Checked {len(files)} source file(s) in {service_dir}",
        file=sys.stderr,
    )

    if must_fix:
        print(f"\n✗ {len(must_fix)} must-fix finding(s):", file=sys.stderr)
        for f in must_fix:
            print(f"  {f['file']}:{f['line']}: {f['message']}", file=sys.stderr)
            print(f"    {f['match']}", file=sys.stderr)
    else:
        print("✓ No must-fix findings", file=sys.stderr)

    if advisory:
        print(f"  {len(advisory)} advisory finding(s):", file=sys.stderr)
        for f in advisory:
            print(f"  {f['file']}:{f['line']}: {f['message']}", file=sys.stderr)

    if args.json_output:
        print(json.dumps(result))

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
