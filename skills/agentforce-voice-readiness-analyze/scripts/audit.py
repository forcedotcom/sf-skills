#!/usr/bin/env python3
"""Voice-readiness audit: detect artifacts, run every scanner, merge, rank, write the report.

Usage:
  python3 -I audit.py <path> [<path> ...] [--out DIR] [--name NAME] [--prompt FILE_OR_DIR] [--live FILE] [--json]

  Starting from an org instead of files? Use org-audit.py (--org ALIAS --agent NAME): it retrieves the agent and
  everything it binds, reads the live org state, and calls this script with --live.

  <path>   a project root (sfdx project, retrieved metadata, or any folder). The audit finds:
             *.agent                      -> Agent Script scan (scan_agent.py)
             *.cls                        -> Apex scan (scan_apex.py)
             *.flow-meta.xml              -> Flow scan (scan_flow.py)
             *.permissionset-meta.xml     -> permission scan + binding cross-check (scan_permsets.py)
  --prompt a plain-text system prompt / tool spec for a NON-Salesforce voice agent (scan_prompt.py)
  --out    directory for voice-readiness-report.md and findings.json (default: ./voice-readiness-out)
  --live   live-org-facts.json written by org-audit.py (permission grants, TraceFlag, versions as read from the org)
  --expect-bound  set by org-audit.py: the bound Apex/Flow source was requested from the org, so a binding with no
           scanned source is a HIGH finding (the audit is incomplete) even when nothing at all was retrieved

Read-only: nothing is deployed, edited or activated. Exit code is 2 when any CRITICAL finding exists.
"""
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog_core as cc                                    # noqa: E402
from common import dedupe, finding, md5, sev_sort_key, strip_c_comments, walk  # noqa: E402
from scan_agent import scan_agents                           # noqa: E402
from scan_apex import scan_apex                              # noqa: E402
from scan_flow import scan_flows                             # noqa: E402
from scan_permsets import scan_permsets                      # noqa: E402
from scan_prompt import scan_prompts                         # noqa: E402

SKIP_DIRS = {"node_modules", ".git", ".sfdx", ".sf", "__pycache__"}
VER = re.compile(r"^(.*)_V(\d+)$")
GOLDEN_HINT = re.compile(r"(?i)golden|utterance|asr[_-]?variant|asr[_-]?test")
SHOW = {"CRITICAL": 12, "HIGH": 8, "MEDIUM": 5, "LOW": 3, "INFO": 2}

LIMITS = [
    "Barge-in / talk-over, TTS pronunciation, filler audio, silence timing and ASR confidence cannot be seen "
    "in source. Agent preview is text-only, so preview cannot show them either. They need a live call.",
    "Rule-presence checks (voice style, never-invent, injection guard, hazard rule...) search the prompt text "
    "for the rule's wording. A rule phrased unusually can be reported missing; a rule that is present can "
    "still be ignored by the model. Treat both as prompts to look, then prove with a test call.",
    "Apex taint tracking follows String inputs through assignments in the same method. A spoken value passed "
    "through a helper class, a custom-metadata lookup or a trigger is followed only when the helper is "
    "referenced by name from an invocable class.",
    "The scanners read source. They do not know what is deployed, what the Active agent version binds, what "
    "the bot user is granted, or whether a TraceFlag is live. The live checklist below covers that.",
    "Findings tagged 'candidate' are leads. Each needs a read of the cited lines before it is called a defect.",
]


