# Dialog design reference (design mode)

Design mode turns requirements and use cases into a **portfolio of timed, annotated voice sample dialogs**, plus the voice spec derived from them. This file is the method: voice-fit triage, the coverage matrix, caller archetypes, the notation, budgets, placeholders, traceability and the optional table read. `SKILL.md` (Design mode, Phases D1–D7) is the workflow that uses it. `scripts/lint-dialog.py` checks the parts of it that need no judgment.

## The stance: a designed dialog is a spec, not evidence

In migrate and optimize mode, the sample conversation is **evidence**: it shows how the agent behaves today, and the audit reads it for weaknesses. A synthesized sample there would paper over exactly what the audit is meant to catch.

In design mode, the dialogs are the **target**: they say how the agent must behave, before anything is built. Classic VUI practice works this way (sample dialogs come before flows and code). Every dialog this mode writes carries `provenance: designed`, and that label travels with it:

- A designed dialog may later be supplied as the sample for migrate or optimize. Findings that depend on behavior (repair, latency, grounding, turn length at runtime) are then worded as checks **against design intent**, not as observed behavior, and the hand-back recommends a re-run with a preview or call transcript.
- When both a designed dialog and an observed transcript are supplied, the transcript is the evidence and the dialog is the target: the audit diffs as-built against as-designed.

## D2 — Voice-fit triage

Before writing a line, rate every use case. A designer who writes a heroic dialog for a bad fit is papering over the requirement, not designing for it.

| Rating | Meaning | Typical signals |
|---|---|---|
| **green** | Works well by ear | One goal, a few short slots, answers that fit in two sentences, one lookup |
| **amber** | Works with a redesign | Long or alphanumeric identifiers (D07), email capture (D05), more than three options to compare (E01/E04), long legal or T&C text (E03), payment or card data, a lookup over ~10 s (T-latency-long), content the caller has to keep (links, reference numbers) |
| **red** | Don't put it on voice | Comparing many plans side by side, reading a document aloud, a task that needs the caller to look at something they can't get by phone, a step the law requires in writing |

Every amber rating names its redesign, and the redesign becomes a dialog cell:

| Problem | Redesign | Patterns |
|---|---|---|
| Hard-to-capture identifier | Keypad for numeric values; letter-by-letter with phonetics on the disputed segment; type-don't-say handoff for the rest | D04, D06, D07, D08, T-repair |
| Too many options | Narrow first ("morning or afternoon?"), then offer at most three | E01, E04, A01, P6 |
| Long static content | Summarize in two sentences; send the full text by SMS or email | E03, C04, P12 |
| Content the caller must keep | Say the key part once, slowly, then offer to send it | E02, P12 |
| Long lookup | Progress line as the only lead-in, beepboop at 500 ms, warn past 10 s | G01–G03, H06, T-latency |
| Sensitive data | Keypad as a privacy device; never read it back in full | D09, F03 |

Red use cases are written up with their reason and the channel they belong on. They get no dialog, only a routing line ("For plan comparisons, I can text you a link to the comparison page"), which is a P12 cell.

## D4 — Coverage matrix

Voice designs fail on the unhappy paths, so the portfolio is chosen by risk, not written as one long happy path. The matrix has three dimensions.

**1. Use case.** From the requirements, after triage (green and amber only).

**2. Situational variant.** What happens in the call:

| Variant | What it tests | Principles and patterns |
|---|---|---|
| happy | The shortest successful path | P8, P9, B01, T-opening |
| over-answer | The caller gives several slots at once | I02, P6, P14 |
| mishear | STT gets a value wrong; the caller corrects it | P2, P10, T-repair, T-translate-correction |
| no-match | The agent can't parse the answer twice | P3, T-repair-tier-1, T-repair-tier-2 |
| silence | The caller says nothing | P3, H06 (speak-up at 10 s or later) |
| long-lookup | A tool takes 3 s or more | P7, G01, G02, G03, H06, T-latency |
| empty-result | The lookup finds nothing | T-translate-empty, A11 |
| barge-in | The caller cuts in mid-turn | P1, H07 |
| multi-intent | Two requests in one turn | P14 |
| distress | The caller is upset, or a safety signal appears | P13, F01, F02 |
| capture | An identifier is collected and grounded | D-class, T-grounding |
| commit | An irreversible action (booking, payment, cancel) | T-grounding-money, E02, A11, G02 |
| out-of-scope | A request the agent can't handle | P12, J01 |
| handoff | Escalation to a human, with state preserved | J01, T-repair-tier-3 |
| surface-handoff | Multimodal only: the caller moves to the screen or a sent link and back, and state survives the switch | P12, D08, J01 |

