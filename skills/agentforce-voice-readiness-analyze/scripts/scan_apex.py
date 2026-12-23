#!/usr/bin/env python3
"""Scan Apex classes called by a voice agent.

Usage: python3 -I scan_apex.py <classes-dir-or-file> [--json] [--base DIR]

What it scans:
  * every class with an @InvocableMethod (these are the agent actions)
  * helper classes that an invocable class references by name (same call path)
Test classes are used only to judge test coverage (APEX-06/07/08).

It is a static scan: it finds the patterns that failed in real voice calls. It cannot prove a value is
actually spoken; ENT findings carry a note telling the reviewer what to confirm.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (Lines, finding, match_close, print_findings, read, rel,  # noqa: E402
                    strip_c_comments, walk)

SPOKEN_FIELD = re.compile(r"(?i)name|street|address|city|store|phone|number|company|zip|postal|code|site|"
                          r"location|mobile|email|subject")
PHONE_FIELD = re.compile(r"(?i)phone|mobile|fax")
CODE_LIKE = re.compile(r"(?i)code|key|type|status|stage|developer|api|record")
ID_FIELD = re.compile(r"(?i)^(id|recordtypeid|ownerid)$|(?<=[a-z])id$")
RETRY_WORDS = re.compile(r"(?i)attempt|retry|retries|failed|miss")
ABBR_WORDS = re.compile(r"(?i)'(st|street|rd|road|hwy|highway|cir|circle|ave|avenue|blvd|dr|drive)'")
NUM_WORDS = re.compile(r"(?i)'(zero|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty)'")
FUZZY_WORDS = re.compile(r"(?i)levenshtein|editdistance|jaro|soundex|metaphone|similar|fuzzy|score|tokeni[sz]|"
                         r"ngram|trigram|bigram")
NORM_WORDS = re.compile(r"(?i)normali[sz]|canonical|standardi[sz]|abbrev")
MSG_VAR = re.compile(r"(?i)(\w*(?:message|msg|speech|utterance|spoken|prompt|text)\w*)\s*=\s*([^;]+);")
STR_LIT = re.compile(r"'(?:[^'\\\n]|\\.)*'")
CLAUSE = re.compile(r"(?i)([A-Za-z_][\w.]*)\s*(NOT\s+LIKE|LIKE|!=|=|NOT\s+IN|IN)\s*:\s*"
                    r"([A-Za-z_]\w*(?:\.[A-Za-z_]\w*|\([^()]*\))*)")
ASSIGN = re.compile(r"(?<![\w.])(\w+)\s*=\s*(?!=)([^;]+);")
METHOD = re.compile(r"(?m)^[ \t]*(?:@\w+(?:\([^)]*\))?\s*)*(?:public|private|global|protected)\s+"
                    r"(?:static\s+)?(?:override\s+)?[\w<>\[\],.\s]+?\s+(\w+)\s*\(([^)]*)\)\s*\{")
HEX_ID = re.compile(r"'(0[0-9A-Za-z]{2}[A-Za-z0-9]{12}(?:[A-Za-z0-9]{3})?)'")


def line_text(src, ln):
    return src.splitlines()[ln - 1].strip() if 0 < ln <= len(src.splitlines()) else ""


def class_info(src):
    m = re.search(r"(?im)^\s*(?:@\w+(?:\([^)]*\))?\s+)*(?:public|global|private)?\s*"
                  r"(with sharing|without sharing|inherited sharing)?\s*(?:virtual\s+|abstract\s+)?"
                  r"class\s+(\w+)", src)
    return (m.group(2), (m.group(1) or "").lower()) if m else ("", "")


def inner_classes(src):
    out = []
    for m in re.finditer(r"\bclass\s+(\w+)[^{;]*\{", src):
        end = match_close(src, m.end() - 1, "{", "}")
        out.append((m.group(1), m.end(), end if end > 0 else len(src)))
    return out


def invocable_io(src):
    """-> (input field list, output field list); a field is (name, type, attrs, pos)."""
    cls = inner_classes(src)
    fields = {}
    for name, a, b in cls:
        body = src[a:b]
        fl = []
        for m in re.finditer(r"@InvocableVariable\s*(?:\(([^)]*)\))?\s*(?:public|global)\s+([\w<>\[\],.]+)\s+"
                             r"(\w+)", body):
            fl.append((m.group(3), m.group(2), m.group(1) or "", a + m.start()))
        if fl:
            fields[name] = fl
    in_names = set()
    m = re.search(r"@InvocableMethod", src)
    if m:
        p = m.end()
        if p < len(src) and src[p:p + 1] == "(":
            e = match_close(src, p, "(", ")")
            p = e + 1 if e > 0 else p
        hdr_end = src.find("{", p)
        hdr = src[p:hdr_end if hdr_end > 0 else p + 400]
        pm = re.search(r"\(\s*(?:List<)?(\w+)>?\s+\w+\s*\)", hdr)
        if pm:
            in_names.add(pm.group(1))
    ins, outs = [], []
    for name, fl in fields.items():
        if name in in_names or (not in_names and re.search(r"(?i)req|input|param|arg", name)):
            ins += fl
        else:
            outs += fl
    return ins, outs


def methods_of(src):
    out = []
    for m in METHOD.finditer(src):
        end = match_close(src, m.end() - 1, "{", "}")
        out.append((m.start(), end if end > 0 else len(src), m.group(1)))
    return out


def method_at(ms, pos):
    best = ""
    for a, b, n in ms:
        if a <= pos <= b:
            best = n
    return best


def soql_statements(src):
    """Static [SELECT ...] statements -> (start, end, text)."""
    out = []
    for m in re.finditer(r"\[\s*SELECT\b", src, re.I):
        e = match_close(src, m.start(), "[", "]")
        if e > 0:
            out.append((m.start(), e, src[m.start():e + 1]))
    return out


def db_calls(src):
    out = []
    for m in re.finditer(r"\bDatabase\.(query|queryWithBinds|countQuery|getQueryLocator|insert|update|upsert|"
                         r"delete|undelete)\s*\(", src, re.I):
        e = match_close(src, m.end() - 1, "(", ")")
        out.append((m.start(), e if e > 0 else m.end(), m.group(1).lower(), src[m.start():(e if e > 0 else m.end()) + 1]))
    return out


def plain_dml(src):
    out = []
    for m in re.finditer(r"(?:^|[;{}])\s*(insert|update|upsert|delete|undelete|merge)\s+([^;]+);", src,
                         re.I | re.M):
        out.append((m.start(1), m.group(1).lower(), m.group(2).strip()))
    return out


def loop_bodies(src):
    out = []
    for m in re.finditer(r"\b(for|while)\s*\(", src):
        e = match_close(src, m.end() - 1, "(", ")")
        if e < 0:
            continue
        j = e + 1
        while j < len(src) and src[j] in " \t\r\n":
            j += 1
        if j < len(src) and src[j] == "{":
            k = match_close(src, j, "{", "}")
            if k > 0:
                out.append((j, k))
    return out


def taint(src, input_names):
    """Variables whose value derives from an invocable String input."""
    tainted = {n.lower() for n in input_names}
    norm, wild = {}, {}
    assigns = [(m.group(1), m.group(2)) for m in ASSIGN.finditer(src)]
    for _ in range(4):
        grew = False
        for var, rhs in assigns:
            vl = var.lower()
            words = set(w.lower() for w in re.findall(r"[A-Za-z_]\w*", rhs))
            if words & tainted and vl not in tainted:
                tainted.add(vl)
                grew = True
            if vl in tainted:
                if NORM_WORDS.search(rhs) or any(norm.get(w) for w in words):
                    norm[vl] = True
                if rhs.strip().startswith("'%") or any(wild.get(w) for w in words):
                    wild[vl] = True
    return tainted, norm, wild


def clauses_in(text):
    for m in CLAUSE.finditer(text):
        yield m.start(), m.group(1), re.sub(r"\s+", " ", m.group(2)).upper(), m.group(3)


def scan_class(path, src, info, tests, base, is_helper_of=None):
    f = []
    fn = rel(path, base)
    ln = Lines(src)
    cname, sharing = info
    inv = bool(re.search(r"@InvocableMethod", src))
    ins, outs = invocable_io(src) if inv else ([], [])
    spoken_inputs = [n for n, t, a, p in ins if t.lower() == "string" and not ID_FIELD.search(n)]
    tainted, norm, wild = taint(src, spoken_inputs)
    ms = methods_of(src)
    socl = soql_statements(src)
    calls = db_calls(src)
    note_helper = f"helper called from {is_helper_of}" if is_helper_of else ""

    # ---------- data-access mode (APEX-01/02/03)
    plain_s, plain_d, sys_n = [], [], 0
    vc_vars = set(re.findall(r"\b(?:List<)?VoiceCall>?\s+(\w+)", src))
    for a, b, text in socl:
        mode = re.search(r"(?i)\bWITH\s+(SYSTEM_MODE|USER_MODE)", text)
        if mode and mode.group(1).upper() == "SYSTEM_MODE":
            sys_n += 1
            continue
        frm = re.search(r"(?i)\bFROM\s+(\w+)", text)
        plain_s.append((a, text, (frm.group(1) if frm else "").lower()))
    for a, b, kind, text in calls:
        if "AccessLevel.SYSTEM_MODE" in text or "SYSTEM_MODE" in text:
            sys_n += 1
        elif kind in ("query", "querywithbinds", "countquery", "getquerylocator"):
            frm = re.search(r"(?i)\bFROM\s+(\w+)", text)
            plain_s.append((a, text, (frm.group(1) if frm else "").lower()))
        else:
            plain_d.append((a, kind, text))
    plain_s = [p for p in plain_s if p]
    for a, kind, target in plain_dml(src):
        if re.match(r"(?i)database\.", target):
            continue
        plain_d.append((a, kind, target))
    covered_apex02 = set()
    for a, text, obj in plain_s:
        l = ln.at(a)
        meth = method_at(ms, a)
        is_vc = obj == "voicecall" or re.search(r"(?i)\bFROM\s+VoiceCall\b", text)
        if (is_vc or RETRY_WORDS.search(meth) or RETRY_WORDS.search(text)) and RETRY_WORDS.search(meth + " " + text) \
                and is_vc:
            f.append(finding("APEX-03", fn, l, line_text(src, l),
                             note=f"method {meth}(): plain SOQL on VoiceCall. {note_helper}".strip()))
            covered_apex02.add(a)
        elif is_vc:
            f.append(finding("APEX-02", fn, l, line_text(src, l), note=f"method {meth}(). {note_helper}".strip()))
            covered_apex02.add(a)
    for a, kind, target in plain_d:
        if target.split()[0] in vc_vars or re.search(r"(?i)\bVoiceCall\b", target):
            l = ln.at(a)
            f.append(finding("APEX-02", fn, l, line_text(src, l),
                             note=f"plain DML on VoiceCall in {method_at(ms, a)}(). {note_helper}".strip()))
    rest_s = [p for p in plain_s if p[0] not in covered_apex02]
    if rest_s or plain_d:
        first = min([p[0] for p in rest_s] + [d[0] for d in plain_d])
        lines_s = sorted({ln.at(p[0]) for p in rest_s})
        lines_d = sorted({ln.at(d[0]) for d in plain_d})
        objs = sorted({p[2] for p in rest_s if p[2]})
        # Mixed class: the author used SYSTEM_MODE where it mattered, so the remaining plain statements are a
        # "confirm the bot has this grant" item. A class with no SYSTEM_MODE at all never considered the bot.
        sev = "MEDIUM" if sys_n else "HIGH"
        mixed = (f" while {sys_n} other statements use SYSTEM_MODE (mixed)" if sys_n
                 else " and none use SYSTEM_MODE")
        advice = ("confirm the bot user has read/edit on these objects (ObjectPermissions for its permission "
                  "sets) or switch them to SYSTEM_MODE; prove with a runAs(bot) test" if sys_n else
                  "switch every query/DML to SYSTEM_MODE and prove with a runAs(bot) test")
        f.append(finding("APEX-01", fn, ln.at(first),
                         f"{len(rest_s)} plain SOQL on {objs[:6]} (lines {lines_s[:8]}), {len(plain_d)} plain "
                         f"DML (lines {lines_d[:8]}){mixed}",
                         sev=sev, note=(advice + ". " + note_helper).strip()))

    # ---------- statements for ENT / loops / counts
    all_queries = [(a, text) for a, b, text in socl] + [(a, text) for a, b, k, text in calls
                                                        if k in ("query", "querywithbinds")]
    if inv:
        n_q = len(all_queries)
        if n_q > 8:
            f.append(finding("APEX-05", fn, ln.at(all_queries[0][0]),
                             f"{n_q} SOQL statements in the class (static count; the path an action takes "
                             f"runs fewer - measure with Limits.getQueries() in the debug log)"))
    for a, b in loop_bodies(src):
        for qa, text in all_queries:
            if a < qa < b:
                f.append(finding("APEX-04", fn, ln.at(qa), line_text(src, ln.at(qa)), note=note_helper))
        for da, kind, tgt in plain_d:
            if a < da < b:
                f.append(finding("APEX-04", fn, ln.at(da), line_text(src, ln.at(da)), note="DML in loop"))
        for ca, cb, kind, text in calls:
            if kind in ("insert", "update", "upsert", "delete") and a < ca < b:
                f.append(finding("APEX-04", fn, ln.at(ca), line_text(src, ln.at(ca)), note="DML in loop"))

    # ---------- entity matching (ENT-01..09)
    ent_hits = []
    pieces = [(a, text) for a, text in all_queries]
    for m in STR_LIT.finditer(src):
        if CLAUSE.search(m.group(0)):
            pieces.append((m.start(), m.group(0)))
    for a, text in pieces:
        for off, fld, op, bind in clauses_in(text):
            last = fld.split(".")[-1]
            if ID_FIELD.search(last) or not (SPOKEN_FIELD.search(last) or op.endswith("LIKE")):
                continue
            tokens = [t.lower() for t in re.findall(r"[A-Za-z_]\w*", bind)]
            is_taint = any(t in tainted for t in tokens)
            is_norm = any(norm.get(t) for t in tokens)
            like = "LIKE" in op
            if not is_taint and not (is_helper_of and like):
                continue
            if PHONE_FIELD.search(last) and is_norm and not like:
                continue
            sev, note = "HIGH", ""
            if not is_taint:
                sev, note = "MEDIUM", f"helper called from {is_helper_of}: confirm the bound value is spoken"
            elif not like and CODE_LIKE.search(" ".join(tokens)):
                sev, note = "MEDIUM", ("code-like value: if the script owns it (a code chosen from a list), "
                                       "ignore; if the caller or model can produce it from speech, it is "
                                       "ASR-exposed")
            elif is_norm:
                sev, note = "MEDIUM", ("value is normalized but the stored side is compared as-is; normalize "
                                       "the stored side too (key field) or score in Apex")
            else:
                note = ("confirm this value originates from speech or a model-transcribed slot; if it is a "
                        "script-owned id/code, downgrade")
            l = ln.at(a + off) if a >= 0 else 0
            evid = f"{fld} {op.replace('  ', ' ')} :{bind}"
            f.append(finding("ENT-01", fn, l, evid, sev=sev, note=note))
            ent_hits.append((l, fld, op, a, text, tokens))
            if like and (any(wild.get(t) for t in tokens) or re.search(r"LIKE\s+'%", text, re.I)):
                f.append(finding("ENT-02", fn, l, f"{fld} {op} :{bind} (leading wildcard)"))
    if ent_hits:
        for l, fld, op, a, text, tokens in ent_hits:
            if re.search(r"(?i)\bLIMIT\s+1\b", text):
                f.append(finding("ENT-04", fn, l, f"LIMIT 1 on a spoken-value query ({fld} {op})"))
            if not re.search(r"(?i)\bAccountContactRelation\b|\bContactId\b|\bAccountId\b|\bParentId\b|"
                             r"\bId\s+IN\s*:", text):
                f.append(finding("ENT-09", fn, l, f"query filters only on {fld}; no contact/account/parent "
                                 f"narrowing in the statement"))
        first_l = ent_hits[0][0]
        low = [h for h in ent_hits if h[1].split(".")[-1]]
        if not NORM_WORDS.search(src):
            f.append(finding("ENT-03", fn, first_l, "no normalization identifier anywhere in the class"))
        if not ABBR_WORDS.search(src) and any(re.search(r"(?i)name|street|address|city", h[1]) for h in ent_hits):
            f.append(finding("ENT-07", fn, first_l, "no abbreviation table (st/street, rd/road, cir/circle ...)"))
        if not FUZZY_WORDS.search(src):
            f.append(finding("ENT-08", fn, first_l, "no fuzzy / phonetic / score logic anywhere in the class"))
        if any(re.search(r"(?i)number|phone|zip|postal|store|code", h[1]) for h in low) and \
                not NUM_WORDS.search(src):
            f.append(finding("ENT-06", fn, first_l,
                             "numeric / id field matched with no spoken-number handling (fifteen twenty, oh, "
                             "double seven)"))
    if inv and (ent_hits or re.search(r"(?i)lookup|resolve|match|find|search", cname)):
        if not any(re.search(r"(?i)score|confidence|candidate|matchcount|count|numMatches|method", n)
                   for n, t, a, p in outs):
            f.append(finding("ENT-05", fn, ln.at(outs[0][3]) if outs else 1,
                             f"output fields {[n for n, t, a, p in outs][:8]} carry no score / count / "
                             f"candidate list", note="the script cannot choose act / confirm / re-ask"))

    # ---------- invocable-only hygiene
    if inv:
        for n, t, a, p in ins:
            if re.search(r"(?i)required\s*=\s*true", a) and t.lower() == "string" and \
                    re.search(r"(?i)name|address|street|store|phone|number|company|city|zip|account|site", n + a) \
                    and not ID_FIELD.search(n):
                f.append(finding("APEX-14", fn, ln.at(p), f"required input '{n}' ({t}) receives ASR text"))
        guards = src
        seen_expr = set()
        for m in re.finditer(r"\b(\w+)\.(\w+)\.(trim|toLowerCase|toUpperCase|length|split|contains|startsWith|"
                             r"endsWith|replace|substring|left|right|normalizeSpace|deleteWhitespace)\(", src):
            obj, fld = m.group(1), m.group(2)
            if fld.lower() not in {n.lower() for n in spoken_inputs} or (obj, fld) in seen_expr:
                continue
            seen_expr.add((obj, fld))
            expr = re.escape(f"{obj}.{fld}")
            if not re.search(rf"isBlank\(\s*{expr}\s*\)|isNotBlank\(\s*{expr}\s*\)|{expr}\s*(==|!=)\s*null|"
                             rf"isEmpty\(\s*{expr}\s*\)", guards, re.I):
                f.append(finding("APEX-15", fn, ln.at(m.start()), line_text(src, ln.at(m.start())),
                                 note="no isBlank / null guard on this input anywhere in the class"))
        # tests
        mine = [t for tn, t in tests.items() if re.search(rf"\b{re.escape(cname)}\b", t)]
        if not mine:
            f.append(finding("APEX-06", fn, 1, f"no test class references {cname}"))
        else:
            if not any(re.search(r"(?i)System\.runAs", t) for t in mine):
                f.append(finding("APEX-07", fn, 1, f"{len(mine)} test class(es) exist, none calls System.runAs"))
            if not any(re.search(r"Limits\.get(Queries|CpuTime|DmlStatements)", t) for t in mine):
                f.append(finding("APEX-08", fn, 1, f"{len(mine)} test class(es) exist, none asserts Limits.*"))
            if ent_hits and not any(re.search(r"(?i)maine|mac ?donald|fifteen|\bcir\b|circle|\bhwy\b|highway|"
                                              r"\bstreet\b.*\bst\b|\bsaint\b", t) for t in mine):
                f.append(finding("TEST-02", fn, 1,
                                 f"lookup class {cname}: its test classes contain no ASR-style variants "
                                 f"(abbreviation swaps, number words, homophones)"))
        # replay guard on create actions
        if re.search(r"(?i)new\s+(Case|WorkOrder)\s*\(|insert\s+\w*(case|workorder)\w*", src) and \
                not re.search(r"(?i)replay|idempot|duplicate|already|existing|dedup", src):
            f.append(finding("DATA-07", fn, 1, f"{cname} inserts Case/WorkOrder with no replay / duplicate guard"))
        if sharing == "with sharing":
            f.append(finding("APEX-18", fn, 1, f"class {cname} is 'with sharing'",
                             note="sharing rules can hide records from the bot user"))
        if not re.search(r"(?i)system\.debug|\blog\w*\(", src) and (ent_hits or
                                                                  re.search(r"(?i)lookup|resolve|match", cname)):
            f.append(finding("DATA-06", fn, 1, f"{cname} logs nothing (no System.debug / logger)"))

    # ---------- any scanned class
    for m in re.finditer(r"(?i)\bFOR\s+UPDATE\b", src):
        f.append(finding("APEX-13", fn, ln.at(m.start()), line_text(src, ln.at(m.start())), note=note_helper))
    for m in re.finditer(r"(?i)\[\s*FIND\b|\bSearch\.query\s*\(", src):
        f.append(finding("APEX-19", fn, ln.at(m.start()), line_text(src, ln.at(m.start())), note=note_helper))
    if re.search(r"\bnew\s+Http\s*\(|\bHttpRequest\b", src) and not re.search(r"(?i)setTimeout\s*\(", src):
        m = re.search(r"\bnew\s+Http\s*\(|\bHttpRequest\b", src)
        f.append(finding("APEX-12", fn, ln.at(m.start()), line_text(src, ln.at(m.start())),
                         note="default callout timeout is 10 s of dead air"))
    for m in re.finditer(r"catch\s*\(\s*\w+(?:\.\w+)*\s+\w+\s*\)\s*\{", src):
        e = match_close(src, m.end() - 1, "{", "}")
        body = src[m.end():e] if e > 0 else ""
        if not re.search(r"\bthrow\b|\breturn\b|[^=!<>]=[^=]|\.add\(|\.put\(", body):
            f.append(finding("APEX-10", fn, ln.at(m.start()), line_text(src, ln.at(m.start())),
                             note="catch block only logs: " + re.sub(r"\s+", " ", body.strip())[:80]))
    for m in HEX_ID.finditer(src):
        v = m.group(1)
        if re.search(r"\d", v) and re.search(r"[A-Za-z]", v):
            f.append(finding("APEX-11", fn, ln.at(m.start()), line_text(src, ln.at(m.start()))))
    for m in re.finditer(r"(?i)(\w+)\s*=\s*([^;]*\bgetMessage\(\)[^;]*);", src):
        if re.search(r"(?i)message|msg|error|status|text", m.group(1)) and inv:
            f.append(finding("APEX-16", fn, ln.at(m.start()), line_text(src, ln.at(m.start()))))
    if inv:
        for a, text in all_queries:
            if re.search(r"(?i)\bLIMIT\b|count\s*\(|\bWHERE\s+Id\s*=|\bFROM\s+\w+\s+WHERE\s+Id\s*=", text):
                continue
            f.append(finding("APEX-17", fn, ln.at(a), re.sub(r"\s+", " ", text)[:120]))
    for m in MSG_VAR.finditer(src):
        for lit in STR_LIT.findall(m.group(2)):
            body = lit[1:-1]
            if re.search(r"<\s*/?[a-zA-Z]+[^>]*>|https?://|\\n|\*\*|[A-Z]{3,}_[A-Z_]{3,}|[\U0001F300-\U0001FAFF]",
                         body):
                f.append(finding("TTS-02", fn, ln.at(m.start()), f"{m.group(1)} = {lit[:100]}",
                                 note="unspeakable markup / URL / newline / enum code in text the caller hears"))
            elif len(body) > 220:
                f.append(finding("TTS-03", fn, ln.at(m.start()), f"{m.group(1)} = {len(body)}-char literal"))
    for m in re.finditer(r"(?i)(\w*(?:message|msg|speech)\w*)[^;]*\.format\(\s*'[yMdHhms\-/: T']*y{4}", src):
        f.append(finding("TTS-08", fn, ln.at(m.start()), line_text(src, ln.at(m.start()))))
    for m in re.finditer(r"(?i)\b(subject|name)\s*=\s*([^;]+);", src):
        rhs = m.group(2)
        if re.search(r"(?i)left\(|abbreviate\(|substring\(|\bmid\(", rhs):
            continue
        words = {w.lower() for w in re.findall(r"[A-Za-z_]\w*", rhs)}
        if words & tainted and inv and "'" not in rhs.replace("' '", ""):
            f.append(finding("DATA-05", fn, ln.at(m.start()), line_text(src, ln.at(m.start())),
                             note="caller text written to a 255-char field with no truncation"))
    return f


def scan_apex(root, base=None, files=None, context=None):
    """Scan the Apex under `root`, or exactly the `files` given.

    `context` is a list of extra .cls files that are read only so helper and test lookups can resolve: they are
    never scanned as invocable roots and are reported only when an in-scope class reaches them by name.
    """
    base = base or (root if os.path.isdir(root) else os.path.dirname(root))
    files = sorted(files) if files is not None else walk(root, (".cls",))
    in_scope = set(files)
    srcs = {}
    for p in files + [c for c in (context or []) if c not in in_scope]:
        raw = read(p)
        srcs[p] = strip_c_comments(raw)
    infos = {p: class_info(s) for p, s in srcs.items()}
    is_test = {p: bool(re.search(r"(?i)@isTest", s)) or re.search(r"(?i)test\.cls$", p) is not None
               for p, s in srcs.items()}
    tests = {infos[p][0] or os.path.basename(p): s for p, s in srcs.items() if is_test[p]}
    by_name = {infos[p][0]: p for p in srcs if infos[p][0] and not is_test[p]}
    inv_paths = [p for p, s in srcs.items() if p in in_scope and not is_test[p]
                 and re.search(r"@InvocableMethod", s)]
    helpers = {}
    seen = set(inv_paths)
    frontier = list(inv_paths)
    for _ in range(3):      # same 3-hop helper closure as audit.bound_closure / org_client.class_closure
        nxt = []
        for p in frontier:
            me = infos[p][0]
            for tok in set(re.findall(r"\b([A-Za-z_]\w*)\b", srcs[p])):
                q = by_name.get(tok)
                if q and tok != me and q not in seen:
                    seen.add(q)
                    helpers[q] = me
                    nxt.append(q)
        frontier = nxt
    out = []
    for p in inv_paths:
        out += scan_class(p, srcs[p], infos[p], tests, base)
    for p, parent in helpers.items():
        out += scan_class(p, srcs[p], infos[p], tests, base, is_helper_of=parent)
    return out, {"classes": len(files), "invocable": len(inv_paths), "helpers": len(helpers),
                 "tests": len(tests)}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    base = None
    if "--base" in sys.argv:
        base = sys.argv[sys.argv.index("--base") + 1]
        args = [a for a in args if a != base]
    res, stats = scan_apex(args[0], base)
    print_findings(res, "--json" in sys.argv)
    if "--json" not in sys.argv:
        print(f"-- scanned {stats}")
