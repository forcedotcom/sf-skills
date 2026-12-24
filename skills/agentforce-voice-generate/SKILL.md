---
name: agentforce-voice-generate
description: "Adapts Agentforce Agent Script for voice: migrates a chat agent, optimizes a voice agent, or drafts voice sample dialogs from requirements. Rewrites what the agent says and does and generates a voice-ready `.agent` from voice best practices, optionally published. Reads an optional Persona for the ear (Vocal Identity brief, casting, prosody) and designs `modality voice:` settings. TRIGGER when: the user asks to migrate a chat agent to voice, optimize a voice agent, or draft voice dialogs from requirements or use cases; fix robotic, lengthy, or misheard speech; write a vocal identity brief; handle voice casting, voice tuning, prosody, audio tags, pronunciation, STT bias, or `modality voice:` configuration. DO NOT TRIGGER for: defining the character, linguistic voice, or Tone Flex word choices (use agentforce-persona-generate); building or deploying an `.agent` from scratch (use agentforce-generate); chat-only conversation flows; or scoring real call transcripts."
allowed-tools: "Read Write Edit AskUserQuestion Glob Grep Bash"
metadata:
  relatedSkills:
  - agentforce-generate
  - agentforce-observe
  - agentforce-persona-generate
  - agentforce-test
  - service-agentforce-channel-configure
  version: "1.17.4"
  domains:
  - "Agentforce"
  cliTools:
  - tool:
    - "gh"
    semver: ">=2.0"
  - tool:
    - "git"
    semver: ">=2.0"
  - tool:
    - "node"
    semver: ">=22.0.0"
  - tool:
    - "npm"
    semver: ">=8.0.0"
  - tool:
    - "npx"
    semver: ">=8.0.0"
  - tool:
    - "pnpm"
    semver: ">=1.0.0"
  - tool:
    - "python3"
    semver: ">=3.8.0"
  - tool:
    - "sf"
    semver: ">=2.0.0"
---

# Voice design for Agent Script

Designing for the ear is different from designing for the eye. This skill applies voice UX practice to an Agentforce agent and cites every change to a principle.

**Three modes**, detected and then confirmed with the user:

- **Migrate:** the source is a text-based Agent Script. Output is a voice-optimized rewrite.
- **Optimize:** the source is a voice Agent Script. Output is an improved script; weak applications are flagged `[consider]`.
- **Design:** no Script yet, only requirements. Output is timed, annotated voice sample dialogs chosen by risk, plus the voice spec. No `.agent` is written.

**Brief-only requests** (a Vocal Identity brief, casting or tuning, from a Persona or a description of the agent): run only Phase 4b and write only the vocal identity file; without a Persona, label it `inferred`.

**Asking questions.** Where this skill says `AskUserQuestion`, batch independent questions in one call. If your tool doesn't have it, ask the same questions in plain text, numbered, in one message.

**Progress.** Long phases (4, 5, 7, 8, D5–D6) post a one-line result at least once a minute ("12 of 30 strings rewritten; Layer C next"). If something stalls, say what's blocking.

## Inputs

- **Migrate and optimize** need all three, or the skill doesn't proceed:
  1. the source Agent Script (`.agent`, YAML, or text instructions);
  2. a turn-by-turn sample conversation of the main use case: a redacted production log, a mockup, a best guess or a design-mode dialog;
  3. `agentforce-generate` installed (Phase 0).
- **Design mode** needs one requirements source (free text, `requirements.json`, `jtbd.yaml`, journey maps, …).
- **Optional, authoritative: a completed Persona** from `agentforce-persona-generate` (`persona-handoff.json`, `persona.md`, or both). When supplied, it is the authoritative character contract (Phase 1).

**The boundary with the Persona, in one line:** `agentforce-persona-generate` decides who the agent is and what it would say. This skill decides what that character sounds like on a phone line and how it behaves in spoken time. It may shorten, chunk, re-voice and add audible variants; it never redefines the character. Conflicts are `[review needed]`. If a request like "make it warmer" is ambiguous, ask once: words and stance belong to the Persona, audible delivery belongs here; if both, finish the Persona first.

## Phase 0: dependency gate

Run the `agentforce-generate` check in `references/dependencies.md` as the first tool call, before greeting or asking anything. Check the files yourself; don't ask. If it's missing, show the install message there and stop. Brief-only requests skip the gate. Design mode runs it but goes on after a miss, noting it for the D7 hand-back.

## Phase 1: intake (migrate and optimize)

Design mode skips to **Design mode** below.