If an earlier conversation design already lists error states, map them onto these cells: a recognition failure is the mishear and no-match cells, a timeout is silence, a failed surface handoff is surface-handoff, and a fallback is out-of-scope or handoff.

**3. Caller archetype.** Who is calling (below).

**Choosing cells.** The default portfolio is **6–10 dialogs**. A dialog may cover more than one variant (a mishear inside a capture), but it is listed against each one. Rules:

- Every green and amber use case gets its happy path and at least one unhappy variant.
- Every amber use case gets a dialog for its redesign.
- **Default risk cells, always in:** one mishear-and-correction, one silence, one long-lookup, one handoff with state preserved. Add one commit cell whenever the requirements include an irreversible action, and one distress cell whenever the domain can produce one (health, money, bereavement, outages).
- Every archetype in the brief appears at least once. Don't give every unhappy path to the same caller.
- The matrix shows the chosen cells **and the gaps**. A gap left on purpose has a one-line reason.

The user approves the matrix before any drafting (D4 gate). Changing a cell costs a line; changing a dialog costs a rewrite.

## Caller archetypes

Most sample dialogs feature an ideal caller who answers exactly what was asked. Real callers don't. Write the caller as carefully as the agent.

| Archetype | How they talk | What it stresses |
|---|---|---|
| **terse** | "Order status." "Yeah." "The blue one." | Context, implicit grounding, P8 progressivity |
| **over-sharer** | Answers three questions at once, with a story in front | I02 volunteered-slot capture, P6, not re-asking |
| **hedger** | "Uh, I think it's, like, the fourteenth? Or the fifteenth." | Soft checks, T-grounding, P2 |
| **self-corrector** | "It's 4 4 7, no sorry, 4 7 4" | T-translate-correction, grounding on the corrected value |
| **second-language speaker** | Shorter sentences, non-native word order, an accent the STT finds harder | STT-heard divergence, P10, slower pacing |
| **stressed** | Fast, interrupting, repeating the problem | P13, P1 barge-in, short turns |
| **noisy line** | Fragments, words lost to wind, traffic or kids | `heard:` divergence, T-repair, keypad for numbers |
| **older caller** | Polite, full sentences, may ask for repetition | Pace, E02 readback, no time pressure |
| **asks for a person first** | "Agent." "Representative." "I don't want to talk to a robot." No topic yet, or a topic in the same breath ("someone about my refund") | J02's one honest offer (an open question, or a choice when the topic is in scope), the skip conditions, a straight transfer on the second ask |

Archetypes are behavior, not demographics. Never infer an archetype from a name, and don't write a caller's speech as a caricature.

**Caller language evidence.** Ask for real material (human-agent call transcripts, IVR logs, chat logs) in D1. Caller turns grounded in it are labeled `evidence: <source>`. Without it, caller language is labeled `invented — validate` in the dialog header, and the assumptions ledger carries one row saying so.

## Notation

Dialogs live in fenced blocks tagged `dialog`. The linter only reads those blocks. Everything outside them (headings, tables, prose) is free text.

````markdown
### D03 · Order status, mishear, noisy line

cell: order-status × mishear × noisy-line
traits: telephony · IVR yes · SMS handoff
caller-language: invented — validate

```dialog
SYS: Thanks for calling Northwind. This call may be recorded and transcribed.
⟨handover 0.8s⟩
AGENT: Hi, I'm Ava, Northwind's AI assistant. I can help with orders, deliveries and returns. What do you need?  ‹18w ~7s›
CALLER: yeah hi, um, where's my order, it's (0.5) eight four two one
  heard: "yeah hi um where's my order it's a four to one"
AGENT: Sure. Is that order eight four two one?  ‹8w ~3s›
  ↳ T-grounding-phone, P2: low-confidence digits get an explicit check
CALLER: yes
AGENT: Let me pull that up.  ‹5w ~2s›
⟨tool get_order ~2.5s · beepboop 0.5s · "Checking your order now…" → ok⟩
AGENT: Got it. It shipped on Tuesday and should reach you by Thursday.  ‹12w ~5s›
```

Applied: B01, B02, T-opening, D06, T-grounding-phone, G02, G01, H06, A12, P9
````

### Line types

