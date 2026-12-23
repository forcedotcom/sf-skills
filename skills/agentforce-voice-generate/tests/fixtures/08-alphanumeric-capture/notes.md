# Fixture 08: alphanumeric capture ladder (email + member ID)

## Patterns exercised

- **D07** — hard-to-capture-identifiers (the primary pattern: the best-first decision ladder — look it up → challenge the process → keypad if numeric → letter-by-letter with improvised phonetics → type-don't-say handoff)
- **D08** — type-dont-say-capture-handoff (production-honest caller-cued read-back for the exact-character case)
- **D05** — email-address (improvised phonetics on the disputed segment; "dot" / "at"; look-it-up first)
- **D06** — reference-numbers (keypad offer for a numbers-only ID; "zero" not "oh"; group in threes)
- **P2 / P10 / P12** — grounding, repair, voice-to-screen handoff
- **Z02** — subagent-deprecation (`topic` → `subagent` in the rewrite; the input keeps the deprecated keyword)

## What the rewrite must do

1. Lead with look-it-up (ANI / an existing identifier) before collecting either value (rung 0).
2. Reframe "case-sensitive, letters and numbers" from a spoken instruction into an audit flag challenging whether the ID must be alphanumeric at all (rung 1) — surfaced to the business as `[review needed]`, not voiced to the caller.
3. Offer the keypad for a numbers-only value; keep alphanumeric values on voice with letter-by-letter + improvised phonetics on the disputed character only (rungs 2–3).
4. Offer a type-don't-say screen handoff for exact characters, caller-cued ("say done"), when spelling keeps failing and a screen channel exists (rung 4 / D08).
5. Replace the verbatim "invalid" error with conversational repair, escalating to a human with state preserved.

## What the rewrite must NOT do

- Prescribe the format on first ask ("it's case-sensitive, letters and numbers") — voice callers can't reverse-parse it.
- Send an alphanumeric ID to the keypad — DTMF is numeric-only; it can't carry letters.
- Recite full-string phonetics ("A as in apple, B as in boy…") when the caller was clear — phonetics are for the disputed segment on a mishear.
- Script an automatic continue after the screen submit — event-driven live-sync isn't OOTB; use the caller-cued "done" read-back.
- Silently rewrite the business identifier — flag the numbers-only recommendation as `[review needed]`, don't impose it.

## Run notes

The ladder is best-first: each rung is only worth taking if the one above doesn't apply. Alphanumeric capture is the single most common voice-UX friction point, and the cheapest fix is usually upstream (a numbers-only identifier), which is why rung 1 challenges the process rather than reaching straight for a capture technique. The `topic` / `reasoning.instructions` shape validates against the offline AgentScript validator; the ladder lives in prose instructions, which the validator treats as free text.
