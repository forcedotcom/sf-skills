#!/usr/bin/env python3
"""Generate ASR-style variants of a spoken entity so a golden-utterance set has more than the clean string.

Usage:
  python3 -I asr-variants.py "123 Main Street" ["Acme Mart #4521" ...] [--csv] [--max N]
  python3 -I asr-variants.py --file entities.txt --csv > golden.csv

Deterministic (no randomness) so the output can be committed and diffed. Every variant is something a speech
recogniser plausibly returns for the clean string: abbreviation swaps, number words, homophones, dropped
filler words, run-together letters, spelled-out letters, and disfluencies. It does NOT know your domain: add
the entity-specific mishears your real failed calls produce (HWY for Highway, Maine for Main, "fifteen
twenty" for 1520) to the list in assets/golden-utterances.csv.

Output columns: expected, variant, kind.  Feed each variant to the lookup and assert the expected record.
"""
import csv
import re
import sys

ABBR = [("street", "st"), ("avenue", "ave"), ("road", "rd"), ("drive", "dr"), ("boulevard", "blvd"),
        ("highway", "hwy"), ("lane", "ln"), ("court", "ct"), ("circle", "cir"), ("place", "pl"),
        ("parkway", "pkwy"), ("suite", "ste"), ("north", "n"), ("south", "s"), ("east", "e"), ("west", "w"),
        ("saint", "st"), ("mount", "mt"), ("fort", "ft"), ("number", "#"), ("and", "&"), ("company", "co"),
        ("incorporated", "inc"), ("corporation", "corp"), ("restaurant", "rest")]
