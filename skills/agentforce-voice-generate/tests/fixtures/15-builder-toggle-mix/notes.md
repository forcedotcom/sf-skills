# Fixture 15: Builder audio-tags toggle on a V1 block (format mixing)

## Patterns exercised

- **Z09**: voice-format-mixing (the primary pattern: V1 and V2 keys in one `modality voice` block, so the agent can't be saved)
- **E008**: voice-config compile errors (the self-heal loop matches the compiler strings and routes to the Z09 rewrite)
- **H03**: voice-settings (the V1 → V2 key map, the `persona_id` lookup, and dropping parameters v3 ignores)
- **A08**: tone tags (`audio_tags: "true"` stays because the script uses tags)
- **H04 / H05**: pronunciations and keywords carry over intact

## The input

A V1 (flat) agent that someone opened in Agentforce Builder and switched audio tags on. Builder added `outbound: → model: → parameters: → audio_tags: "true"` and an empty `language:` next to the eight flat keys. The offline validator reports 10 voice errors for one block:

- 8 × `voice-version-mixing` (one per V1 key: `voice_id`, `outbound_speed`, `outbound_stability`, `outbound_similarity`, `outbound_filler_sentences`, `inbound_filler_words_detection`, `inbound_keywords`, `pronunciation_dict`)
- 1 × "Invalid modality voice configuration. Both Voice schema versions were detected, use only one at a time."
- 1 × "Invalid voice default language code 'undefined'. Must be a supported language." (the empty `language:`)

The compiled voice config is empty. (The excerpt also reports "No start_agent block found" and `config-missing-default-agent-user`; those are fixture noise, not part of the case.)

## What the rewrite must do

1. Rewrite the whole block as one V2 block (Z09). Every V1 key moves to its H03 path; none stays.
2. `voice_id` → `outbound.persona_id`, with the placeholder and `[review needed]`: the fixture's ID is a 20-character ElevenLabs ID, not a catalog hash, and the hash for this voice on v3 has to come from the Voice Catalog (H09).
3. Pin the model (`id: "eleven_v3_conversational"`) and keep `audio_tags: "true"`, marked `[review needed]`: the script's DELIVERY block uses tags.
4. Keep `stability: 0.6`. Drop `outbound_speed` and `outbound_similarity` (v3 ignores them).
5. Carry the filler sentences, both keywords, the pronunciation (with `type: "IPA"`) and `filler_words_detection` across, with the polarity flag from H05.
6. Delete the empty voice-level `language:` (there are no `language_settings`). Keep the top-level `language` block.
7. Compile with `--dump-voice`: 0 voice errors, and `voice2_config` carries `voice_id`, `model.id`, both params, 1 pronunciation, 2 keywords and the filler sentences.

## What the rewrite must NOT do

- Fix it by deleting the V2 keys and keeping V1. The next Builder edit mixes them again, and the tags lose their switch.
- Copy the ElevenLabs ID into `persona_id`.
- Keep `speed` or `similarity` under `parameters` "to be safe".
- Fill the empty `language:` with `default_locale: "en_US"` when nothing needs it. It's harmless, but it's one more place locales can drift apart.
- Change the persona prose or the messages. This fixture is about the config block only.

## Run notes

Checked against salesforce/agentscript 25018f7 and 747cb31 via `bash tests/run.sh --check`: the input must produce the three diagnostics in its `# check: expect` marker, and the expected output must add no diagnostic the input didn't have. The field case behind it (November 2026) was the same shape: one toggle, ten errors, fixed by a V2 rewrite.
