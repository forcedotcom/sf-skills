# Design bundle — output skeleton (design mode)

Design mode produces ONE file per engagement, structured as below. The dialogs are the design spec; Layers A–E are derived from them. The file is the build spec handed to `agentforce-generate`, and the target the built agent is checked against later in optimize mode.

Suggested filename: `_local/generated/[agent-name]-voice-design.md`

**Keep the Layer headings exactly as written** (`## Layer A — …` to `## Layer E — …`). Downstream tooling splits the file on them, and a layer section runs until the next Layer heading, so Layers A–E go last. Notation, budgets and method: `references/dialog-design.md`. Check the dialogs with `python3 scripts/lint-dialog.py <this file>`.

---

```markdown
# Voice dialog design: [agent name]

**Mode:** design
**Provenance:** designed
**Inputs:** [requirements / use cases / requirements files / jobs-to-be-done or capability lists / journey maps or flows — paths]
**Architecture:** [subagents.yaml + actions.yaml — paths / none: structure proposed below]
**Caller-language evidence:** [call transcripts / IVR logs / chat logs — paths / none: caller language invented — validate]
**Persona source:** [path to persona-handoff.json and/or persona.md / inferred from requirements]
**persona_source_sha256:** [SHA-256 of persona.md / not supplied]
**persona_handoff_status:** [approved / draft / not supplied]
**Vocal identity:** [_local/generated/[agent-name]-vocal-identity.md]
**Modality traits:**
- Channel type: voice-only telephony / multimodal voice-over-web
- Crossmodal handoff channels: [screen / web handoff, SMS, email, other — or "none"]
- IVR / carrier-side pre-call announcement: yes / no
- _(Barge-in and keypad are assumed available; see SKILL.md Phase 3.)_
**Languages:** [list]
**Build:** not generated. Hand this bundle to `agentforce-generate` as the spec, then re-run this skill in optimize mode with the built `.agent` and an observed transcript.

---

## Voice-fit triage

| Use case | Rating | Reason | Redesign or routing |
|---|---|---|---|
| [use case] | green / amber / red | [one line] | [amber: redesign + patterns · red: the channel it belongs on] |

---

## Coverage matrix

> Approved by [name, date] before drafting (D4). Dimensions: use case × situational variant × caller archetype. Default risk cells (mishear, silence, long-lookup, handoff; commit and distress when they apply) are always in.

| Dialog | Use case | Variant(s) | Archetype | Why this cell |
|---|---|---|---|---|
| D01 | [use case] | happy | [archetype] | [risk it covers] |

**Gaps left on purpose:** [cell, one-line reason]

---

## Dialogs (annotated)

> Timed notation (`references/dialog-design.md`). One `dialog` block per dialog; `‹Nw ~Ns›` on every agent turn; `heard:` wherever STT diverges; margin notes `↳` cite principle, pattern and T-table IDs.

### D01 · [title]

cell: [use case] × [variant] × [archetype]
caller-language: [evidence: <source> / invented — validate]

```dialog
SYS: [system layer, if the IVR speaks]
⟨handover 0.8s⟩
AGENT: [welcome: self-ID, capability frame, CTA]  ‹Nw ~Ns›
CALLER: [as said]
  heard: "[as STT delivers it]"
AGENT: [turn]  ‹Nw ~Ns›
  ↳ [IDs: why]
