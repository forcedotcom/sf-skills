# ACE agent Connect API contract (reached through the MCP facade)

This skill drives every call through the **Data 360 MCP server** (`search` →
`payload_examples` → `execute`). It never calls the Salesforce CLI, never constructs a
`/services/data/...` path by hand, and never extracts a token. The MCP server signs
requests with session-bound credentials.

The REST contract below is recorded as the **authority the `d360_*` operations map to**,
for grounding and debugging. Discover the live operation names and payload shapes at run
time with `search` and `payload_examples`; the `d360_*` names here are the expected ops at
authoring time and may surface under equivalent labels. **Match on capability, not on an
exact string**, and if an op is not surfaced, treat the capability as unavailable rather
than falling back to the CLI.

## Operations

Op names shown are the **v264 generation** verified in Core, with the older `d360_agent_*` /
`d360_context_pack_*` generation in parentheses as an alias. The facade is matched on
**capability**, so discover the live name with `search` and do not hardcode either string.

| Capability | Expected op (v264, alias) | REST method + path | Role |
|---|---|---|---|
| List data spaces | `d360_dataspace_list` | GET `/ssot/data-spaces?limit=&offset=` | read / preflight |
| List unified profile objects | `d360_profile_dmo_list` | GET `/ssot/identity-resolutions?filterGroup=Big` (+ `/ssot/data-model-objects` for labels) | read |
| List real-time data graphs | `d360_data_graph_metadata_list` | GET `/ssot/data-graphs/metadata?dataspace=` | read |
| List agents | `d360_agent_config_list` (`d360_agent_list`) | GET `/ssot/agentic/agents?limit=&offset=` | read |
| Get one agent | `d360_agent_config_get` (`d360_agent_get`) | GET `/ssot/agentic/agent/{agentIdOrApiName}` | read |
| Create agent (+ setup) | `d360_agent_config_create` (`d360_agent_create`) | POST `/ssot/agentic/agent` | write |
| Update agent | `d360_agent_config_update` (`d360_agent_update`) | PATCH `/ssot/agentic/agent/{agentIdOrApiName}` | write |
| Delete agent | `d360_agent_config_delete` (`d360_agent_delete`) | DELETE `/ssot/agentic/agent/{agentIdOrApiName}` | write |
| Get setup | `d360_agent_setup_get` | GET `/ssot/agentic/setups/{dataSpaceName}` | read / repair |
| Create setup | `d360_agent_setup_create` | POST `/ssot/agentic/setups` | write / repair |
| List context packs | `d360_context_pack_definition_list` (`d360_context_pack_list`) | GET `/ssot/agentic/context-pack-definitions?limit=&offset=` | read |
| Get one context pack | `d360_context_pack_definition_get` (`d360_context_pack_get`) | GET `/ssot/agentic/context-pack-definitions/{contextPackIdOrName}?dataSpaceName=` | read |
| Get associations | `d360_agent_context_pack_definition_associations_get` (`d360_agent_associations_get`) | GET `/ssot/agentic/agent/{agentIdOrApiName}/context-pack-definition-associations` | read |
| Replace associations | `d360_agent_context_pack_definition_associations_replace` (`d360_agent_associations_replace`) | PUT `/ssot/agentic/agent/{agentIdOrApiName}/context-pack-definition-associations` | write (full state) |

Path and version notes (true of the underlying REST, surfaced through the facade):

- Create is the **singular** `/ssot/agentic/agent`. Get/update/delete of one agent also use
  the singular path with `{agentIdOrApiName}`. List uses the **plural** `/ssot/agentic/agents`.
- Setup is **`/ssot/agentic/setups`** (plural). There is no singular `/ssot/agentic/setup`.
- Get/update/delete resolve **API names only** — pass the `name` from create, never the `id`.
- Context pack **definitions** are the v264 path (`/ssot/agentic/context-pack-definitions`).
  An older `/ssot/agentic/context-packs` resource also exists; prefer the `*-definition*`
  path and its `*_definition_*` ops. Get a definition requires the `dataSpaceName` query arg.
