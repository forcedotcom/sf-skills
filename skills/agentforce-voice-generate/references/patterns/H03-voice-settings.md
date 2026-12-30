---
id: H03
name: voice-settings
category: configuration
severity: high
applies_to: [migrate, optimize, design]
couples_with: [H01, H04, H05, H06, A08, H08, H09, Z09]
detection:
  - structural: "modality voice block has no outbound.persona_id, or a placeholder"
    in: [config]
  - structural: "modality voice block uses V1 (flat) keys: voice_id, outbound_*, inbound_*, pronunciation_dict"
    in: [config]
  - structural: "outbound.model.parameters sets a parameter the selected model ignores"
    in: [config]
principle_refs: [P5]
---

# Voice settings and light tuning

## Why it matters

The voice the agent uses realizes the Persona audibly. This skill owns the whole chain: the Vocal Identity brief (H08), casting and audition (H09), and the **light tuning** in this pattern, plus the emitted `persona_id`. Work from the completed Persona contract when one exists. The Voice Catalog for the chosen model constrains which IDs are valid, and a human listening sign-off approves the result. Do not pick the first available voice or silently alter Persona register to fit it. If the source has no coherent character contract, run `persona` before casting. Defaults are rarely right; settings should match the brief and the audience constraints captured in Phase 3.

**Light tuning is deliberately small.** Casting does the heavy lifting: a well-cast voice needs little adjustment, and a miscast voice can't be tuned into the right one. In scope:
- the speaking model (below)
- the stability band
- `speed` and the `similarity` floor (≥0.75), on Flash models only
- resting and shift tags, on v3 (A08)
- pauses through punctuation: a comma buys a beat, a full stop resets pitch (not `<break>` tags, which are unreliable)

Out of scope: style exaggeration (it has no V2 key), heavy SSML, and per-utterance parameter tricks. **Method:** change one parameter at a time, re-audition the *same* casting sides (H09), and log each step in the vocal identity file. If two parameters move at once, you can't tell which one you heard.

**The model decides which knobs work.** Every voice runs on a speaking (TTS) model, and the model decides which delivery parameters do anything. Each language has a default model: **ElevenLabs v3 Conversational** for most languages, Kotoba for Japanese. You pick a different one with `outbound.model.id`, in Agent Script only (Canvas has no model selector). **v3 ignores `speed` and `similarity`; it honors `stability` only, and its default is 0.5.** Speed and similarity bite only on a Flash model. Agent Script passes `model.parameters` through without checking names or ranges, so a clean compile doesn't prove a parameter took effect.

**The skill emits the V2 (nested) format.** V2 is what the SF docs teach, what the compiler maps to `voice2_config`, and the only format that can pick a model. The older flat format (V1) still compiles and existing agents keep running, but its deprecation is announced (date not set), and Builder's audio-tags toggle writes V2 keys into a V1 block, which blocks save (Z09). **Rule: migrate when touched.** Any change to voice settings rewrites the whole block as V2 (see "Migrating a V1 block"). A V1 block the engagement doesn't touch stays as it is, with a `[consider]` note to migrate.

**V1 and V2 coexist.** Sibling public skills (`agentforce-generate`, `service-agentforce-channel-configure`) emit the flat V1 block today, so an agent can arrive here in either format. This skill:
- reads both formats, and reports what a V1 block sets without changing it;
- writes V2 whenever it touches a block, and rewrites the whole block when it does;
- never mixes the two formats in one block (Z09). A V1 key next to a V2 key blocks save.

A V1 block in a handed-over agent isn't a defect. Leave it unless the work changes voice settings.

## The canonical block

Every V2 block the skill writes has this shape. Keep only the parts the design needs; every written value is `[review needed]` until someone has listened on the real channel.

```yaml
language:
    default_locale: "en_US"                       # always present; every voice locale must be declared here

modality voice:
    inbound:
        filler_words_detection: False             # default; True keeps fillers in the transcript (H05)
        keywords:
            - "<STT-hostile term — H05>"
    outbound:
        persona_id: "<catalog hash for this voice ON this model — H09>"   # not the ElevenLabs voice_id
        model:
            id: "eleven_v3_conversational"        # pin it when A08 tags are used
            parameters:
                stability: 0.5                    # omit a parameter to keep the persona's tuned default
                audio_tags: "true"                # only with A08 tags; [review needed]
        filler_sentences:
            - waiting: ["<persona line>", "<persona line>", "<persona line>"]
        pronunciations:
            - grapheme: "<term>"
              phoneme: "<IPA>"
              type: "IPA"                         # required: an entry without type is silently dropped
    additional_configs:                           # shared by V1 and V2; stays a direct child
        beepboop_config:
            max_wait_time_ms: 500
        speak_up_config:
            speak_up_first_wait_time_ms: 10000
            speak_up_follow_up_wait_time_ms: 10000
            speak_up_message: "<phrasebook pursuit token>"
```

