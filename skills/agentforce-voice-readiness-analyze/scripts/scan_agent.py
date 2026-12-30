#!/usr/bin/env python3
"""Scan an Agentforce Agent Script (.agent) file, or a directory of them.

Usage: python3 -I scan_agent.py <file.agent|dir> [--json] [--base DIR]

Handles both the `subagent X:` and the older `topic X:` syntax, `instructions: ->` (script + `|` prompt
lines) and `instructions: |` (plain prompt). It is a static scan: findings marked "candidate" in the note
need a human read; rule-absence checks (TTS-04/05/07, SAFE-*, DATA-04, TURN-17) look for the *rule text* in
the prompts, so a rule written in unusual words can be missed.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import finding, print_findings, read, rel, walk  # noqa: E402
from scan_prompt import rule_checks  # noqa: E402

VAR_DECL = re.compile(r'^    (\w+):\s*(mutable|linked)\s+([\w\[\]<>]+)(?:\s*=\s*(.*?))?\s*$')
QSTR = re.compile(r'"((?:[^"\\]|\\.)*)"')
VARREF = re.compile(r"@variables\.(\w+)")
SET_STMT = re.compile(r"^\s*set\s+@variables\.(\w+)\s*=\s*(.*)$")
WITH_STMT = re.compile(r"^\s*with\s+(\w+)\s*=\s*(.*)$")
BINDING = re.compile(r"^\s*(\w+):\s*(@actions\.\w+|@utils\.\w+)(?:\s+to\s+@(?:subagent|topic)\.(\w+))?")
TRANSITION_TO = re.compile(r"transition\s+to\s+@(?:subagent|topic)\.(\w+)")
TARGET = re.compile(r'^\s*target:\s*"([\w]+)://([^"]+)"')
ENTRY_IN = re.compile(r"(?i)company|account|store|site|address|street|city|zip|postal|location|customer")
NOTE_VAR = re.compile(r"(?i)desc|note|statement|summary|issue|reason|utterance|transcript|comment")
CALL_LEN = re.compile(r"(?i)^(turn_count|turns?|total_turns|call_turns|conversation_turns|turn_number|turn_index|message_count|exchange_count|interaction_count)$")
DIGIT_VAR = re.compile(r"(?i)phone|callback|digits|last_?four|zip|postal|email|ani\b|dtmf|pin")
NUMBER_VAR = re.compile(r"(?i)case|ticket|confirm|reference|order|request_number|booking|reservation|"
                        r"phone|callback|tracking")
GUARDRAIL_NAMES = re.compile(r"(?i)prompt_injection|reverse_engineering|inappropriate_content|toxicity|"
                             r"harmful|jailbreak|profanity")


def ind(l):
    return len(l) - len(l.lstrip(" "))


def split_top(lines):
    blocks = []
    for i, l in enumerate(lines):
        if l and not l[0].isspace() and not l.startswith("#"):
            m = re.match(r"^(\w+)(?:\s+(\w+))?\s*:", l)
            if m:
                blocks.append([m.group(1), m.group(2) or "", i, None])
    for k, b in enumerate(blocks):
        b[3] = blocks[k + 1][2] if k + 1 < len(blocks) else len(lines)
    return blocks


def sections(lines, a, b, indent):
    out = []
    pat = re.compile(r"^" + " " * indent + r"(\w+)\s*:")
    for i in range(a, b):
        if ind(lines[i]) == indent:
            m = pat.match(lines[i])
            if m:
                out.append([m.group(1), i, None])
    for k in range(len(out)):
        out[k][2] = out[k + 1][1] if k + 1 < len(out) else b
    return out


def words(s):
    return len(re.findall(r"[A-Za-z0-9']+", re.sub(r"\{!.*?\}", " ", s)))


def enclosing_cond(lines, i):
    """Nearest enclosing if / else if line above line i (by indentation), or ''."""
    want = ind(lines[i])
    for j in range(i - 1, -1, -1):
        st = lines[j].strip()
        if not st or st.startswith("#") or st.startswith("|"):
            continue
        if ind(lines[j]) < want:
            if re.match(r"(if|else if|elif)\b", st):
                return st
            want = ind(lines[j])
            if want == 0:
                return ""
    return ""


def scan_agent(path, base=None):
    base = base or os.path.dirname(path)
    text = read(path)
    lines = text.split("\n")
    fn = rel(path, base)
    F = []

    def add(cid, ln, ev, sev=None, note=None):
        F.append(finding(cid, fn, ln, ev, sev=sev, note=note))

    blocks = split_top(lines)
    top = {}
    for kw, nm, a, b in blocks:
        top.setdefault((kw, nm), (a, b))
    subs = [(nm, a, b, kw) for kw, nm, a, b in blocks if kw in ("subagent", "topic", "start_agent")]
    start_names = [nm for nm, a, b, kw in subs if kw == "start_agent"]

    def owner(lineno0):
        for nm, a, b, kw in subs:
            if a <= lineno0 < b:
                return nm
        return "system" if "system" in {k[0] for k in top} and \
            top[("system", "")][0] <= lineno0 < top[("system", "")][1] else ""

    # ------------------------------------------------ prompt text (system + subagents), with owner
    prompt = []          # (lineno1, text, owner)
    in_scalar = None
    for i, l in enumerate(lines):
        st = l.strip()
        if in_scalar is not None:
            if st == "":
                continue
            if ind(l) > in_scalar:
                prompt.append((i + 1, st, owner(i)))
                continue
            in_scalar = None
        m = re.match(r"^(\s*)(\w+):\s*\|[-+]?\s*$", l)
        if m:
            in_scalar = len(m.group(1))
            continue
        if st.startswith("|"):
            prompt.append((i + 1, st[1:].strip(), owner(i)))
    sys_prompt = [p for p in prompt if p[2] == "system"]
    sys_text = "\n".join(p[1] for p in sys_prompt)
    all_text = "\n".join(p[1] for p in prompt)
    all_low = all_text.lower()

    def has(pat, txt=None):
        return re.search(pat, txt if txt is not None else all_low, re.I) is not None

    # ------------------------------------------------ variables
    decl = {}
    vb = top.get(("variables", ""))
    var_lines = set()
    if vb:
        for i in range(vb[0] + 1, vb[1]):
            var_lines.add(i)
            m = VAR_DECL.match(lines[i])
            if m:
                decl[m.group(1)] = dict(line=i + 1, kind=m.group(2), type=m.group(3),
                                        default=m.group(4))

    sets, setvars, reads, cond_reads = {}, {}, {}, {}
    cond_lines = []
    setvar_indent = None
    bindings, model_bindings = [], {}
    for i, l in enumerate(lines):
        if i in var_lines:
            continue
        st = l.strip()
        if st.startswith("#") or st == "":
            continue
        is_prompt = st.startswith("|")
        if setvar_indent is not None and ind(l) <= setvar_indent:
            setvar_indent = None
        if re.search(r":\s*@utils\.setVariables", l):
            setvar_indent = ind(l)
        sm = SET_STMT.match(l)
        wm = WITH_STMT.match(l)
        rhs_scan = l
        if sm:
            sets.setdefault(sm.group(1), []).append((i + 1, sm.group(2)))
            rhs_scan = sm.group(2)
        elif wm and setvar_indent is not None:
            setvars.setdefault(wm.group(1), []).append((i + 1, wm.group(2)))
            rhs_scan = wm.group(2)
        for v in VARREF.findall(rhs_scan):
            reads[v] = reads.get(v, 0) + 1
        if not is_prompt and (st.startswith("if ") or st.startswith("else if ") or st.startswith("elif ")
                              or " available when " in l or st.startswith("available when")):
            cond_lines.append((i + 1, l))
            for v in VARREF.findall(rhs_scan):
                cond_reads[v] = cond_reads.get(v, 0) + 1
        bm = BINDING.match(l)
        if bm and not st.startswith("run ") and not is_prompt:
            model_bindings.setdefault(owner(i), []).append((i + 1, bm.group(1), bm.group(2), bm.group(3)))

    # ------------------------------------------------ action definitions
    actions = []           # dict(sub, name, line, target, scheme, tname, indicator, message, inputs, outputs)
    for nm, a, b, kw in subs:
        for key, ka, kb in sections(lines, a + 1, b, 4):
            if key != "actions":
                continue
            entries = sections(lines, ka + 1, kb, 8)
            for ename, ea, eb in entries:
                blk = lines[ea:eb]
                act = dict(sub=nm, name=ename, line=ea + 1, target=None, scheme=None, tname=None,
                           indicator=False, message=None, inputs=[], outputs=[])
                sec12 = sections(lines, ea + 1, eb, 12)
                for k2, a2, b2 in sec12:
                    l2 = lines[a2]
                    if k2 == "target":
                        tm = TARGET.match(l2)
                        if tm:
                            act["scheme"], act["tname"], act["target"] = tm.group(1), tm.group(2), l2.strip()
                    elif k2 == "include_in_progress_indicator":
                        act["indicator"] = "true" in l2.lower()
                    elif k2 == "progress_indicator_message":
                        qm = QSTR.search(l2)
                        act["message"] = qm.group(1) if qm else l2.split(":", 1)[1].strip()
                    elif k2 in ("inputs", "outputs"):
                        for iname, ia, ib in sections(lines, a2 + 1, b2, 16):
                            req = any("is_required" in x and "true" in x.lower() for x in lines[ia:ib])
                            act[k2].append((iname, req, ia + 1))
                if act["target"]:
                    actions.append(act)
                    bindings.append(dict(scheme=act["scheme"], name=act["tname"], sub=nm, action=ename,
                                         line=act["line"], file=fn))

    # ------------------------------------------------ top-level facts
    telephony = top.get(("connection", "telephony"))
    voice = top.get(("modality", "voice"))
    access = top.get(("access", ""))
    all_script = "\n".join(l for l in lines if not l.strip().startswith("#"))
    uses_escalate = bool(re.search(r"@utils\.escalate", all_script))

    # ================================================== LAT
    if not voice:
        add("LAT-06", 1, "no 'modality voice:' block in this bundle",
            note="if voice settings are managed outside the bundle (channel config), confirm they exist there")
    else:
        vtxt = "\n".join(lines[voice[0]:voice[1]])
        sp = re.search(r"outbound_speed:\s*([0-9.]+)", vtxt)
        if sp and not (0.7 <= float(sp.group(1)) <= 1.25):
            add("LAT-05", voice[0] + 1, f"outbound_speed: {sp.group(1)}")
        if "outbound_filler_sentences" not in vtxt:
            add("LAT-03", voice[0] + 1, "modality voice has no outbound_filler_sentences")
        if "speak_up_config" not in vtxt:
            add("LAT-04", voice[0] + 1, "modality voice has no speak_up_config")
    if telephony and "adaptive_response_allowed" not in "\n".join(lines[telephony[0]:telephony[1]]):
        add("LAT-10", telephony[0] + 1, "connection telephony does not set adaptive_response_allowed")

    pm_count = {}
    for act in actions:
        if not act["indicator"] or not act["message"]:
            add("LAT-01", act["line"],
                f"action {act['sub']}.{act['name']} -> {act['scheme']}://{act['tname']} has "
                f"{'no progress_indicator_message' if act['indicator'] else 'include_in_progress_indicator off'}",
                note="dead air while this action runs; only progress messages / fillers are audible")
        if act["message"]:
            pm_count[act["message"]] = pm_count.get(act["message"], 0) + 1
            if words(act["message"]) > 8:
                add("LAT-02", act["line"], f"progress message of {words(act['message'])} words: "
                                           f"\"{act['message'][:70]}\"")
    for msg, n in pm_count.items():
        if n >= 4:
            add("LAT-02", 1, f"progress message \"{msg[:60]}\" is reused on {n} actions")
    for nm, a, b, kw in subs:
        mb = model_bindings.get(nm, [])
        if len(mb) > 12:
            add("LAT-08", a + 1, f"{nm}: {len(mb)} model-callable bindings (actions + utils)")
        n_run = sum(1 for i in range(a, b) if re.match(r"^\s*run\s+@actions\.", lines[i]))
        if n_run >= 4:
            add("LAT-09", a + 1, f"{nm}: {n_run} `run @actions` steps in one subagent",
                sev="LOW", note="candidate: most are gated by conditions; check the longest chain that can "
                                "run in a single turn and sum its latency")
        chars = sum(len(p[1]) for p in prompt if p[2] == nm)
        if chars > 6000:
            add("LAT-07", a + 1, f"{nm}: ~{chars} chars of static prompt text",
                sev="MEDIUM" if chars > 12000 else "LOW",
                note="static total overstates what one turn renders when branches are stage-gated; measure "
                     "the rendered prompt size in a debug log")
    if len(sys_text) > 5000:
        add("LAT-07", top[("system", "")][0] + 1 if ("system", "") in top else 1,
            f"system instructions ~{len(sys_text)} chars", sev="LOW")

    # ================================================== static spoken messages (TTS-03, SAFE-11, TURN-13)
    statics = []
    err_msg = None
    sysb = top.get(("system", ""))
    if sysb:
        for key, ka, kb in sections(lines, sysb[0] + 1, sysb[1], 4):
            if key != "messages":
                continue
            for ename, ea, eb in sections(lines, ka + 1, kb, 8):
                chunk = " ".join(x.strip() for x in lines[ea:eb])
                body = chunk.split(":", 1)[1].strip()
                body = body[1:].strip() if body.startswith("|") else body
                statics.append((ea + 1, f"messages.{ename}", body.strip('"')))
                if ename == "error":
                    err_msg = (ea + 1, body.strip('"'))
        if err_msg is None:
            add("SAFE-11", sysb[0] + 1, "system.messages has no `error:` message")
        elif not re.search(r"(?i)transfer|connect|representative|agent|person|someone|hold|specialist|human",
                           err_msg[1]):
            add("SAFE-11", err_msg[0], f"error message offers no way forward: \"{err_msg[1][:90]}\"")
    if telephony:
        tb = [x for x in sections(lines, telephony[0] + 1, telephony[1], 4)]
        route = [x for x in tb if x[0] == "outbound_route_name"]
        if uses_escalate and not route:
            add("TURN-12", telephony[0] + 1, "connection telephony has no outbound_route_name",
                note="@utils.escalate has nowhere to route")
        for key, ka, kb in tb:
            if key == "escalation_message":
                chunk = " ".join(x.strip() for x in lines[ka:kb])
                body = chunk.split(":", 1)[1].strip().lstrip("|").strip().strip('"')
                statics.append((ka + 1, "telephony.escalation_message", body))
                if words(body) < 3:
                    add("TURN-13", ka + 1, f"escalation_message is only variables: {body[:100]}",
                        note="blank variables mean a silent transfer; add a static sentence first")
        if not any(k[0] == "escalation_message" for k in tb):
            add("TURN-13", telephony[0] + 1, "connection telephony has no escalation_message")
    elif uses_escalate:
        add("TURN-12", 1, "@utils.escalate used but there is no `connection telephony:` block",
            note="nothing defines where the transfer goes or what the caller hears")
    if voice:
        for i in range(voice[0], voice[1]):
            l = lines[i]
            if "speak_up_message" in l or l.strip().startswith("- "):
                for q in QSTR.findall(l):
                    statics.append((i + 1, "voice.filler/speak_up", q))
            if "outbound_filler_sentences" in l or "waiting" in l:
                for q in QSTR.findall(l):
                    statics.append((i + 1, "voice.filler", q))
    for act in actions:
        if act["message"]:
            statics.append((act["line"], f"progress({act['name']})", act["message"]))
    seen_static = set()
    for ln_, src_, s in statics:
        if (ln_, s) in seen_static or re.fullmatch(r"\s*\{!.*?\}\s*", s):
            continue
        seen_static.add((ln_, s))
        bad = re.search(r"<\s*/?[a-zA-Z]+[^>]*>|https?://|www\.|\*\*|\[[^\]]+\]\([^)]+\)|^#|"
                        r"[\U0001F300-\U0001FAFF☀-➿]", s)
        if bad:
            add("TTS-03", ln_, f"{src_}: \"{s[:90]}\"", note=f"unspeakable: {bad.group(0)!r}")
        elif words(s) > 25 and not src_.startswith("messages.welcome"):
            add("TTS-03", ln_, f"{src_}: {words(s)} words", note="long static messages cannot be interrupted usefully")

    # ================================================== variables: TURN-03/05/06/07/08
    def first_read_line(name):
        pat = re.compile(rf"@variables\.{name}\b")
        for i, l in enumerate(lines):
            if i in var_lines or l.strip().startswith("#"):
                continue
            if pat.search(l) and not re.match(rf"\s*(set\s+@variables\.{name}\s*=|with\s+{name}\s*=)", l):
                return i + 1
        return None

    for name, d in decl.items():
        if d["kind"] == "mutable" and d["default"] is None:
            sets_l = [x[0] for x in sets.get(name, [])] + [x[0] for x in setvars.get(name, [])]
            fs, fr = (min(sets_l) if sets_l else None), first_read_line(name)
            ordered = fs is not None and fr is not None and fs < fr
            cmp_read = fr is not None and re.search(rf"@variables\.{name}\s*(==|!=|<=|>=|<|>)|"
                                                  rf"(==|!=|<=|>=|<|>)\s*@variables\.{name}\b", lines[fr - 1])
            if d["type"] == "number":
                add("TURN-03", d["line"], f"{name}: mutable number with no default",
                    sev="HIGH" if (cmp_read and not ordered) else "MEDIUM",
                    note=(f"first set at line {fs}, first read at line {fr}: safe only if no path reads it first"
                          if ordered else
                          "a null number compared in a router crashed turn 1" if cmp_read else
                          f"first read (line {fr}) is a pass-through, not a comparison; give it `= 0` anyway"))
            elif d["type"] == "boolean":
                add("TURN-03", d["line"], f"{name}: mutable boolean with no default", sev="MEDIUM")
            else:
                add("TURN-03", d["line"], f"{name}: mutable {d['type']} with no default", sev="LOW",
                    note="null until first set; comparisons to \"\" are false until then")
    for v, n in sorted(reads.items()):
        if v not in decl:
            first = next((i + 1 for i, l in enumerate(lines) if f"@variables.{v}" in l and i not in var_lines), 1)
            add("TURN-08", first, f"@variables.{v} is referenced but never declared")
    for name, d in decl.items():
        written = name in sets or name in setvars
        if d["kind"] == "mutable":
            if not written and name in reads:
                if name.endswith("_at_turn_start") or name.endswith("_snapshot"):
                    add("TURN-06", d["line"], f"{name} is a turn-start snapshot read {reads[name]}x but never "
                                              f"captured (default {d['default']!r})", sev="HIGH",
                        note="every condition gated on this snapshot is permanently false (or true) at its "
                             "default: if it gates an escalate-after-retry action, that action can never "
                             "become available. Capture it at the top of the turn "
                             "(before_reasoning: set @variables.<name> = @variables.<live counter>) and "
                             "test with a two-non-answer preview")
                else:
                    add("TURN-06", d["line"], f"{name} is read {reads[name]}x but never set (default "
                                              f"{d['default']!r})", note="the branch it guards never changes")
            if not written and name not in reads:
                add("TURN-07", d["line"], f"{name}: mutable, never read, never set")
            elif written and name not in reads:
                add("TURN-07", d["line"], f"{name}: set but never read", sev="INFO",
                    note="write-only variable (may be intended for logging)")
        else:
            if name not in reads:
                add("TURN-07", d["line"], f"{name}: linked variable never read",
                    note="every linked field is a Bot context variable; unused ones add Builder commit risk")

    # state-literal orphans (TURN-05)
    comp = {}
    for ln_, l in cond_lines:
        for m in re.finditer(r"@variables\.(\w+)\s*(?:==|!=)\s*\"([^\"]*)\"", l):
            comp.setdefault(m.group(1), {}).setdefault(m.group(2), ln_)
    for var, lits in comp.items():
        d = decl.get(var)
        if not d or d["kind"] != "mutable" or var in setvars:
            continue
        assigned, nonliteral = set(), False
        for ln_, rhs in sets.get(var, []):
            rs = rhs.strip()
            lm = re.fullmatch(r"\"([^\"]*)\"", rs)
            if lm:
                assigned.add(lm.group(1))
            else:
                nonliteral = True
        dflt = (d["default"] or "").strip().strip('"')
        if nonliteral:
            continue
        for lit, ln_ in lits.items():
            if lit == "" or lit == dflt or lit in assigned:
                continue
            add("TURN-05", ln_, f"{var} is compared to \"{lit}\" but only ever assigned {sorted(assigned)[:6]}",
                note="dead branch: nothing sets that value")
        used_elsewhere = var in setvars or any(f"{{!@variables.{var}" in l for l in lines)
        if not used_elsewhere:
            for lit in sorted(assigned - set(lits)):
                if lit == "" or lit == dflt:
                    continue
                ln_ = next((ln2 for ln2, rhs in sets[var] if rhs.strip() == f'"{lit}"'), 1)
                add("TURN-05", ln_, f"{var} is set to \"{lit}\" but no condition ever tests that value",
                    sev="LOW", note="state that is set and never read can fall through to a catch-all")

    # counters and turn-start snapshots (TURN-01)
    counters = []
    for var, items in sets.items():
        for ln_, rhs in items:
            if re.fullmatch(rf"@variables\.{var}\s*\+\s*1", rhs.strip()) and var != "turn_count" and \
                    not re.search(r"(?i)^turn", var):
                counters.append((var, ln_))
                break
    snaps = [n for n in decl if "turn_start" in n or n.endswith("_snapshot")]
    for var, ln_ in counters:
        tested = []
        for l2, l in cond_lines:
            if re.search(rf"@variables\.{var}\s*(?:>=|>|==|<=|<)\s*\d", l):
                win = "\n".join(lines[l2 - 1:l2 + 6])
                if re.search(r"transition\s+to|@utils\.escalate|escalat", win):
                    tested.append((l2, l))
        if not tested:
            continue
        inc_cond = enclosing_cond(lines, ln_ - 1)
        if "@variables.turn_count" in inc_cond or re.search(r"checked_turn|last_turn|_this_turn", inc_cond):
            continue                    # increment is already once-per-turn guarded
        toks = {t for t in var.lower().split("_") if t not in ("count", "counter", "n", "num", "number", "tries")}
        covered = any(toks & set(s.lower().split("_")) for s in snaps)
        if not snaps:
            add("TURN-01", ln_, f"{var} is incremented and gates an escalation/transition ({len(tested)} "
                                f"conditions, first at line {tested[0][0]}) and the script has no "
                                f"*_at_turn_start snapshot variable",
                note="ask and evaluate can chain in one turn: snapshot at turn start and gate "
                     "escalate-after-retry on the snapshot")
        elif not covered:
            add("TURN-01", ln_, f"{var} is incremented and gates an escalation/transition ({len(tested)} "
                                f"conditions, first at line {tested[0][0]}); none of the snapshot variables "
                                f"{snaps[:3]}... looks like its turn-start copy",
                sev="LOW", note="candidate: confirm one ask/evaluate pair cannot chain within a single turn")

    # turn_count escalation (TURN-02)
    for ln_, l in cond_lines:
        m = re.search(r"@variables\.(\w+)\s*(>=|>)\s*(\d+)", l)
        if not m or not CALL_LEN.match(m.group(1)):
            continue
        window = "\n".join(lines[max(0, ln_ - 1):ln_ + 8])
        if re.search(r"transition\s+to|@utils\.escalate|@utils\.transition|escalat", window):
            add("TURN-02", ln_, l.strip()[:150], note="escalating on call length punishes healthy long calls")

    # ================================================== reachability / exits
    targets_in = {}
    for i, l in enumerate(lines):
        if l.strip().startswith("#"):
            continue
        for m in TRANSITION_TO.finditer(l):
            targets_in.setdefault(m.group(1), []).append(i + 1)
    for nm, a, b, kw in subs:
        blk = "\n".join(lines[a:b])
        if not re.search(r"transition\s+to|@utils\.transition|@utils\.escalate|@utils\.end_session|escalat", blk):
            hub_routed = any(tgt == nm for sn in start_names for _, _, b2, tgt in model_bindings.get(sn, [])
                             if b2 == "@utils.transition")
            planner_routed = hub_routed or (not targets_in and not any(
                b2 == "@utils.transition" for v in model_bindings.values() for _, _, b2, _ in v))
            add("TURN-09", a + 1, f"{kw} {nm} has no transition and no escalate",
                sev="LOW" if planner_routed else None,
                note=("hub-and-spoke: the start_agent router reaches this subagent and it has no exit of its own. "
                      "Confirm the router re-evaluates on the next turn, and that a caller can still reach a "
                      "person from here (SAFE-01)" if planner_routed else
                      "a caller can enter this subagent and never leave"))
        if kw != "start_agent" and nm not in targets_in and nm not in start_names:
            add("TURN-10", a + 1, f"{kw} {nm} is never the target of a transition")
        if GUARDRAIL_NAMES.search(nm):
            add("SAFE-10", a + 1, f"{kw} named {nm}")
        has_model_tr = any(b2 == "@utils.transition" for _, _, b2, _ in model_bindings.get(nm, []))
        after = [x for x in sections(lines, a + 1, b, 4) if x[0] == "after_reasoning"]
        if has_model_tr and after and any(re.search(r"transition\s+to", "\n".join(lines[x[1]:x[2]]))
                                          for x in after):
            add("TURN-04", after[0][1] + 1, f"{nm}: model-callable @utils.transition AND an after_reasoning "
                                            f"transition", sev="LOW",
                note="candidate: each model-callable transition must update the state variable "
                     "the after_reasoning tests, or both transitions fire")
    if not uses_escalate and not any(re.search(r"escalat", l) for l in lines):
        add("SAFE-01", 1, "no @utils.escalate anywhere in the script")

    # ================================================== prompt-rule presence checks (shared with scan_prompt.py)
    sys_first = top[("system", "")][0] + 1 if ("system", "") in top else 1
    rule_checks(prompt, add, sys_first)

    # ================================================== data capture (DATA-01/02/03)
    def lhs_is_note(v):
        return NOTE_VAR.search(v) is not None

    def snap_accum(var):
        """True if some site builds var from a turn-start copy + new input (the accumulate pattern)."""
        for items in list(sets.get(var, [])) + list(setvars.get(var, [])):
            rs = items[1]
            if "user_input" in rs and ("_at_turn_start" in rs or re.search(rf"@variables\.{var}\b", rs)):
                return True
        return False

    def once_per_turn(ln_):
        c = enclosing_cond(lines, ln_ - 1)
        return bool(re.search(r"turn_count|checked_turn|_this_turn|_at_turn_start", c))

    seen_data = set()

    def data_sites(var, ln_, rs, form):
        if rs == "..." :
            if DIGIT_VAR.search(var):
                add("DATA-03", ln_, f"{form} {var} = ...  (model transcribes a digit string)",
                    note="candidate: model-written digits are plausible but not heard; read back digit by "
                         "digit or take the value from the platform (ANI / linked var)")
            elif lhs_is_note(var):
                add("DATA-01", ln_, f"{form} {var} = ...  (model decides what the note contains)",
                    sev="LOW", note="candidate: the model may drop earlier statements; accumulate in script "
                                    "from a turn-start snapshot")
        elif re.fullmatch(r"@system_variables\.user_input", rs) and lhs_is_note(var):
            if snap_accum(var):
                add("DATA-01", ln_, f"{form} {var} = user_input (replace)", sev="INFO",
                    note="this variable is accumulated elsewhere, so this site reads as an intentional "
                         "first-capture / reset; confirm")
            else:
                add("DATA-01", ln_, f"{form} {var} = user_input replaces the earlier text and the variable is "
                                    f"never accumulated anywhere",
                    note="keep every caller statement: var = var_at_turn_start + ' ' + user_input")
        if "user_input" in rs and re.search(rf"@variables\.{var}\b(?!_at)", rs) and not once_per_turn(ln_):
            add("DATA-02", ln_, f"{var} appended to itself with no once-per-turn guard or turn-start "
                                f"snapshot: {rs[:90]}")

    for var, items in sets.items():
        for ln_, rhs in items:
            data_sites(var, ln_, rhs.strip(), "set")
    for var, items in setvars.items():
        for ln_, rhs in items:
            data_sites(var, ln_, rhs.strip(), "with")

    # ================================================== TTS-01: numbers interpolated into prompt text
    built = {m.group(1) for m in re.finditer(r"@variables\.(\w+)\[\s*0\s*\]", all_script)}
    for ln_, t, ow in prompt:
        for m in re.finditer(r"\{!@variables\.(\w+)\}", t):
            v = m.group(1)
            if NUMBER_VAR.search(v) and not v.endswith("_sentence") and not v.endswith("_line"):
                d = decl.get(v)
                if d and d["kind"] == "linked":
                    continue
                if v in built:
                    add("TTS-01", ln_, f"{{!@variables.{v}}} is interpolated in prompt text", sev="LOW",
                        note=f"a script-built spaced-digit version of {v} exists; make sure the prompt speaks "
                             f"that one, not the raw value")
                else:
                    add("TTS-01", ln_, f"{{!@variables.{v}}} is interpolated in prompt text",
                        note="the model reads it as a number or drops/adds digits; build a spaced-digit "
                             "string in the script")
    for var, items in sets.items():
        if re.search(r"(?i)sentence|message|line|speech|spoken", var):
            for ln_, rhs in items:
                for m in re.finditer(r"@variables\.(\w+)(?!\[)", rhs):
                    v = m.group(1)
                    if NUMBER_VAR.search(v) and v not in built and not v.endswith("_sentence"):
                        add("TTS-01", ln_, f"{var} built from raw {v} (no digit spacing)")

    # ================================================== ENT-12: model-filled entity slot without a confirm step
    ENT_SLOT = re.compile(r"(?i)store|company|business|site|address|street|city|zip|postal|account_?name|"
                          r"location_?name|customer_?name|contact_?name|first_?name|last_?name|^name$")
    confirm_pat = re.compile(r"confirm|read (it|that|them|this) back|is that right|did you say|is that correct|"
                             r"correct\?|repeat (it|that) back|right\?|verify|spell")
    for var, items in setvars.items():
        for ln_, rhs in items:
            if rhs.strip() != "..." or not ENT_SLOT.search(var):
                continue
            own = owner(ln_ - 1)
            sub_text = "\n".join(p[1] for p in prompt if p[2] == own).lower()
            if not confirm_pat.search(sub_text):
                add("ENT-12", ln_, f"with {var} = ...  in {own}: the model fills an entity slot and this "
                                   f"subagent's prompts contain no confirm / read-back / spell wording",
                    note="candidate: a verbatim capture (`= @system_variables.user_input`) feeding a fuzzy Apex "
                         "match is the safer shape; if a model-filled value must be used, read it back")

    # ================================================== PERM-05 / TEST-xx
    if not access or "default_agent_user" not in "\n".join(lines[access[0]:access[1]]):
        add("PERM-05", access[0] + 1 if access else 1, "no access.default_agent_user")

    def collapse(check, keyfn, fmt):
        nonlocal F
        mine = [f for f in F if f["check"] == check]
        if len(mine) < 2:
            return
        F = [f for f in F if f["check"] != check]
        groups = {}
        for f in mine:
            groups.setdefault(keyfn(f), []).append(f)
        for key, fs_ in groups.items():
            first = min(fs_, key=lambda x: x["line"])
            ev = fmt(key, fs_)
            F.append(dict(first, evidence=re.sub(r"\s+", " ", ev).strip()[:260]))

    def name_of(f):
        return f["evidence"].split(":", 1)[0].split(" ")[0]

    collapse("TURN-04", lambda f: "file",
             lambda k, g: f"{len(g)} subagents mix a model-callable @utils.transition with an after_reasoning "
                          f"transition: {', '.join(name_of(f) for f in g[:8])}")
    collapse("TURN-07", lambda f: (f["sev"], f["evidence"].split(": ", 1)[1] if ": " in f["evidence"] else ""),
             lambda k, g: f"{len(g)} variables, {k[1]}: {', '.join(name_of(f) for f in g[:10])}"
                          f"{' ...' if len(g) > 10 else ''}")
    def tts01_key(f):
        m = re.search(r"@variables\.(\w+)", f["evidence"])
        if m:
            return ("interpolated", m.group(1))
        return ("built", re.search(r"built from raw (\w+)", f["evidence"]).group(1))

    def tts01_text(k, g):
        lines_ = sorted({f["line"] for f in g})[:8]
        if k[0] == "interpolated":
            return f"{{!@variables.{k[1]}}} is interpolated into prompt text at lines {lines_}"
        return f"raw {k[1]} (no digit spacing) is used to build {', '.join(name_of(f) for f in g[:8])} at lines {lines_}"

    def ent12_slots(g):
        return ", ".join(sorted({re.search(r"with (\w+) =", f["evidence"]).group(1) for f in g}))

    collapse("TTS-01", tts01_key, tts01_text)
    collapse("ENT-12", lambda f: re.search(r" in (\w+): ", f["evidence"]).group(1),
             lambda k, g: f"{k}: the model fills entity slot(s) {ent12_slots(g)} "
                          f"and this subagent's prompts contain no confirm / read-back / spell wording")

    n_sub = len(subs)
    facts = dict(file=fn, subagents=n_sub, variables=len(decl), actions=len(actions),
                 bindings=bindings, prompt_chars=len(all_text), has_voice=bool(voice),
                 has_telephony=bool(telephony), lines=len(lines))
    return F, facts


def scan_agents(root, base=None):
    base = base or (root if os.path.isdir(root) else os.path.dirname(os.path.abspath(root)))
    out, facts = [], []
    for p in walk(root, (".agent",)):
        f, ft = scan_agent(p, base)
        out += f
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
    res, facts = scan_agents(args[0], base)
    print_findings(res, "--json" in sys.argv)
    if "--json" not in sys.argv:
        for ft in facts:
            print(f"-- {ft['file']}: {ft['subagents']} subagents, {ft['variables']} variables, "
                  f"{ft['actions']} actions, {len(ft['bindings'])} apex/flow bindings, voice={ft['has_voice']}, "
                  f"telephony={ft['has_telephony']}")
