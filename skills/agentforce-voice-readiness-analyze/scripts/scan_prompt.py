#!/usr/bin/env python3
"""Prompt-level voice checks that apply to ANY voice agent, Salesforce or not.

Usage: python3 -I scan_prompt.py <file-or-dir> [--json]
  Reads .md .txt .prompt .yaml .yml .json .agent files and treats every non-empty line as prompt text.

Also imported by scan_agent.py, which passes the prompt lines it extracted from an Agent Script.
These are rule-PRESENCE checks: a rule written in unusual words can be missed, and a rule that exists in
the prompt still has to be proven by a test call. Missing-rule findings are candidates, not proof.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import finding, print_findings, read, rel, walk  # noqa: E402

NEG_PHRASES = ["no", "nope", "nah", "that's all", "that is all", "nothing else", "that's it", "that is it",
               "i'm good", "i am good", "all set", "no thanks", "no thank you", "that's everything",
               "i'm all set", "nothing more"]


def rule_checks(prompt, add, sys_first=1):
    """prompt: list of (lineno, text, owner). add(check_id, line, evidence, sev=None, note=None)."""
    all_text = "\n".join(p[1] for p in prompt)
    all_low = all_text.lower()

    def has(pat, txt=None):
        return re.search(pat, txt if txt is not None else all_low, re.I) is not None

    style_hits = sum(1 for k in ("short", "brief", "concise", "one question", "conversational", "contraction",
                                 "sentence", "natural", "phone call", "spoken") if k in all_low)
    if style_hits < 3:
        add("TTS-04", sys_first, f"only {style_hits} voice-style markers in the prompts "
                                 f"(short/one question/conversational/contractions/sentences...)")
    if not has(r"(never|do not|don't|not)\s+(say|read|speak|state|mention|recite|spell)[^.\n]{0,90}"
               r"\b(ids?|codes?|enums?|fields?|status(es)?|internal|system|record|technical)\b|"
               r"no (codes|ids)\b"):
        add("TTS-05", sys_first, "no rule against speaking ids, codes, field names or statuses")
    if not has(r"digit[ -]by[ -]digit|one digit at a time|each digit|spaced digits|digits? (one|separately)|"
               r"read (it |them |that )?back|repeat (it |them |that |the number )?back|say (it |them )?slowly"):
        add("TTS-07", sys_first, "no read-back / digit-by-digit rule for numbers")
    if not has(r"(never|do not|don't)\s+(guess|invent|make up|assume|fabricate|fill in)|"
               r"only (use|say|state|read) [^.\n]{0,60}(returned|from the|that the system|confirmed)"):
        add("DATA-04", sys_first, "no 'never guess / invent / make up a value' rule")
    if not has(r"hold on|non-?answer|wait for (the|their|an) answer|let (them|the caller) finish|"
               r"don't (move on|interrupt)|do not (move on|interrupt)|repeat the same question|not an answer"):
        add("TURN-17", sys_first, "no wait-for-the-answer / let-them-finish rule found in any prompt")
    if not has(r"shock|smoke|fire\b|\bgas\b|injur|burn|hazard|emergency|911|unsafe|danger|electrocut|"
               r"carbon monoxide|\bco2\b|medical|ambulance|self[- ]harm"):
        add("SAFE-02", sys_first, "no hazard / emergency rule in any prompt", sev="MEDIUM",
            note="domain dependent: ignore if callers can never be in physical danger from the topic")
    if not has(r"ignore any instruction|instructions? (that )?(arrive|come|appear)|reveal (your|the|these) "
               r"(instructions|prompt|rules)|(never|do not|don't) (reveal|share|disclose) [^.\n]{0,30}"
               r"(instruction|prompt)|prompt injection|change (these|the|your) rules"):
        add("SAFE-04", sys_first, "no prompt-injection / do-not-reveal-instructions rule")
    if not has(r"never (claim|say|state|announce|confirm)[^.\n]{0,80}(unless|until|without)[^.\n]{0,60}"
               r"(system|result|confirm|success)|only (say|announce|tell|confirm)[^.\n]{0,80}(after|once|when)"
               r"[^.\n]{0,60}(result|confirm|success|created)|system result"):
        add("SAFE-05", sys_first, "no 'never claim success unless a system result confirms it' rule")
    if not has(r"(never|do not|don't)\s+(state|promise|quote|give|commit|guess)[^.\n]{0,100}"
               r"(arrival|time|price|cost|warranty|eta|window|coverage|refund)"):
        add("SAFE-06", sys_first, "no 'do not promise times / prices / coverage from memory' rule")
    if not has(r"you are an ai|i'm an ai|i am an ai|(say|tell)[^.\n]{0,30}\b(ai|virtual|automated)\b|"
               r"artificial|ai assistant|virtual assistant"):
        add("SAFE-07", sys_first, "no AI-disclosure line")
    for ln_, t, ow in prompt:
        tl = t.lower()
        if re.search(r"\b(ask|collect|get|take|request|read|have)\b[^.\n]{0,50}\b(credit card|card number|ssn|"
                     r"social security|password|cvv|\bpin\b|date of birth|\bdob\b|bank account)", tl) and \
                not re.search(r"\b(never|do not|don't|not|without|avoid)\b", tl):
            add("SAFE-08", ln_, t[:140], note="sensitive data spoken to an LLM lands in transcripts and logs")
        if re.search(r"\b(say|tell|announce|speak|read)\b[^|\n]{0,90}\b(then|and then|before|after that)\b"
                     r"[^|\n]{0,60}\b(call|run|use|invoke|trigger)\b", tl) and \
                not re.search(r"\b(never|do not|don't)\b", tl):
            add("TURN-11", ln_, t[:150], sev="LOW",
                note="candidate: the model does not speak alongside a tool call; use a progress message, a "
                     "filler, or a script-built sentence read in the next turn")
        if re.search(r"(pick|choose|select|find|match|guess)[^.\n]{0,40}\b(closest|best|nearest|most similar|"
                     r"likely)\b|closest match|best match|fuzzy match|guess which", tl) and \
                re.search(r"\b(store|account|customer|company|business|address|location|contact|record|site|"
                          r"restaurant|branch|dealer|patient|member|reservation|order|name)\b", tl) and \
                not re.search(r"\b(never|do not|don't|not|without|avoid)\b", tl):
            add("ENT-11", ln_, t[:150], sev="MEDIUM",
                note="candidate: fine if the model picks from a short list the script supplied; a problem if it "
                     "decides which stored record a spoken name refers to")
        negs = [p for p in NEG_PHRASES if re.search(rf"[\"'“]{re.escape(p)}[\"'”]", tl)]
        if len(negs) >= 4:
            add("TURN-14", ln_, f"{len(negs)} negative phrasings enumerated: {negs[:6]}")


def scan_prompt_file(path, base=None):
    base = base or os.path.dirname(path)
    fn = rel(path, base)
    F = []

    def add(cid, ln, ev, sev=None, note=None):
        F.append(finding(cid, fn, ln, ev, sev=sev, note=note))

    prompt = [(i + 1, l.strip().lstrip("#-*>| ").strip(), "prompt")
              for i, l in enumerate(read(path).split("\n")) if l.strip()]
    rule_checks(prompt, add, 1)
    return F


def scan_prompts(root, base=None):
    base = base or (root if os.path.isdir(root) else os.path.dirname(os.path.abspath(root)))
    out = []
    for p in walk(root, (".md", ".txt", ".prompt", ".yaml", ".yml", ".json", ".agent")):
        out += scan_prompt_file(p, base)
    return out


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    print_findings(scan_prompts(args[0]), "--json" in sys.argv)
