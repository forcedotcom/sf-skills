# Data 360 ACE Agent Manage Skill

A customer-facing skill for the full lifecycle of a Salesforce Data 360 **ACE (Agentic
Context Engine) agent** — register, view, edit, deregister, and associate business context
packs — all through the **Data 360 MCP server**.

## What This Is

One skill that consolidates the whole agent registry + setup surface:

- **Create / register** an agent (name, platform, type, context + storage data spaces, user
  profile object, real-time data graph)
- **List / view** agents and one agent's context-pack associations
- **Update** an agent's editable fields (name, purpose, platform, data graph, memory)
- **Delete / deregister** an agent (non-recoverable, confirmed)
- **Associate** business context packs with an agent (full desired-state replace)

It does **not** author the context pack Markdown — that is `sf-d360-context-pack-author`.
SDK install, live test conversation, and event monitoring have no Connect/MCP surface today;
the admin finishes those in the Data 360 Agent Setup UI.

## Transport: Data 360 MCP only

Every org read and write goes through the Data 360 MCP server's three facade tools —
`search`, `payload_examples`, `execute` — and the underlying `d360_*` operations are
discovered at run time. There is **no Salesforce CLI, no script, and no hand-rolled HTTP**.
The MCP server signs requests with session-bound credentials, so this skill never handles
tokens, org aliases, or instance URLs. If an expected operation is not surfaced by the
facade, the skill reports the capability as unavailable rather than falling back to the CLI.

> This is a deliberate change from the reference single-op skills (`data360-ace-agent-*`),
> which each shipped Salesforce CLI shell scripts. Here all CRUD + association live in
> one skill and run through the MCP facade.

## File Structure

```text
sf-d360-ace-agent-manage/
├── SKILL.md                      # Main workflow (routing + 7 lifecycle sections)
├── README.md                     # This file
├── references/
│   ├── connect-api-spec.md       # d360_* ops ↔ Connect REST contract, bodies, status, gaps
│   ├── lifecycle.md              # configuration fields, round-trip-on-update, immutability, merge rule
│   └── prerequisites.md          # MCP transport, identity, entitlements, Preview gating
└── evals/                        # Eval cases + rubric + unmeasured baseline
```

## Operations (via the MCP facade)

| Capability | Expected op (v264) | REST it maps to |
|---|---|---|
| List data spaces | `d360_dataspace_list` | GET `/ssot/data-spaces` |
| List profile objects | `d360_profile_dmo_list` | GET `/ssot/identity-resolutions` (+ labels) |
| List real-time data graphs | `d360_data_graph_metadata_list` | GET `/ssot/data-graphs/metadata?dataspace=` |
| List agents | `d360_agent_config_list` | GET `/ssot/agentic/agents` |
| Get agent | `d360_agent_config_get` | GET `/ssot/agentic/agent/{apiName}` |
| Create agent (+setup) | `d360_agent_config_create` | POST `/ssot/agentic/agent` |
| Update agent | `d360_agent_config_update` | PATCH `/ssot/agentic/agent/{apiName}` |
| Delete agent | `d360_agent_config_delete` | DELETE `/ssot/agentic/agent/{apiName}` |
| Get / create setup | `d360_agent_setup_get` / `_create` | GET / POST `/ssot/agentic/setups` |
| List / get context packs | `d360_context_pack_definition_list` / `_get` | GET `/ssot/agentic/context-pack-definitions` |
| Get / replace associations | `d360_agent_context_pack_definition_associations_get` / `_replace` | GET / PUT `/ssot/agentic/agent/{apiName}/context-pack-definition-associations` |

Operation names are discovered at run time with `search`; the names above are the v264 ops
(pre-v264 `d360_agent_*` / `d360_context_pack_*` are equivalent aliases) and may surface under
equivalent labels — match on capability. Full contract and bodies:
`references/connect-api-spec.md`.

## Key Behaviors

### Lifecycle discipline
- Create, update, delete, and association are **separately confirmed** writes — never chained.
- "Create the agent" creates it and **stops**; it is not permission to associate packs.
- Create provisions setup for the conversation space — setup is never pre-created.
- Agent API Name, Agent Type, Context Data Space, and Conversation Storage Data Space are
  **immutable after Save** (warned).
- The update PATCH **rewrites `configuration`** — edits round-trip the current config (profile
  DMO, data graphs) forward, never sending a bare field.

### Honesty & safety
- Org identity: in an in-org runtime the MCP binding **is** the execution org — the skill
  uses it without asking the customer to confirm an org id; it verifies only when a specific
  named org could differ.
- Agent Platform, Agent Type, and Context Data Space are **real `configuration` fields**
  (`agentPlatform`, `agentType`, `contextDataSpace`) — sent on the body, not UI notes.
- Context Data Space is **not** `dataspaceName` — it scopes context packs/business context,
  storage is a separate field. The real-time data graph attaches only when the two match.
- User Profile object is offered for an **Enterprise agent** (its storage space's unified
  Individual DMOs, or None — None when the space has none, never the base `Individual` object)
  and disabled for a User agent.
- Association is **full desired state**: the skill merges current + selected before replacing,
  so existing associations are never silently dropped.
- Delete is non-recoverable and destructively confirmed.
- Stop-on-uncertainty: a timeout/5xx after a write stops and reports; mutating calls are never
  replayed.

## Compatibility

- **API version:** Connect v68.0 (context-pack and association reads require v68.0+).
- **Transport:** the Data 360 MCP server (`search`/`payload_examples`/`execute`), connected
  and bound to the intended org.
- **Preview gating:** the agentic ACE capability may be Preview/pilot-gated; an org with Data
  Cloud can still report the endpoints unavailable. The read-only agent-list probe is the real
  test of access.

## Evals

`evals/` contains tiered cases, a rubric with a 7.0/10 ship gate, and a baseline marked
**unmeasured** (no fabricated scores). All cases require the Data 360 MCP server bound to a
provisioned org — see `evals/env-prereqs.yaml`.

## License

Provided for use with Salesforce Data 360 products.
