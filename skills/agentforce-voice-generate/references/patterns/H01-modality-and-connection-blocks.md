---
id: H01
name: modality-and-connection-blocks
category: configuration
severity: high
applies_to: [migrate]
couples_with: [I01, H03]
detection:
  - regex: '^connection messaging:'
    in: [config]
  - structural: "no `connection telephony:` block"
    in: [config]
  - structural: "no `modality voice:` block"
    in: [config]
  - regex: '^\s*additional_parameter__disable_graph_runtime:'
    in: [config]
  - keyword: "Disabling the graph runtime is not permitted"
    in: [validator_output]
principle_refs: [P4]
---

# Modality and connection blocks

## Why it matters

Chat agents typically have only `connection messaging:` configured. Voice agents need additional config. Older scripts can also carry a legacy-runtime flag that the compiler now rejects outright.

This pattern handles three concerns, in priority order:

1. **Delete `additional_parameter__disable_graph_runtime` if present, at any value.** It used to opt the agent into the legacy runtime and the legacy Bot Builder. The compiler now rejects the key whether it's `True` or `False` ("Disabling the graph runtime is not permitted. Please reach out to support if you need that."), so the agent won't save until it's gone. See E004.
2. **Add `connection telephony:`** — declares telephony channel support.
3. **Add `modality voice:`** in the V2 (nested) format: at minimum `outbound.persona_id`. H03 owns the full block (model, parameters, the `persona_id` lookup). Everything else voice lives inside it too: `additional_configs` for beep-boop and speak-up (H06), `inbound.keywords` and `inbound.filler_words_detection` (H05), and `outbound.pronunciations` (H04). If the source already has a V1 (flat) block, H03's migrate-when-touched rule applies; if it has both formats, Z09 runs first.
   Keep a top-level `language:` block with `default_locale`. Every voice locale must be declared there, and voice-level language settings without it raise E008 diagnostics.
4. **Optionally add `connection customer_web_client:`** for voice-over-web multimodal AND so Agent Builder Preview works correctly. Without it, Preview can return "Something went wrong".
5. **Keep `connection messaging:`** if multi-channel (recommended — leaves the chat-fallback surface available).

This pattern is **deployment-blocking**: missing voice config means the agent doesn't function on voice channels at all. Apply early in Phase 5/7 (Application order step 1).

See also:
- `references/publish-errors/E004-disable-graph-runtime-legacy-builder.md`: the flag's compile error and fix
- H03: voice settings detail
- E008: voice-config compile errors

## Detection

Source `config:` block satisfies any of:
- Has `additional_parameter__disable_graph_runtime` at any value (immediate rewrite: delete the key)
- Has only `connection messaging:`, no `connection telephony:` and no `modality voice:`

## Chat example (before)

```yaml
config:
    developer_name: "Customer_Support_Assistant_script"
    agent_label: "Customer Support Assistant"
    agent_type: "AgentforceServiceAgent"
    enable_enhanced_event_logs: True
    additional_parameter__disable_graph_runtime: True   # ← legacy-runtime flag; any value is now a compile error

connection messaging:
    adaptive_response_allowed: False
```

## Voice example (after) — recommended

**Delete the legacy flag, add the telephony connection and voice modality. Keep messaging for fallback. Add customer_web_client so Preview works:**

```yaml
config:
    developer_name: "Customer_Support_Assistant_voice"
    agent_label: "Customer Support Assistant (Voice)"
    agent_type: "AgentforceServiceAgent"
    enable_enhanced_event_logs: True
    # additional_parameter__disable_graph_runtime deleted (any value is a compile error)

language:
    default_locale: "en_US"                 # every voice locale must be declared here

connection messaging:
    adaptive_response_allowed: False

connection telephony:
    adaptive_response_allowed: True

connection customer_web_client:
    adaptive_response_allowed: True

modality voice:
    outbound:
        persona_id: "<catalog hash for the cast voice on this model>"   # H03, H09
    additional_configs:
        beepboop_config:
            max_wait_time_ms: 500           # filler audio at ~0.5s, not the 6000ms default (H06)
```

The rest of the voice config is authored right here inside `modality voice:`, in-script, not Workbench-only: `additional_configs` (beep-boop and speak-up timers, H06), `inbound.keywords` and `inbound.filler_words_detection` (H05), `outbound.pronunciations` (H04), and the model and its parameters (H03). Leaving out `outbound.model` uses the language's default speaking model (v3 for English).

