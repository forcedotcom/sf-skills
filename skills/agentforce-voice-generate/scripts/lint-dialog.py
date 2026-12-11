#!/usr/bin/env python3
"""
lint-dialog.py — checks designed voice dialogs (design mode) against the
budgets and notation in references/dialog-design.md.

Run:    python3 scripts/lint-dialog.py <design-bundle.md> [more.md ...]
Exit:   0 = clean, 1 = at least one finding, 2 = usage error / nothing to lint

Reads only fenced ```dialog blocks (the annotated copy); everything outside
them is free text. Also reads two things from the rest of the file:
  - the Layer C line "Acknowledgment set: Got it · Okay · ..."
  - the "## Assumptions ledger" table (placeholder owners)

Checks (rule id → source):
  welcome       first AGENT turn ≤35 words, ≤3 sentences (B01, T-opening);
                ≤18 words when a SYS line plays before it (two-layer opening)
  turn-length   later AGENT turns ≤2 sentences, ≤20 s (P8, E03); a one-word
                opener ("Sure.", "Okay.") is a discourse marker, not a sentence
  question      ≤1 question per turn, at the end of the turn; no two questions
                joined by "and what / and do you" (A04, P9)
  list          spoken series ≤3 items (A01, E01, E04)
  display       interface verbs, visual references, markdown, URLs (C01–C05)
  spoken-form   digit times, slash/ISO dates, currency symbols, timezones,
                3+ digit runs (A06, A12, D06)
  dash          em/en dashes in AGENT/SYS lines (Z04)
  ellipsis      more than one … in an AGENT turn, or ... typed as three dots (A09)
  ack           same acknowledgment opening adjacent agent turns; set of 4–6
                (T-phrasebook)
  feeling       first-person feeling claims (A10, A05)
  commitment    done/booked/sent claim before a ⟨tool … → ok⟩ (A11)
  latency       tool ≥1 s not pre-announced and no progress line; tool ≥3 s
                without beepboop + progress line; beepboop later than 0.5 s
                (T-latency, G01, G02, H06)
  speak-up      agent pursuit after <10 s of silence (H06, P3)
  placeholder   {{placeholder}} with no owner in the assumptions ledger (A11)
  notation      unknown line types, malformed events or annotations, stale
                ‹Nw ~Ns› annotations, broken overlap or heard: lines,
                audio tags in AGENT lines (move them to ↳ prosody: notes),
                unclosed ```dialog fences

What this can't check is fit — whether the cells, callers and turns are
right. The linter proves form, not fit.

Dependencies: Python 3.8+ stdlib only — no third-party libraries.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

WPM = 150
SECONDS_PER_WORD = 60.0 / WPM
PLACEHOLDER_WORDS = 2
WELCOME_MAX_WORDS = 35
AGENT_LAYER_MAX_WORDS = 18      # agent layer after a SYS layer (B01 two-layer opening)
ELLIPSIS_MAX = 1
WELCOME_MAX_SENTENCES = 3
TURN_MAX_SENTENCES = 2
TURN_MAX_SECONDS = 20
ACK_SET_MIN, ACK_SET_MAX = 4, 6
SPEAK_UP_MIN_S = 10
BEEPBOOP_MAX_S = 0.5
PRE_ANNOUNCE_MIN_S = 1
FULL_COVER_MIN_S = 3

DEFAULT_ACKS = ["got it", "okay", "right", "sure", "thanks for that", "alright"]

FENCE_OPEN_RE = re.compile(r"^```dialog\s*$")
FENCE_CLOSE_RE = re.compile(r"^```\s*$")
DIALOG_HEADING_RE = re.compile(r"^###\s+(D\d{2})\b")

SYS_RE = re.compile(r"^SYS:\s*(.*)$")
AGENT_RE = re.compile(r"^AGENT:\s*(.*)$")
CALLER_RE = re.compile(r"^CALLER:\s*(.*)$")
HEARD_RE = re.compile(r'^\s+heard:\s*"(.*)"\s*$')
NOTE_RE = re.compile(r"^\s+↳\s*\S")
EVENT_RE = re.compile(r"^⟨(.+)⟩\s*$")

ANNOTATION_RE = re.compile(r"\s*‹(\d+)w ~(\d+)s›\s*$")
PAUSE_RE = re.compile(r"\((\d+(?:\.\d+)?)\)")
PLACEHOLDER_RE = re.compile(r"\{\{(\w+)\}\}")
WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['’\-][A-Za-z0-9]+)*")
SENTENCE_END_RE = re.compile(r"[.!?]+(?=[\s\"”’]|$)")
ABBREV_RE = re.compile(r"\b(Mr|Mrs|Ms|Dr|St)\.")

# A lowercase bracketed direction such as [warm] or [softly] is an audio tag
# (A08), not an overlap mark. Tags aren't heard, so they're stripped before
# measuring and flagged as notation: in a dialog, delivery belongs in a
# ↳ prosody: note. Capitalized brackets ([Tuesday]) are never tags. Any '['
# left after stripping tags is a cut.
AUDIO_TAG_RE = re.compile(r"\[[a-z][a-z -]{0,30}\]")

TOOL_RE = re.compile(r"^tool\s+(\S+)\s+~(\d+(?:\.\d+)?)s(.*?)→\s*(ok|fail|empty)\s*$")
BEEPBOOP_RE = re.compile(r"beepboop\s+(\d+(?:\.\d+)?)s")
PROGRESS_RE = re.compile(r'"[^"]+"')
SILENCE_RE = re.compile(r"^silence\s+(\d+(?:\.\d+)?)s$")
HANDOVER_RE = re.compile(r"^handover\s+(\d+(?:\.\d+)?)s$")
OTHER_EVENT_RE = re.compile(r"^(keypad|screen|transfer)\s+\S.*$|^(hangup|mid-call)$")

# A spoken list item is a short phrase that doesn't start with a subject
# pronoun: "I found it" is a clause, so "Got it, thanks, I found it and
# booked it" is prose, not a four-item list. The sentence's opening
# acknowledgment is stripped before matching (see list_text), so "Sure,
# Tuesday, Wednesday, or Friday" counts three items.
LIST_ITEM = r"(?!(?:i|you|we|they|he|she|it)\b)[\w'’]+(?:\s+[\w'’]+){0,3}"
LIST_RE = re.compile(
    rf"\b(?:{LIST_ITEM},\s+){{2,}}{LIST_ITEM},?\s+(?:and|or)\s+[\w'’]+",
    re.IGNORECASE)
DISPLAY_RES = [
    (re.compile(r"\b(click|clicking|scroll|swipe|select|submit|drop-?down|button|checkbox)\b", re.I),
     "interface verb '{0}' (C03, T-translate-2)"),
    (re.compile(r"\b(see below|as shown|shown (?:below|above)|listed (?:below|above)|the following)\b", re.I),
     "visual reference '{0}' (C05, T-translate-5)"),
    (re.compile(r"(\*\*|__|`|\[[^\]]*\]\([^)]*\)|<[a-z/][^>]*>)"),
     "markdown or HTML '{0}' (C01, C02)"),
    (re.compile(r"(https?://\S+|www\.\S+|\b\w+\.(?:com|org|net)\b)", re.I),
     "URL read aloud '{0}' (C04)"),
]
SPOKEN_FORM_RES = [
    (re.compile(r"\b\d{1,2}:\d{2}\b"), "digit clock time '{0}'; say it (A12)"),
    (re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b"), "written date '{0}'; say it (A12)"),
    (re.compile(r"[$€£]\s?\d[\d.,]*"), "currency symbol '{0}'; say it (A06)"),
    (re.compile(r"\b(AM|PM|GMT|UTC|BST|EST|EDT|PST|PDT|CET)\b"), "'{0}' read as letters; say it or drop it (A12)"),
    (re.compile(r"\b\d{3,}\b"), "digit run '{0}'; write codes as heard (D06)"),
]
BUNDLED_Q_RE = re.compile(
    r",?\s+and\s+(?:what|which|when|where|who|why|how|(?:do|did|can|could|would|will|is|are)\s+you)\b",
    re.IGNORECASE)
DASH_RE = re.compile(r"[—–]|\s-\s")
FEELING_RE = re.compile(
    r"\bI(?:'|’)?m\s+(?:so\s+|really\s+|just\s+)?(?:excited|thrilled|delighted|overjoyed|so happy)\b"
    r"|\bI love\b|\bI(?:'|’)m happy for you\b|\bI feel\b",
    re.IGNORECASE)
COMMITMENT_RE = re.compile(
    r"\b(?:I(?:'|’)ve|I have|we(?:'|’)ve|we have|it(?:'|’)s|that(?:'|’)s|has been|have been|is now|are now|you(?:'|’)re)"
    r"\s+(?:\w+\s+)?(?:booked|cancell?ed|sent|saved|noted|scheduled|refunded|updated|logged|submitted|processed|confirmed|done)\b"
    r"|\ball set\b|\ball done\b",
    re.IGNORECASE)


@dataclass
class Finding:
    dialog: str
    line: int
    rule: str
    detail: str

    def __str__(self) -> str:
        return f"  [{self.rule}] L{self.line}: {self.detail}"


@dataclass
class Turn:
    """One AGENT turn, with the numbers the checks need."""
    line: int
    raw: str
    spoken: str
    words: int
    seconds: int
    annotation: tuple[int, int] | None
    cut: bool


def strip_annotation(text: str) -> tuple[str, tuple[int, int] | None]:
    m = ANNOTATION_RE.search(text)
    if not m:
        return text, None
    return text[:m.start()], (int(m.group(1)), int(m.group(2)))


def measure(spoken: str) -> tuple[int, int]:
    pauses = sum(float(p) for p in PAUSE_RE.findall(spoken))
    text = PAUSE_RE.sub(" ", spoken)
    placeholders = len(PLACEHOLDER_RE.findall(text))
    text = PLACEHOLDER_RE.sub(" ", text)
    words = len(WORD_RE.findall(text)) + placeholders * PLACEHOLDER_WORDS
    seconds = int(round(words * SECONDS_PER_WORD + pauses))
    return words, seconds


def sentences(spoken: str) -> list[str]:
    text = PAUSE_RE.sub(" ", spoken)
    text = ABBREV_RE.sub(r"\1", text)
    parts = SENTENCE_END_RE.split(text)
    marks = SENTENCE_END_RE.findall(text)
    out = []
    for i, part in enumerate(parts):
        part = part.strip()
        if not part:
            continue
        out.append(part + (marks[i] if i < len(marks) else ""))
    return out


def list_text(sentence: str, acks: list[str]) -> str:
    """The sentence without its opening acknowledgment ("Sure, ...")."""
    ack = opening_ack(sentence, acks)
    if not ack:
        return sentence
    rest = sentence.strip().lstrip("\"“")[len(ack):]
    return rest.lstrip(".,! ")


def opening_ack(spoken: str, acks: list[str]) -> str | None:
    low = spoken.strip().lower().lstrip("\"“")
    for ack in sorted(acks, key=len, reverse=True):
        if low.startswith(ack) and (len(low) == len(ack) or low[len(ack)] in ".,!"):
            return ack
    return None


def parse_ack_set(text: str) -> list[str] | None:
    m = re.search(r"^\W*acknowledgment set\W*:\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
    if not m:
        return None
    tokens = re.split(r"\s*[·|/]\s*", m.group(1))
    out = []
    for t in tokens:
        t = t.strip().strip("*\"“”'`").rstrip(".!").strip().lower()
        if t:
            out.append(t)
    return out


def parse_ledger_owners(text: str) -> dict[str, str]:
    """Return {placeholder: owner} from the '## Assumptions ledger' table."""
    owners: dict[str, str] = {}
    m = re.search(r"^##\s+Assumptions ledger.*$", text, re.IGNORECASE | re.MULTILINE)
    if not m:
        return owners
    rest = text[m.end():]
    nxt = re.search(r"^##\s", rest, re.MULTILINE)
    section = rest[:nxt.start()] if nxt else rest
    rows = [r for r in section.splitlines() if r.strip().startswith("|")]
    if not rows:
        return owners
    header = [c.strip().lower() for c in rows[0].strip().strip("|").split("|")]
    owner_idx = next((i for i, c in enumerate(header) if c == "owner"), None)
    if owner_idx is None:
        return owners
    for row in rows[2:]:
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        owner = cells[owner_idx] if owner_idx < len(cells) else ""
        for ph in PLACEHOLDER_RE.findall(row):
            if owner and owner not in ("—", "-", "?"):
                owners[ph] = owner
    return owners


def extract_dialogs(text: str) -> tuple[list[tuple[str, list[tuple[int, str]]]], str | None]:
    """Return ([(dialog_id, [(file_line_no, line), ...]), ...], id of an unclosed block or None).

    A block left open at end of file is still returned, so it is linted too.
    """
    dialogs = []
    current_id = None
    block: list[tuple[int, str]] | None = None
    unnamed = 0

    def close() -> None:
        nonlocal current_id, block, unnamed
        if current_id is None:
            unnamed += 1
            current_id = f"dialog#{unnamed}"
        dialogs.append((current_id, block))

    for no, line in enumerate(text.splitlines(), start=1):
        if block is None:
            h = DIALOG_HEADING_RE.match(line)
            if h:
                current_id = h.group(1)
            if FENCE_OPEN_RE.match(line):
                block = []
        elif FENCE_CLOSE_RE.match(line):
            close()
            block = None
            current_id = None
        else:
            block.append((no, line))
    if block is None:
        return dialogs, None
    close()
    return dialogs, dialogs[-1][0]


def lint_dialog(dialog_id: str, lines: list[tuple[int, str]], acks: list[str],
                owners: dict[str, str]) -> list[Finding]:
    findings: list[Finding] = []

    def add(line: int, rule: str, detail: str) -> None:
        findings.append(Finding(dialog_id, line, rule, detail))

    prev_kind = None            # kind of the last non-blank line
    seen_agent = False
    seen_sys = False
    mid_call = False
    ok_since_fail = False
    last_ack: str | None = None
    pending_overlap: int | None = None
    pending_silence: tuple[int, float] | None = None
    agent_since_caller = False

    for no, line in lines:
        if not line.strip():
            continue

        if NOTE_RE.match(line):
            if prev_kind is None:
                add(no, "notation", "margin note with no turn above it")
            continue

        h = HEARD_RE.match(line)
        if h or line.strip().startswith("heard:"):
            if not h:
                add(no, "notation", 'heard: line must be indented and quoted: heard: "…"')
            elif prev_kind != "caller":
                add(no, "notation", "heard: line must directly follow a CALLER line")
            prev_kind = "heard"
            continue

        e = EVENT_RE.match(line)
        if e:
            body = e.group(1).strip()
            t = TOOL_RE.match(body)
            s = SILENCE_RE.match(body)
            hv = HANDOVER_RE.match(body)
            if t:
                dur = float(t.group(2))
                opts = t.group(3)
                outcome = t.group(4)
                has_progress = bool(PROGRESS_RE.search(opts))
                bb = BEEPBOOP_RE.search(opts)
                if dur >= PRE_ANNOUNCE_MIN_S and not has_progress and not agent_since_caller:
                    add(no, "latency", f"tool '{t.group(1)}' ~{dur:g}s starts silently: "
                        "pre-announce it or give it a progress line (T-latency-pre-announce, G02)")
                if dur >= FULL_COVER_MIN_S and not (bb and has_progress):
                    add(no, "latency", f"tool '{t.group(1)}' ~{dur:g}s needs beepboop and a "
                        "progress line (T-latency-filler-audio, G01, H06)")
                if bb and float(bb.group(1)) > BEEPBOOP_MAX_S:
                    add(no, "latency", f"beepboop starts at {bb.group(1)}s; recommend 0.5s (H06)")
                ok_since_fail = outcome == "ok"
            elif s:
                pending_silence = (no, float(s.group(1)))
            elif hv:
                gap = float(hv.group(1))
                if not 0.6 <= gap <= 0.9:
                    add(no, "notation", f"handover {gap:g}s outside 0.6–0.9s (T-opening-handover)")
            elif body == "mid-call":
                if seen_agent:
                    add(no, "notation", "⟨mid-call⟩ must be the first line of the dialog")
                mid_call = True
            elif OTHER_EVENT_RE.match(body):
                pass
            elif body.startswith("tool"):
                add(no, "notation", "malformed tool event; expected "
                    "⟨tool <name> ~<s>s[ · beepboop <s>s][ · \"line\"] → ok|fail|empty⟩")
            else:
                add(no, "notation", f"unknown event ⟨{body}⟩")
            prev_kind = "event"
            continue

        sm = SYS_RE.match(line)
        if sm:
            spoken = sm.group(1)
            for ph in PLACEHOLDER_RE.findall(spoken):
                if ph not in owners:
                    add(no, "placeholder", f"{{{{{ph}}}}} has no owner in the assumptions ledger")
            if DASH_RE.search(spoken):
                add(no, "dash", "dash in spoken system line; use a full stop or comma (Z04)")
            if not seen_agent:
                seen_sys = True
            prev_kind = "sys"
            continue

        cm = CALLER_RE.match(line)
        if cm:
            if pending_overlap is not None and not cm.group(1).lstrip().startswith("["):
                add(no, "notation", f"agent turn at L{pending_overlap} marks overlap '[' "
                    "but this CALLER line doesn't start with '['")
            pending_overlap = None
            pending_silence = None
            agent_since_caller = False
            prev_kind = "caller"
            continue

        am = AGENT_RE.match(line)
        if am:
            raw = am.group(1)
            text, annotation = strip_annotation(raw)
            for tag in AUDIO_TAG_RE.findall(text):
                add(no, "notation", f"audio tag '{tag}' in a dialog line isn't heard; "
                    f"move it to a margin note, e.g. ↳ prosody: tone {tag[1:-1].replace(' ', '-')} (A08)")
            untagged = AUDIO_TAG_RE.sub(" ", text)
            cut = "[" in untagged
            spoken = untagged.split("[", 1)[0] if cut else untagged
            spoken = re.sub(r"\s{2,}", " ", spoken)
            words, seconds = measure(spoken)
            turn = Turn(no, raw, spoken.strip(), words, seconds, annotation, cut)
            is_welcome = not seen_agent and not mid_call
            seen_agent = True
            agent_since_caller = True
            check_turn(turn, is_welcome, add, acks, two_layer=is_welcome and seen_sys)

            if annotation is None:
                add(no, "notation", f"missing turn annotation; expected ‹{words}w ~{seconds}s›")
            else:
                aw, asec = annotation
                if abs(aw - words) > 1 or abs(asec - seconds) > 1:
                    add(no, "notation", f"stale annotation ‹{aw}w ~{asec}s›; recomputed ‹{words}w ~{seconds}s›")

            ack = opening_ack(turn.spoken, acks)
            if ack and ack == last_ack:
                add(no, "ack", f"'{ack}' opens two agent turns in a row; rotate (T-phrasebook)")
            last_ack = ack

            for sent in sentences(turn.spoken):
                if sent.rstrip().endswith("?"):
                    continue
                if COMMITMENT_RE.search(sent) and not ok_since_fail:
                    add(no, "commitment", f"'{COMMITMENT_RE.search(sent).group(0)}' claimed before any "
                        "⟨tool … → ok⟩ (A11)")
            for ph in PLACEHOLDER_RE.findall(turn.spoken):
                if ph not in owners:
                    add(no, "placeholder", f"{{{{{ph}}}}} has no owner in the assumptions ledger")

            if pending_silence is not None:
                s_no, s_dur = pending_silence
                if s_dur < SPEAK_UP_MIN_S:
                    add(no, "speak-up", f"pursuit after only {s_dur:g}s of silence (L{s_no}); "
                        "wait at least 10s (H06)")
                pending_silence = None
            if cut:
                pending_overlap = no
            prev_kind = "agent"
            continue

        add(no, "notation", f"unknown line type: {line.strip()[:40]!r}")

    return findings


def check_turn(turn: Turn, is_welcome: bool, add, acks: list[str] = DEFAULT_ACKS,
               two_layer: bool = False) -> None:
    sents = sentences(turn.spoken)
    if is_welcome:
        if turn.words > WELCOME_MAX_WORDS:
            add(turn.line, "welcome", f"welcome is {turn.words} words; max {WELCOME_MAX_WORDS} (B01)")
        elif two_layer and turn.words > AGENT_LAYER_MAX_WORDS:
            add(turn.line, "welcome", f"agent layer is {turn.words} words after a system layer; "
                f"max {AGENT_LAYER_MAX_WORDS} (B01)")
        if len(sents) > WELCOME_MAX_SENTENCES:
            add(turn.line, "welcome", f"welcome has {len(sents)} sentences; max 3 (self-ID, frame, CTA)")
    else:
        counted = sents[1:] if len(sents) > 1 and len(sents[0].split()) == 1 else sents
        if len(counted) > TURN_MAX_SENTENCES:
            add(turn.line, "turn-length", f"{len(counted)} sentences; max {TURN_MAX_SENTENCES} (P8)")
        if turn.seconds > TURN_MAX_SECONDS:
            add(turn.line, "turn-length", f"~{turn.seconds}s spoken; max {TURN_MAX_SECONDS}s (E03)")

    q = turn.spoken.count("?")
    if q > 1:
        add(turn.line, "question", f"{q} questions in one turn; ask one (A04)")
    elif q == 1 and not turn.cut and not turn.spoken.rstrip().rstrip("\"”’").endswith("?"):
        add(turn.line, "question", "question isn't at the end of the turn (P9)")
    for sent in sents:
        m = BUNDLED_Q_RE.search(sent) if sent.rstrip().endswith("?") else None
        if m:
            add(turn.line, "question", f"two questions joined by '{m.group(0).strip()}'; ask one (A04, T-translate-8)")

    for sent in sents:
        m = LIST_RE.search(list_text(sent, acks))
        if m:
            add(turn.line, "list", f"spoken series of 4+ items: '{m.group(0)}'; max 3 (A01, E01)")

    for rx, msg in DISPLAY_RES:
        m = rx.search(turn.spoken)
        if m:
            add(turn.line, "display", msg.format(m.group(0)))
    for rx, msg in SPOKEN_FORM_RES:
        m = rx.search(PLACEHOLDER_RE.sub(" ", turn.spoken))
        if m:
            add(turn.line, "spoken-form", msg.format(m.group(0)))
    if DASH_RE.search(turn.spoken):
        add(turn.line, "dash", "dash in spoken line; use a full stop or comma (Z04)")
    if "..." in turn.spoken:
        add(turn.line, "ellipsis", "'...' typed as three dots; use one … character (A09)")
    elif turn.spoken.count("…") > ELLIPSIS_MAX:
        add(turn.line, "ellipsis", f"{turn.spoken.count('…')} ellipses in one turn; "
            f"max {ELLIPSIS_MAX} (A09)")
    m = FEELING_RE.search(turn.spoken)
    if m:
        add(turn.line, "feeling", f"first-person feeling '{m.group(0)}' (A10)")


def lint_file(path: Path) -> tuple[int, list[Finding]]:
    text = path.read_text(encoding="utf-8")
    dialogs, open_id = extract_dialogs(text)
    findings: list[Finding] = []
    if not dialogs:
        return 0, findings

    ack_set = parse_ack_set(text)
    if ack_set is None:
        findings.append(Finding("bundle", 0, "ack",
            "no 'Acknowledgment set:' line (Layer C); defaults used for rotation checks"))
        acks = DEFAULT_ACKS
    else:
        acks = ack_set
        if not ACK_SET_MIN <= len(ack_set) <= ACK_SET_MAX:
            findings.append(Finding("bundle", 0, "ack",
                f"acknowledgment set has {len(ack_set)} tokens; use 4–6 (T-phrasebook)"))

    if open_id is not None:
        findings.append(Finding(open_id, 0, "notation",
            "```dialog block is never closed; add the closing ``` fence"))

    owners = parse_ledger_owners(text)
    for dialog_id, lines in dialogs:
        findings.extend(lint_dialog(dialog_id, lines, acks, owners))
    return len(dialogs), findings


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: python3 scripts/lint-dialog.py <design-bundle.md> [more.md ...]", file=sys.stderr)
        return 2

    total_dialogs = 0
    all_findings: dict[str, list[Finding]] = {}
    for arg in argv:
        path = Path(arg)
        if not path.exists():
            print(f"ERROR: {arg} not found", file=sys.stderr)
            return 2
        count, findings = lint_file(path)
        if count == 0:
            print(f"ERROR: no ```dialog blocks in {arg}", file=sys.stderr)
            return 2
        total_dialogs += count
        if findings:
            all_findings[arg] = findings

    n = sum(len(f) for f in all_findings.values())
    if n:
        print(f"lint-dialog: FAIL, {n} finding(s) across {total_dialogs} dialog(s)\n")
        for arg, findings in all_findings.items():
            by_dialog: dict[str, list[Finding]] = defaultdict(list)
            for f in findings:
                by_dialog[f.dialog].append(f)
            for dialog_id in by_dialog:
                print(f"{arg} · {dialog_id}:")
                for f in by_dialog[dialog_id]:
                    print(str(f))
                print()
        return 1
    print(f"OK: {total_dialogs} dialog(s) clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
