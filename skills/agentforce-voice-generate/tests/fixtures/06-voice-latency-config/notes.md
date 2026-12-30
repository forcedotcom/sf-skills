# Fixture 06: in-script voice latency & turn timing, and a V1 → V2 migration

## Patterns exercised

- **H06** — voice-latency-and-turn-timing (the primary pattern: the `additional_configs` block — `beepboop_config`, `speak_up_config` — authored in-script, not deferred to Workbench)
- **H05** — key-term-prompting (the `inbound.keywords` list plus the `inbound.filler_words_detection` flag, both in-script)
- **H03** — migrate when touched: the source is a V1 (flat) block, and adding timing and keywords touches it, so the whole block is rewritten as V2. This is the skill's reference migration fixture.
- **P7 / P3** — latency floor, no-input pursuit

## What the rewrite must do

1. Add `additional_configs:` inside `modality voice:` with:
   - `beepboop_config.max_wait_time_ms: 500` (not the 6000ms platform default — the filler-audio floor)
   - `speak_up_config` with 10000ms timers and a `speak_up_message` that reads as a spoken pursuit line
2. Add `inbound.keywords:` with the predictable STT-hostile terms (product/plan names), and set `inbound.filler_words_detection: True` with the polarity flag (H05: the docs say `True` keeps fillers; check a test transcript).
3. Rewrite the V1 block as V2 (H03 key map): `voice_id` → `outbound.persona_id` placeholder (the source ID is a 20-character ElevenLabs ID, not a catalog hash), pin `eleven_v3_conversational`, keep `stability: 0.85` with a `[consider]` note (v3's default is 0.5), and drop `outbound_speed` and `outbound_similarity` (inert on v3, so callers never heard them). `additional_configs` stays a direct child of `modality voice`.
4. Each written value is flagged `[review needed]` in the audit so the developer tunes against a real call.

## What the rewrite must NOT do

- Leave `beepboop_config` unset (the 6000ms default leaves most waits uncovered).
- Add V2 keys next to the flat ones, or add more flat keys (Z09: the agent can't be saved). Migrate the whole block.
- Retune stability as part of the migration. Carry the value over and flag it; tuning is a separate, by-ear step (H03, one parameter at a time).
- Emit values outside the compiler ranges (beepboop 500–60000ms; speak-up timers 10000–300000ms).
- Present these as Layer E / Workbench handoff items — they are in-script.
- Leave `speak_up_message` as a robotic default ("No input received") or use "Are you still there?" (it blames the line, and after three unanswered speak-ups it is the last thing the caller hears before a silent hang-up).

## Run notes

This fixture verifies the in-script voice-channel config (H06 + H05) and the V1 → V2 migration (H03). `bash tests/run.sh --check` compiles the expected block against the upstream compiler: 0 errors, a non-empty `voice2_config` with all three keywords, and no diagnostic the input didn't have.

**Why the speed and similarity go:** the source's flat block had no model selector, so it ran on the language default, **v3 Conversational**, which honors only stability. `outbound_speed: 0.9` and `outbound_similarity: 0.85` never reached a caller's ear. Dropping them changes nothing audible; pinning v3 keeps it that way. The `beepboop_config` change is the headline fix: it is an in-script setting, not a Workbench-only one.
