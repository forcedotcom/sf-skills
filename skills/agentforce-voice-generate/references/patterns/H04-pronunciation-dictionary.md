---
id: H04
name: pronunciation-dictionary
category: configuration
severity: medium
applies_to: [migrate, optimize, design]
couples_with: [H03, H05]
detection:
  - structural: "agent uses brand / product / jargon terms recurringly"
    in: [welcome, instructions, response_templates]
  - structural: "outbound.pronunciations entry without `type`, or with a lowercase type"
    in: [config]
principle_refs: [P5]
---

# Pronunciation dictionary

## Why it matters

TTS engines mispronounce brand names, product names, medical specialties, and domain jargon at predictable rates. Place names whose spelling doesn't match their sound are classic traps: "Gloucester" is two syllables ("GLOSS-ter"), "Keighley" is "KEETH-lee", and a spelling-driven reading gets both wrong. "Orthopaedics" mispronounces in en-US engines defaulting to en-GB content. Town names pronounce inconsistently ("Newcastle" stress varies).

The fix is an **in-script** `modality voice` key: `outbound.pronunciations`, a list of grapheme→phoneme entries the speaking model consults before synthesis. Each entry pairs a `grapheme` (the written term) with a `phoneme` (its pronunciation) and a `type` (`"IPA"` or `"CMU"`). It lives in the `.agent` file alongside the other voice settings. The skill writes it directly, and also emits a human-readable starter list as a side artifact (`pronunciation-dictionary.md`) for review before the entries go into the script.

**All three fields, every time.** An entry without `type` is silently dropped from the compiled dictionary. An entry without `grapheme` or `phoneme` is a compile error, and it empties the whole voice config. The type is uppercase: `"ipa"` is an error (E008).

**Model dependency.** Per the docs, custom pronunciation works on **v3 Conversational** (the default) and **Flash v2**, with IPA. **Flash v2.5 doesn't support it at all**, and Kotoba's support isn't documented. The compiler accepts CMU (ARPAbet), but the docs don't confirm it for either model `[review needed]`, so write IPA, and use CMU only when a by-ear check shows it working. On Flash v2.5, the fix for a mispronounced term is a model change (Flash v2 for English, H03) or a respelling, not more entries. Confirm every entry by ear in **Voice Preview or on a live call**, on the model the agent will actually run. CLI preview is text only.

**A term has to be heard, then said right.** The reasoning model reads the transcript, so a pronunciation fix does nothing for a term the recognizer mangles on the way in. Brand, product and drug names usually need both: `inbound.keywords` (H05) so they're heard, and `outbound.pronunciations` so they're said right.

**The agent's own name and the brand are always on the list.** Take them from the Persona (and the H08 name block). The name is the first thing the caller hears, so a wrong stress or vowel there costs more than anywhere else. Add both to `outbound.pronunciations` and test them in the casting sides (H09). If the model still says the name wrong after the entry, spell it phonetically in the spoken copy only (e.g. "Ny-AH-mh" for "Niamh" in the welcome), never in fields that are displayed or logged. Add both to `inbound.keywords` too (H05), so the recognizer hears the caller say them.

## Detection

Source uses recurring proper nouns or domain terms:
- Brand names (the client brand, partner or insurer brands)
- Location names ("Gloucester", "Greenwich", "Keighley")
- Medical specialties ("Orthopaedics", "Otolaryngology", "Cardio-Thoracic")
- Insurer names
- Foreign-origin terms or names

The skill scans user-visible content + topic instructions and proposes candidates.

## Chat example (before)

(Not applicable — chat displays text correctly without phonetic guidance.)

## Voice example (after) — recommended

**Write the entries in-script** under `modality voice: → outbound:` (this is what the validator checks and what real voice agents use):

```yaml
modality voice:
    inbound:
        keywords:
            - "Keighley"
            - "Zelvia"
    outbound:
        persona_id: "<catalog hash for the cast voice on this model>"   # H03, H09
        pronunciations:
            - grapheme: "Gloucester"
              phoneme: "ˈɡlɒstə"
              type: "IPA"
            - grapheme: "Orthopaedics"
              phoneme: "ɔːθəˈpiːdɪks"
              type: "IPA"
            - grapheme: "Zelvia"
              phoneme: "ˈzɛlviə"
              type: "IPA"
```

A word that's said differently in one of the agent's languages goes in that language's `language_settings` entry instead (H03, "Per-language settings"). Keep everything else at the agent level.

**Stage candidates as a side artifact first** (couples with `assets/pronunciation-dictionary.md`). The skill scans the agent's terms and proposes a starter list for human review before the entries land in `outbound.pronunciations`:

