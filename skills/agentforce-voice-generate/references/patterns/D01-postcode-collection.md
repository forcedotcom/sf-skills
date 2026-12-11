---
id: D01
name: postcode-collection
category: input-collection
severity: high
applies_to: [migrate, optimize, design]
detection:
  - keyword: "postcode"
    in: [instructions, response_templates]
  - keyword: "postal code"
    in: [instructions, response_templates]
  - structural: "postcode is collected without spell-confirm"
    in: [instructions]
principle_refs: [P2, P10]
pattern_refs: [T-grounding, T-repair-tier-2]
---

# Postcode collection

## Why it matters

UK postcodes (`BV7 1PZ`) are STT-hostile: alphanumeric, mix of letter and digit, similar-sounding letters (B/D/E/V, M/N), and identical-sounding digits (5/9, oh/zero). Mishears are common: "BV7 1PZ" → "DV7 1PZ", "BE7 1BZ", "B E V seven one P Z". Postcode is a routing-critical field — wrong postcode means hospital lookup fails, slot search returns wrong region, callback address is wrong.

This is a textbook T-grounding case for a low-confidence-triggered explicit confirmation.

## Detection

Source has a topic that collects postcode (`Check_Postcode`, `store_postcode`, `Postal_Code` variable references) without an explicit spell-confirm step in the reasoning instructions.

## Chat example (before)

```text
"Please provide your postcode."
```

```text
"Provided postal code is invalid, please provide a valid postal code"
```

(Both rely on the user's text input being correct — fine in chat, not in voice.)

## Voice example (after) — recommended

**Capture, normalize, implicit echo on high confidence:**

> Agent: What's your postcode?
>
> Caller: BV7 1PZ.
>
> Agent: B-V-seven, one-P-Z. Got it.

**On low recognition confidence — explicit letter-by-letter confirmation:**

> Agent: What's your postcode?
>
> Caller: [unclear] D-V seven one B Z.
>
> Agent: Just to confirm, that's D-V-seven, one-B-Z. Is that right?

Keep the inward / outward gap audible: pause briefly between the outward part (`BV7`) and the inward part (`1PZ`). Read letters individually ("B, V, seven") not concatenated ("bee-vee-seven").

**Tier-1 repair on no-match:**

> Agent: Sorry, I didn't catch that. Could you say your postcode again?

**Tier-2 repair on second miss (constrained format hint):**

> Agent: You can say it letter by letter, like B-V-seven, one-P-Z.

## Voice example — alternatives

**Skip explicit confirmation when ASR confidence is high.** If the platform exposes a confidence score, only confirm when below threshold (e.g., 0.75). When above, implicit echo is enough.

**Skip postcode entirely if not needed for routing.** Some flows ask for postcode out of habit — if the actual use is hospital search, the user could pick a hospital by name instead.

**Letter-by-letter on first ask** (most robust, slowest):

> Agent: What's your postcode? Take it letter by letter, like B, V, seven.

Use only when the audience profile suggests heavy ASR difficulty (older callers, dialect mismatch).

## Anti-patterns

- **Asking for postcode but accepting any input without confirmation.** "BV7 1PZ" gets transcribed as "BE7 1BZ", silently saves, hospital search returns nothing — caller gets a wrong-postcode-no-hospitals error and has no idea why.
- **Concatenated read-back ("bee-vee-seven, one-pee-zee").** Some engines collapse hyphens. Verify in preview.
- **Reading "Z" as "zee" in en-GB.** Should be "zed". Configure pronunciation dictionary if engine defaults to American (Layer E item).
- **Reading "0" as "oh".** Standardize: "zero" for digits, "oh" only for letter-O. Mishears between O/0 are common.
- **Voicing the postcode validation error verbatim.** The chat error "Provided postal code is invalid, please provide a valid postal code" is a Tier-0 error with no escalation. Replace with Tier-1/Tier-2 repair language (no blame, varies across attempts).

## Where it lives

- Topic that calls `Check_Postcode` (typically `Booking` and `FAQ`).
- The `before_reasoning:` block that seeds postcode from pre-chat may still exist; in voice, drop it (couples with H02 and B04).
- The Tier-1 / Tier-2 repair language goes in the `reasoning.instructions` of the same topic.

## Mis-applications (optimize mode)

- **Pattern: Tier-1 and Tier-2 repair language is identical.** The script has two attempts but both say "Sorry, didn't catch that". Tier-2 should add a constraint or hint.
- **Pattern: confirmation reads the postcode as one chunk ("BV71PZ").** Some engines pronounce concatenated postcodes badly. Insert hyphens or pauses.
- **Pattern: same-format prescription ("say it as letters and numbers") at Tier-1.** Format prescriptions are anti-patterns at Tier-1; only legitimate at Tier-2.
- **Pattern: postcode change mid-flow doesn't reset hospital lookup.** Caller updates postcode but the previous lookup result is reused. Reset the hospital cache on postcode change.
