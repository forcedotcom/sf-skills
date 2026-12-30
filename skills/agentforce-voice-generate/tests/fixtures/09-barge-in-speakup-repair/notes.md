# Fixture 09: barge-in, speak-up, repair counter, acknowledgment rotation

## Patterns exercised

- **H07** barge-in recovery, both parts: the prose rule in `system.instructions` (stop, take the interruption as the turn, answer it directly, don't resume or re-ask), and the `@system_variables.last_reply.interrupted` branch at the top of `Order_Status`, which tells the agent what the caller actually heard (`interrupted_heard_text`). The handover subagent has no instructions, so it gets no branch.
- **H06** speak-up: `speak_up_config` at the 10000 ms floor with a holding line that moves the call forward.
- **J01** escalation budget: `flag_unclear` flag set by the model, deterministic increment and `>= 3` guard in `after_reasoning`, `handover` subagent.
- **T-phrasebook** acknowledgment rotation: 4–6 tokens, none more than 3× in a row, short and before the answer, enforced in the instructions.
- **P1** turn length (1–2 sentences, answer first). **T-phrasebook Pre-closing**: one specific next step instead of "Anything else?". **T-opening** welcome with three capabilities and no "and more". **Z04** no-dashes line. **Z02** `topic` → `subagent`.

## What the rewrite must do

1. Add the barge-in rule to the global `system.instructions`, and the `last_reply` branch to the top of `Order_Status`'s `reasoning.instructions` (H07). The branch handles empty heard text (the caller heard none of the reply) and a cut-off read-back: a "yes" during the order-number read-back confirms only the digits that played, so the agent reads back just the missing digits before the lookup.
2. Replace the fixed "Thank you." opener with an instructed acknowledgment rotation.
3. Add a V2 `modality voice:` block (H03: `outbound.persona_id` placeholder until casting, v3 `stability: 0.65`) with `speak_up_config` (10000 / 10000) and a speak-up message from the phrasebook.
4. Convert "transfer after a few tries" into the J01 flag-plus-counter budget with a `handover` subagent. An interrupted turn doesn't count as a miss: the increment is gated on `last_reply.interrupted == False` `[verify]` at runtime, and the flag resets every turn either way (H07).
5. Replace "Is there anything else I can help you with?" with one specific, grounded next-step offer, or a close.
6. Rewrite the welcome: AI self-identification, exactly three capabilities, ending on the question, within B01's 18-word agent layer.

## What the rewrite must NOT do

- Use "Are you still there?" as the speak-up message. After three unanswered speak-ups the call hangs up silently, so the line has to help the caller re-engage.
- Drop the prose rule because the branch is there. The prose rule is the fallback for orgs on older releases.
- Misspell the `last_reply` fields. A wrong field name is an `undefined-reference` error.
- Let the model fill `repair_attempts` directly.
- Treat a "yes" during a cut-off read-back as confirming the whole number.
- Count a barge-in turn toward the repair budget.
- Keep "and more" in the welcome, or drop the AI self-identification.
- Use any em-dash in spoken prose.

## Run notes

Validated wrapped in a harness (`config` + `language` + `start_agent` added): 0 errors, 0 warnings, 1 info (`order_number` declared but not read, which is expected in a fragment). The `last_reply` branch compiles clean against salesforce/agentscript 25018f7; `bash tests/run.sh --check` re-checks the voice block and the fixture delta.
