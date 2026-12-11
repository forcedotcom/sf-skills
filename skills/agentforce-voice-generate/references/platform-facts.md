# Platform facts ledger

Platform values and behaviors that patterns depend on, each with a source, a date and a status. Patterns cite a row by ID (`see PF-beepboop`) instead of restating a number on their own authority, so when a doc page, a compiler release or a production build changes a value, the change is one row here, and every pattern that cites the row can be found by grep.

**Status values**
- **verified:** a public doc page, the open-source compiler or a live call confirms it.
- **reported:** one source says it and nothing public confirms it yet. Patterns may use it, labeled "reported".
- **conflicting:** sources disagree. The row says which way the skill goes and why. Patterns follow that choice and mark the value `[review needed]`.
- **method:** not a platform value; how to decide or measure it on your own org.

**Sources**
- **Docs:** the public Agentforce Developer Guide pages named in the row, chiefly *Configure Voice Models in Agent Script* and the *Agent Script Reference*.
- **Compiler:** the open-source Agent Script compiler and dialect schema ([salesforce/agentscript](https://github.com/salesforce/agentscript)).
- **Build:** what one production build observed. Client, agent and persona names are never recorded here.

| ID | Fact | Value the skill uses | Sources | As of | Status | Affects |
|---|---|---|---|---|---|---|
| PF-endpointing | In-script endpointing value | Omit the key and keep the platform default | Compiler: `endpointing_config.max_wait_time_ms` accepts 500–60000. Build: the default worked. | 2026-11-19 | reported | H06 |
| PF-beepboop | `beepboop_config.max_wait_time_ms`, and what it does | 500 ms. It holds filler audio until the action has run N ms. | Compiler: accepts 500–60000 and describes it as "beep-boop detection". Docs: the *Blocks* page describes it as "inbound tone analysis". Build: 500. | 2026-11-19 | Value reported. The description is conflicting; the skill goes with what the build heard. | G01, H06 |
| PF-speakup | `speak_up_config` first wait and follow-up wait | 10000 / 10000 with a warm line. Raise the *first* wait to about 20000 when callers fetch a card or a reference number. | Compiler: `speak_up_first_wait_time_ms`, `speak_up_follow_up_wait_time_ms`, `speak_up_message`. Build: first wait raised to 20 s on a fetch-heavy line. | 2026-11-19 | reported | H06 |
| PF-progress | Progress indicator, dynamic or static | Dynamic: `include_in_progress_indicator: True` with an empty message, and the action description shapes the line | Compiler: accepts both `include_in_progress_indicator` and `progress_indicator_message`. Which one sounds better is the skill's call; check by ear. | 2026-11-19 | reported | G01, G03 |
| PF-progress-precedence | Order of beepboop, `filler_sentences` and the progress line when all three are configured | Unknown. Configure all three and check by ear. | None public yet. Needs a live call. | 2026-11-19 | reported | G01 |
| PF-tags | Audio tags per reply | At most one per reply, none on routine turns, never the same tag twice in a row | Build: more than one tag per reply sounded performed. The skill's choice. | 2026-11-19 | reported | A08 |
| PF-stt-select | `inbound.model.id`, selectable or fixed | Omit it, or pin `nova-3` when you must. Any other ID is `[review needed]` until the docs list it. | Compiler: accepts any string for `model.id`; its own tests use `nova-3`. Docs: *Configure Voice Models in Agent Script* lists the supported IDs. | 2026-11-19 | reported | H03, H05 |
| PF-pron-v3 | Custom pronunciation on Eleven v3 | Supported on v3 and Flash v2, per the docs | Docs: *Configure Voice Models in Agent Script*. Settle any doubt with a live call. | 2026-11-19 | verified | H04 |
| PF-models | Reasoning models for voice subagents | Use the fastest model your org offers that passes your tests. Use the same model at the subagent and prompt-template level. The Hyperclassifier router is unchanged. | Measure it: see PF-model-latency. | 2026-11-19 | method | SKILL.md Layer E, audit-rubric L-model |
| PF-model-latency | Speaking-stage latency, large vs. small model | A smaller model cut the average delay noticeably on one build. Measure on your own org before you switch: same script, one call per version, average the gap from the end of the caller's speech to the agent's first audio. | Build, Oct 2026, one call per version | 2026-11-19 | method | SKILL.md Layer E, `T-latency-costs` |
| PF-lastreply | `@system_variables.last_reply.interrupted` (true or false) and `.interrupted_heard_text` (text, **or empty**) | Voice only, read-only, usable anywhere a custom variable is | Docs: *Agent Script Reference: System Variables*. Compiler: both members are typed in the dialect schema. | 2026-11-19 | verified | H07, J02 |
| PF-lastreply-open | What `interrupted_heard_text` holds: tag brackets? a progress line or filler that was playing? Can the branch live once in `system.instructions`? | Unknown. Keep the branch in each subagent, and tell the model to ignore bracketed tags. | None yet. Needs a live call. | 2026-11-19 | reported | H07 |
| PF-preaction-speech | Is model text written before an action call voiced *before* the action runs, or only after it returns? | Assumed voiced before, which G02's echo depends on. Check by ear on a slow commit. | None yet. Needs a live call. | 2026-11-20 | reported | G02, G01 |
| PF-hyperclassifier | Hyperclassifier router model | `model_config: model: "model://sfdc_ai__DefaultEinsteinHyperClassifier"`. The router does no I/O and never speaks. | Compiler: a router topic may only use `@utils.transition` and may not define `before_reasoning` or `after_reasoning`. | 2026-11-19 | verified | SKILL.md Layer E, J02 |
| PF-citations | Citations runtime flag | `config.runtime: citation: False` turns citations off. It flips the polarity of the old `additional_parameter__disable_citation`. | Compiler: `RuntimeConfigBlock.citation` ("When False, skip it"), and the deprecated-parameter lint names `citation` as the replacement for `disable_citation`. | 2026-11-19 | verified | E004, migrate checklist |
| PF-setvars-transition | `@utils.setVariables` and a transition in one step | Draws a compiler warning. Write flags in `after_reasoning` instead. | Compiler: "Actions using @utils.setVariables cannot have transitions or follow-up actions." | 2026-11-19 | verified | J01, J02 |
| PF-escalation-message | Where the spoken handover line lives, and who speaks it | `escalation_message:` is one string on `connection telephony:`, not a parameter on `@utils.escalate`. Keep it static: template syntax compiles, but runtime substitution is unverified. The compiler keeps it only when `outbound_route_name` is set. The platform speaks it at the transfer, so the model's reply on that turn is a bare acknowledgment ("Okay."). | Compiler (upstream c3f8249): `escalation_message` is a connection field next to `outbound_route_type` and `outbound_route_name`, and is dropped without a route name. Field: spoken at handover; a silent-turn instruction made the model fill the turn (Z08). | 2026-11-23 | verified (location, compiler). Reported (playback, field). | J01, J02, H01 |

## Adding or changing a row

1. Change the value here first, with the source and the date.
2. Grep the patterns for the row ID and update the prose that cites it.
3. If two sources disagree, record both in **Sources**, set **conflicting**, and say which way the skill goes.
4. Cite only public sources: the docs, the open-source compiler, public release notes, or "Build". Never name a client, agent or persona in **Sources**.
