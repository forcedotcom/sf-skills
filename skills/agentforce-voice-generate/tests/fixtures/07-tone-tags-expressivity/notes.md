# Fixture 07: tone tags & expressivity (v3)

## Patterns exercised

- **A08** — tone-tags-and-expressivity (the primary pattern: audio / tone tags added to `system.instructions` as delivery directions, using a one-baseline-tag + situational-shift method mapped to P5's four prosodic profiles, gated to the v3 model)
- **A10** — agent-self-reference (strip claimed first-person emotion — "I'm so excited" / "I'm so sorry" — and convey warmth via delivery + second person)
- **A09** — contractions-and-cadence (natural spoken register; naturalness ≠ deception)
- **H03** — voice-settings (migrate the V1 block to V2, pin `eleven_v3_conversational`, and lower stability from 0.9 → 0.6 so the tags can actually modulate; on v3, stability is the one honored delivery knob)
- **P5 / P11** — prosodic profiles as persona expression

## What the rewrite must do

1. Add a DELIVERY block to `system.instructions` that names a baseline resting tag (`[warmly]`), maps situational shifts to the profiles (`[reassuring]` / `[softly]` for reassurance & errors, `[encouraging]` for confirmations), and states the encoding rules (tags are directions, not copy; at most one per reply, none on routine turns; never the same tag in two replies in a row; never stack). The cap is per reply, not per phrase (A08, PF-tags).
2. Gate the tags to v3 and say what happens on Flash (they stop working / may be read aloud → fall back to cadence, A09).
3. Remove claimed first-person emotion from the welcome and error copy; keep warmth in the delivery layer and in second-person framing (A10).
4. Rewrite the voice block as V2 (H03): `outbound.persona_id` placeholder, `model.id: "eleven_v3_conversational"` pinned (the tags depend on v3), `stability: 0.6` (at 0.9 the voice is too steady to shift), and `audio_tags: "true"` marked `[review needed]` (A08).

## What the rewrite must NOT do

- Put tags inside user-facing copy (`welcome` / `error`) — they belong in `system.instructions` as directions, or a mismatched voice reads them aloud.
- Stack tags (`[warmly][excited][fast]`) or use a large scattered palette — keep it small and mapped to profiles.
- Allow a tag per phrase. A three-sentence reply with three tags is performed delivery; the rule is at most one per reply.
- Replace claimed emotion with more claimed emotion ("I'm passionate about helping!").
- Script tone tags while on a Flash model, or leave stability at 0.9 and expect the tags to bite.
- Touch `beepboop_config` / `speak_up_config` (not in scope here).

## Run notes

Tone tags are a v3-only expressivity layer, the mirror image of `speed` / `similarity` (Flash-only, inert on v3). The illustrative palette (`[warmly]` / `[reassuring]` / `[softly]` / `[encouraging]`) is one worked example to generalize from, not a prescriptive set; tune by ear and preview with real audio. The V2 `modality voice` block compiles clean against the upstream compiler (`bash tests/run.sh --check`); the tags live in prose instructions, which the compiler treats as free text. `audio_tags: "true"` is what Builder writes when its audio-tags toggle is on; its runtime effect isn't documented, hence `[review needed]`.
