#!/usr/bin/env python3
"""Scan permission sets and cross-check them against an agent's apex:// and flow:// bindings.

Usage: python3 -I scan_permsets.py <permsets-dir-or-file> [--agent AGENT_FILE_OR_DIR] [--json]

PERM-01 / PERM-02  a bound Apex class / Flow has no enabled access entry in any scanned permission set
PERM-03            a permission set grants VoiceCall objects/fields (deploys can silently drop these)
PERM-04            a permission set still grants a superseded _Vn of a class the agent now binds
"""
import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import finding, print_findings, rel, walk  # noqa: E402

NS = "{http://soap.sforce.com/2006/04/metadata}"
VER = re.compile(r"^(.*)_V(\d+)$")


def text(el, name):
    c = el.find(NS + name)
    return c.text.strip() if c is not None and c.text else ""


def parse_permset(path):
    root = ET.parse(path).getroot()
    d = dict(file=path, label=text(root, "label"), classes={}, flows={}, voicecall_objs=[], voicecall_fields=[])
    for c in root.findall(NS + "classAccesses"):
        d["classes"][text(c, "apexClass")] = text(c, "enabled") == "true"
    for c in root.findall(NS + "flowAccesses"):
        d["flows"][text(c, "flow")] = text(c, "enabled") == "true"
    for o in root.findall(NS + "objectPermissions"):
        if text(o, "object") == "VoiceCall":
            d["voicecall_objs"].append(o)
    for fld in root.findall(NS + "fieldPermissions"):
        if text(fld, "field").startswith("VoiceCall."):
            d["voicecall_fields"].append(text(fld, "field"))
    return d


def scan_permsets(root, bindings=None, base=None, files=None):
    """Scan the permission sets under `root`, or exactly the `files` given. Grants are pooled across all of
    them before the PERM-01/02 binding check, so pass every set that is in scope in one call."""
    base = base or (root if os.path.isdir(root) else os.path.dirname(os.path.abspath(root)))
    F, sets = [], []
    for p in sorted(files) if files is not None else walk(root, (".permissionset-meta.xml", ".permissionset")):
        try:
            sets.append(parse_permset(p))
        except ET.ParseError as e:
            sys.stderr.write(f"skip {rel(p, base)}: {e}\n")

    def add(cid, ps, ev, sev=None, note=None):
        F.append(finding(cid, rel(ps["file"], base) if ps else "(permission sets)", 1, ev, sev=sev, note=note))

    for ps in sets:
        n_obj, n_fld = len(ps["voicecall_objs"]), len(ps["voicecall_fields"])
        if n_obj or n_fld:
            add("PERM-03", ps, f"{os.path.basename(ps['file'])}: grants VoiceCall ({n_obj} object entr"
                               f"{'y' if n_obj == 1 else 'ies'}, {n_fld} field entr{'y' if n_fld == 1 else 'ies'})",
                note="after every deploy query ObjectPermissions / FieldPermissions for the set; a deploy has "
                     "reported success while the org dropped these grants")
    bindings = bindings or []
    apex_bound = sorted({b["name"] for b in bindings if b["scheme"] == "apex"})
    flow_bound = sorted({b["name"] for b in bindings if b["scheme"] == "flow"})
    if sets:
        granted_c = {c for ps in sets for c, en in ps["classes"].items() if en}
        granted_f = {f for ps in sets for f, en in ps["flows"].items() if en}
        where = ", ".join(sorted(os.path.basename(ps["file"]).replace(".permissionset-meta.xml", "")
                                 for ps in sets))[:120]
        for c in apex_bound:
            if c not in granted_c:
                add("PERM-01", None, f"apex://{c} is bound by the agent and no scanned permission set grants it "
                                     f"({where})",
                    note="a new _Vn needs its classAccess in the set the bot holds; confirm with a "
                         "SetupEntityAccess query for that set")
        for fl in flow_bound:
            if fl not in granted_f:
                add("PERM-02", None, f"flow://{fl} is bound by the agent and no scanned permission set grants it "
                                     f"({where})",
                    sev="MEDIUM",
                    note="only the scanned sets are checked. If the flow runs live, access comes from a profile, "
                         "the Run Flows system permission or a set outside this folder: confirm with a "
                         "SetupEntityAccess query for the bot's sets before changing anything")
        roots = {}
        for c in apex_bound:
            m = VER.match(c)
            if m:
                roots[m.group(1)] = max(roots.get(m.group(1), 0), int(m.group(2)))
        for ps in sets:
            old = []
            for c, en in ps["classes"].items():
                m = VER.match(c)
                if en and m and m.group(1) in roots and int(m.group(2)) < roots[m.group(1)]:
                    old.append(c)
            if old:
                add("PERM-04", ps, f"{os.path.basename(ps['file'])}: still grants superseded "
                                   f"{sorted(old)[:8]}{' ...' if len(old) > 8 else ''}",
                    note="remove only after the rebind is verified live and a rollback version is named")
    facts = dict(permsets=[os.path.basename(p["file"]) for p in sets], bound_apex=apex_bound,
                 bound_flows=flow_bound, scanned=len(sets))
    return F, facts


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    bindings = []
    if "--agent" in sys.argv:
        from scan_agent import scan_agents
        agent_path = sys.argv[sys.argv.index("--agent") + 1]
        args = [a for a in args if a != agent_path]
        _, ft = scan_agents(agent_path)
        for x in ft:
            bindings += x["bindings"]
    res, facts = scan_permsets(args[0], bindings)
    print_findings(res, "--json" in sys.argv)
    if "--json" not in sys.argv:
        print(f"-- {facts['scanned']} permission set(s); {len(facts['bound_apex'])} bound class(es), "
              f"{len(facts['bound_flows'])} bound flow(s)")