def find_artifacts(paths):
    """Collect the files in scope: every artifact under a directory argument, exactly the file for a file argument.

    `apex_ctx` holds the sibling .cls files of the in-scope classes that are not themselves in scope. They are
    read only to resolve helpers and tests, so auditing one class never reports on its unrelated neighbours.
    """
    art = dict(agents=[], apex=[], flows=[], permsets=[], apex_ctx=[], dirs={})
    seen = set()
    for root in paths:
        root = os.path.abspath(root)
        if os.path.isfile(root):
            walker = [(os.path.dirname(root), [], [os.path.basename(root)])]
        else:
            walker = os.walk(root)
        for d, dns, fns in walker:
            dns[:] = [x for x in dns if x not in SKIP_DIRS]
            for f in fns:
                p = os.path.join(d, f)
                if p in seen:
                    continue
                seen.add(p)
                if f.endswith(".agent"):
                    art["agents"].append(p)
                elif f.endswith(".cls"):
                    art["apex"].append(p)
                elif f.endswith((".flow-meta.xml", ".flow")):
                    art["flows"].append(p)
                elif f.endswith((".permissionset-meta.xml", ".permissionset")):
                    art["permsets"].append(p)
    for k in ("apex", "flows", "permsets"):
        ds = sorted({os.path.dirname(p) for p in art[k]})
        art["dirs"][k] = ds
    in_scope = set(art["apex"])
    art["apex_ctx"] = sorted(
        os.path.join(d, f) for d in {os.path.dirname(p) for p in art["apex"]} for f in os.listdir(d)
        if f.endswith(".cls") and os.path.join(d, f) not in in_scope and os.path.isfile(os.path.join(d, f)))
    return art


def apex_sources(art):
    """{class name: path} for every Apex file the closure may read: in-scope classes plus their context."""
    return {os.path.basename(p)[:-4]: p for p in art["apex"] + art.get("apex_ctx", [])}


def bound_closure(art, bound_names):
    """Apex classes the agent calls plus helpers they reference by name (3 hops). Tests are not followed."""
    srcs = apex_sources(art)
    keep = {n for n in bound_names if n in srcs}
    frontier = list(keep)
    for _ in range(3):
        nxt = []
        for n in frontier:
            with open(srcs[n], encoding="utf-8", errors="replace") as fh:
                text = strip_c_comments(fh.read())
            text = re.sub(r"'(?:[^'\\\n]|\\.)*'", "''", text)     # class names inside strings are not references
            for tok in set(re.findall(r"\b[A-Za-z_]\w*\b", text)):
                if tok in srcs and tok not in keep and not tok.lower().endswith("test"):
                    keep.add(tok)
                    nxt.append(tok)
        frontier = nxt
    return keep


DATA_ACCESS = ("APEX-01", "APEX-02", "APEX-03")
GUARD = re.compile(r"if\s*\(\s*(?:(\w+)\.(\w+)\s*!=\s*true|!\s*(\w+)\.(\w+))\s*\)")


def refine_reach(findings, art, bound_apex, keep_c):
    """Static closure over-approximates what runs. Two precision steps for data-access findings:

    1. A finding in a class the agent reaches only through another class is capped at HIGH: the code path may
       not execute for the inputs the agent passes (e.g. a lookup that only queries when a Id is supplied).
    2. If every call site of the flagged method sits behind `if (opts.flag != true)` / `if (!opts.flag)` and the
       closure demonstrably sets that flag, the method is skipped on the live path: LOW. "Demonstrably" is
       deliberately strict (see flag_set_true): when it cannot be shown, the finding keeps its severity.
    """
    srcs = apex_sources(art)
    cache = {}

    def text_of(name):
        if name not in cache:
            with open(srcs[name], encoding="utf-8", errors="replace") as fh:
                cache[name] = strip_c_comments(fh.read())
        return cache[name]

    def flag_set_true(flag):
        """Name of a closure class that sets `<var>.<flag> = true` on a variable it then passes into a call, when
        no class in the closure ever assigns the flag anything but true. An assignment on a variable that is never
        passed on (`unused.flag = true`), or a second object that carries `flag = false`, proves nothing about the
        object the guarded call receives, so neither is accepted. Still a heuristic: it does not follow the
        argument into the guarded method."""
        texts = {n: text_of(n) for n in sorted(keep_c) if n in srcs}
        other = re.compile(r"\.%s\s*=(?!=)\s*(?!\s|true\b)" % re.escape(flag))
        if any(other.search(t) for t in texts.values()):
            return None
        for n, t in texts.items():
            for m in re.finditer(r"\b(\w+)\.%s\s*=\s*true\b" % re.escape(flag), t):
                if re.search(r"\w\s*\([^;]*\b%s\b" % re.escape(m.group(1)), t[m.end():]):
                    return n
        return None

    for f in findings:
        if f["check"] not in DATA_ACCESS:
            continue
        cls = os.path.basename(f["file"])[:-4] if f["file"].endswith(".cls") else None
        if cls not in srcs or cls not in keep_c:
            continue
        m = re.search(r"(?:method |in )(\w+)\(\)", f.get("note", ""))
        src = text_of(cls)
        if m:
            meth = m.group(1)
            calls = [c for c in re.finditer(r"(?<![\w.])%s\s*\(" % re.escape(meth), src)
                     if not re.search(r"(?:static|void|public|private|protected|global)\s+[\w<>,\s]*$",
                                      src[max(0, c.start() - 60):c.start()].split("\n")[-1])]
            flags = set()
            for c in calls:
                g = GUARD.findall(src[max(0, c.start() - 160):c.start()])
                if not g:
                    flags = None
                    break
                last = g[-1]
                flags.add(last[1] or last[3])
            if calls and flags:
                setter = next((s for s in (flag_set_true(x) for x in sorted(flags)) if s), None)
                if setter:
                    f["sev"] = "LOW"
                    f["note"] = (f["note"] + f" Skipped on the live path: every call to {meth}() is guarded by "
                                 f"{'/'.join(sorted(flags))}, {setter} sets it to true on an object it passes on, and "
                                 f"nothing in the closure assigns it any other value. Reachable only if another "
                                 f"caller leaves the option off.").strip()
                    continue
        if cls not in bound_apex and f["sev"] == "CRITICAL":
            f["sev"] = "HIGH"
            f["note"] = (f["note"] + " Reached through a helper, not bound directly: capped at HIGH until you "
                         "confirm the path runs for the inputs the agent passes.").strip()


