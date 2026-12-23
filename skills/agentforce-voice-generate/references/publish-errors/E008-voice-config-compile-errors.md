---
id: E008
name: voice-config-compile-errors
match:
  regex: "voice-version-mixing|Both Voice schema versions were detected|Invalid voice default language code|Invalid voice additional_locale|Invalid voice language_settings tag|voice-language-not-declared|voice-language-settings-not-declared|voice-language-missing-language-block|voice-adaptive-conflict|Empty 'modality voice' block|in modality voice|(Too small|Invalid value).* for voice|'type' must be one of|session_language_switching' must be one of|speak_up_\\w+' must be >=|max_wait_time_ms' must be >=|Missing required field '(phoneme|grapheme)'|identifier-confusable-boolean|Syntax error: unexpected `#"
  context: "offline validator, Builder save, sf agent validate or publish"
severity: blocking
auto_fix: true
narrows: false
---

# Voice config compile errors (`modality voice`)

## Symptom

The agent won't save in Builder, or the offline validator, `sf agent validate authoring-bundle` or publish reports one or more of the strings below. They all point at the `modality voice:` block. Several of them are one-per-key, so "10 errors" usually means one bad block, not ten problems.

The strings were checked against the open-source compiler (salesforce/agentscript, November 2026). Severity is the compiler's: **error** blocks save and publish, **warning** doesn't.

| Compiler string (code) | Severity | Cause | Fix |
|---|---|---|---|
| `Invalid modality voice configuration. Both Voice schema versions were detected, use only one at a time.` | error | V1 and V2 keys in one block. Most often Builder's audio-tags toggle on a V1 block | Rewrite the whole block as V2 (Z09, H03 key map) |
| `Cannot mix V1 and V2 voice properties. '<key>' is a V1 property but V2 properties are also present: …` (`voice-version-mixing`) | error, one per V1 key | Same as above | Same fix. All of them clear together |
| `Invalid voice default language code 'undefined'. Must be a supported language.` | error | A voice-level `language:` with no `default_locale`. Builder writes an empty one. Older compilers also say this for `all_additional_locales: True` | Delete it, or fill it from the top-level `language` block if there are `language_settings` |
| `Invalid voice default language code '<x>'` / `Invalid voice additional_locale '<x>'` | error | Unsupported locale code in the voice-level `language:` | Use a supported locale code (`en_US`, `fr_CA`, `ja`), the same as in the top-level `language` block |
| `Voice language '<x>' is not declared in the language block.` (`voice-language-not-declared`) | error | A voice locale isn't in the top-level `language` block | Add it to the top-level `default_locale` or `additional_locales`, or drop it from the voice block |
| `Voice language setting '<x>' is not a declared voice language.` (`voice-language-settings-not-declared`) | error | A `language_settings` key isn't in the voice-level `language:`. With no voice-level `language:`, newer compilers accept only the agent's default locale; older ones accept none | Declare it in the voice-level `language:` block (H03 writes it out in full) |
| `Invalid voice language_settings tag '<x>'. '<x>' isn't one of the agent's languages.` | error | A `language_settings` key that isn't in the top-level `language` block either (newer compilers; arrives with the row above) | Add the locale to the top-level block and the voice-level one, or drop the entry |
| `Voice languages are defined but no 'language' block exists.` (`voice-language-missing-language-block`) | warning | Voice-level `language:` without a top-level `language` block | Add the top-level block. Always write one (H01) |
| `Adaptive mode cannot be used over voice modality.` (`voice-adaptive-conflict`) | warning | `language: adaptive: True` on a voice agent. Voice ignores it | Remove `adaptive` and set `default_locale` |
| `Empty 'modality voice' block: it has no content and will have no effect.` (`empty-block`) | error | `modality voice:` with nothing under it | Write the canonical block (H03), or remove it |
| ``Unknown field `<key>` in modality voice <section>`` (`unknown-field`) | error | A key that doesn't exist, often a V1 name in a V2 block (`outbound_speed` under `outbound:`) or a typo. Or a key newer than the compiler: `endpointing_config: → min_wait_time_ms` (upstream November 12, 2026) is unknown to older builds | Use the V2 path from H03's key map. For a newer key, remove it, or confirm the org's compiler accepts it |
| `'type' must be one of: "IPA", "CMU". Got "ipa"` (`constraint-enum`) | error | Lowercase phoneme type | Uppercase `"IPA"` or `"CMU"` (H04) |
| `Missing required field 'phoneme'` / `'grapheme'` (`missing-required-field`) | error | A pronunciation entry without one of them. The whole voice config compiles empty | Complete the entry, or remove it |
| `'speak_up_first_wait_time_ms' must be >= 10000, got <n>` / `'max_wait_time_ms' must be >= 500, got <n>` (`constraint-minimum`) | error | Timing below the compiler floor | Use the H06 ranges |
| `'session_language_switching' must be one of: "Monolingual", "Multilingual"` (`constraint-enum`) | error | Any other value | Use one of the two, or omit it (H03) |
| `'false' is not a valid value in AgentScript. Did you mean 'False' (capitalized)?` (`identifier-confusable-boolean`) | error | Lowercase boolean, e.g. Kotoba's `kana: false` | Capitalize: `True` / `False` |
| ``Syntax error: unexpected `# …` `` (`syntax-error`), often followed by unexpected `phoneme:` / `type:` lines and "No start_agent block found" | error | A trailing comment on the first line of a mapping list item (`- grapheme: "X"   # note`, `- waiting: [...]   # note`). The parser loses the item and the errors cascade | Move the comment to its own line above the item, or onto a later key (H03) |

