---
id: E004
name: disable-graph-runtime-legacy-builder
match:
  regex: "disable_graph_runtime|Disabling the graph runtime is not permitted|disabled-additional-parameter"
  context: "offline validator, Builder save, sf agent validate or publish; older orgs: agent opens in legacy Bot Builder"
severity: blocking
auto_fix: true
narrows: false
---

# Disable graph runtime: compile error (formerly legacy Builder)

## Symptom

The agent won't compile. The offline validator, Builder save, `sf agent validate authoring-bundle` or publish reports:

```text
[disabled-additional-parameter] Disabling the graph runtime is not permitted. Please reach out to support if you need that.
```

It fires for **any value**: `True` and `False` both fail.

On older releases the flag didn't fail. The agent published and then opened in the **legacy Bot Builder** instead of Agentforce Builder. If you see that symptom on an older org, the cause and the fix are the same.

## Root cause

The `config:` block contains:

```yaml
config:
    additional_parameter__disable_graph_runtime: True
```

The flag used to opt the agent into the legacy non-graph runtime. That opt-out is gone: the compiler now rejects the key outright (checked against salesforce/agentscript, November 2026). Scripts written for the legacy runtime, or copied from one, still carry it.

## Canonical fix

Delete the key. Don't set it to `False`; that fails too.

```diff
 config:
     developer_name: "..."
     agent_label: "..."
     agent_type: "AgentforceServiceAgent"
     enable_enhanced_event_logs: True
-    additional_parameter__disable_graph_runtime: True
```

Re-run the offline validator, then re-save or re-publish. The graph runtime is the default.

## Manual fallback

- **The error persists:** search the whole file for `disable_graph_runtime`. A second `config:` block or a pasted fragment can carry another copy.
- **The source agent genuinely depended on the legacy runtime** (planner behavior tuned to it, tool-call sequences that change on the graph runtime): there's no in-script way to keep it. Re-test those flows on the graph runtime. If something can't move, the compiler's own message says to contact support.
- **Other `additional_parameter__*` keys warn; they don't block.** The deprecated ones name their replacement (`deprecated-additional-parameter`: "…Use config.runtime.streaming instead."; same for `reset_to_initial_node`, `groundedness`, `citation`, `thought_chunks`). Newer compilers also flag any ungoverned one as `experimental-additional-parameter`. Leave them as they are unless the engagement owns that runtime setting, and add a `[consider]` note. Two replacements change meaning on the way over (PF-citations): `config.runtime: citation: False` turns citations **off**, so it's the opposite polarity of `additional_parameter__disable_citation: True`; copy the intent, not the value. `config.runtime: streaming: True` is the replacement for the streaming parameter.
- **An older org still opens the agent in legacy Bot Builder after the key is gone:**
  1. Check the BotVersion picked up the change: `sf data query --query "SELECT IsActive, VersionNumber FROM BotVersion WHERE BotDefinition.DeveloperName = '<name>' ORDER BY VersionNumber DESC" --target-org <org> --use-tooling-api`.
  2. Publish a fresh BotVersion.
  3. Check the permissions of the user opening the agent. Agentforce Builder may need a permission set they don't have.
