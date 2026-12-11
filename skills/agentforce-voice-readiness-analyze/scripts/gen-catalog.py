#!/usr/bin/env python3
"""Write references/checks-catalog.md from the registry, so the catalog and the scanners cannot drift apart.

Usage: python3 -I gen-catalog.py [OUTFILE]      (default: ../references/checks-catalog.md)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import cc  # noqa: E402


def main(out):
    L = ["# Voice-readiness check catalog", "",
         "Generated from `scripts/catalog_core.py` and the `checks_*.py` modules. Do not edit by hand: change the "
         "registry and run `python3 -I scripts/gen-catalog.py`.", ""]
    total = len(cc.C)
    by_kind = {k: sum(1 for m in cc.C.values() if m["kind"] == k) for k in ("auto", "review", "live")}
    by_scope = {k: sum(1 for m in cc.C.values() if m["scope"] == k) for k in ("any", "sf")}
    L.append(f"**{total} checks.** auto {by_kind['auto']} (a scanner detects it), review {by_kind['review']} "
             f"(needs judgment), live {by_kind['live']} (needs org or call evidence). Scope: any "
             f"{by_scope['any']} (any voice agent), sf {by_scope['sf']} (Agentforce / Salesforce).")
    L += ["", "| Severity | Meaning |", "|---|---|",
          "| CRITICAL | Silent in text and admin testing, certain on a live call. Block go-live. |",
          "| HIGH | Likely to fail real callers. Fix or consciously accept before go-live. |",
          "| MEDIUM | Degrades quality or latency, or hides a defect. Plan the fix. |",
          "| LOW | Hygiene or candidate worth a look. |",
          "| INFO | Context for the reviewer. |", ""]
    for cat, label in cc.CATEGORIES.items():
        items = sorted((m for m in cc.C.values() if m["cat"] == cat), key=lambda m: m["id"])
        if not items:
            continue
        L += [f"## {cat}: {label}", ""]
        for m in items:
            L.append(f"### {m['id']} {m['title']}")
            L.append(f"`{m['sev']}` `{m['kind']}` `{m['scope']}`")
            L.append("")
            L.append(f"- **Why:** {m['why']}")
            L.append(f"- **Fix:** {m['fix']}")
            if m["accept"]:
                L.append(f"- **Done when:** {m['accept']}")
            if m["tradeoff"]:
                L.append(f"- **Trade-off:** {m['tradeoff']}")
            if m["src"]:
                L.append(f"- **Source:** {m['src']}")
            L.append("")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w") as f:
        f.write("\n".join(L))
    print(f"wrote {out}: {total} checks")


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "references", "checks-catalog.md"))