- Prefer the `context-pack-definition-associations` resource (it has the MCP op). The legacy
  `/context-pack-associations` resource is catalog/UI-only — no MCP op.
- Underlying agentic Connect is **minVersion 264**; context-pack/association reads 404 on
  pre-v68 orgs. The in-repo `metadata.minApiVersion` stays the declared floor for packaging.
- **User Profile objects** (for an Enterprise agent) are the data space's **unified Individual
  DMOs**: read from `/ssot/identity-resolutions?filterGroup=Big`, kept to rulesets whose
  `configurationType` is `Individual` and whose `dataSpaceName` matches the Conversation Storage
  space, taking each ruleset's reconciliation-rule `unifiedDmoName`. Labels are enriched from
  `/ssot/data-model-objects`. A 404 or no Individual ruleset → the space offers only None. The
  split is **client-side** — the endpoint has no root-DMO filter.
- **Real-Time Data Graphs** come from `/ssot/data-graphs/metadata?dataspace=<storage space>`
  (scoped by the storage data space). Keep only entries with `extendedProperties.isRT === 'true'`,
  exclude the platform's out-of-the-box agentic graphs (developer names ending `AgenticUser`,
  `AgenticIndividual`, `AgenticConversation`), then split by `primaryObjectName` **suffix** —
  `User__dlm` for a User agent (employee graphs), `Individual__dlm` for an Enterprise agent
  (consumer graphs). Match on the trailing DMO name, not the full name: DMOs are prefixed per
  data space (`ssot__User__dlm` in `default`, `aix_User__dlm` in a custom space). A graph is
  chosen by its `developerName`. A 404 → the space has none. This split is **client-side**.

## Cross-side read fields (for compare + verify-both-sides)

- **Agent get** returns `associatedContextPacks[]` = `{ id, name, label, status,
  isPreloadedInSession }` (the packs attached to the agent) plus `configuration` (incl.
  `isMemoryGenerationEnabled`, `agentDescription`, `agentPlatform`, `agentType`,
  `contextDataSpace`, `profileDmos[]`, and `contextDataSources.dataGraphs[]`), top-level
  `dataspaceName`, `status`, and `createdBy/createdDate/lastModifiedBy/lastModifiedDate`.
  The description is read from `configuration.agentDescription` (a top-level `description` is
  tolerated on older payloads but is not canonical).
- **Context pack definition get** returns `associatedAgents[]` = `{ id, agentApiName,
  agentLabel, status, isPreloadedInSession }` (the agents using the pack), `contextPackStatus`
  (`Draft` | `Active`), `description`, `dataspaceName`, per-data-need
  `contextPackDataNeedStatus` + `error`, `version`, and `contextPackCreatedBy/CreatedDate/
  ModifiedDate/PublishedDate`.
- **Context pack definition list** items are summaries: name, label, dataspace, description,
  status, current-version id + modified date, and the API names of agents using the pack.
  There is no server `isRecommended`/ranking — compare client-side on status, dataspace match,
  description/data-need fit; never invent a recommendation badge.

Verify an attach from **both** sides: the agent's `associatedContextPacks[]` includes the
pack **and** the pack's `associatedAgents[]` includes the agent.

## Attach-time candidate filter: the agent's *effective* Profile DMO

The context-pack candidate filter does **not** key off the raw stored `configuration.profileDmos`,
because a User Agent stores none and an Enterprise agent registered with None stores none — matching
on the raw set would list zero packs for both. Instead derive an **effective Profile DMO** from the
agent's `agentType` and match each pack's single Profile DMO against it (match on the DMO
family/suffix, not a hardcoded API name, since DMOs are prefixed per data space — `ssot__User__dlm`
in `default`, `aix_User__dlm` in a custom space):

