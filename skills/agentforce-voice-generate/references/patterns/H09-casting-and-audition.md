---
id: H09
name: casting-and-audition
category: configuration
severity: high
applies_to: [migrate, optimize, design]
couples_with: [H08, H03, H04]
applies_after: [H08]
detection:
  - structural: "persona_id (or a V1 voice_id) is a placeholder, or was set without a shortlist, audition, or recorded decision"
    in: [config]
  - structural: "no runner-up voice recorded for when the chosen voice is deprecated"
    in: [config]
  - structural: "voice approved from a Builder play-button sample only, with no audition against agent-specific lines"
    in: [config]
principle_refs: [P5]
pattern_refs: [T-opening]
---

# Casting and audition

## Why it matters

Casting is choosing the voice that best fits the Vocal Identity brief (H08), among the voices that actually exist in the target org and work on the chosen model. It's a design decision this skill owns: the shortlist, the audition, the decision record, and the emitted `persona_id`. Two parts stay with humans: picking the voice in the org's voice library, and the final listening sign-off.

Voices fail in ways a library sample won't show you. Accents drift partway through a long turn. Loudness creeps. Some voices garble alphanumerics. A voice can sound one gender in the sample and another on the phone. The only reliable test is the agent's own lines, heard on the channel callers will use. And voices get deprecated, so a decision record without a runner-up leaves the next person to start from zero.

## Detection

- `persona_id` (or `voice_id` on a V1 block) is a placeholder, or set with no shortlist or reason.
- `persona_id` holds a 20-character ElevenLabs voice ID, not a catalog hash (E008, silent failures).
- The voice was approved from the Builder play-button sample, not from the agent's own lines.
- No runner-up is recorded.
- Optimize mode: the configured voice hasn't been checked against a brief.

## Chat example (before)

(Not applicable. Chat agents have no voice.)

## Voice example (after) — recommended

Record everything below in `_local/generated/[agent-name]-vocal-identity.md`, after the brief (H08).

**1. Hard filters.** Drop any voice that fails one:
- **Locale and language** match the brief's locale variants.
- **Model fit** (H03 model table): needs custom pronunciation → v3 or Flash v2, not Flash v2.5; needs expressive tags → v3; needs a steady non-US English accent → Flash v2; needs a regional non-English accent → Flash v2.5. A voice is only as good as the model it can run on.
- **Exists in the target org, on the chosen model.** Check the target org's voice library, not a colleague's sandbox. A voice has one `persona_id` per model: the same voice has a different hash on v3 and on Flash v2. Whether custom org voices also get org-scoped IDs isn't documented, so treat a custom voice's ID as `[review needed]` until it resolves in this org.
- **No static catalog.** Voices are added and deprecated constantly. This skill doesn't ship a voice list; take a fresh snapshot of the target org's library per engagement and date it.

**2. Shortlist of three.** From the dated snapshot, pick three voices that fit the brief's perceived identity and perceptual target. For a "deliberately ambiguous" brief, shortlist the voices that sound most neutral to you, and say so (H08).

Steps 1–2 can arrive as a supplied shortlist (a section B block): a preliminary pool (seven, say) with the brief path and its SHA, a dated catalog snapshot, and a screening record. Take it as-is when its Brief SHA at shortlisting matches the current brief; otherwise shortlist again. Narrow the designer-retained voices to three; if screening is still pending, ask the designer to listen first, or narrow from the catalog evidence and mark the shortlist *unscreened*. Its `Model` column arrives `unverified`, so the model-fit filter stays open until H03 settles the model and the ID is confirmed for that model in the target org.

**3. Casting sides.** A fixed audition script generated from *this* agent, so every voice is judged on the same lines:
- the agent-layer welcome (B01), including the agent's name and the brand
- a readback of an alphanumeric or number value the agent really handles (D04, D06)
- a Tone Flex distress turn (the agent answering a worried or upset caller)
- a repair turn (T-repair tier 1 or 2)
- the agent name, the brand, and three hard Lexicon terms in a sentence
- one long turn of about 25 seconds, to catch accent or loudness drift

Write the sides in the agent's real register, with the tags it will really use on v3 (A08).

**4. Audition.** Play every side, for every shortlisted voice, the same way.
- **Blind.** Present the voices under neutral labels (Voice A, B, C) in random order. Keep the shortlist rationale ("closest fit", catalog quotes) away from listeners until the scores are in, then map labels back to voices.
- **Channel.** A real phone call is recommended, because Builder Preview doesn't render the way callers hear it on a phone line. If no phone number is provisioned for the sandbox, Preview is acceptable. Record the channel, and carry the caveat that phone rendering may differ. CLI preview (`sf agent preview`) is text only, so it can't audition anything.
- **Listeners (tiered).** Minimum: one listener. Recommended for go-live or brand-critical agents: three to five independent listeners, at least one close to the target audience. Record which tier you used.
- **Scoring.** Each listener scores on their own, before any discussion: 1–5 per brief adjective, plus defect flags: accent drift, garbled alphanumerics, loudness drift, unintended gender perception, tags read aloud. Ask each listener "did this voice sound female, male, or hard to say?" whenever the brief specifies a gender presentation.

