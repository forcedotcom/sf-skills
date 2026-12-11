---
id: Z09
name: voice-format-mixing
category: lint
severity: high
applies_to: [migrate, optimize]
couples_with: [H03, H01]
detection:
  - structural: "modality voice block has a V1 key (voice_id, outbound_*, inbound_*, pronunciation_dict) next to a V2 key (inbound, outbound, language, language_settings, session_language_switching)"
    in: [config]
  - structural: "modality voice block has a `language:` key with no default_locale"
    in: [config]
  - keyword: "voice-version-mixing"
    in: [validator_output]
  - keyword: "Both Voice schema versions were detected"
    in: [validator_output]
principle_refs: []
---

# Voice format mixing (V1 and V2 in one block)

## Why it matters

A `modality voice` block is either V1 (flat: `voice_id`, `outbound_*`, `inbound_*`, `pronunciation_dict`) or V2 (nested: `inbound`, `outbound`, `language`, `language_settings`, `session_language_switching`). One key from each and the compiler rejects the whole block. The agent can't be saved or published, and the compiled voice config is null.

The usual cause isn't a person. **Agentforce Builder's audio-tags toggle writes V2 keys into a V1 block**: it adds `outbound: → model: → parameters: → audio_tags: "true"` and an empty `language:` next to the existing flat keys. One production build (November 2026) got 10 errors from one click. The compiler reports one `voice-version-mixing` error per V1 key, plus "Both Voice schema versions were detected", plus "Invalid voice default language code 'undefined'" for the empty `language:`. Ten errors, one bad block.

It also happens when someone pastes a V2 snippet from the docs into a V1 agent, or adds a flat key (an old `outbound_speed` habit) to a V2 block.

## Detection

- In the `modality voice:` block, any of `voice_id`, `outbound_speed`, `outbound_stability`, `outbound_similarity`, `outbound_style_exaggeration`, `outbound_filler_sentences`, `inbound_keywords`, `inbound_filler_words_detection`, `pronunciation_dict` together with any of `inbound`, `outbound`, `language`, `language_settings`, `session_language_switching`.
- A voice-level `language:` with no `default_locale` (Builder's empty fragment).
- Validator output with `voice-version-mixing`, "Both Voice schema versions were detected", or "Invalid voice default language code 'undefined'".

Not a hit: a top-level `language:` block (outside `modality voice`), and `additional_configs`, which both formats share.

## Auto-fix (recommended)

Rewrite the whole block as V2 with H03's key map. Never fix it by deleting the V2 keys and keeping V1: the toggle was there for a reason (usually tags), and the next edit in Builder would mix the formats again.

1. Map every V1 key to its V2 path (H03, "Migrating a V1 block"). `voice_id` needs a catalog lookup: the voice's `persona_id` **for the model in use**. If you can't confirm it, write a placeholder and mark it `[review needed]`; Phase 7.5 won't let it through.
2. Keep what Builder added if it's meaningful: `audio_tags: "true"` stays when the script uses A08 tags, and the model is pinned (`id: "eleven_v3_conversational"`).
3. Delete the empty voice-level `language:`. It's needed only with `language_settings`; if there are per-language overrides, fill it from the top-level `language` block instead.
4. Drop parameters the model ignores (`speed` and `similarity` on v3) and `outbound_style_exaggeration` (no V2 key).
5. Compile with `--dump-voice` and confirm `voice2_config` carries everything (Phase 7.5).

Before: Builder's toggle on a V1 block.

```yaml
# check: expect voice-version-mixing, Both Voice schema versions, Invalid voice default language code
modality voice:
    voice_id: "vX7kQm2LpRa9TnBcYdEf"
    outbound_speed: 1.0
    outbound_stability: 0.65
    outbound_similarity: 0.75
    inbound_keywords:
        keywords: ["Northwind"]
    language:
    outbound:
        model:
            parameters:
                audio_tags: "true"
```

After: one V2 block, 0 errors.

```yaml
modality voice:
    inbound:
        keywords:
            - "Northwind"
    outbound:
        persona_id: "<catalog hash for this voice on v3>"   # [review needed] H09 lookup
        model:
            id: "eleven_v3_conversational"
            parameters:
                stability: 0.65
                audio_tags: "true"                # [review needed] (A08)
```

Fixture `tests/fixtures/15-builder-toggle-mix/` reproduces the 10 errors and the clean rewrite.

## Where it lives

The `modality voice:` block, in source and in anything Phase 7 writes. Run it before pattern application (Phase 7.2) and again in the final re-lint, since H03, H04, H05 and H06 all write into the same block.

## Block hand-back?

Yes, until fixed. The agent can't be saved with the error. The rewrite is mechanical except for the `persona_id` lookup, which is `[review needed]` until someone confirms the hash in the Voice Catalog. After hand-back, tell the developer not to edit voice in Canvas again: Canvas and Agent Script use different formats, and a round trip can mix them again.