| Agent | `configuration` | Effective Profile DMO |
|-------|-----------------|-----------------------|
| User Agent | `agentType = USER_AGENT`, no `profileDmos` | the **User** DMO (`*User__dlm` suffix) |
| Enterprise, None | `agentType = ENTERPRISE_AGENT`, `profileDmos` empty/omitted | the base **Individual** DMO (`*Individual__dlm` suffix) |
| Enterprise, unified | `agentType = ENTERPRISE_AGENT`, `profileDmos = [{ name: <unified> }]` | that exact unified Individual DMO name |

This derivation is **attach-filter-only** — it does **not** change what `create`/`update` stores in
`profileDmos` (a User Agent still sends none; Enterprise+None still omits it; the base
`ssot__Individual__dlm` is still never a *selectable* profile object at registration). It only
decides which packs are listed as candidates for an existing agent.

## Bodies

### Create agent (`AgentInput`)
Top-level: `name` (Agent API Name — derive from Agent Name when omitted), `label` (Agent
Name), `dataspaceName` (Conversation Storage Data Space; `default` for "Managed for me").
**There is no top-level `description`, `apiName`, or `enabled` on the create body** — the
description lives in `configuration.agentDescription`. Everything else rides in
`configuration`:

- `isMemoryGenerationEnabled` — always sent; the create form has no toggle, so it is `true`.
- `agentDescription` — "What does this agent do?"; omit when empty.
- `agentPlatform` — canonical uppercase enum (`CLAUDE_AGENT_SDK`, `GOOGLE_ADK`, `LANGGRAPH`,
  `MICROSOFT_FOUNDRY`, `OPENAI_AGENTS_SDK`, `OTHER`); omit when unset.
- `agentType` — `USER_AGENT` or `ENTERPRISE_AGENT` (required).
- `contextDataSpace` — Context Data Space (required); **distinct from `dataspaceName`**.
- `profileDmos` — `[{ name }]`; offered for an Enterprise agent (its data space's unified
  Individual DMOs) and omitted for a User agent, for None, or when the space has no unified
  Individual DMO (the picker then shows only None). Never substitute the base
  `ssot__Individual__dlm` — it matches identity-resolution rules internally and is not a
  selectable profile object.
- `contextDataSources.dataGraphs` — `[{ name }]` by developer name; the form sends at most one,
  only when Context Data Space = Conversation Storage Data Space. An empty array means none.

```json
{
  "name": "Finance_Help_Agent",
  "label": "Finance Help Agent",
  "dataspaceName": "default",
  "configuration": {
    "isMemoryGenerationEnabled": true,
    "agentDescription": "Answers billing and payment questions for finance customers.",
    "agentPlatform": "CLAUDE_AGENT_SDK",
    "agentType": "ENTERPRISE_AGENT",
    "contextDataSpace": "default",
    "profileDmos": [{ "name": "UnifiedIndividual__dlm" }],
    "contextDataSources": { "dataGraphs": [{ "name": "Finance_Account_RT" }] }
  }
}
```

### Update agent (`PATCH`) — round-trip the whole `configuration`
```json
{
  "label": "Support Agent",
  "configuration": {
    "isMemoryGenerationEnabled": true,
    "agentDescription": "Who it helps and what a good answer looks like.",
    "agentPlatform": "CLAUDE_AGENT_SDK",
    "agentType": "ENTERPRISE_AGENT",
    "contextDataSpace": "default",
    "profileDmos": [{ "name": "UnifiedIndividual__dlm" }],
    "contextDataSources": { "dataGraphs": [{ "name": "Finance_Account_RT" }] }
  }
}
```
The PATCH **rewrites `configuration` from what it receives** — the association sub-fields
(`profileDmos`, `contextDataSources.dataGraphs`, `memoryCategories`) are set to exactly the
body's values. So always GET the agent first, start from its current `configuration`, and
overlay only the changed field; a bare `{ configuration: { isMemoryGenerationEnabled } }`
**wipes** the profile DMO and data graphs. Editable: `label`, `configuration.agentDescription`
(empty string clears it), `configuration.agentPlatform` (empty clears it), and
`configuration.contextDataSources.dataGraphs`. Do **not** change `name`, `dataspaceName`,
`configuration.agentType`, `configuration.contextDataSpace`, or `configuration.profileDmos` —
they are immutable (carry them forward unchanged).

