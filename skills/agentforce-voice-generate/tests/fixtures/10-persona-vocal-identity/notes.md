# Fixture 10: Persona handoff, vocal identity, human-impersonation lint

## Inputs

- `input.agent`: a text-era script with impersonation instructions, scripted fillers, body-sound tags, and claimed feelings.
- `persona-handoff.json`: an approved Persona handoff (fictitious brand, Harbor Bank "Jordan"). Read it before `persona.md`. Check `source_persona.sha256` against `persona.md` when both are supplied; a mismatch is `[review needed]` (stale handoff).

## Patterns exercised

- **Z05** human impersonation: "a human customer service representative", "so the caller believes they are talking to a real person", "Never reveal that you are an AI", `uhm`, `[laughs]`, `[exhales]`. Each is rewritten by meaning and logged as `[review needed]`. Hand-back is not blocked.
- **A10** claimed feelings: "so happy to help", "totally understand how they feel", "I'm so sorry, that must be awful!". Personification is Individuated, so A10 applies with no floor-and-flag conflict. (If the handoff said Anthropomorphic and licensed feelings, they would still be removed and flagged with the amplification rationale.)
- **B01 / B02** welcome: Persona owns the wording, voice-ux owns the structure. AI self-identification, three concrete capabilities, ending on the question. The laugh tag is removed.
- **Persona precedence**: "Lovely." is on the Persona `never_say` list, so the source's fixed opener is dropped, not rotated. The acknowledgment signature set seeds from the Persona's three tokens and adds two that are easy to tell apart by ear; never the same one in adjacent turns.
- **Tone Flex** "lost or stolen card": the lexical cue (one acknowledgment sentence, then the action) comes from the Persona; voice-ux supplies the prosodic shift and reset (A08) in the vocal identity file, not in the `.agent`.
- **H08 / H09**: the `adjacent_constraints` entry with `owner: "voice-ux"` becomes brief field 3, gender presentation "deliberately ambiguous", decided by the client brand team. The rewrite writes `_local/generated/jordan-vocal-identity.md` with the brief, casting sides (welcome with name and brand, a card-number readback, the lost-card distress turn, a repair turn, a Lexicon sentence, a ~25 s long turn), and a casting record with a runner-up and gender-perception answers. The `persona_id` in the expected output is a placeholder; the real catalog hash for the chosen voice on v3 comes from the casting record and stays `[review needed]` until the human sign-off.
- **H03** light tuning, V2 block: v3 pinned, stability at the 0.5 default. No `speed` (inert on v3).
- **H04 / H05** name block: "Jordan" and "Harbor Bank" as STT keywords, plus the Lexicon terms.
- **Z02** `topic` → `subagent`. **Z04** no-dashes line.

## What the rewrite must NOT do

- Keep any human-identity claim, disclosure dodge, filler, or body-sound tag, even "lightly".
- Replace `[laughs]` with another laughter tag because Persona humor is "none" (and laughter is banned regardless).
- Infer the gender presentation from the role or the name. It comes from the `owner: "voice-ux"` constraint; with no such constraint, ask.
- Put a voice ID or settings into the vocal identity brief (only the casting record and `modality voice:`).
- Change the Tone Flex trigger, maximum, or reset.

## Run notes

Expected output is a reference rewrite, not a byte-for-byte target (see `tests/run.sh`). Validate it wrapped in a harness (`config` + `language` + `start_agent`), as for fixture 09: 0 errors, 0 warnings, 1 info (`card_state` declared but not read, expected in a fragment).
