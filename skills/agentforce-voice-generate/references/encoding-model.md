# Encoding model and output layers

Where each voice behavior lives in Agent Script, what each layer of the bundle holds, and the latency triage that goes into Layer E. Read this before Phase 5 (and before D7 in design mode).

## Three surfaces, one division of labor

Every voice behavior this skill encodes lands on one of three surfaces in Agent Script. Knowing which surface a fix belongs to keeps the rewrite from drifting into instructions the platform can't honor.

1. **Prose instructions (`|`)**: conversational behavior. Turn shape, end-focus, repair phrasing, grounding wording. Write concrete turn rules ("Place the question at the very end"), not tone descriptors ("Be helpful"). The reasoning engine acts on them each turn.
2. **Deterministic logic and variables**: the parts of a behavior that must run the same way every time once their input is known. Failure counters, stored slot values, mandatory summary confirmations, forced escalation. These live in variables and in the blocks around the reasoning loop (`before_reasoning`, `after_reasoning`), plus `require_user_confirmation` on hard-to-reverse actions. Be precise about the boundary: the arithmetic and the transition are deterministic, but whatever *detects* a failure or *extracts* a slot is still model judgment. A counter only increments when the model reports the failure (J01); a capture action only stores what the model extracts (I02). Say so in the bundle instead of promising an unconditional guarantee.
3. **Voice channel configuration (`modality voice:`)**: sound, timing and wiring, in the V2 (nested) format. `outbound.persona_id`, the speaking model and its `parameters`, `outbound.pronunciations` (H03, H04), the `additional_configs` latency and turn-timing block (H06), and `inbound.keywords` plus `inbound.filler_words_detection` (H05). The skill writes these in the script; they aren't deferred to a human. Two model caveats: v3 Conversational honors only `stability`, while `speed` and `similarity` apply only on Flash; and pronunciations work on v3 and Flash v2 but not Flash v2.5 (H03).

**Conversational behavior goes in prose; sequential guarantees go in the deterministic blocks and variables; sound, timing and wiring go in voice channel config.** When voice best practice and business logic conflict, that's `[review needed]`, not a silent override.

This describes where a design lives. Layers A–E are the shape of the output bundle, for review and handoff. The two are orthogonal: a Layer A rule is a prose-surface fix, and a voice config value is written into the file even though it's listed near Layer E.

## Layers A–E

- **Layer A, rewritten instructions (LLM-facing).** Voice practice as directives: turn structure, grounding policy by field type, the repair ladder as conditional behavior, latency communication, sequential gathering.
- **Layer B, rewritten user-facing copy.** Every changed string with the original quote, the rewrite and the principle cited. Short in optimize mode, often long in migrate mode.
- **Layer C, spoken-function phrasebook.** A signature set per function: 4–6 tokens for acknowledgments, 3–4 for holding and repair, 2–3 for the rest. Never the same token in adjacent turns; rotate within the set (T-phrasebook). With a Persona, derive the tokens from its alternatives and keep register, meaning, Never-Say entries, immutable wording and Tone Flex boundaries. Widening the palette for spoken rotation is channel adaptation, not character redesign. In optimize mode without a Persona, start from the existing phrasebook and check coherence and completeness.
- **Layer D, opening sequence.** The two-voice structure where it applies. In optimize mode, check the agent layer's length (18 words at most), the audible contrast between the two voices (a distinct system voice, not just uncontracted wording; A09) and the handover pause (B01, T-opening).
- **Voice channel configuration (in the script).** The `modality voice:` block in V2: `outbound.persona_id` and the model and delivery `parameters` (H03), `audio_tags` when the script uses A08 tags, `additional_configs` (H06: `beepboop_config` 500 ms, `speak_up_config`), `inbound.keywords` and `inbound.filler_words_detection` (H05), and `outbound.pronunciations` (H04). Each value is `[review needed]`. The casting record (Phase 4b) supplies the voice, the org's Voice Catalog supplies its `persona_id` for the chosen model, and a human listening sign-off approves it. The three wait layers (`T-latency-filler-audio`: beepboop audio, spoken `outbound.filler_sentences`, and each action's `progress_indicator_message` via G01) live here. Keep the Persona's character while adapting the progress line, and never change the action contract. Recommended delivery values are starting points to tune by ear. **Format rule:** a V1 block the rewrite touches is migrated whole to V2 (H03); an untouched V1 block stays, with a `[consider]` note; the two formats never mix in one block (Z09, E008). See `dependencies.md` for how this fits with sibling skills.
- **Layer E, notes outside Agent Script.** What can't be encoded in the `.agent`: recognizer-side ASR thresholds, the system or IVR-layer voice, SSML, the carrier or IVR pre-call announcement (its recording, AI and privacy disclosures are legal-owned and vary by market and language, so flag a review whenever a market or language is added), sensitive-digit privacy routing, and the Apex or Flow behind utility actions. If it can go in `modality voice:`, it belongs in the voice config above, not here.