HOMO = {"main": ["maine", "mane"], "to": ["two", "too"], "two": ["to", "too"], "for": ["four", "fore"],
        "four": ["for"], "one": ["won"], "eight": ["ate"], "right": ["write"], "no": ["know"],
        "k": ["kay", "okay"], "circle": ["circuit", "sir cull"], "mart": ["march"], "shell": ["shale"],
        "pine": ["pyne"], "oak": ["oke"], "wood": ["would"], "hill": ["hell"], "lake": ["lack"]}
ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
TEENS = ["ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
         "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
FILLER_SUFFIX = {"inc", "llc", "ltd", "co", "corp", "store", "restaurant", "the"}


def pair_words(n):
    n = int(n)
    if n < 10:
        return ONES[n]
    if n < 20:
        return TEENS[n - 10]
    t, o = divmod(n, 10)
    return TENS[t] + ("" if o == 0 else " " + ONES[o])


def num_variants(tok):
    """Spoken forms of a digit string."""
    out = {}
    d = tok
    out["digit-by-digit"] = " ".join(ONES[int(c)] for c in d)
    out["digit-by-digit-oh"] = " ".join("oh" if c == "0" else ONES[int(c)] for c in d)
    if len(d) in (3, 4):
        h = len(d) - 2
        a, b = d[:h], d[h:]
        if int(a) and int(b):
            out["paired"] = pair_words(a) + " " + (pair_words(b) if b[0] != "0" else "oh " + ONES[int(b[1])])
    if len(d) == 3 and d[0] != "0":
        rest = d[1:]
        out["hundred"] = ONES[int(d[0])] + " hundred " + (pair_words(rest) if rest != "00" else "")
    return {k: v.strip() for k, v in out.items()}


def variants(text):
    base = re.sub(r"\s+", " ", text.strip())
    low = base.lower()
    out = []

    def add(kind, v):
        v = re.sub(r"\s+", " ", v).strip()
        if v and v.lower() != low and (kind, v.lower()) not in {(k, x.lower()) for k, x in out}:
            out.append((kind, v))

    add("lowercase-no-punct", re.sub(r"[^\w\s#&']", "", low))
    # abbreviation swaps, both directions
    for full, ab in ABBR:
        if re.search(rf"\b{re.escape(full)}\b", low):
            add("abbrev-short", re.sub(rf"\b{re.escape(full)}\b", ab, low))
        if re.search(rf"\b{re.escape(ab)}\b", low) and len(ab) > 1:
            add("abbrev-long", re.sub(rf"\b{re.escape(ab)}\b", full, low))
    # homophones / near words, one swap at a time
    for w in re.findall(r"[a-z]+", low):
        for h in HOMO.get(w, []):
            add("homophone", re.sub(rf"\b{w}\b", h, low, count=1))
    # numbers -> words, whole-number tokens
    for m in re.finditer(r"\b\d{2,5}\b", low):
        for kind, spoken in num_variants(m.group(0)).items():
            add("number-" + kind, low[:m.start()] + spoken + low[m.end():])
    # '#4521' style
    m = re.search(r"#\s*(\d+)", low)
    if m:
        add("hash-as-number", low.replace(m.group(0), "number " + m.group(1)))
        add("hash-dropped", low.replace(m.group(0), m.group(1)))
    # drop leading street number, drop trailing filler word, drop articles
    toks = low.split()
    if toks and re.fullmatch(r"\d+", toks[0]):
        add("dropped-leading-number", " ".join(toks[1:]))
    if toks and toks[-1] in FILLER_SUFFIX:
        add("dropped-suffix", " ".join(toks[:-1]))
    add("dropped-the", re.sub(r"\bthe\b", "", low))
    # spelled letters for short all-caps tokens, e.g. "CIR" -> "c i r"
    for w in re.findall(r"\b[A-Z]{2,4}\b", base):
        add("spelled-letters", base.replace(w, " ".join(w.lower())))
        add("run-together", base.replace(w, w.lower()))
    # run-together words
    if len(toks) >= 2:
        add("run-together", "".join(toks[:2]) + (" " + " ".join(toks[2:]) if len(toks) > 2 else ""))
    # disfluencies and noise
    add("disfluency-um", "um " + low)
    add("disfluency-repeat", " ".join(toks[:1] * 2 + toks[1:]) if toks else "")
    add("carrier-phrase", "yeah it's " + low + " I think")
    add("trailing-noise", low + " uh hello")
    # doubled/dropped letter on the longest word
    longest = max(re.findall(r"[a-z]{5,}", low) or [""], key=len)
    if longest:
        add("dropped-letter", low.replace(longest, longest[:-1], 1))
        add("vowel-swap", low.replace(longest, re.sub(r"[aeiou]", lambda mm: "e" if mm.group(0) != "e" else "a",
                                                      longest, count=1), 1))
    return out


def phone_variants(digits):
    d = re.sub(r"\D", "", digits)
    if len(d) < 7:
        return []
    out = [("phone-digit-words", " ".join(ONES[int(c)] for c in d)),
           ("phone-oh", " ".join("oh" if c == "0" else ONES[int(c)] for c in d)),
           ("phone-grouped", " ".join(" ".join(ONES[int(c)] for c in d[i:i + 3]) + "," for i in range(0, len(d), 3))
            .rstrip(",")),
           ("phone-dashed", re.sub(r"(\d{3})(\d{3})(\d{4})$", r"\1-\2-\3", d)),
           ("phone-no-country", d[-10:]),
           ("phone-plus1", "+1" + d[-10:])]
    return out


def main(argv):
    mx, as_csv, items, i = 40, False, [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--csv":
            as_csv = True
        elif a == "--max" and i + 1 < len(argv):
            mx = int(argv[i + 1])
            i += 1
        elif a == "--file" and i + 1 < len(argv):
            with open(argv[i + 1], encoding="utf-8") as fh:
                items += [l.strip() for l in fh if l.strip() and not l.startswith("#")]
            i += 1
        elif not a.startswith("--"):
            items.append(a)
        i += 1
    if not items:
        sys.exit(__doc__)
    w = csv.writer(sys.stdout) if as_csv else None
    if w:
        w.writerow(["expected", "variant", "kind"])
    for it in items:
        vs = phone_variants(it) if re.fullmatch(r"[\d\s()+.-]{7,}", it) else variants(it)
        vs = vs[:mx]
        if w:
            for kind, v in vs:
                w.writerow([it, v, kind])
        else:
            print(f"== {it}  ({len(vs)} variants)")
            for kind, v in vs:
                print(f"  {kind:<22} {v}")


if __name__ == "__main__":
    main(sys.argv[1:])