## Voice example — alternatives

**Telephony-only (most restrictive — minimum to run on voice):**

```yaml
config:
    developer_name: "..."
    agent_label: "..."
    agent_type: "AgentforceServiceAgent"
    enable_enhanced_event_logs: True

connection telephony:
    adaptive_response_allowed: True
    outbound_route_type: "OmniChannelFlow"
    outbound_route_name: "flow://Route_To_Agent"     # needed, or escalation_message is dropped
    escalation_message: "I'll put you through to a colleague now. Please stay on the line."

language:
    default_locale: "en_US"

modality voice:
    outbound:
        persona_id: "<catalog hash for the cast voice on this model>"
```

`escalation_message` is the one line the caller hears at a transfer, spoken by the platform, so write it for the ear. It's static, and the model's own reply on the transfer turn should be a bare acknowledgment, or the transfer gets announced twice (J02, PF-escalation-message).

This works on the Agent Script runtime at the metadata level. It just lacks the `customer_web_client` surface, so Preview from Agent Builder may return "Something went wrong" — verify before relying.

**Voice-over-web only** (no telephony): use `connection customer_web_client:` alone, no `connection telephony:`. Voice settings still required.

**Multi-channel (chat + voice in one agent)**: keep `connection messaging` and add `connection telephony` + `modality voice`. The agent must handle both channels gracefully — most teams deploy two separate agents instead. Multi-channel coordination in one agent is a larger design problem. When one agent does serve both, branch on `@system_variables.current_modality` (`"voice"` on telephony, `"text"` on messaging) where the spoken and written behavior must differ, rather than writing voice-only rules that also fire in chat.

## Anti-patterns

- **Keeping `additional_parameter__disable_graph_runtime` "because the source had it", or setting it to `False`.** Any value is a compile error now. Delete the key. See E004.
- **Adding `modality voice:` without `connection telephony:`.** Voice settings exist but the connection isn't declared — agent won't actually run on voice.
- **Leaving `persona_id` as a placeholder ("REPLACE_ME", `"<…>"`) and forgetting to fill it in.** Publish succeeds, but the agent speaks in the locale's default voice. Phase 7.5's `--dump-voice` check catches it; it's also on the Layer E review checklist.
- **Adding flat keys (`voice_id`, `outbound_speed`) next to V2 keys.** That's Z09: the agent can't be saved. Write one V2 block.
- **Setting speed to 1.5 for "faster calls".** Flash models accept 0.7–1.2, and above about 1.1 is rarely intelligible. On the default v3 model speed has no effect at all. See H03.
- **Copying `persona_id` between models.** The same voice has a different hash on each model's catalog page. Look it up for the model the block selects (H03). Custom org voices may be org-scoped too `[review needed]`; check the target org's catalog.
- **Skipping `connection customer_web_client:` "because we're voice-only".** Builder Preview typically uses the customer_web_client surface even for voice-targeted agents. Without it, the developer can't preview their agent in Builder. Cheap to include; expensive to debug "Something went wrong" later.

## Where it lives

`config:` block at the top of the `.agent` file. The `language`, `connection` and `modality` declarations are siblings of `config`. Before publishing, compile with `--dump-voice` and confirm the voice config came through (`build-and-publish.md` 7.5); after publishing, confirm it reached the org (Phase 8, step 6). A clean compile doesn't prove either.

## Application order

This pattern is the **first** to apply (step 1 in `README.md` Application order), after the Z lint pass (Z09 fixes a mixed voice block before anything writes into it). Other patterns assume the voice connection and modality are present and the legacy-runtime flag is gone.

## Verification (post-publish)

After publishing, verify the planner type via SOQL (this is checked in Phase 8 step 5):

```bash
sf data query --query "SELECT DeveloperName, PlannerType FROM GenAiPlannerDefinition WHERE DeveloperName LIKE '<api_name>_v%' ORDER BY LastModifiedDate DESC LIMIT 1" --target-org <org>
```

Expect `PlannerType = Atlas__ConcurrentMultiAgentOrchestration`. If it's anything else, there's a different blocker (the legacy flag can't survive a compile any more).
