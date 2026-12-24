"""Shared helpers for the voice-readiness scanners."""
import bisect
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog_core as cc          # noqa: E402
import checks_entity_tts           # noqa: E402,F401
import checks_turn_data_safe       # noqa: E402,F401
import checks_platform             # noqa: E402,F401


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def md5(path):
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


class Lines:
    """Offset -> 1-based line number."""

    def __init__(self, text):
        self.starts = [0] + [m.end() for m in re.finditer(r"\n", text)]

    def at(self, pos):
        return bisect.bisect_right(self.starts, pos)


def finding(check, file, line, evidence, sev=None, note=None, scope_hint=None):
    meta = cc.C[check]
    ev = re.sub(r"\s+", " ", evidence).strip()
    return {
        "check": check,
        "sev": sev or meta["sev"],
        "file": file,
        "line": line,
        "evidence": ev[:260],
        "note": note or "",
    }


def dedupe(findings):
    seen, out = set(), []
    for f in findings:
        k = (f["check"], f["file"], f["line"], f["evidence"][:80])
        if k in seen:
            continue
        seen.add(k)
        out.append(f)
    return out


def strip_c_comments(src):
    """Remove // and /* */ comments, keep string literals, preserve length and newlines."""
    out, i, n, in_s = [], 0, len(src), False
    while i < n:
        c = src[i]
        if in_s:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(src[i + 1])
                i += 2
                continue
            if c == "'":
                in_s = False
            i += 1
            continue
        if c == "'":
            in_s = True
            out.append(c)
            i += 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            while i < n and src[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "*":
            while i < n and not (src[i] == "*" and i + 1 < n and src[i + 1] == "/"):
                out.append("\n" if src[i] == "\n" else " ")
                i += 1
            out.append("  ")
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)[:n]


def match_close(text, open_pos, open_ch, close_ch):
    """Index of the bracket that closes the one at open_pos (string-aware). -1 if none."""
    depth, i, n, in_s = 0, open_pos, len(text), False
    while i < n:
        c = text[i]
        if in_s:
            if c == "\\":
                i += 2
                continue
            if c == "'":
                in_s = False
        elif c == "'":
            in_s = True
        elif c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def sev_sort_key(f):
    return (cc.SEV_RANK[f["sev"]], f["check"], f["file"], f["line"])


def print_findings(findings, as_json=False):
    findings = sorted(dedupe(findings), key=sev_sort_key)
    if as_json:
        print(json.dumps(findings, indent=2))
        return
    for f in findings:
        print(f"[{f['sev']:<8}] {f['check']:<8} {f['file']}:{f['line']}  {f['evidence'][:150]}")
        if f["note"]:
            print(f"           note: {f['note']}")
    print(f"-- {len(findings)} findings")


def walk(root, exts):
    root = os.path.abspath(root)
    if os.path.isfile(root):
        return [root] if root.endswith(tuple(exts)) else []
    out = []
    for d, _, fs in os.walk(root):
        for f in fs:
            if f.endswith(tuple(exts)):
                out.append(os.path.join(d, f))
    return sorted(out)


def rel(path, base):
    try:
        return os.path.relpath(path, base)
    except ValueError:
        return path
