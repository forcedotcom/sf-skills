# Fixture 05: volunteered-slot capture

## Patterns exercised

- **I02** — volunteered-slot-capture (the primary pattern: one `@utils.setVariables` action capturing the whole slot set with `...`, so a caller who volunteers several details in one turn is never re-asked)
- **P6 / A04** — one-question-per-turn (the instruction still asks for one detail at a time; capture ≠ asking)
- **P4** — the all-slots-filled summary guard using `instructions: ->` conditional logic
- **Z02** — subagent-deprecation (incidental: `topic` → `subagent`)

## What the rewrite must do

1. Add the full set of slot variables (`street_address`, `time_preference`, `gate_code`, `adult_present`), with `adult_present` as an unset boolean ("unset means unasked").
2. Replace the single-slot `save_address` with one `capture_details` action binding the whole set via `with <var> = ...`, and a description that licenses volunteered capture ("even several volunteered in one turn. Never re-ask…").
3. Keep the one-question-per-turn instruction — the capture guarantees volunteered data survives without changing how the agent *asks*.
4. Add an all-slots-filled conditional that fires the summary/confirmation turn reading back stored values (not re-asking).

## What the rewrite must NOT do

- Keep single-slot capture actions in a multi-slot flow (guarantees re-asks when a caller volunteers ahead).
- Use fixed values where `...` (agent-fills) is wanted.
- Re-elicit values in the summary turn that are already stored.
- Bundle multiple questions into one turn (one-per-turn still governs asking).

## Run notes

This fixture verifies the working-memory encoding (I02) — capture happens turn by turn as each detail arrives, so nothing volunteered early is lost and the closing summary reads back `@variables` rather than re-eliciting. The `setVariables … with x = ...` slot-set form and the `instructions: ->` conditional were validated against the offline AgentScript validator (0 errors).