**Known gotcha to surface in Layer E:** connected subagents may play "Collaborating with other agents" on every turn, and `loading_text` may not suppress it (`reported`). If the design uses a `connected_subagent`, flag it so the team tests it on a real call before go-live.

## Layer E: voice latency triage (detect, `[consider]`, never refactor)

Latency tracks the number of LLM passes that run back to back in a turn, not the length of the reply. Speech starts when the final pass begins, so the caller waits for every pass before it. Read the stage map (Phase 2) and flag each item below as `[consider]`, with its cost and a paste-ready snippet. The skill doesn't restructure routing, models or actions; the owner makes the change. Costs below come from one production build (one live call per version), so treat them as directional (`T-latency-costs`).

- **Router passes.** A router that branches on a phase variable with no prompt costs about 0 s, HyperClassifier about 0.1 s, an LLM router about 1 s. End the router with a catch-all transition. Use HyperClassifier on classification forks (yes/no, which of three), never on a speaking or tool-calling stage: the router does no I/O and never speaks (PF-hyperclassifier). Example: `start_agent router:` with `model_config:` set to `model: "model://sfdc_ai__DefaultEinsteinHyperClassifier"` and only `@utils.transition` actions.
- **Reasoning model on speaking stages.** Use the fastest model your org offers that passes your tests, and pin `model_config` explicitly. Measure it: change one thing per version and compare per-turn delay on a fixed call path (v1 review checklist §9). Pins on logic-only stages don't matter, because they never generate (PF-models).
- **Model parity.** Use the same model at subagent and prompt-template level. A mismatch adds a reasoning step (PF-models).
- **Tool re-calls.** A tool with no `available when` guard can be called again on a later turn; one re-call added about 1.4 s. Guard on the variable the tool sets.
- **Writes after speech.** A fire-and-forget write (call result, case note) run as an LLM tool keeps the caller waiting. Running it with `run` in `after_reasoning` cut a final turn from 3.86 s to 1.53 s. The spoken line then mustn't claim success (A11). Writes whose outcome the caller has to hear (a booking, a payment) stay as G02: narrate, run, then confirm.
- **Pre-fetched context.** A turn-one lookup of caller context (account, open case) can move into the inbound flow, written onto the VoiceCall and read through `linked` variables; this saved about 0.6 s on turn one.
- **Lean prompts.** Keep global instructions under about 600 words and each stage under about 800; condensing the largest stage was worth 0.6–0.8 s. Hide action outputs the model doesn't need (`filter_from_agent`, or `is_used_by_planner: False` on the output; also a voice-floor issue, see `T-translate-plumbing`).
- **Cached common answers.** If a few FAQ answers drive most lookups, a cached answer (Platform Cache, loaded at setup) skips the retrieval pass. The skill flags it; the platform owner builds it.
- **Dynamic progress indicator** on model-called actions (`include_in_progress_indicator: True` with an empty message, G01).
- **Chit-chat handling.** If small talk lands in a slow stage, the built-in Chit_Chat handling (`additional_parameter__disabled_topics`) may be the cheaper path. Flag it for whoever owns routing; the skill doesn't change it.
- **When the delay is outside the script.** If the stage map is already lean and the sample still shows long waits, say so plainly and hand it to the engineer: "The script isn't the bottleneck here. The wait is in [the inbound flow / the action / retrieval], so this goes to the platform owner." Don't cover it with more filler.

## Layer E: platform-latency checklist (handoff to the platform owner)

These are set outside the `.agent`. Include them when a sample call or the audit shows long waits, instead of covering the wait with more filler.

- **Call routing:** direct phone routing to the agent vs. an inbound Omni flow. An Omni flow holds the connection until the whole flow finishes.
- **Lean inbound flow:** if an Omni flow is needed, avoid DML, index the fields used in reads, remove unused branches, and pass only the context the agent needs before it says hello.
- **Model choice:** the fastest model available in the org that passes your call scenarios. Date the choice and re-test when the org's model list changes (PF-models).
- **Cache common answers:** refresh popular FAQ content into Platform Cache on a schedule and load it at setup.
- **Tight retrieval:** chunk only the fields used for lookup, and use a retriever with filters.
- **Light Apex and flows:** return only what the agent uses, and move non-blocking DML to async.
- **Don't tune Trust Layer checks for latency.** They run off the critical path.
- **Contact-center routing:** if the call arrives through a contact-center routing layer, check caller ID on the transfer, the routing logs, and that the route points at the active agent.

## Inline audit section

Every `[changed]`, `[review needed]`, `[consider]` and `[out-of-scope]` entry with its citation, and a summary table with counts per category and tag.
