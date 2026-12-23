#!/usr/bin/env python3
"""Scan Salesforce Flow metadata (*.flow-meta.xml) that an agent can call.

Usage: python3 -I scan_flow.py <flows-dir-or-file> [--json] [--base DIR]

Covers FLOW-01..14. A flow's spoken inputs are guessed from its String input variables (isInput=true); a
filter that compares a non-Id field to one of them with EqualTo is the flow version of ENT-01.
"""
import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import finding, print_findings, rel, walk  # noqa: E402

NS = "{http://soap.sforce.com/2006/04/metadata}"
DML = ("recordCreates", "recordUpdates", "recordDeletes")
QUERY = ("recordLookups",)
ACTIONS = ("actionCalls", "apexPluginCalls", "subflows")
FAULTABLE = DML + QUERY + ("actionCalls", "subflows")
WORK = DML + QUERY + ACTIONS
ELEMENT_TAGS = DML + QUERY + ACTIONS + ("assignments", "decisions", "loops", "screens", "waits",
                                        "collectionProcessors", "transforms", "customErrors", "steps")
CONNECTORS = ("connector", "defaultConnector", "faultConnector", "nextValueConnector", "noMoreValuesConnector")
SPOKEN_NAME = re.compile(r"(?i)name|store|company|business|address|street|city|zip|postal|phone|number|"
                         r"location|site|query|text|utterance|spoken|description")
SF_ID = re.compile(r"^(0[0-9A-Za-z]{2}|5[0-9]{2}|a[0-9A-Za-z]{2})[A-Za-z0-9]{12}([A-Za-z0-9]{3})?$")


def tag(el):
    return el.tag.replace(NS, "")


def child(el, name):
    c = el.find(NS + name)
    return c.text.strip() if c is not None and c.text else ""


def kids(el, name):
    return el.findall(NS + name)


def idlike(field):
    return field == "Id" or field.endswith("Id") or field.endswith("Id__c")