def golden_set_present(paths):
    for root in paths:
        for d, dns, fns in os.walk(os.path.abspath(root)):
            dns[:] = [x for x in dns if x not in SKIP_DIRS]
            for f in fns:
                if GOLDEN_HINT.search(f):
                    return os.path.join(d, f)
    return None


def main(argv):
    args, flags = [], {}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--out", "--name", "--prompt", "--live") and i + 1 < len(argv):
            flags[a] = argv[i + 1]
            i += 2
        elif a.startswith("--"):
            flags[a] = True
            i += 1
        else:
            args.append(a)
            i += 1
    if not args and "--prompt" not in flags:
        sys.exit(__doc__)
    paths = args or [flags["--prompt"]]
    base = os.path.commonpath([os.path.abspath(p) if os.path.isdir(p) else os.path.dirname(os.path.abspath(p))
                               for p in paths])
    name = flags.get("--name") or os.path.basename(base.rstrip("/")) or "voice-agent"
    art = find_artifacts(args) if args else dict(agents=[], apex=[], flows=[], permsets=[], apex_ctx=[], dirs={})
    expect_bound = "--expect-bound" in flags

    findings, facts = [], dict(agents=[], apex={}, flows=[], perm={})
    # ---- agent scripts
    bindings = []
    for p in art["agents"]:
        r, ft = scan_agents(p, base)
        findings += r
        facts["agents"] += ft
        for x in ft:
            bindings += x["bindings"]
    # ---- Apex, Flows, permission sets: each scanner gets exactly the files in scope, in one call. Handing it the
    # parent directory would also audit unrelated neighbours of a single-file input, and scanning per directory would
    # check a permission-set grant against only the sets that happen to share that directory.
    if art["apex"]:
        r, facts["apex"] = scan_apex(base, base, files=art["apex"], context=art["apex_ctx"])
        findings += r
    if art["flows"]:
        r, facts["flows"] = scan_flows(base, base, files=art["flows"])
        findings += r
    if art["permsets"]:    # cross-checked against agent bindings
        r, facts["perm"] = scan_permsets(base, bindings, base, files=art["permsets"])
        findings += r
    # ---- plain prompts (non-Salesforce agents)
    if "--prompt" in flags:
        findings += scan_prompts(flags["--prompt"], base)

    # ---- cross-artifact: APEX-09 stale binding, missing class/flow behind a binding
    apex_names = {os.path.basename(p)[:-4] for p in art["apex"]}
    flow_names = {os.path.basename(p).split(".flow")[0] for p in art["flows"]}
    newest = {}
    for n in apex_names:
        m = VER.match(n)
        if m:
            newest[m.group(1)] = max(newest.get(m.group(1), 0), int(m.group(2)))
    for b in bindings:
        if b["scheme"] == "apex":
            m = VER.match(b["name"])
            if m and m.group(1) in newest and newest[m.group(1)] > int(m.group(2)):
                findings.append(finding(
                    "APEX-09", b["file"], b["line"],
                    f"{b['sub']}.{b['action']} binds {b['name']} but {m.group(1)}_V{newest[m.group(1)]} exists in "
                    f"the scanned source",
                    note="confirm which version is intended; never edit a bound class in place, ship _Vn+1 and "
                         "rebind in a new agent version"))
            if (art["apex"] or expect_bound) and b["name"] not in apex_names and "__" not in b["name"]:
                findings.append(finding(
                    "APEX-09", b["file"], b["line"],
                    f"{b['sub']}.{b['action']} binds apex://{b['name']}, which is not in the scanned classes",
                    sev="HIGH" if expect_bound else "MEDIUM",
                    note=("the org run could not retrieve this class, so its source was NOT audited; retrieve it and "
                          "re-run, or the binding points at something that is not deployed" if expect_bound else
                          "retrieve the class, or the binding points at something that is not deployed")))
        elif b["scheme"] == "flow" and (art["flows"] or expect_bound) and b["name"] not in flow_names \
                and "__" not in b["name"]:
            findings.append(finding(
                "FLOW-08", b["file"], b["line"],
                f"{b['sub']}.{b['action']} binds flow://{b['name']}, which is not in the scanned flows",
                sev="HIGH" if expect_bound else "MEDIUM",
                note=("the org run could not retrieve this flow, so its source was NOT audited; retrieve it and "
                      "re-run, or confirm it is active in the org" if expect_bound else
                      "retrieve the flow, or confirm it is active in the org")))
    # ---- live org facts (org-audit.py): confirmed findings, and what the org says about scanner findings
    live = None
    if flags.get("--live") not in (None, True):
        with open(flags["--live"]) as fh:
            live = json.load(fh)
        findings += live.get("findings", [])
        for f in findings:
            txt = live.get("annotations", {}).get(f["check"])
            if txt and f["check"] in DATA_ACCESS and f["file"].endswith(".cls"):
                f["note"] = (f["note"] + " " + txt).strip()
                if live.get("vc_read") is True and f["check"] in ("APEX-02", "APEX-03"):
                    lower = {"CRITICAL": "HIGH", "HIGH": "MEDIUM"}.get(f["sev"])
                    if lower:
                        f["sev"] = lower
    # ---- TEST-01 golden set
    has_sf = bool(art["agents"] or art["apex"] or art["flows"])
    if args and live is None:
        g = golden_set_present(args)
        if not g:
            findings.append(finding(
                "TEST-01", "(project)", 1,
                "no file named golden / utterance / asr-variant found anywhere under the scanned paths",
                note="candidate: if the golden set lives in another repo or a test org, point the audit at it"))

    findings = sorted(dedupe(findings), key=sev_sort_key)
    legacy = []
    if bindings:
        keep_c = bound_closure(art, {b["name"] for b in bindings if b["scheme"] == "apex"}) if art["apex"] else None
        keep_f = {b["name"] for b in bindings if b["scheme"] == "flow"}
        if keep_c is not None:
            refine_reach(findings, art, {b["name"] for b in bindings if b["scheme"] == "apex"}, keep_c)
            findings = sorted(findings, key=sev_sort_key)
        for f in findings:
            nm = os.path.basename(f["file"])
            if keep_c is not None and nm.endswith(".cls"):
                f["inuse"] = nm[:-4] in keep_c
            elif nm.endswith((".flow-meta.xml", ".flow")):
                f["inuse"] = nm.split(".flow")[0] in keep_f
            else:
                f["inuse"] = True
        legacy = [f for f in findings if not f["inuse"]]
        findings = [f for f in findings if f["inuse"]]
    scope_sf = has_sf
    report = render(name, base, art, facts, findings, scope_sf, legacy, live)
    out = flags.get("--out") or "voice-readiness-out"
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "voice-readiness-report.md"), "w") as f:
        f.write(report)
    with open(os.path.join(out, "findings.json"), "w") as f:
        json.dump(dict(name=name, base=base, generated=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                       artifacts={k: len(v) for k, v in art.items() if k not in ("dirs", "apex_ctx")},
                       source=(live or {}).get("source"),
                       live=(dict(read_at=live.get("read_at"), checked=live.get("checked"), facts=live.get("facts"))
                             if live else None),
                       findings=findings, not_bound_findings=legacy), f, indent=2)
    counts = {s: sum(1 for x in findings if x["sev"] == s) for s in cc.SEVERITIES}
    if "--json" in flags:
        print(json.dumps(dict(counts=counts, out=out), indent=2))
    else:
        print(f"voice-readiness audit of {name}: " + ", ".join(f"{counts[s]} {s}" for s in cc.SEVERITIES))
        if legacy:
            print(f"(+ {len(legacy)} findings in classes/flows the scanned agent does not bind: listed in the "
                  f"report appendix, not counted above)")
        print(f"artifacts: {len(art['agents'])} agent file(s), {len(art['apex'])} Apex file(s), "
              f"{len(art['flows'])} flow(s), {len(art['permsets'])} permission set(s)")
        print(f"report:   {os.path.join(out, 'voice-readiness-report.md')}")
        print(f"findings: {os.path.join(out, 'findings.json')}")
    return 2 if counts["CRITICAL"] else 0


