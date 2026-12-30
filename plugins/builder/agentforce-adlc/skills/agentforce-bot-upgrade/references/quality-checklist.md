# Quality Checklist

Run this checklist before handing off to `/agentforce-generate`.

## Completeness

- Input mode is explicitly recorded for the run (Online org-backed or Offline local metadata).
- Agent Spec uses the exact section names/order from [agent-spec-template.md](../assets/_vendored/agent-spec-template.md) (from the `agentforce-generate` skill).
- Every major bot capability is represented in the Agent Spec.
- Every critical dialog/intent/action is either mapped or listed in `unmapped_items`.
- Fallback and escalation behavior is explicit.
- The Agent Spec includes the default `ambiguous` (unclear requests) and `off_topic` (out-of-scope requests) subagents, each with its own router transition.

## Fidelity

- Action purpose and I/O are preserved from source metadata where available.
- For Offline mode, action signatures come from local Apex/Flow/referenced files when present, falling back to bot metadata mappings when they are not; unresolved signature details are tracked in `open_questions` (non-blocking).
- Dialog-to-subagent and intent-to-subagent mappings are consistent.
- High-risk flows contain clear deterministic guidance.
- When the bot has custom knowledge feedback, the Agent Spec keeps its logging actions (never `CANDIDATE_FOR_REMOVAL`), turns off knowledge pre-fetch, and asks for and logs feedback after every knowledge answer (see [Mapping Rules](mapping-rules.md), Custom Knowledge Feedback Mapping Rule). Default `logFeedback` capture is not converted.
- Every action input that the bot sets from a context variable, a fixed value or an earlier action's output is bound to the same value in the Agent Spec (see [Mapping Rules](mapping-rules.md), Action Input Source Mapping Rule).
- Each dialog's reply in the Agent Spec has the bot's messages with their text, its links with their labels, and its options, in the bot's order, with either menu hierarchy strategy (see [Mapping Rules](mapping-rules.md), Dialog Reply Order Mapping Rule).

## Handoff Readiness

- Agent Spec markdown is coherent and structured for implementation.
- Handoff JSON is machine-readable and aligned with markdown.
- Open questions are specific, non-duplicative, and decision-ready.
- Open questions are resolved — one-by-one with the user in interactive mode, or auto-applied from recommended defaults when `--interactive=false` — and each resolution is reflected in both Agent Spec and `extraction-summary.json`.

## Failure Conditions (must fix before handoff)

- Missing action inventory for flows that clearly invoke actions
- Claimed parity while unresolved items are not documented
- Ambiguous routing with no fallback
- The bot has custom knowledge feedback, but one of its logging actions (Apex or flow) is missing from the action inventory or is marked `CANDIDATE_FOR_REMOVAL`
- An action input that the bot sets from a context variable, a fixed value or an earlier action's output is missing, or is left for the model to fill
- A dialog's reply is missing a bot message, a link label or its options, rewords a message, or changes the bot's order
- Unresolved or ambiguous open questions remain before automatic handoff to `/agentforce-generate`
