# Agent lifecycle detail — create, setup repair, and association

All operations run through the Data 360 MCP facade (`search` → `payload_examples` →
`execute`). This file expands the create and setup-repair flow and the association merge
rule. The operation/REST contract is in [connect-api-spec.md](connect-api-spec.md).

## Create provisions setup — do not pre-create it

`POST /ssot/agentic/agent` (the create op) also sets up the Conversation Storage data space.
So:

- Do **not** read or create setup before create.
- Do **not** check datakit `last-deployment-status`.
- The **first** agent in a brand-new data space can sit in `PROCESSING` while setup finishes.
  That is expected, not a failure.

## Verify-after-create

Get the agent by the API name returned from create (`name`), never the `id`.

- `ACTIVE` → ready. Offer association or view.
- `PROCESSING` → ask the user to wait, then re-read once when they say so. Never poll in a
  loop.
- `ERROR` → read setup for the Conversation Storage space:
  - If setup is `ACTIVE`/`PROCESSING` → the error is elsewhere; surface the agent body and
    stop.
  - If setup is also `ERROR` → re-create setup **only after the user confirms**, with body
    `{ "enabled": true, "dataSpaceName": "<space>" }`, then get the agent once more and
    report. Do not redeploy datakits.

## The `configuration` object

Most of the form lands in `configuration` on create:

- `isMemoryGenerationEnabled` — always sent. The create form has no toggle, so it is `true`;
  Off is only reachable through the Enable context and memory update step (see SKILL.md).
- `agentDescription` — "What does this agent do?"; optional/skippable. **On create, skipped →
  send a blank string (`""`), not omitted.** (On update, an empty string clears it.)
- `agentPlatform` — canonical uppercase enum (`CLAUDE_AGENT_SDK`, `GOOGLE_ADK`, `LANGGRAPH`,
  `MICROSOFT_FOUNDRY`, `OPENAI_AGENTS_SDK`, `OTHER`); optional/skippable. **Skipped/unset → omit
  the field from the body (null / not present).**
- `agentType` — `USER_AGENT` or `ENTERPRISE_AGENT` (required).
- `contextDataSpace` — Context Data Space (required); **distinct from top-level `dataspaceName`**.
- `profileDmos` — `[{ "name": "<UnifiedProfile__dlm>" }]`; offered for an Enterprise agent and
  omitted for a User agent, for None, or when the storage space has no unified Individual DMO
  (the picker shows only None then). Never substitute the base `ssot__Individual__dlm`.
- `contextDataSources.dataGraphs` — `[{ "name": "<developerName>" }]`; the form sends at most
  one, and only when Context Data Space = Conversation Storage Data Space.

### Field dependencies (driven by Agent Type and the two data spaces)

- **User Profile object:** Enterprise agent → chosen from the **Conversation Storage Data
  Space's** unified Individual DMOs, or None; when the space has none, the only option is None
  and the agent is created with no profile object (never the base `Individual` object). User
  agent → disabled and not sent.
- **Real-Time Data Graph:** scoped to the **Conversation Storage Data Space** and filtered by
  Agent Type — User agent sees **User**-DMO (employee) graphs, Enterprise agent sees
  **Individual**-DMO (consumer) graphs. Attachable only when **Context Data Space =
  Conversation Storage Data Space**; otherwise the picker is disabled and None is sent. Empty
  list for a type/space is normal.
- Both lists re-fetch and reset when the Conversation Storage Data Space changes.

### Update rewrites `configuration` — round-trip it

The update PATCH **overwrites `configuration` with exactly what the body carries**, so the
association sub-fields (`profileDmos`, `contextDataSources.dataGraphs`, `memoryCategories`) are
replaced, not merged. On any edit:

1. GET the agent and read its current `configuration`.
2. Start the new `configuration` from the current one — carry `profileDmos`,
   `contextDataSources.dataGraphs`, `memoryCategories`, `agentType`, and `contextDataSpace`
   forward unchanged.
3. Overlay only the field the user changed (e.g. `isMemoryGenerationEnabled`, `agentDescription`,
   `agentPlatform`, or the data graph set).

Sending a bare `{ configuration: { isMemoryGenerationEnabled: true } }` **wipes** the profile
DMO and data graphs — the same full-desired-state trap as association replace, one level down.

## Immutable after Save

- **Agent API Name** (`name`).
- **Agent Type** (`configuration.agentType`).
- **Context Data Space** (`configuration.contextDataSpace`).
- **Conversation Storage Data Space** (`dataspaceName`).
- **User Profile object** (`configuration.profileDmos`).

Warn the user about the API name, Agent Type, and both data spaces before the create
confirmation. If they later want a different value for any of these, that is a new agent, not
an edit — carry them forward unchanged on every update.

## Association is full desired state

The replace-associations op (PUT) overwrites the agent's entire association set — it does
not append. The safe pattern:

1. Get the current associations.
2. Merge them with the user's selection into the complete intended set.
3. Confirm the final set with the user.
4. Replace with the full `contextPackNames` list (plus `initialContextPack` when one is
   designated).
5. Re-read to verify.

Associating blind (sending only the new picks) silently drops every existing association —
always merge first.

## Hand-offs

- Authoring the context pack Markdown → `sf-d360-context-pack-author`.
- SDK install, live test conversation, events → Data 360 Agent Setup UI (no Connect/MCP
  surface).