Open with a 3–5 bullet frame (what it produces, for developers and for designers who stop at the bundle, what the session looks like), then ask for the Script, sample and any Persona files.

1. Read the Script: subagents, actions, system instructions, welcome, error and copy strings, business logic, compliance constraints. Read the sample.
2. **No sample: stop and ask.** Never make one up: a sample written to fit the Script hides what the audit should catch.
3. Record `sample_provenance`: `observed`, `hand-written`, or `designed` (a dialog from design mode). With a designed sample, word findings against design intent and add to the hand-back: "Sample is a designed dialog. Re-run with a preview or call transcript to check as-built against as-designed."
4. **If a Persona is supplied**, read it per `references/persona-handoff.md`: prefer `persona-handoff.json`, check `source_persona.sha256` against `persona.md`, record `persona_source`, `persona_source_sha256` and `persona_handoff_status`, and extract the fields listed there. Without one, infer character from the Script and sample and label it inferred.

## Phase 2: extraction and mode detection

Infer before asking. Load only `references/patterns/README.md` and walk each pattern's `detection:` rules against the source.

- **Text-shaped signals (migrate):** interface verbs ("click", "select"), format prescriptions ("DD-MM-YYYY"), visual references ("see below"), numbered menus, bundled questions, and no repair tiers, latency pre-announcements, phrasebook or two-voice opening.
- **Voice-shaped signals (optimize):** repair tiers, grounding by field type, latency pre-announcements, phrasebook tokens, a two-voice opening, a deterministic escalation guard, and a `modality voice:` block. Note its format: V1 (flat) or V2 (nested). Both in one block won't compile (Z09).
- **Both present:** propose optimize and show the mixed signals.

**Stage map.** One row per `start_agent` and `subagent` block: stage, role (logic, router, classifier or speaking), model (pinned or inherited), prose word count, tools offered. It tops the audit and grounds the latency triage.

Show the user what you inferred, including the mode and the signals behind it.

## Phase 3: confirm mode and fill gaps

One `AskUserQuestion` batch. Skip anything the Script, sample or Persona already answers.

1. **Mode:** migrate / optimize / design / "let me explain". Always asked.
2. **Channel:** voice-only telephony, or truly multimodal (voice and a visual UI on equal footing)? Gates A03, C01, C03, C05, H01, H02.
3. **Crossmodal handoff channels** (multi-select: screen or web, SMS, email, other). Feeds P12, D05, D08, C04, E03 and tier-3 repair.
4. **IVR or carrier pre-call announcement?** If yes, disclosures play there and the welcome stays short (T-opening). Flag a legal review whenever a market or language is added (B02).
5. **Vocal identity** (H08): gender presentation (ask; never infer it from the role), age band, accent per locale, and who's calling.

Plus languages and, for a multi-intent Script, the primary use case.

**Assumed, not asked.** Barge-in is on, so chunking (P1) always applies. Keypad (DTMF) input works on telephone connections: offer it for numbers, as a repair fallback and for sensitive digits, which still appear in the transcript. Emails and mixed IDs aren't keyable (D04, D06–D08).

## Phase 4: audit

Run `references/audit-rubric.md` (the principle-by-principle contract) and the patterns that hit (the operational source). Load a pattern's full body only when its detector hit. Tag every rubric row and hit:

- `[changed]`: principle violated or absent, rewrite applied.
- `[ok]`: already respected (counted, not shown).
- `[review needed]`: violated, but the source shows intent. Keep the original and flag it.
- `[consider]` (optimize only): present but weak. A suggestion, no rewrite.
- `[out-of-scope]`: detected, but the library doesn't cover it.

**Conflict policy (load-bearing).**

- **Persona precedence and voice floors:** `references/persona-handoff.md`. Never-Say entries, immutable content, Lexicon, Guardrails and Tone Flex semantics are kept; any character change is `[review needed]`. Voice floors the Persona can't lower: A10 (no first-person feelings) and B02/Z05 (AI disclosure, no passing as human).
- **Intent signals.** Strong (compliance language such as "PCI" or "must record", a comment marking a line fixed, questions legally bundled together): keep in both modes. Weak (a rule repeated across turns or topics): keep in migrate, flag in optimize. None: `[changed]`. Migrate assumes the designer knew what they were doing; optimize assumes they want your opinion.

**Mis-application checks** (`audit-rubric.md`): the principle is there but applied wrong. A repair tier 2 identical to tier 1 (P10), fewer than 3 phrasebook tokens per function (P11), phone numbers treated as low-stakes (P2), two opening voices that sound alike (T-opening). Run them in migrate mode too: they catch half-migrated scripts.