```markdown
# Pronunciation Dictionary — starter list (verify by ear in Voice Preview)

| Term | IPA | Notes |
|---|---|---|
| Gloucester | ˈɡlɒstə | Two syllables; the spelling suggests three. |
| Greenwich | ˈɡrɛnɪtʃ | "GREN-itch"; not "green-witch". |
| Keighley | ˈkiːθli | "KEETH-lee"; the -gh- is a "th". |
| Orthopaedics | ɔːθəˈpiːdɪks | Stress on "pae". |
| Cardio-Thoracic | ˌkɑːdɪoʊθəˈræsɪk | Hyphenated; some engines split as two words. |
| Newcastle (upon Tyne) | ˈnjuːkɑːsl | Stress on "New", not "cas". |
| Zelvia | ˈzɛlviə | Insurer brand (fictional); stress on the first syllable. |

⚠️ All entries unverified: transcribe into `modality voice: → outbound.pronunciations` (or the org's Voice Settings dictionary if you use that instead), then listen in Voice Preview on the model the agent runs. Adjust the phoneme if pronunciation is still wrong. Flash v2.5 ignores the dictionary (see H03).
```

## Voice example — alternatives

**SSML `<phoneme>` overrides** inline in instructions: works without `outbound.pronunciations`, but the LLM has to emit the tag consistently:

```text
| When mentioning the Gloucester clinic, use:
| "the <phoneme alphabet='ipa' ph='ˈɡlɒstə'>Gloucester</phoneme> clinic"
```

Brittle: the LLM occasionally drops the phoneme tag. The in-script dictionary is more reliable.

**Org-level Voice Settings dictionary** — if your platform exposes a pronunciation dictionary in Agentforce Builder → Voice Settings, entries there apply org-wide across agents. Use it for terms shared by many agents; use the in-script `outbound.pronunciations` for agent-specific vocabulary that should travel with the script.

**Skip if all terms have standard pronunciations.** If the agent's vocabulary is everyday English with no brand names or jargon, no dictionary needed.

## Anti-patterns

- **Setting IPA without testing.** The engine's interpretation of IPA varies. Always verify by ear in Voice Preview, not by reading the IPA back.
- **Leaving out `type`, or writing it lowercase.** No `type` drops the entry silently; `"ipa"` is a compile error. Write `type: "IPA"`.
- **Fixing pronunciation for a term the recognizer can't hear.** If callers say the term and the transcript mangles it, add it to `inbound.keywords` (H05) first.
- **Adding every English word.** The dictionary is for non-default pronunciations only. Adding everything bloats config and slows TTS.
- **Leaving the starter list un-transcribed.** The skill outputs `pronunciation-dictionary.md` as a *candidate* list; the entries only take effect once they're written into `modality voice: → outbound.pronunciations` (or, if used, the org's Voice Settings dictionary). Add to the V1 review checklist.
- **Writing CMU because the source did.** CMU isn't confirmed in the docs for v3 or Flash v2 `[review needed]`. Convert to IPA, or keep CMU only after a by-ear check.

## Where it lives

- **In-script:** `modality voice: → outbound.pronunciations` (voice channel config, encoding-model surface #3), a list of `{grapheme, phoneme, type: "IPA"|"CMU"}` entries. Per-language overrides go in `language_settings.<locale>.outbound.pronunciations` (H03). It compiles to `voice2_config.outbound.pronunciation_dict.pronunciations`; Phase 7.5's `--dump-voice` check counts the entries.
- **Legacy V1:** `modality voice: → pronunciation_dict`. Read it as the same list; migrate it with the rest of the block when you touch it (H03).
- **Side artifact (staging):** `pronunciation-dictionary.md` (generated by Phase 5/7): the human-review candidate list before entries land in the script.
- **Org-level (alternative):** a platform Voice Settings dictionary, if your org uses one, for terms shared across many agents.

## Mis-applications (optimize mode)

- **Pattern: dictionary exists but only covers brand names, not specialties.** Add the specialty list (these mispronounce often).
- **Pattern: dictionary entries are hard-coded for one TTS engine and the org switched engines.** IPA is portable but verify; CMU/ARPAbet may not be.
- **Pattern: dictionary loaded once and never updated as new terms enter the agent.** Add to a periodic review process.
- **Pattern: pronunciations set but the agent runs on Flash v2.5.** Flash v2.5 ignores the dictionary. If the terms genuinely mispronounce, the fix is model selection (Flash v2 for English, H03) or a respelling in the spoken copy, not more entries.
- **Pattern: entries written but fewer compiled.** An entry without `type` drops silently. Compare the count in `--dump-voice` (Phase 7.5) with the count in the script.
