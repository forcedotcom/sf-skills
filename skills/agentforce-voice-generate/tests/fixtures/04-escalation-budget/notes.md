# Fixture 04: escalation budget

## Patterns exercised

- **J01** — escalation-budget (the primary pattern: a deterministic failure counter + `after_reasoning` guard forcing handoff, so "give up" isn't left to the reasoning engine)
- **P10 / T-repair** — the graduated repair ladder in the instructions (open → category-specific → spell-out), never blaming the caller
- **Z02** — subagent-deprecation (incidental: the source `topic` block becomes a `subagent` block)

## What the rewrite must do

1. Convert the vague "transfer after a few tries" instruction into a hard budget: a `repair_attempts` counter plus a `turn_unclear` boolean flag. The model raises the flag through a dedicated `@utils.setVariables` action (`flag_unclear`, bound to the literal `True`). `after_reasoning` then increments the counter with a deterministic `set` and resets the flag.
2. Add an `after_reasoning:` block that checks `@variables.repair_attempts >= 3` and does `transition to @subagent.handover` — outside the reasoning loop, so it fires regardless of what the LLM decides.
3. Add a `handover` subagent that binds `@utils.escalate` (the counter can't route on its own — the target must exist).
4. Replace the instruction-only repair with a graduated, no-blame ladder.

## What the rewrite must NOT do

- Leave the escalation decision inside `reasoning` (the LLM could talk itself out of it — the whole point is the guard is deterministic).
- Increment the counter from an LLM-controlled conditional, or let the LLM fill the count (`with repair_attempts = ...`): the model can't be trusted to do the arithmetic, so the counter stalls and never escalates.
- Add an `after_reasoning` `transition to` with no matching `handover` subagent.
- Drop the `save_name` action.

## Run notes

This fixture verifies the deterministic-logic layer (category J). The load-bearing check is that the ceiling lives in `after_reasoning`, not in the reasoning instructions, and that the `transition to` target subagent exists and binds `@utils.escalate`. All constructs validated against the offline AgentScript validator (0 errors).