def verdict(counts, scanned=True):
    if not scanned:
        return ("NOTHING SCANNED", "no .agent, .cls, flow or permission-set files were found under the given "
                                   "paths, so this report says nothing about the agent. Check the path")
    if counts["CRITICAL"]:
        return ("NOT READY", "at least one CRITICAL defect: the failure is silent in text/admin testing and "
                             "certain on a live call")
    if counts["HIGH"]:
        return ("READY WITH FIXES", "no CRITICAL defects; HIGH items should be fixed or consciously accepted "
                                    "before go-live")
    return ("STATIC-CLEAN", "no CRITICAL or HIGH findings in source. This is not a go-live clearance: work "
                            "through the live checklist and make at least one real call")


NOT_FROM_ORG = [
    "A golden utterance set (TEST-01) and ASR-variant tests (TEST-02): they live in a repo or test org, not in the "
    "org's metadata. Ask for them.",
    "Field-level security on VoiceCall and Case fields, sharing rules and record ownership (PERM-07): only the "
    "object-level grant was read. A runAs(bot) test proves the rest.",
    "Bot context variables (PERM-08), Case and VoiceCall field lengths, and Apex test coverage: not retrieved.",
    "Real latency, barge-in, TTS reading and ASR accuracy: they need a live call. See 'What this audit cannot see'.",
]


