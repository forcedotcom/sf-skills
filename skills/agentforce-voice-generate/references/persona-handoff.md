# Reading a Persona

How to take a completed Persona from `agentforce-persona-generate` as input (Phase 1 step 4, design step D1), and how its contract limits the rewrite (Phase 4). The Persona is optional. When it's supplied, it's the authoritative character contract.

## Reading it

- **Prefer `persona-handoff.json`** when present. Read `persona_contract`, `semantic_deltas` (including `static-copy-candidate` welcome wording), `adjacent_constraints` and `downstream_acceptance` first. Fall back to `persona.md` for anything the JSON doesn't carry: the agent name and radio-test result live only in `persona.md`.
- **Check freshness.** If both files exist, hash `persona.md` and compare it with the JSON's `source_persona.sha256`. A mismatch means the handoff is stale: mark `[review needed]` and ask which is current before going on.
- **Record** `persona_source` (path or paths), `persona_source_sha256` (of `persona.md`) and `persona_handoff_status` (the JSON's top-level `status`: `approved` or `draft`). A draft Persona can be used, but everything derived from it is labeled draft.
- **Extract:** Identity, agent name and radio-test result, Personification level and organizational "we", Register, the Voice dimensions (Warmth, Emotional Coloring, Empathy, Personality Intensity, Humor, Brevity intent, Reading Level, Formality), Tone, Negative Identity, Tone Flex triggers, maxima, cues and resets, Phrase Book, Never-Say entries, Lexicon meaning, explicit Guardrails, immutable content and response shape, and `technical_explanation_framing`.
- **Client voice requirements.** Read any `adjacent_constraints` with `owner: "voice-ux"`: voice requirements captured verbatim in the Persona workshop ("no strong accent", "gender-neutral like our mascot"). They feed the Vocal Identity brief (H08), and they answer Phase 3's vocal identity questions.

In design mode, look for `persona/<agent>/persona-handoff.json` first, then `persona.md`, then the working directory, then ask.

## Precedence

- **The Persona is authoritative for character; the Script is authoritative for behavior:** business logic, action contracts, routing and source-carried compliance. If their immutable or compliance constraints conflict, keep both, mark `[review needed]` and pause that rewrite until the user settles which source wins.
- **Keep** the Persona's exact Never-Say entries, immutable spans and response shape, Lexicon meaning, explicit Guardrails, Identity, Register, Tone boundaries and Tone Flex semantics. Voice adaptation may shorten, chunk or add spoken variants only inside that contract. Any proposed character change is `[review needed]`; never rewrite it silently.
- **Tone Flex.** Persona Tone Flex keeps owning situational word choice and response patterns. P5 and A08 map the same triggers and resets to prosody without redefining them.
- **Welcome.** The Persona owns the welcome's wording and register. This skill owns its spoken structure: the system/agent split, the 5–7 s budget, disclosure placement, the call to action last. Re-chunking or shortening is fine; a change in meaning is `[review needed]` (B01).
- **Phrasebook (Layer C).** Derive the tokens from the Persona's 2–4 alternatives and keep register, meaning, Never-Say constraints, immutable wording and Tone Flex boundaries. Widening the palette for spoken rotation is channel adaptation, not character redesign.

## Voice floors the Persona can't lower

Two rules hold even against a supplied Persona. Each conflict is surfaced, never resolved silently.

- **A10, no first-person feelings.** If the Persona licenses feelings (typically a Personal Assistant on the Personification spectrum), apply A10 and log `[review needed]` with the reason: a human-sounding voice amplifies anthropomorphism far beyond the same words in text.
- **B02 and Z05, AI disclosure and no human impersonation.** A brand preference to hide the AI, or an instruction to pass as human, is `[review needed]` and goes to legal.

## No Persona

Infer character signals (acknowledgment patterns, discourse markers, register) from the Script and sample, and label them inferred. If the source has no coherent character at all, recommend running `agentforce-persona-generate` before Phase 4.