## Phase 4b: vocal identity and casting

After the audit, since the casting sides use the rewritten lines. A brief-only request has no rewrite, so draft the sides from the Persona or the description, in the agent's register, mark them as drafted, and re-audition on the real lines once a Script exists. Write `_local/generated/[agent-name]-vocal-identity.md` from `assets/vocal-identity-brief.md`.

1. **Brief (H08):** the Persona interpreted for the ear. No voice IDs.
2. **Casting (H09):** filters, a shortlist of three from the target org's library (or the user's own shortlist), casting sides from this agent's lines, an audition, a decision with a runner-up, the audition channel and the listener tier. The pick and sign-off are human; until then `outbound.persona_id` is a `[review needed]` placeholder.
3. **Light tuning (H03):** one parameter at a time, re-auditioning the same sides.

In optimize mode, check the live voice against the brief; recommend a recast only for a clear mismatch.

## Phase 5: write the bundle

Read `references/encoding-model.md` first: it says which of the three surfaces each fix belongs on (prose, deterministic logic, voice config) and what each layer holds. Write `_local/generated/[agent-name]-voice-{migration,optimization}.md` from `assets/rewrite-bundle.md`, with the mode, its rationale and the user's confirmation in the frontmatter.

- **Layer A:** rewritten LLM instructions.
- **Layer B:** every changed user-facing string, original and rewrite, with its citation.
- **Layer C:** the phrasebook. 4–6 acknowledgment tokens, 3–4 for holding and repair, 2–3 for the rest, never the same token in adjacent turns. With a Persona, derive these from Persona's 2–4 alternatives.
- **Layer D:** the opening sequence (two-voice where it applies; agent layer 18 words at most).
- **Voice channel configuration:** the `modality voice:` block, always written in V2 (H03). A V1 block the rewrite touches migrates whole; an untouched one stays, with a `[consider]` note; never mix formats (Z09). Each value is `[review needed]`.
- **Layer E:** what can't live in the `.agent`, plus the voice latency triage and the platform-latency checklist from `encoding-model.md`: flag each item `[consider]` with its cost and a paste-ready snippet; never restructure routing, models or actions yourself.
- **Inline audit:** every non-`[ok]` entry with its `why:` citation, and a summary table of counts.

## Phase 6: hand-back

Summarize, without repeating the rewrite:

- the mode and why;
- the Persona path, hash and status, or `inferred from Script/sample`;
- casting: chosen voice and runner-up, audition channel, listener tier, whether sign-off is pending;
- counts per tag and category, and the top 3 `[review needed]` and `[consider]` items;
- how many Layer E items the platform owner still has;
- the bundle path, and the designed-sample line if it applies.

Then ask whether to continue to Phase 7. Stopping here is the default: the bundle stands on its own as a handoff.

## Design mode (D1–D7)

Runs instead of Phases 1–6. Method, notation and budgets: `references/dialog-design.md`; skeleton: `assets/design-bundle.md`. Every dialog carries `provenance: designed`. **It writes no `.agent`:** `agentforce-generate` builds from the bundle, then the user returns in optimize mode with an observed transcript.

| Step | What happens | Gate |
|---|---|---|
| D1 Intake | Requirements, any Persona, any structure doc (`subagents.yaml` or similar) for real names. Ask once for caller transcripts; without them, caller language is `invented — validate`. | one requirements source |
| D2 Triage | Rate each use case green / amber / red with a reason. Each amber names its redesign. Red gets a routing line, not a dialog (P12). | — |
| D3 Gap-fill | One batch: Phase 3's questions plus identity check, escalation, lookup latency, irreversible actions. Unknowns become `{{placeholders}}` with an owner. | — |
| D4 Coverage | Matrix of use case × situational variant × caller archetype, chosen by risk (default 6–10 dialogs; the default risk cells are always in). Show cells and gaps. | **user approves before drafting** |
| D5 Draft | Timed notation (`heard:` lines, `⟨tool⟩` waits, barge-in, silence); every agent turn gets `‹Nw ~Ns›`; each dialog ends with `Applied:`. Then the clean copy. | — |
| D6 Self-check | `python3 scripts/lint-dialog.py <bundle>` until it exits 0, then the rubric's presence checks. This proves form, not fit. | lint clean |
| D7 Bundle | Write `_local/generated/[agent-name]-voice-design.md` and the vocal identity file (sides come from the dialogs). | — |

**The catalog runs generatively:** every `design`-tagged pattern relevant to the cells is a rule (J02 and B01/B02 for every opening), and the coverage-of-knowledge table marks each applied, N/A or not covered.