def render(name, base, art, facts, findings, scope_sf, legacy=None, live=None):
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    counts = {s: sum(1 for x in findings if x["sev"] == s) for s in cc.SEVERITIES}
    v, vwhy = verdict(counts, bool(art['agents'] or art['apex'] or art['flows'] or art['permsets']) or any(f['file'] != '(project)' for f in findings))
    L = []
    w = L.append
    w(f"# Voice readiness report: {name}")
    w("")
    if live:
        w(f"Generated {now} by the agentforce-voice-readiness-audit skill. Read-only audit of **{live.get('source')}**: source "
          f"retrieved from the org, org state read at {live.get('read_at')}.")
    else:
        w(f"Generated {now} by the agentforce-voice-readiness-audit skill. Read-only static audit of `{base}`.")
    w("")
    w(f"## Verdict: {v}")
    w("")
    w(vwhy + ".")
    w("")
    w("| Severity | Findings |")
    w("|---|---|")
    for s in cc.SEVERITIES:
        w(f"| {s} | {counts[s]} |")
    w("")
    w("**Scanned:** " + ", ".join([
        f"{len(art['agents'])} agent script(s)" if art["agents"] else "",
        f"{facts['apex'].get('invocable', 0)} invocable Apex class(es) ({facts['apex'].get('helpers', 0)} helpers, "
        f"{facts['apex'].get('tests', 0)} test classes seen)" if art["apex"] else "",
        f"{len(facts['flows'])} flow(s)" if facts["flows"] else "",
        f"{facts['perm'].get('scanned', 0)} permission set(s)" if facts["perm"] else ""]).replace(", ,", ",").strip(", "))
    if facts["agents"]:
        for a in facts["agents"]:
            w(f"- `{a['file']}`: {a['subagents']} subagents, {a['variables']} variables, {len(a['bindings'])} "
              f"Apex/Flow bindings, voice block: {'yes' if a['has_voice'] else 'NO'}, telephony: "
              f"{'yes' if a['has_telephony'] else 'NO'}")
    w("")
    if live and live.get("facts"):
        w("## Live org facts")
        w("")
        w("Read from the org by this run (read-only queries). A row marked `could not read` raised no finding.")
        w("")
        w("| Area | Item | Value | |")
        w("|---|---|---|---|")
        mark = {"ok": "ok", "warn": "check", "fail": "FAIL", "info": ""}
        for r in live["facts"]:
            w(f"| {r['area']} | {r['item']} | {str(r['value']).replace('|', '/')} | {mark.get(r['status'], '')} |")
        w("")
        w("**Not read from the org** (still yours to confirm):")
        w("")
        for x in NOT_FROM_ORG:
            w(f"- {x}")
        w("")

    # ---- fix first
    top = [f for f in findings if f["sev"] in ("CRITICAL", "HIGH")]
    seen, first = set(), []
    for f in top:
        k = (f["check"], f["sev"])
        if k in seen:
            continue
        seen.add(k)
        n = sum(1 for x in top if (x["check"], x["sev"]) == k)
        first.append((f, n))
    w("## Fix these first")
    w("")
    if not first:
        w("No CRITICAL or HIGH findings.")
    for f, n in first[:12]:
        m = cc.C[f["check"]]
        w(f"{len([1 for _ in first[:first.index((f, n)) + 1]])}. **{f['check']} {m['title']}** ({f['sev']}, "
          f"{n} location{'s' if n != 1 else ''}). {m['fix']}")
    w("")

    # ---- by category
    w("## Scorecard by category")
    w("")
    w("| Category | CRITICAL | HIGH | MEDIUM | LOW | INFO |")
    w("|---|---|---|---|---|---|")
    for cat, label in cc.CATEGORIES.items():
        row = [sum(1 for x in findings if x["check"].startswith(cat + "-") and x["sev"] == s) for s in cc.SEVERITIES]
        if sum(row):
            w(f"| {cat} {label} | " + " | ".join(str(n) for n in row) + " |")
    w("")

    # ---- findings
    w("## Findings")
    w("")
    for sev in cc.SEVERITIES:
        mine = [f for f in findings if f["sev"] == sev]
        if not mine:
            continue
        w(f"### {sev} ({len(mine)})")
        w("")
        by = {}
        for f in mine:
            by.setdefault(f["check"], []).append(f)
        for chk, fs in by.items():
            m = cc.C[chk]
            w(f"#### {chk}: {m['title']}  ({len(fs)} location{'s' if len(fs) != 1 else ''})")
            w("")
            w(f"- **Why it hurts a voice call:** {m['why']}")
            for f in fs[:SHOW[sev]]:
                w(f"- `{f['file']}:{f['line']}` {f['evidence']}")
                if f["note"]:
                    w(f"  - {f['note']}")
            if len(fs) > SHOW[sev]:
                w(f"- ... and {len(fs) - SHOW[sev]} more (all listed in findings.json)")
            w(f"- **Fix:** {m['fix']}")
            if m["tradeoff"]:
                w(f"- **Trade-off:** {m['tradeoff']}")
            if m["accept"]:
                w(f"- **Done when:** {m['accept']}")
            if m["src"]:
                w(f"- **Source:** {m['src']}")
            w("")

    # ---- checklist
    hit = {f["check"] for f in findings}
    w("## Manual and live checklist")
    w("")
    w("Static analysis cannot decide these. Each is a check from the catalog that needs a person, a live query "
      "or a real call. Tick them off before go-live.")
    w("")
    for kind, head in (("review", "Needs a read of the design"), ("live", "Needs the org or a real call")):
        items = [m for m in cc.C.values() if m["kind"] == kind and (scope_sf or m["scope"] == "any")]
        if not items:
            continue
        w(f"### {head}")
        w("")
        for m in sorted(items, key=lambda x: x["id"]):
            flag = " (a scanner already raised this)" if m["id"] in hit else ""
            done = bool(live) and m["id"] in (live.get("checked") or []) and m["id"] not in hit
            if done:
                w(f"- [x] **{m['id']} {m['title']}**: checked against the org at {live.get('read_at')}, no finding")
            else:
                w(f"- [ ] **{m['id']} {m['title']}**{flag}: {m['fix']}")
        w("")

    # ---- always-do live verification
    w("## Prove it live (never skip)")
    w("")
    if live:
        w(f"This run already read items 2 and 3 from the org ({live.get('read_at')}); see Live org facts. Items 1 "
          f"and 4 to 6 are still open.")
        w("")
    w("1. Run every Apex action as the bot user (`System.runAs`). The bot has no VoiceCall grants, so plain SOQL "
      "returns 0 rows for it while admin tests pass.")
    w("2. After any deploy, query ObjectPermissions / FieldPermissions and SetupEntityAccess for the bot's "
      "permission sets. Deploys have reported success while silently dropping grants.")
    w("3. Confirm an active TraceFlag on the bot's running user before each test round (24 h cap). An expired "
      "flag looks like 'nothing happened'.")
    w("4. Compare the org copy of the agent bundle by md5 against the validated source after Save, and confirm "
      "which version is Active. A deploy result does not tell you either.")
    w("5. Make one real call per release. Preview is text-only: barge-in, TTS reading and ASR errors do not exist there.")
    w("6. Turn every real failed call into a golden regression case with its ASR variants.")
    w("")

    # ---- bindings
    if facts["agents"]:
        w("## Agent to Apex/Flow bindings")
        w("")
        w("| Subagent | Action | Target | Scanned class/flow present |")
        w("|---|---|---|---|")
        apex_names = {os.path.basename(p)[:-4] for p in art["apex"]}
        flow_names = {os.path.basename(p).split(".flow")[0] for p in art["flows"]}
        for a in facts["agents"]:
            for b in a["bindings"]:
                present = ("yes" if b["name"] in (apex_names if b["scheme"] == "apex" else flow_names)
                           else ("n/a" if not (art["apex"] if b["scheme"] == "apex" else art["flows"]) else "NO"))
                w(f"| {b['sub']} | {b['action']} | {b['scheme']}://{b['name']} | {present} |")
        w("")

    if legacy:
        w("## Not bound by the scanned agent")
        w("")
        w(f"{len(legacy)} further findings sit in Apex classes and flows that no scanned agent binds (older "
          f"versions, unused helpers). They are not counted in the verdict. They matter if a rollback agent "
          f"version, another agent or a Flow/Process calls them, and they show which superseded versions "
          f"carry the same defect (a reason to retire them, not to patch them in place).")
        w("")
        w("| Class / flow | CRITICAL | HIGH | MEDIUM | LOW | INFO |")
        w("|---|---|---|---|---|---|")
        grp = {}
        for f in legacy:
            grp.setdefault(os.path.basename(f["file"]), []).append(f)
        for nm in sorted(grp, key=lambda k: (-sum(1 for f in grp[k] if f["sev"] == "CRITICAL"),
                                              -sum(1 for f in grp[k] if f["sev"] == "HIGH"), k))[:60]:
            row = [sum(1 for f in grp[nm] if f["sev"] == sv) for sv in cc.SEVERITIES]
            w(f"| {nm} | " + " | ".join(str(n) for n in row) + " |")
        if len(grp) > 60:
            w(f"| ... {len(grp) - 60} more | | | | | |")
        w("")
    w("## What this audit cannot see")
    w("")
    for x in LIMITS:
        w(f"- {x}")
    w("")
    w("## How to act on this report")
    w("")
    w("- Ship every Apex/Flow fix as a new `_Vn`; never edit a bound class or active flow in place. Name the "
      "rollback version before activating anything.")
    w("- Agent Script changes go through the Builder draft loop (deploy to the draft, Save, Activate). Do not "
      "patch planner or action bindings through the API.")
    w("- Every fix needs a trade-off note and a measurable acceptance criterion (match accuracy on the golden "
      "set, p95 action latency). Both are printed under each check above.")
    w("")
    return "\n".join(L)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