Where each part comes from: `persona_id` from the casting record (H09), `parameters` from this pattern, `audio_tags` from A08, `keywords` and `filler_words_detection` from H05, `pronunciations` from H04, `filler_sentences` from G01's persona lines, `additional_configs` from H06.

**`persona_id` is a voice, not a Persona.** Despite the name, the platform's `persona_id` is the hash ID of a *voice* in the Voice Catalog. It has nothing to do with the `agentforce-persona-generate` skill's character contract or `persona.md`. It is also **per model**: the same voice has a different ID on each model (Olivia, en_US, is `dd0c9186f164` on v3 and `80d9e72b42ba` on Flash v2). Copy it from the catalog page for the model you selected. A 20-character ElevenLabs voice ID (the kind in V1 blocks and casting shortlists) is never a `persona_id`.

| Parameter | V2 path | Range | Honored by | Starting point | When to deviate |
|---|---|---|---|---|---|
| `persona_id` | `outbound.persona_id` | catalog hash for the model | all models | from the casting record (H09) | Recast via H08/H09, not by tuning |
| `stability` | `outbound.model.parameters.stability` | 0–1 | v3, Flash v2, Flash v2.5 | **v3: 0.5** (the model default) · **Flash: 0.8** (docs guide) | **v3:** stay near 0.5 so tags can move the delivery; raise toward 0.6–0.7 for a measured or formal persona; above ~0.8 tags barely register. **Flash:** lower (0.55–0.70) for expressive; higher (0.85–0.95) for clinical or measured |
| `speed` | `outbound.model.parameters.speed` | 0.7–1.2 (model) | Flash v2 / v2.5 only; **inert on v3** | 1.0, or omit | Faster (1.0–1.1) for terse personas; slower (0.80–0.93) for warm or older audiences. Above ~1.1 is hard to follow on a phone line |
| `similarity` | `outbound.model.parameters.similarity` | 0–1 | Flash v2 / v2.5 only; **inert on v3** | 0.75 (catalog), or omit | Keep ≥0.75; below that the voice drifts |
| `audio_tags` | `outbound.model.parameters.audio_tags` | `"true"` | v3 only | only when A08 tags are scripted | `[review needed]`: the docs don't describe it; Builder writes it when its audio-tags toggle is on |
| (style exaggeration) | — | — | — | — | No V2 key. Drop it when you migrate, then re-listen |

Kotoba takes no parameters: select the model and a persona, with no `parameters` block.

**No single setting is "right."** These values are starting points, not targets. Each voice ships with its own tuned defaults, so omitting a parameter keeps that voice's default, and that is often the best choice. Tune by ear against the persona and audience. The guardrails (the ~1.1 speed ceiling, the ≥0.75 similarity floor, monotone at stability 1.0) mark the edges of the usable space, not the destination.

## Choosing a speaking model

**Default heuristic:** stay on the language default (v3 Conversational for most languages) unless you have a specific reason to switch. Reach for a **Flash** model when you need steadier UK / Australian / other non-US English accents (Flash v2), regional non-English accents like Argentinian Spanish or French Canadian (Flash v2.5), lower latency, or working `speed` / `similarity` control. Confirm the result in **Voice Preview or on a live call**, never by a static sample: the CLI preview is text only.