**5. Decision record.**

```text
CASTING DECISION: Harbor Bank "Jordan" (en_US)
Catalog snapshot:  2026-10-14, target org "HB-UAT"
Model:             eleven_v3_conversational (default)
Chosen:            <voice name> / <voice_id> / persona_id <catalog hash on v3>
Runner-up:         <voice name> / <voice_id> / persona_id <catalog hash on v3>  (fallback if the chosen voice is deprecated)
Audition channel:  phone (PSTN, mobile handset)
Listener tier:     recommended (4 listeners, 1 from the target age band)
Scores (mean):     calm 4.5, competent 4.25, approachable 4.0, plain-spoken 4.5
Gender perception: 2 "hard to say", 1 female, 1 male → meets "deliberately ambiguous"
Defects:           none; runner-up drifted toward a Southern accent on the long turn
Approved by:       <name, role>, 2026-10-15
```

**6. Look up the `persona_id`, then emit it.** After sign-off, find the chosen voice in the Voice Catalog for the model H03 settled and copy its `persona_id` into `outbound.persona_id`. Do the same for the runner-up and record both, so a deprecation swap is one edit. If the model changes later (v3 → Flash v2 for an accent), look the hash up again: it doesn't carry over. Until someone has confirmed the hash in the target org, emit the placeholder `"<catalog hash from the casting record>"` marked `[review needed]`; Phase 7.5 stops it from reaching publish.

## Voice example — alternatives

**Optimize mode: audit, don't recast by default.** Run the casting sides through the voice that's already live and score it against the brief. Recommend a recast only when the voice clearly mismatches the brief or has a defect. Familiarity is a real cost to callers; don't churn a working voice for a marginal gain.

**Brand or custom voice.** The hard filters and casting sides still apply. Audition the brand voice against a stock runner-up so the record shows it holds up on the phone.

**Two-voice opening.** Cast the system/IVR voice too, against brief field 6. The test is contrast: a listener should hear the handover without being told (T-opening-mis-1).

## Anti-patterns

- **Casting from the play button.** The sample isn't your lines, and Preview isn't the phone.
- **Discussing before scoring.** The first opinion anchors the room. Score independently, then talk.
- **Showing listeners the shortlist rationale.** "Closest fit" and catalog adjectives anchor the ear the same way. Audition under neutral labels.
- **One long-turn-free audition.** Short lines hide drift. Keep the ~25-second turn.
- **No runner-up.** Deprecation turns into an emergency recast.
- **Copying a `persona_id` from another model or org.** The hash is per model. One from the wrong model or org won't resolve the way you expect, and publish may silently fall back to the default voice.
- **Pasting the ElevenLabs `voice_id` into `persona_id`.** It compiles without a diagnostic and still doesn't pick the voice you cast. The `voice_id` names the voice in the shortlist; the `persona_id` is what the block takes.
- **Recording only the winner's scores.** The runner-up's scores are what justify it as the fallback.

## Where it lives

- Side artifact: `_local/generated/[agent-name]-vocal-identity.md` (casting sides, scores, decision record).
- The chosen voice's `persona_id` for the model in use goes into `outbound.persona_id` (H03), marked `[review needed]` until the human sign-off is recorded.
- The pick in the org voice library and the listening sign-off are human steps; list them in the V1 review checklist.

## Mis-applications (optimize mode)

- **Pattern: casting record exists but lists no runner-up.** `[consider]` — add one from the same snapshot.
- **Pattern: casting record has a `voice_id` but no `persona_id`, or one for a different model than the block uses.** `[review needed]` — look up the hash for the current model before the next publish.
- **Pattern: audition used the voice library sample, not agent lines.** `[consider]` — re-audition with casting sides.
- **Pattern: Preview-only audition approved for a go-live agent.** `[consider]` — a phone-call check before launch, if a number can be provisioned.
- **Pattern: brief asks for "deliberately ambiguous" and the record has no gender-perception answers.** `[consider]` — the claim is untested.
- **Pattern: the shortlist was built against an older brief (its Brief SHA at shortlisting differs from the current brief).** `[consider]` — shortlist again from the current brief.
- **Pattern: the chosen or runner-up voice is missing from a fresh snapshot of the target org.** `[consider]` — deprecation or an ID copied from another org; recast from the runner-up or a new shortlist.