| Prefix | Meaning |
|---|---|
| `SYS:` | System layer: IVR or carrier announcement, in the system voice (T-opening-system). Not the agent. |
| `AGENT:` | What the agent says, written exactly as it will be heard |
| `CALLER:` | What the caller says, written as they say it (fillers, false starts, self-corrections) |
| `  heard:` | Indented under a `CALLER:` line: what STT delivers to the agent, in quotes. The agent only ever gets this. Add it whenever it differs from what was said, and in every mishear or noisy-line cell. |
| `  ↳` | Indented margin note: principle, pattern or T-table IDs and a few words of why. Separable; the clean copy drops it. |
| `⟨…⟩` | An event, on its own line (see below) |

### Events

| Event | Form | Example |
|---|---|---|
| Tool call | `⟨tool <name> ~<s>s[ · beepboop <s>s][ · "<progress line>"] → ok\|fail\|empty⟩` | `⟨tool book_slot ~3s · beepboop 0.5s · "Booking that now…" → ok⟩` |
| Layer handover | `⟨handover <s>s⟩` | `⟨handover 0.8s⟩` (600–900 ms, T-opening-handover) |
| Silence | `⟨silence <s>s⟩` | `⟨silence 10s⟩` |
| Keypad | `⟨keypad <what>⟩` | `⟨keypad 8 digits⟩` |
| Screen or channel handoff | `⟨screen <what>⟩` | `⟨screen SMS with return label⟩` |
| Transfer | `⟨transfer <target>⟩` | `⟨transfer returns queue · summary passed⟩` |
| Call end | `⟨hangup⟩` | |
| Mid-call start | `⟨mid-call⟩` | First line of a dialog that starts after the opening; skips the welcome checks |

### Inside a turn

| Mark | Meaning |
|---|---|
| `(0.6)` | A pause, in seconds, inside a turn (CA convention) |
| `[` | Overlap: in an `AGENT:` line, where the caller came in; text after it is cut off. The next `CALLER:` line starts with `[`. |
| `‹19w ~8s›` | Turn annotation on an `AGENT:` line: word count and estimated seconds. The linter recomputes both. |
| `{{refund_window}}` | A placeholder for a business fact (see Placeholders) |

**Writing agent lines.** Write what the caller hears, not what a template would hold. Dates, times, money and codes are in spoken form ("Tuesday the third", "between two and four", "twelve fifty", "eight four two one"), never `03/11`, `14:00`, `$12.50` or `ORD-8421` (A06, A12, D06). No markdown, no URLs, no dashes (C02, C04, Z04).

### Prosody cues

Where delivery carries meaning, add a margin note under the agent turn: `↳ prosody: <type> <marker>[ on "<phrase>"]`, with type one of `pace`, `pitch`, `pause`, `stress`, `tone`. Keep them few and conservative, and ground them in the Persona or the vocal identity brief, never in invention:

- `↳ prosody: pace measured-on-confirmation on "Saturday the eighth"`: slow down when confirming a commit or money
- `↳ prosody: pause long-pre-handoff`: a half-beat before a transfer
- `↳ prosody: tone warm-on-error`: error turns sound warm, not blaming

Each cue has a type, a marker and a target phrase. At build time they map to A08 audio tags and punctuation pauses, depending on the voice model (H03).

Don't write audio tags (`[calm]`, `[warm]`) inside dialog lines. They aren't heard, so they'd hide words from the turn's measurement, and a `[` there already means overlap. `scripts/lint-dialog.py` measures the turn without the tag and flags it as notation; move it to a `↳ prosody: tone …` note.

### Duration

Estimate at **150 words per minute**, so **0.4 s per word**, plus inline pauses. A placeholder counts as two words. Round to whole seconds. Speech starts only after the turn's LLM passes run, so the estimate is talk time, not response delay; response delay belongs to `⟨tool⟩` events and the Layer E latency triage.

## Budgets the linter checks