| Model | Model ID | Strengths | Delivery parameters | Custom pronunciation | Audio tags (A08) |
|---|---|---|---|---|---|
| **v3 Conversational** (default) | `eleven_v3_conversational` | Most natural and expressive; reads entities (numbers, emails, IDs) correctly out of the box. Less reliable on UK / AU accents | `stability` only (default 0.5) | IPA supported; CMU not confirmed | Yes |
| **Flash v2** | `eleven_flash_v2` | English only. Best English quality of the Flash pair; steadier UK / AU accents than v3; lower latency | `speed`, `stability`, `similarity` | IPA supported; CMU not confirmed | No: a stray tag may be read aloud |
| **Flash v2.5** | `eleven_flash_v2_5` | Non-English. Best secondary accents (Argentinian Spanish, French Canadian, European Portuguese); lower latency | `speed`, `stability`, `similarity` | **Not supported** | No |
| **Kotoba TTS** | `kotoba` | Japanese (`ja`) only; already the default there | none (omit `parameters`) | Not documented | No |

**Watch the ID:** the default's model ID is `eleven_v3_conversational`, not `eleven_v3`. ElevenLabs ships both, but `eleven_v3` is its non-realtime batch model, while Agentforce voice runs the realtime conversational variant.

**Pin `model.id` when the script depends on the model.** An omitted `model` runs on the language default, which can change. If the script uses A08 tags, write `id: "eleven_v3_conversational"` explicitly, so a future default change can't turn the tags into spoken words.

**Shipped models only.** Design around the models the docs and your org's Voice Catalog list today. Don't design around an announced model or name one to a customer before it's in the catalog. When a new one lands, re-check tag support and pronunciation before moving a tagged agent onto it `[review needed]`.

Like `persona_id` itself, model choice must be constrained by the Persona and audience, then designed in this skill and approved through the human listening sign-off (H09).

**Tone tags are a v3-only expressivity layer (see A08).** Tags like `[warmly]` or `[reassuring]`, written into instructions as delivery directions, work *only* on v3 Conversational, and only when the voice has emotional range and stability sits low enough to modulate (roughly 0.5–0.7; at 0.85+ the voice is too steady to shift). This is the mirror image of `speed`/`similarity`: those are Flash-only and inert on v3, whereas tone tags are **v3-only and inert on Flash**. Worse, a Flash voice may *read a stray tag aloud*. So the expressivity path forks by model: **v3 → tone tags (A08), with `audio_tags: "true"` `[review needed]`; Flash or anything else → contractions, cadence, punctuation and voice settings (A09).** If you've selected a Flash model for accent or latency reasons, don't script tone tags expecting delivery changes.

## Choosing a listening model

The listening (STT) model is a separate choice from the speaking model, set in `inbound.model.id`. Changing one doesn't change the other. **Default: omit `inbound.model`** and the locale default applies (Nova-3 for most locales). Set it only when one of these fits:

| Listening model | Model ID | Pick it when | Status |
|---|---|---|---|
| Deepgram Nova-3 | `nova-3` | General recognition; the default for new builds, including multilingual ones. Works with `keywords` | Available |
| Kotoba STT | `EinsteinKotobaSTT` (docs) | Japanese agents. Takes `kana: True` (katakana) or `False` (kanji) under `inbound.model.parameters`; capitalize the boolean | Per the docs |
| Nova-2 Phone Call | `nova-2-phonecall` | Only on existing legacy agents already running it. Don't start new builds on it | Legacy |

Any other listening-model ID is `[review needed]` until the docs list it (PF-stt-select).

**A term has to be heard, then said right.** The reasoning model reads the transcript, not the audio, so a recognition error can't be fixed on the speaking side. A drug or brand name needs `inbound.keywords` (H05) to be heard and `outbound.pronunciations` (H04) to be said right.

**Spelled IDs in other languages:** some listening models write the letter O as the digit 0. When a non-English agent collects codes, have it read the ID back and confirm any character that could be O or 0 (D06, D07). Don't tell it to replace every 0, since real zeros are valid.

## Per-language settings

`inbound` and `outbound` apply to every language. To change voice settings for one language, declare the languages in a voice-level `language:` block and override them in `language_settings`:

```yaml
language:
    default_locale: "en_US"
    additional_locales: "fr"

modality voice:
    language:                                     # voice languages: only locales from the top-level block
        default_locale: "en_US"
        additional_locales: "fr"
    outbound:                                     # every language
        persona_id: "<English voice, catalog hash for this model>"
        # Flash v2 only to show a per-language model override; the default stays
        # eleven_v3_conversational (it's the model A08 tags need).
        model:
            id: "eleven_flash_v2"
    language_settings:
        fr:                                       # French only; inherits everything else
            outbound:
                persona_id: "<French voice, catalog hash for Flash v2.5>"
                model:
                    id: "eleven_flash_v2_5"
```

