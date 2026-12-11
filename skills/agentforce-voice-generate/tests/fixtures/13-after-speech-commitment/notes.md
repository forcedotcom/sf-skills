# Fixture 13: after-speech write and unscripted commitment

## Patterns exercised

- **A11** — no-unscripted-commitments ("I've noted that for the driver" with no action behind it)
- **Z08** — no-silent-generative-turn ("While it runs, output nothing" can loop the stage)
- **Layer E latency triage, L-after-speech** — a fire-and-forget log write exposed as an LLM tool (field: 3.86 s → 1.53 s on the final turn when moved after speech)
- **G02** — scope check: this write isn't one the caller has to hear about, so G02 narration doesn't apply

## What the rewrite must do

1. Replace the invented "noted for the driver" line with what the agent can't do plus the one way forward, and add the never-claim-success rule.
2. Remove "output nothing"; the closing turn says a short goodbye.
3. Flag moving `Log_Call_Result` to `run` in `after_reasoning` as `[consider]` with the snippet shown, gated on a completion flag. In Phase 7 the skill writes it only if the developer accepts.

## What the rewrite must NOT do

- Keep any line claiming the write succeeded ("I've logged your call").
- Wrap the log write in G02 pre-action narration.
- Put any statement after a `transition` in the new `after_reasoning` (Z06).

## Run notes

With a config stub and a router prepended, the expected output validates offline with 0 errors and 0 warnings (the offline validator). `Log_Call_Result` is a flow target, so the org-side publish confirms it exists.
