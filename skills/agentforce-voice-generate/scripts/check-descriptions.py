#!/usr/bin/env python3
"""Find over-length `description:` fields in an Agent Script file (Z01).

The org rejects any description over 255 characters, and its error names only
one of them. This script lists them all, with where each one lives, and says
how it may be fixed:

  cut-ok   the agent's own `config.description`. It only says what the agent
           is, so a cut at a sentence or comma boundary is safe.
  rewrite  everything else: variables, actions, action inputs and outputs,
           transitions (actions under `reasoning:`), subagents. These tell the model when to call
           something, what a value means, and what it must never do, so they
           are rewritten by meaning, keeping every constraint.

The split is by location, not by wording: a keyword list misses constraints
like "Requires a verified caller", and a missed constraint gets cut silently.

Usage: check-descriptions.py <file.agent> [--json]
Exit:  0 when every description fits, 1 when any is over the limit, 2 on usage error.
Reads the file only; it never edits it.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

LIMIT = 255
TARGET = 240

DESC_RE = re.compile(r'^(?P<indent>\s*)description:\s*(?P<value>.*?)\s*$')
DOUBLE_RE = re.compile(r'^"(?P<body>(?:[^"\\]|\\.)*)"(?:\s+#.*)?$')
SINGLE_RE = re.compile(r"^'(?P<body>(?:[^']|'')*)'(?:\s+#.*)?$")
KEY_RE = re.compile(r'^\s*(?P<key>"[^"]*"|[^\s:]+)(?:\s+(?P<name>[^\s:]+))?\s*:')


@dataclass
class Finding:
    line: int
    kind: str
    name: str
    length: int
    fix: str


def measure(lines: list[str], index: int, indent: int, value: str) -> int:
    """Length of the description's text, whichever YAML style it is written in."""
    if m := DOUBLE_RE.match(value):
        return len(re.sub(r'\\(.)', r'\1', m.group("body")))
    if m := SINGLE_RE.match(value):
        return len(m.group("body").replace("''", "'"))
    if value[:1] in ("|", ">"):  # block scalar: the deeper-indented lines that follow
        body = []
        for text in lines[index + 1:]:
            if text.strip() and len(text) - len(text.lstrip()) <= indent:
                break
            body.append(text.strip())
        return len((" " if value[0] == ">" else "\n").join(body).strip())
    return len(value.split(" #")[0].strip())


def ancestors(lines: list[str], index: int, indent: int) -> list[tuple[str, str | None]]:
    """Enclosing keys, innermost first, found by walking up to shallower lines."""
    chain = []
    for j in range(index - 1, -1, -1):
        text = lines[j]
        stripped = text.strip()
        if not stripped or stripped.startswith("#"):
            continue
        depth = len(text) - len(text.lstrip())
        if depth >= indent:
            continue
        m = KEY_RE.match(text)
        if m:
            chain.append((m.group("key").strip('"'), m.group("name")))
        indent = depth
        if depth == 0:
            break
    return chain


def classify(chain: list[tuple[str, str | None]]) -> tuple[str, str]:
    if not chain:
        return "unknown", ""
    keys = [key for key, _ in chain]
    owner, owner_name = chain[0]
    if keys == ["config"]:
        return "config", "config"
    if "inputs" in keys[:2]:
        return "action input", owner
    if "outputs" in keys[:2]:
        return "action output", owner
    if keys[1:2] == ["variables"]:
        return "variable", owner
    if keys[1:3] == ["actions", "reasoning"]:
        return "transition", owner
    if keys[1:2] == ["actions"]:
        return "action", owner
    if owner in ("subagent", "topic", "start_agent"):
        return "subagent", owner_name or owner
    return "other", owner


def check(text: str) -> list[Finding]:
    lines = text.splitlines()
    findings = []
    for i, line in enumerate(lines):
        m = DESC_RE.match(line)
        if not m:
            continue
        indent = len(m.group("indent"))
        length = measure(lines, i, indent, m.group("value"))
        if length <= LIMIT:
            continue
        kind, name = classify(ancestors(lines, i, indent))
        fix = "cut-ok" if kind == "config" else "rewrite"
        findings.append(Finding(i + 1, kind, name, length, fix))
    return findings


def main(argv: list[str]) -> int:
    args = [a for a in argv if a != "--json"]
    usage = next(p for p in __doc__.split("\n\n") if p.startswith("Usage:"))
    if len(args) != 1:
        print(usage, file=sys.stderr)
        return 2
    path = Path(args[0])
    if not path.is_file():
        print(f"{path}: no such file\n{usage}", file=sys.stderr)
        return 2
    findings = check(path.read_text(encoding="utf-8"))
    if "--json" in argv:
        print(json.dumps([asdict(f) for f in findings], indent=2))
    else:
        for f in findings:
            how = (f"cut at a sentence or comma boundary to ≤{TARGET}" if f.fix == "cut-ok"
                   else f"rewrite by meaning to ≤{TARGET}, keeping every condition and prohibition")
            print(f"L{f.line}  {f.kind} {f.name}: {f.length} chars  [{f.fix}] {how}")
        print(f"{len(findings)} description(s) over {LIMIT} chars")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