**Never invent business facts** (A11): they become `{{placeholders}}` with an owner in the ledger.

**D7 hand-back:** triage counts, dialogs and gaps, lint and coverage results, open ledger rows by owner, casting status, `agentforce-generate` status and the next step, paths. Offer, never require, a table read and Phase 9.

## Phase 7: generate the `.agent` (optional)

Follow `references/build-and-publish.md`. The core rules:

- **Validator first.** It needs the user's own build of the open-source compiler with V2 voice support (7.0). Without it, stop at Phase 6; never skip validation.
- **Start from a clean copy, edit in small batches, validate after every batch** with `node scripts/validate-agent.mjs`. Never write the file from scratch. Cap at 20 iterations.
- **Z-class lints first and last.** The table in `references/patterns/README.md` ("Z-class lints") lists each check, its auto-fix and whether it blocks. Hand back nothing with errors or uncleared Z-class warnings. Z09 (`references/patterns/Z09-voice-format-mixing.md`) rewrites a mixed voice block as V2.
- **Patterns in the README's Application order**, H01 first.
- **Check the compiled voice (blocking):** `--dump-voice` must show every setting the skill wrote, with a real catalog `persona_id`. A clean compile alone doesn't prove the settings arrived (`references/publish-errors/E008-voice-config-compile-errors.md`).
- Write the side artifacts from `assets/` and the `.bundle-meta.xml`, and show the iteration table.
- Say what's guaranteed: offline-clean, not org-clean.

## Phase 7.7 and Phase 8: validate against the org, publish (optional)

Both in `references/build-and-publish.md`. Confirm the target org and get an explicit yes before any org command. 7.7 is a read-only server compile (`sf agent validate authoring-bundle`). Phase 8 publishes with `--skip-retrieve` and self-heals from `references/publish-errors/`. Never apply a fix that narrows the agent without asking. It verifies the result and hands back a **draft, inactive** agent with the activation pre-flight.

## Phase 9: stakeholder HTML page (optional)

Offered after Phase 6, D7 or Phase 7, never automatic. One self-contained, interactive HTML page built from the bundle: patterns and mapping in `references/stakeholder-html-artifact.md`. The bundle and the `.agent` stay the sources of truth.

## What this skill does not do

- Build an `.agent` from scratch, design the character, or restructure subagents, actions or routing (a structure that fights voice is `[review needed]` with a recommendation).
- Detect distress from tone of voice (the agent sees only transcript text), or write non-English copy.
- Set up external carrier, IVR, TTS-vendor or ASR-vendor systems; those are Layer E handoffs. Casting the agent voice is in scope, and so is in-script `modality voice:` configuration, written in V2.

## Before you call it done

- The mode was shown with its signals and confirmed; every non-`[ok]` entry cites an ID; no business logic was overridden silently.
- A sample exists with its provenance; none was invented. Optimize mode checked mis-applications, not just presence.
- The brief exists or is labeled inferred, gender presentation was asked, casting names a runner-up, and Z05 has no open hits.
- Design mode: no `.agent`, the matrix approved first, the linter exits 0, every placeholder has an owner, and the `## Layer A — ` to `## Layer E — ` headings come last.
- Advise testing with audio, not text: call from a noisy place, hand the phone to someone who hasn't seen the script, and listen for interruptions and silences nobody designed. Measure latency with one change per version on a fixed call path (`assets/v1-review-checklist.md` §9).

## Reference map

| File | Load when |
|---|---|
| `references/dependencies.md` | Phase 0; V1/V2 coexistence |
| `references/persona-handoff.md` | a Persona is supplied |
| `references/voice-ux-principles.md` | Phase 4 citations (P1–P14 and mis-applications) |
| `references/telephony-patterns.md` | Phase 4–5 (T-translate, T-grounding, T-repair, T-latency, T-phrasebook, T-opening) |
| `references/audit-rubric.md` | Phase 4 and D6 |
| `references/patterns/README.md` | Phase 2 index, Application order, Z-class lints; bodies load on a hit |
| `references/platform-facts.md` | when a pattern cites a `PF-…` row |
| `references/encoding-model.md` | Phase 5 and D7 |
| `references/dialog-design.md` | design mode |
| `references/build-and-publish.md` | Phases 7, 7.7, 8 |
| `references/offline-validator-setup.md` | Phase 7.0, if the validator is missing |
| `references/publish-errors/` | Phases 7.7 and 8 |
| `references/stakeholder-html-artifact.md` | Phase 9 |
| `references/attributions.md` | sources and credits |