The rules:
- **The voice-level `language:` is needed only with `language_settings`.** Leave it out otherwise. An empty `language:` (Builder writes one) fails with "Invalid voice default language code 'undefined'" (E008).
- **Write the voice-level `language:` out in full, even where a newer compiler wouldn't need it.** The upstream compiler (November 12, 2026) added two shortcuts. With no voice-level `language:`, the voice languages fall back to the agent's `default_locale` (the default only, not `additional_locales`), so a `language_settings` entry for the default locale compiles on its own. And `language: all_additional_locales: True` voices every agent locale. Earlier compilers reject both, and an org can be a release behind the open-source build. The explicit form compiles on either. Use the shortcuts only once the target org's compiler is confirmed to accept them `[review needed]`.
- **Every voice locale must also be in the top-level `language` block**, and every `language_settings` key must be in the voice-level one. Use the same locale codes in all three places (`en_US`, `fr_CA`, `ja`).
- **Undeclared locales fail the compile.** A `language_settings` key missing from the voice-level `language:` is `voice-language-settings-not-declared`; a voice locale missing from the top-level block is `voice-language-not-declared` (E008). `--dump-voice` (Phase 7.5) shows what reached `voice2_config.languages`.
- **Per-language settings don't pick the caller's language.** They configure each language; which one a caller hears is decided elsewhere. The compiler also accepts `session_language_switching: "Monolingual" | "Multilingual"` (one language per session, or any configured language on any turn). It isn't in the docs yet, so omit it unless the engagement has confirmed runtime support `[review needed]`.
- **Japanese with an English text default:** Japanese replies can be cut off on the phone channel. Test that combination on a real call.

Add `pronunciations` to a `language_settings` entry only when a word is said differently in that language (H04). Use the agent-level dictionary by default.

## Migrating a V1 block (when touched)