### Create setup (`POST /ssot/agentic/setups`) — repair only
Do not call before create (create provisions setup). Use only when a get-agent returns
`ERROR` **and** get-setup for that space is also `ERROR`, **and** the user confirms.
```json
{ "enabled": true, "dataSpaceName": "default" }
```

### Replace associations (`AgentContextPackAssociationsInput`) — full desired state
The one write op for attaching/detaching packs is
`d360_agent_context_pack_definition_associations_replace` (PUT). Do not use any other
attach/associate op — writing to the wrong one silently takes no effect. The PUT **replaces the
whole set**, so it is a replace, not an append: always call
`d360_agent_context_pack_definition_associations_get` first, merge the user's selection into the
current set, then send the **complete** list. Sending only the new pack detaches everything else.
```json
{
  "contextPackNames": ["Initial_Business_Context", "Warranty_Returns"],
  "initialContextPack": "Initial_Business_Context"
}
```

## Status values

Agent and setup status: `ACTIVE` | `PROCESSING` | `ERROR` (`AgentContextStatusEnum`).
`PROCESSING` right after create is expected the first time a data space is set up — ask the
user to wait, then re-read; do not loop.

## Not available on Connect / MCP today

No public operation exists for these — do not invent one. Send the admin to the Data 360
Agent Setup UI:

- Available-dataspaces for setup (`/ssot/agentic/setup/available-dataspaces`)
- SDK templates (`/ssot/agentic/setup/sdk-templates/{platform}`)
- Test conversation (`/ssot/agentic/agent/{id}/test-conversation`)
- **Live retrieval test / preview for an ACE agent or context pack.** There is no ACE
  retrieval-test op. (`d360_retriever_playground_evaluate` exists but tests a Data 360
  *Retriever* object, not an ACE agent or pack — only route there if the user literally means
  a Data 360 Retriever.) For an agent/pack retrieval test, route to the Data 360 UI. The
  closest supported proxy is compiling the pack's data needs (validate → per-need
  `contextPackDataNeedStatus`), which is **not** a retrieval test with returned context/latency.
- Events (`/ssot/agentic/agent/{id}/events`)
- Change history / audit trail with before-after values; rollback / undo of a definition.
- Context-pack search / `isRecommended` ranking.
- A separate **template** entity — a "template" is just a context pack definition; its
  **Category** (Sales, Retail & Consumer Goods, Travel & Logistics, Manufacturing, Staffing,
  Uncategorized) is a UI note, **not** a Connect field. "Save as template only" = keep the
  definition `Draft` and do not activate. (Note: the agent's **Context Data Space**, **Agent
  Platform**, and **Agent Type** are *not* in this list — they are real `configuration` fields,
  see Bodies above.)

## Error signals

| Signal | Meaning |
|--------|---------|
| Permission error on a read | The MCP-bound user lacks agent-setup / Data Cloud app access. Stop before any write. |
| Not-found / unavailable on the agent-list op while identity + dataspace succeed | Feature likely gated on this org/version (Preview/pilot). Report plainly; do not route around MCP. |
| Get-agent "does not exist" | `INTERNAL_ERROR` "Agent Context not found" — the not-found signal, not an outage. Safe to create. |
| 409 / DUPLICATE on create | API name already taken — offer a `_v2`/`_prod` variant. |
| Agent `ERROR` after create | Read setup; re-create setup only if setup is `ERROR` and the user confirms. Do not redeploy kits. |
| Uncertain write (timeout / 5xx / lost response) | Stop and report. Do not replay the write — the server may have saved it. |