| Check | Budget | Source |
|---|---|---|
| Welcome | First `AGENT:` line of a dialog, ≤35 words, `SYS:` lines not counted; ≤3 sentences (self-ID, capability frame, CTA) | B01, T-opening |
| Turn length | ≤2 sentences per `AGENT:` turn after the welcome; ≤20 s estimated | P8, E03 |
| Question placement | At most one question per turn, and it ends the turn; no two questions joined by "and what" or "and do you" | A04, P9 |
| Spoken lists | ≤3 items in a series | A01, E01, E04 |
| Display-isms | No interface verbs (click, scroll, select, submit), visual references (see below, as shown), markdown, URLs | C01–C05, T-translate-2, T-translate-5 |
| Spoken forms | No digit clock times, slash or ISO dates, currency symbols, timezone codes | A06, A12 |
| Dashes | No em or en dashes in `AGENT:` or `SYS:` lines | Z04 |
| Acknowledgments | No acknowledgment token opening two adjacent agent turns; the Layer C set has 4–6 tokens | T-phrasebook |
| Feelings | No first-person feeling claims (excited, thrilled, delighted, I love) | A10, A05 |
| Commitments | No "booked / sent / saved / cancelled / all set" before a `⟨tool … → ok⟩` | A11, T-translate-empty |
| Latency | A tool ≥1 s is pre-announced or carries a progress line; a tool ≥3 s has beepboop and a progress line | T-latency, G01, G02, H06 |
| Speak-up | No agent pursuit after `⟨silence⟩` shorter than 10 s | H06, P3 |
| Placeholders | Every `{{placeholder}}` has a row with an owner in the assumptions ledger | A11 |
| Notation | Every line in a `dialog` block is a known type; events and annotations are well-formed; annotations match the recomputed count | this file |

What the linter can't check is fit: whether the right cells were chosen, whether the caller sounds real, whether a turn lands. The skill grading its own drafts proves form, not fit. That's what the human read, and the optional table read, are for.

## Placeholders and the assumptions ledger

A11 (no unscripted commitments) applies to the designer too. Never invent a business fact: refund windows, opening hours, fees, SLAs, delivery promises, eligibility rules, phone numbers. Write a placeholder instead:

> AGENT: You can return it within {{return_window}} of delivery.

Every placeholder, and every assumption the dialogs rest on, gets one row in the ledger:

| ID | Placeholder or assumption | Used in | Owner | Status |
|---|---|---|---|---|
| L01 | `{{return_window}}` | D02, D05 | Returns policy owner | open |
| L02 | Order lookup takes about 2.5 s | D01, D03 | Integration team | assumed |
| L03 | Caller language invented, no transcripts supplied | all | CX research | open |

`Owner` is a role, not a name. The open rows are the stakeholder agenda: the open-questions list in the bundle is drawn from them.

## Binding to architecture

When an agent structure already exists (an `actions.yaml` and `subagents.yaml`, or an existing `.agent`), it holds the real action IDs. Use them as `⟨tool⟩` names, and use the subagent IDs for the per-subagent Layer A blocks. Don't invent an ID that isn't in the file. When a dialog needs an action the architecture doesn't have yet, write it as `proposed:<name>` (`⟨tool proposed:bill_breakdown ~2s → ok⟩`), list it under Proposed structure, and flag it for an architecture re-pass.

With no architecture yet, every tool name is `proposed:`, and the Proposed structure section is the dialogs' input to whoever designs the agent's structure. Either order works: architecture first binds the dialogs to real IDs; dialogs first lets the calls show where the subagent seams are.

Latency doesn't come from the architecture files. It comes from the D3 answers and stays a `⟨tool⟩` estimate, a target for the integration owner.

## Traceability

A traceability matrix maps each requirement to the dialogs that cover it. A requirement with no dialog is a visible gap, not a silent one.

| Requirement | Use case | Dialogs | Status |
|---|---|---|---|
| R1 Check order status | order-status | D01, D03 | covered |
| R4 Change delivery address | address-change | — | gap: amber, needs identity check design |

After the build, the dialogs become the acceptance oracle: run optimize mode with the built `.agent` and an observed transcript, and the audit diffs as-built against as-designed.

## The clean copy

Each annotated dialog has a clean read-aloud twin in a `screenplay` block: `SYS:`, `AGENT:` and `CALLER:` lines only, events in plain words in square brackets (`[two-second pause while the order loads]`), no `heard:` lines, no margin notes, no annotations. It's for stakeholders and for the table read. It's derived from the annotated copy; edit the annotated copy and regenerate.

## Optional table read

The skill can't hear. After the bundle is written, it **offers** a table-read sheet; it's never a gate, and declining it ends the session normally.

Protocol:
1. Two people, out loud. The agent reader has the script; the caller reader gets only the cell line and the archetype, and improvises.
2. One extra person listens with eyes closed and keeps the findings log.
3. Read each dialog once as written, then once with the caller improvising.
4. Log every place where the listener lost track, wanted to interrupt, heard a repeat, or noticed an unplanned silence.

Findings log columns: dialog · turn · what happened · proposed fix · fixed in (version). Findings feed back into D5; re-run the linter after each fix.