Enum and range errors arrive in pairs: the specific one above, plus a generic `schema-validation` twin (`Invalid value "ipa" for voice`, `Too small: expected number to be >=10000 for voice`). Fix the specific one and the twin goes with it.

## Silent failures (no error, still wrong)

A clean compile doesn't prove the voice config arrived. These compile with no diagnostic and lose settings:

- **A pronunciation entry without `type`.** Dropped from the compiled dictionary. Count the entries in `--dump-voice`.
- **A 20-character ElevenLabs ID in `persona_id`.** It's not a catalog hash, so the voice won't resolve the way you expect. Look up the `persona_id` for the chosen model (H03, H09).
- **A `persona_id` from another model's catalog.** The same voice has a different hash per model.
- **A model parameter the model ignores** (`speed` or `similarity` on v3, anything on Kotoba). Agent Script passes parameters through without checking names or ranges.

Catch these in Phase 7.5 with `node scripts/validate-agent.mjs --dump-voice <file>`.

## Root cause

V1 (flat) and V2 (nested) are two schemas for the same block. The compiler takes one or the other and rejects a mix. Builder and Agent Script also store voice in different shapes, so editing voice in Canvas after setting it in Agent Script (or the reverse) can leave a mix behind. The language errors come from V2's two-level locale model: voice locales must be a subset of the agent's text locales, and per-language overrides must be declared voice locales. The upstream compiler relaxed this on November 12, 2026 (a default-locale fallback and `all_additional_locales: True`, see H03). An org can lag the open-source build, so the skill still writes the explicit form, which compiles on both.

## Canonical fix

1. Apply Z09: rewrite the block as one V2 block using H03's key map. Keep `audio_tags: "true"` if the script uses A08 tags, and pin the model.
2. Fix any locale declarations so the three levels agree: top-level `language`, voice-level `language:` (only with `language_settings`), and `language_settings` keys.
3. Re-run the offline validator with `--dump-voice`. Expect 0 errors and a `voice2_config` that carries `voice_id`, `model.id`, the parameters, every pronunciation and keyword, and a `languages[]` entry per declared voice locale.
4. Re-save or re-publish. Don't open the voice settings in Canvas afterward.

`auto_fix: true` covers the mechanical rewrite. The `persona_id` lookup isn't mechanical: if the catalog hash for the chosen model isn't confirmed, the fix writes a placeholder marked `[review needed]` and stops before publish.

## Manual fallback

- **The error persists after the rewrite:** search the whole `modality voice:` block for any remaining V1 key, including nested leftovers (`inbound_keywords` under `inbound:`), and for a second `modality voice:` block (Z03 duplicate keys).
- **Builder keeps re-adding the fragment:** stop editing voice in Canvas for this agent. Make voice changes in Agent Script only.
- **The org compiler disagrees with the offline validator:** the offline build may be stale. Rebuild it at upstream HEAD (`references/offline-validator-setup.md`) and re-run before changing the script further.