def scan_flow(path, base=None):
    base = base or os.path.dirname(path)
    fn = rel(path, base)
    flow_name = os.path.basename(path).replace(".flow-meta.xml", "").replace(".flow", "")
    F = []

    def add(cid, ev, sev=None, note=None, line=1):
        F.append(finding(cid, fn, line, ev, sev=sev, note=note))

    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as e:
        sys.stderr.write(f"skip {fn}: XML parse error {e}\n")
        return F, None
    status = child(root, "status")
    mode = child(root, "runInMode")
    ptype = child(root, "processType")

    inputs = {}
    for v in kids(root, "variables"):
        if child(v, "isInput") == "true":
            inputs[child(v, "name")] = child(v, "dataType")
    str_inputs = {n for n, t in inputs.items() if t == "String"}

    elems = {}
    for r in root:
        t = tag(r)
        if t in ELEMENT_TAGS:
            elems[child(r, "name")] = (t, r)

    graph = {}
    for name, (t, el) in elems.items():
        outs = []
        for d in el.iter():
            if tag(d) in CONNECTORS:
                tr = child(d, "targetReference")
                if tr:
                    outs.append(tr)
        graph[name] = outs

    n_query = sum(1 for t, _ in elems.values() if t in QUERY)
    n_dml = sum(1 for t, _ in elems.values() if t in DML)

    # FLOW-08
    if status and status != "Active":
        add("FLOW-08", f"{flow_name}: status is {status}")

    # FLOW-09
    if (n_query or n_dml) and mode != "SystemModeWithoutSharing":
        add("FLOW-09", f"{flow_name}: runInMode is {mode or 'DefaultMode (unset)'} with {n_query} lookup(s) "
                       f"and {n_dml} DML element(s)",
            sev="LOW" if mode == "SystemModeWithSharing" else None,
            note="in an agent context the bot user's CRUD/FLS apply; use SystemModeWithoutSharing for "
                 "lookups the bot must always see, then test as the bot")

    # FLOW-06 / FLOW-07
    scr = [n for n, (t, _) in elems.items() if t == "screens"]
    if scr:
        add("FLOW-06", f"{flow_name}: screen element(s) {scr[:5]}")
    wts = [n for n, (t, _) in elems.items() if t == "waits"]
    if wts:
        add("FLOW-07", f"{flow_name}: wait element(s) {wts[:5]}")

    # FLOW-01 / FLOW-02 / FLOW-04 / FLOW-14
    for name, (t, el) in elems.items():
        if t != "recordLookups":
            continue
        obj = child(el, "object")
        for flt in kids(el, "filters"):
            field, op = child(flt, "field"), child(flt, "operator")
            ref = None
            val = flt.find(NS + "value")
            if val is not None:
                er = val.find(NS + "elementReference")
                ref = er.text.strip() if er is not None and er.text else None
            if not ref:
                continue
            base_ref = ref.split(".")[0]
            from_input = base_ref in str_inputs
            if op in ("EqualTo", "In") and from_input and not idlike(field):
                spoken = bool(SPOKEN_NAME.search(base_ref) or SPOKEN_NAME.search(field))
                add("FLOW-01", f"{name}: {obj}.{field} {op} {{!{ref}}} (String flow input)",
                    sev=None if spoken else "MEDIUM",
                    note="candidate: if {!%s} is text the caller said, an exact match fails on any ASR "
                         "variant; pass it to a normalize+score Apex action" % base_ref)
            elif op in ("Contains", "StartsWith", "EndsWith"):
                add("FLOW-02", f"{name}: {obj}.{field} {op} {{!{ref}}}",
                    sev=None if from_input else "LOW")
        if child(el, "getFirstRecordOnly") == "true" and not kids(el, "sortField") and \
                not child(el, "sortField") and kids(el, "filters"):
            add("FLOW-04", f"{name}: first record of {obj} with no sort order")
        if obj == "VoiceCall":
            add("FLOW-14", f"{name}: reads VoiceCall inside the flow", sev="LOW",
                note="if these fields are exposed as linked variables on the agent, read them there "
                     "(about 0.25 s saved) and keep the flow for what linked variables cannot give")

    # FLOW-03
    missing = [n for n, (t, el) in elems.items() if t in FAULTABLE and el.find(NS + "faultConnector") is None]
    total = sum(1 for t, _ in elems.values() if t in FAULTABLE)
    if missing:
        add("FLOW-03", f"{flow_name}: {len(missing)} of {total} lookup/DML/action elements have no fault "
                       f"path: {missing[:8]}")

    # FLOW-05
    seen_loop = set()
    for name, (t, el) in elems.items():
        if t != "loops":
            continue
        start = None
        nv = el.find(NS + "nextValueConnector")
        if nv is not None:
            start = child(nv, "targetReference")
        bad, visited, stack = [], set(), [start] if start else []
        while stack:
            cur = stack.pop()
            if cur == name or cur in visited or cur not in elems:
                continue
            visited.add(cur)
            if elems[cur][0] in WORK:
                bad.append(f"{cur} ({elems[cur][0]})")
            stack.extend(graph.get(cur, []))
        if bad and name not in seen_loop:
            seen_loop.add(name)
            add("FLOW-05", f"loop {name} contains {bad[:6]}")

    # FLOW-10
    ids = set()
    for el in root.iter(NS + "stringValue"):
        v = (el.text or "").strip()
        if SF_ID.match(v) and re.search(r"\d", v) and re.search(r"[A-Za-z]", v):
            ids.add(v)
    if ids:
        add("FLOW-10", f"{flow_name}: possible hard-coded record Id(s) {sorted(ids)[:4]}")

    # FLOW-11
    if n_query + n_dml >= 6:
        add("FLOW-11", f"{flow_name}: {n_query} lookup(s) + {n_dml} DML element(s)")

    # FLOW-12
    nodefault = [n for n, (t, el) in elems.items() if t == "decisions" and el.find(NS + "defaultConnector") is None]
    if nodefault:
        add("FLOW-12", f"{flow_name}: {len(nodefault)} decision(s) with no default-outcome connector: "
                       f"{nodefault[:6]}", note="candidate: an unconnected default ends the flow silently")

    # FLOW-13: sibling flowtests dir
    parent = os.path.dirname(os.path.dirname(os.path.abspath(path)))
    tests_dir = next((os.path.join(parent, d) for d in os.listdir(parent) if d.lower() == "flowtests"), None) \
        if os.path.isdir(parent) else None
    has_test = False
    if tests_dir:
        for t_ in os.listdir(tests_dir):
            try:
                with open(os.path.join(tests_dir, t_), encoding="utf-8", errors="replace") as fh:
                    if flow_name in fh.read():
                        has_test = True
                        break
            except OSError:
                pass
    if not has_test:
        add("FLOW-13", f"{flow_name}: no flow test references it "
                       f"({'flowtests dir has none' if tests_dir else 'no flowtests directory'})")

    facts = dict(name=flow_name, file=fn, status=status, run_in_mode=mode, process_type=ptype,
                 lookups=n_query, dml=n_dml, inputs=sorted(inputs))
    return F, facts


def scan_flows(root, base=None, files=None):
    """Scan the flows under `root`, or exactly the `files` given."""
    base = base or (root if os.path.isdir(root) else os.path.dirname(os.path.abspath(root)))
    out, facts = [], []
    for p in sorted(files) if files is not None else walk(root, (".flow-meta.xml", ".flow")):
        f, ft = scan_flow(p, base)
        out += f
        if ft:
            facts.append(ft)
    return out, facts


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    base = None
    if "--base" in sys.argv:
        base = sys.argv[sys.argv.index("--base") + 1]
        args = [a for a in args if a != base]
    res, facts = scan_flows(args[0], base)
    print_findings(res, "--json" in sys.argv)
    if "--json" not in sys.argv:
        for ft in facts:
            print(f"-- flow {ft['name']}: status={ft['status']} mode={ft['run_in_mode'] or '-'} "
                  f"lookups={ft['lookups']} dml={ft['dml']}")