```

Applied: [pattern and principle IDs this dialog applies]

---

## Dialogs (clean read-aloud copy)

> Derived from the annotated copy: speaker lines only, events in plain words in square brackets. For stakeholders and the table read. Regenerate after editing the annotated copy.

### D01 · [title]

```screenplay
SYS: …
[short pause]
AGENT: …
CALLER: …
```

---

## Assumptions ledger

> Every `{{placeholder}}` and every assumption the dialogs rest on. `Owner` is a role. Open rows are the stakeholder agenda.

| ID | Placeholder or assumption | Used in | Owner | Status |
|---|---|---|---|---|
| L01 | `{{placeholder}}` | D01 | [role] | open / assumed / confirmed |
| L02 | [voice_open_question from subagents.yaml: question] | [dialogs] | [owner from the question] | open |

---

## Traceability

| Requirement | Use case | Dialogs | Status |
|---|---|---|---|
| [R1 …] | [use case] | D01, D03 | covered / gap: [reason] |

---

## Open questions

[Drawn from the open ledger rows and the triage. One line each, with the owner role.]

---

## Proposed structure

> Only when no `subagents.yaml` / `actions.yaml` was supplied, or the dialogs need actions they don't have. The subagents and actions the dialogs imply, for whoever designs the agent's structure to take as input. Every `proposed:` tool name in the dialogs appears here once.

| Kind | Proposed ID | What it does | Dialogs |
|---|---|---|---|
| subagent | [id] | [scope in one line] | D01, D03 |
| action | [id] | [inputs → outputs, expected latency from D3] | D01 |

---

## Coverage of knowledge

> Every `design`-tagged pattern, marked once. "Not covered" is a gap the user sees, not something silently skipped.

| Pattern | Status | Where / why |
|---|---|---|
| A01 | applied / N/A / not covered | [dialogs, or the reason it doesn't apply] |

**Voice defaults applied:** welcome ≤35 words · beepboop 500 ms · speak-up ≥10 s · welcome-already-spoken rule (if a static welcome or IVR intro plays) · no unscripted commitments (A11) · spoken dates and times (A12) · no dashes (Z04) · no human impersonation (Z05)

**Self-check:** `lint-dialog.py` [clean / N findings fixed in M passes]. The linter proves form, not fit; fit needs a human read.

---

## Voice channel configuration (in-script)

> Values for `agentforce-generate` to write, each `[review needed]`. Same V2 block as `assets/rewrite-bundle.md`: `outbound.persona_id` for the chosen model from casting (H09), the pinned `model.id` and `audio_tags` if the dialogs use A08 tags, `beepboop_config` 500 ms, `speak_up_config` 10000 ms with a phrasebook pursuit line, `inbound.keywords` seeded from the caller vocabulary in the dialogs (H05), `outbound.pronunciations` for the agent name, brand and names in the dialogs (H04). V2 only: no flat keys (Z09).

---

## Layer A — Instructions derived from the dialogs (LLM-facing)

> Start from the standard Layer A rules in `assets/rewrite-bundle.md` (turn structure, grounding, repair, latency, opening and commitments, sequential gathering) and specialize them to what the dialogs show. Each rule names the dialog that demonstrates it.

### Turn structure
### Grounding (by field type, from the capture and commit dialogs)
### Repair (tiers, from the mishear and no-match dialogs)
### Latency (per tool, from the `⟨tool⟩` events)
### Opening and commitments
### Sequential gathering
### [Per-subagent blocks, if multi-subagent — copy this template]
**Subagent: [id from subagents.yaml, or the proposed ID]**
[Subagent-specific rules the dialogs show: repair, grounding, escalation overrides]

### Deterministic guarantees (variables + flow-control)

---

## Layer B — User-facing copy

> Static strings the dialogs fix: welcome, error, speak-up message, progress lines per action, filler sentences. One row per string, with the dialog it comes from.

| String | Text | From | why |
|---|---|---|---|
| welcome | "[…]" | D01 | B01, T-opening |

---

## Layer C — Spoken-function phrasebook

Acknowledgment set: [token] · [token] · [token] · [token]

| Function | Tokens |
|---|---|
| Acknowledgment | [4–6, as above] |
| Holding | [3–4] |
| Repair (Tier 1) | [2–3] |
| Repair (Tier 2 frame) | [2–3] |
| Resumption | [2–3] |
| Pre-closing | [2–3 specific offers] |
| Terminal | [2–3] |

> `lint-dialog.py` reads the `Acknowledgment set:` line. Keep it on one line, tokens separated by `·`.

---

## Layer D — Opening sequence

> As in `assets/rewrite-bundle.md`: system layer, handover, agent layer (self-ID, capability frame, CTA). Quote the opening from D01.

---

## Layer E — Out-of-Agent-Script notes

> Platform and carrier work the dialogs assume: IVR announcement, disclosure and consent review per market, recognizer thresholds, sensitive-digit routing, expected latency per integration (from the `⟨tool⟩` estimates; these are targets for the integration owner, not measurements), handoff targets and hours.

### Optional: table-read log

> Only if the table read was run (offered after the bundle, never required).

| Dialog | Turn | What happened | Proposed fix | Fixed in |
|---|---|---|---|---|
```text