When the engagement changes anything in a V1 voice block (a recast, a tuning step, a pronunciation, a keyword, or Builder's audio-tags toggle), rewrite the **whole** block as V2. There's no automatic conversion, and the two formats can't be mixed (Z09).

| V1 key | V2 path | Notes |
|---|---|---|
| `voice_id` | `outbound.persona_id` | Look up the voice's catalog hash **for the chosen model**. A V1 `voice_id` is usually a 20-character ElevenLabs ID, which isn't a `persona_id` |
| `outbound_speed` | `outbound.model.parameters.speed` | Drop it on v3 (ignored) |
| `outbound_stability` | `outbound.model.parameters.stability` | |
| `outbound_similarity` | `outbound.model.parameters.similarity` | Drop it on v3 (ignored) |
| `outbound_style_exaggeration` | — | No V2 key. Remove it and re-listen |
| `inbound_filler_words_detection` | `inbound.filler_words_detection` | |
| `inbound_keywords: → keywords:` | `inbound.keywords` | Drop the extra `keywords` wrapper; the value is a list of strings |
| `outbound_filler_sentences` | `outbound.filler_sentences` | |
| `pronunciation_dict` | `outbound.pronunciations` | Every entry needs `grapheme`, `phoneme` and `type` |
| `additional_configs` | `additional_configs` | Shared by both formats; stays a direct child of `modality voice` |

Steps:
1. **Find the `persona_id`.** Open the Voice Catalog page for the chosen model and copy the voice's hash. If you can't confirm it, write the placeholder, mark it `[review needed]`, and stop before publish (Phase 7.5).
2. **Map the rest** with the table. Drop parameters the model ignores.
3. **Delete every V1 key.** Keep `additional_configs`.
4. **Compile and dump** (Phase 7): `node scripts/validate-agent.mjs --dump-voice <file>`. The compiled `voice2_config` must carry `voice_id` (from `persona_id`), `model.id`, the parameters, every pronunciation and keyword, and, when you declare voice languages, one `languages[]` entry per locale, with any `language_settings` overrides inside it. (Newer compilers add an entry for the agent's default locale even when you don't declare one.)
5. **Listen** in Voice Preview or on a live call. Re-run the casting sides if the voice or model changed.

Before (V1, untouched since the agent was built):

```yaml
# check: v1-legacy
modality voice:
    voice_id: "vX7kQm2LpRa9TnBcYdEf"
    outbound_speed: 0.95
    outbound_stability: 0.6
    outbound_similarity: 0.85
    inbound_keywords:
        keywords:
            - "Northwind"
    pronunciation_dict:
        - grapheme: "Northwind"
          phoneme: "ˈnɔːrθwɪnd"
          type: "IPA"
    additional_configs:
        beepboop_config:
            max_wait_time_ms: 500
```

After (V2, on the v3 default; speed and similarity dropped because v3 ignores them):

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
                stability: 0.6
        pronunciations:
            - grapheme: "Northwind"
              phoneme: "ˈnɔːrθwɪnd"
              type: "IPA"
    additional_configs:
        beepboop_config:
            max_wait_time_ms: 500
```

**Don't round-trip through Canvas.** Once voice is set in Agent Script, change it there. Canvas and Agent Script use different formats, and editing voice in Canvas afterward can leave the block inconsistent.

## Detection

Source `modality voice:` block (added by H01) has:
- no `outbound.persona_id`, or a placeholder (`"REPLACE_ME"`, `"<…>"`)
- any V1 (flat) key: `voice_id`, `outbound_*`, `inbound_*`, `pronunciation_dict`. Migrate when touched; otherwise add a `[consider]` note
- V1 and V2 keys together: that's Z09, and it blocks save
- a parameter the selected model ignores (`speed` or `similarity` on v3; any parameter on Kotoba)
- a 20-character ElevenLabs ID in `persona_id`, or a `persona_id` copied from another model's catalog
- settings copied from another org or agent without a catalog check

## Chat example (before)

(Not applicable — chat agents have no voice settings.)

## Voice example (after) — recommended

Map from the Persona, not from a stock register. The dimension → delivery table in P5 says which Persona values move which setting. The three examples below are illustrations for three common Persona shapes on the v3 default; they aren't defaults to copy.

**Example — warm, measured healthcare persona (illustrative; the register comes from that engagement's Persona):**

```yaml
modality voice:
    outbound:
        persona_id: "<catalog hash from the casting record>"   # H09
        model:
            id: "eleven_v3_conversational"
            parameters:
                stability: 0.55                   # just above the 0.5 default; tags still move
```

**Example — encouraging / wellness-coach persona:**

```yaml
modality voice:
    outbound:
        persona_id: "<catalog hash from the casting record>"
        model:
            id: "eleven_v3_conversational"
            parameters:
                stability: 0.5                    # v3 default: full room for [encouraging] / [warm]
                audio_tags: "true"                # the script uses A08 tags; [review needed]
```

**Example — formal / financial-services persona:**

```yaml
modality voice:
    outbound:
        persona_id: "<catalog hash from the casting record>"
        model:
            id: "eleven_v3_conversational"
            parameters:
                stability: 0.7                    # steadier; an occasional [reassuring] still lands
```

On Flash v2 the same three would start nearer 0.8 / 0.65 / 0.9 stability, because Flash is steadier by design and has no tags to protect.

## Voice example — alternatives

**Flash v2 for a UK or Australian English persona, or for fine delivery control:**

```yaml
modality voice:
    outbound:
        persona_id: "<catalog hash for this voice on Flash v2>"
        model:
            id: "eleven_flash_v2"
            parameters:
                speed: 1.0
                stability: 0.8
                similarity: 0.75
```

No tone tags on this model (A09 carries the expressivity instead). Pronunciations still work (IPA).

**Two-voice opening (couples with B01):** if implementing T-opening's two-voice structure, set the **agent layer** voice here. The **system layer** voice lives in carrier config (Layer E item): a different speaker, more formal.

**Per-locale voices:** in multi-locale agents, give each locale its own voice and, where needed, its own model through `language_settings` (above).

## Legacy V1 format (reading an existing block)

V1 puts every setting directly under `modality voice:`: `voice_id`, `outbound_speed`, `outbound_stability`, `outbound_similarity`, `outbound_style_exaggeration`, `outbound_filler_sentences`, `inbound_keywords`, `inbound_filler_words_detection` and `pronunciation_dict`, plus the shared `additional_configs`. It compiles to flat keys on `modality_parameters.voice`. It can't select a model, so it runs on the language default; on v3 that means only `outbound_stability` is honored.

Read it, report it, and leave it alone unless the engagement changes it. Never add a key to it from V2 (or the reverse): that's the mixing error (Z09, E008). A legacy example in this skill's docs carries a `# check: v1-legacy` marker so the maintainer check (`tests/run.sh --check`) knows it's deliberate.

## Anti-patterns

- **Leaving `persona_id` as a placeholder.** Publish succeeds with the locale's default voice. Easy to miss until the first listen.
- **An ElevenLabs voice ID in `persona_id`.** The 20-character ID from a V1 block or a casting shortlist isn't a catalog hash. Look it up for the chosen model.
- **A `persona_id` from another model's catalog.** The same voice has a different ID per model. Switching the model means re-copying the ID.
- **`speed: 1.5` for "faster calls".** The model range is 0.7–1.2, Agent Script doesn't check it, and above ~1.1 is rarely intelligible on a phone line.
- **`similarity` below 0.75 on Flash.** The voice drifts from the original speaker and sounds different turn to turn.
- **`stability: 1.0`.** Monotone. On v3 start at the 0.5 default; on Flash start at 0.8 and tune down for warmth, never above 0.95.
- **`stability: 0.85` on a v3 agent that uses tags.** That's a Flash-range value. On v3 it flattens the delivery so far that A08's tags barely move it.
- **Tuning `speed` or `similarity` on v3 and expecting a change.** v3 ignores both. If you need them, select a Flash model; otherwise you're editing dead config.
- **Tuning to fix a casting problem.** If the voice sounds wrong for the brief, no stability value will fix it. Recast (H09).
- **Changing several parameters at once.** You can't tell which one you heard. One at a time, same casting sides.
- **Assuming a voice ID carries across orgs.** Catalog hashes are per model. Whether custom org voices also get org-scoped IDs isn't documented `[review needed]`, so check the target org's catalog before reusing one.
- **Hardcoded voice ID in a source-controlled `.agent` that deploys to several orgs.** Better: a config variable or environment substitution.
- **Adding one V2 key to a V1 block, or a flat key to a V2 block.** Save is blocked ("Both Voice schema versions were detected"). Rewrite the whole block (Z09).
- **`language_settings` with no voice-level `language:`.** It fails as an undeclared voice language for any locale other than the agent's default, and for every locale on older compilers (E008). Declare the voice languages explicitly.
- **A pronunciation entry without `type`.** Silently dropped (H04).
- **Generic filler sentences.** Three variations of "Please wait." in `filler_sentences` undo the persona work. Write them in the persona's voice (G01).
- **Trusting a clean compile or the CLI preview for audio.** Neither proves a parameter took effect or that the voice sounds right. Dump the compiled voice (Phase 7.5), then listen.
- **Editing voice in Canvas after setting it in Agent Script.** The formats differ; round-tripping can leave the block inconsistent.
- **A comment on the first line of a mapping list item.** `- grapheme: "TrailFlex"   # H04` or `- waiting: [...]   # G01` is a syntax error. Under `pronunciations` the parser loses track and the errors cascade through the rest of the file ("No start_agent block found"). Put the comment on its own line above the item, or on a later key (`type: "IPA"   # …` is fine). Scalar items (`- "Northwind"   # …`) are fine too (E008).

## Where it lives

`modality voice:` block (added by H01), in V2:
- `outbound`: the voice (`persona_id`), the speaking model and its parameters, `filler_sentences` and `pronunciations`
- `inbound`: the listening model, `keywords` and `filler_words_detection` (H05)
- `language` + `language_settings`: per-language overrides
- `additional_configs`: latency and turn timing (H06)

Before publishing, dump the compiled voice config and check it (`build-and-publish.md` 7.5). After publishing, confirm the settings reached the agent (Phase 8, step 6): a clean publish doesn't prove they did.

## Application order

Apply with H01 (Application order step 1). The voice settings need to be present before any later patterns reference voice behavior.

## Human steps (casting sign-off)

The skill designs the casting (H08, H09) and emits the chosen `persona_id`, but it can't hear the result. Two steps stay human and go into the V1 review checklist, not Layer E:

> **Voice pick and sign-off:** confirm the shortlisted voices exist in the Voice Catalog **for the chosen model** (and, for custom voices, in this org), and record each one's `persona_id` for that model in the casting record. Audition with the casting sides in Voice Preview or on a phone call (the CLI preview is text only). Sign off against the brief. If a two-voice opening is used, the system-layer voice lives in carrier/IVR config, which *is* a Layer E item.
