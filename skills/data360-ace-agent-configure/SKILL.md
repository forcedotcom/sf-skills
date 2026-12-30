---
name: data360-ace-agent-configure
description: "Register and manage Salesforce Data 360 ACE (Agentic Context Engine) agents end to end — create/register, list and view, edit, deregister, enable context and memory (with a readiness check), and attach business context packs — all through the Data 360 MCP server. Use when the user wants to register, create, onboard, view, list, edit, update, deregister, delete, or set up an ACE / Data 360 / Agentic Context agent; enable or check context and memory readiness for an agent; or find, compare, attach, or verify context packs on an agent. Do NOT use for authoring or activating the context pack Markdown itself (that is sf-d360-context-pack-author) or for Agentforce Agent Script."
metadata:
  version: "1.5.0"
  minApiVersion: "68.0"
  maxApiVersion: "68.0"
  accessCheck: "CDP.userCanAccessCustomerDataCloudAPI || CDP.orgHasRemoteGeniePlatform"
---

# Manage Data 360 ACE agents

Register and manage ACE (Agentic Context Engine) agents through their whole
lifecycle — **create, list/view, update, delete, and context-pack association** —
in one skill. Everything runs through the **Data 360 MCP server** (`search` →
`payload_examples` → `execute`); there is no CLI, no script, and no hand-built
HTTP. The MCP server owns credentials and org binding, so you never see a token,
alias, or instance URL.

This skill manages the **agent registry and its setup**. It does **not** author
the business context pack Markdown — that is `sf-d360-context-pack-author`. SDK
install, live test conversation, and event monitoring have no Connect/MCP surface
today; send the admin to the Data 360 Agent Setup UI for those.

## Behavior guidelines

- **Be a consultant, not an API.** This skill replaces a multi-screen UI. Ask for
  what you need in plain language; never show the user operation names, payloads,
  HTTP paths, status codes, org usernames, or instance URLs.
- **Discover, then present.** Before asking the user to choose a data space, profile
  object, agent, or context pack, read the real options from the org through the
  MCP server and present them as a short labeled list — never ask them to recall a
  name from memory. Summarize to the few fields that matter; never paste raw JSON.
- **Confirm before every write.** Create, update, delete, and association each change
  the org. Show what will change and get an explicit yes before the `execute` write.
  Treat them as **separate** confirmations — never chain a create into a compile, an
  update, or an association automatically.
- **Never invent.** Do not fabricate an agent name, data space, profile object,
  context pack, or a request/response field. If a required value is unset and you
  cannot resolve it unambiguously, stop and ask, surfacing the real options.
- **Stop on uncertainty.** If a write returns an uncertain outcome (timeout, lost
   response, server error), stop and report it. Do not replay a mutating call — the
   server may have saved it. A read can be re-run; a write cannot.

These expand into the full shared behavior contract — outcome-first, reuse state, present
choices, confirm-before-write, read-before-retry, no-invent / route-honestly, verify both
sides, prerequisites and identity. See
[references/behavior-contract.md](references/behavior-contract.md); it is the same contract
every skill in this suite follows.

## The MCP facade is the only transport

All org operations use the Data 360 MCP server's three facade tools. The configured
server name varies by client and environment, so use the **bare** facade names
rather than inventing a server prefix (the literal names may surface as
`mcp__<server>__execute`, etc.):

- **`search`** — discover the agent / data-space / context-pack operations by intent
  (e.g. "agentic agent create", "data spaces", "profile data model objects",
  "context pack associations").
- **`payload_examples`** — retrieve the live input schema and any curated example for
  an underlying `d360_*` operation before you call it.
- **`execute`** — invoke the underlying `d360_*` operation with its parameters.

Discover the exact `d360_*` operation names at run time with `search`; **do not
hardcode an operation name** this skill cannot confirm against the live facade. If an
operation this skill expects is not surfaced by `search`/`payload_examples`, treat
the capability as unavailable and say so — never fall back to the CLI or a
hand-constructed Connect path. The operations this skill relies on, and the Connect
REST contract they map to, are catalogued in [connect-api-spec.md](references/connect-api-spec.md).

## Prerequisites

Verify these through the MCP server before promising anything org-specific. See
[prerequisites.md](references/prerequisites.md) for the full checklist and how to
report a failure.

1. **The Data 360 MCP server is connected.** Its `search`/`payload_examples`/`execute`
   tools are available in this session. If not, you cannot manage agents — say so.
2. **You are on the right org.** The MCP binding is one org per session. **When this
   skill runs inside an org runtime (coworker/Hive/Agentforce), that binding is the
   execution org — use it; do not ask the customer to name or confirm an org id.**
   Verify identity explicitly only when the user named a specific org that could
   differ from the binding: run a read-only identity op and compare the first 15
   chars of the org id, and if they differ, stop and ask them to point the MCP server
   at the right org.
3. **Data Cloud is enabled with at least one data space.** A dataspace-list op returns
   a space. An empty/failed list means Data Cloud is not enabled — stop and say so.
4. **The agentic ACE capability is reachable.** An agent-list op returns (not a
   permission or unavailable error). A permission error = the user lacks agent-setup /
   Data Cloud app access. A not-found/unavailable response can mean the feature is
   gated on this org or API version (Preview/pilot) — report it plainly; do not route
   around the MCP facade.

## Routing — which operation

Figure out the user's intent and run only that path. If the intent is unclear, ask
once with a short picker (Create / View / Edit / Deregister / Enable context & memory /
Attach context packs).

| Intent | Section |
|--------|---------|
| Register / create / onboard an agent | [Create an agent](#create-an-agent) |
| List / view / inspect agents | [View agents](#view-agents) |
| Edit / update / change an agent | [Update an agent](#update-an-agent) |
| Deregister / delete / remove an agent | [Delete an agent](#delete-an-agent) |
| Enable context & memory / check readiness for an agent | [Enable context and memory](#enable-context-and-memory) |
| Find / compare / attach / verify context packs on an agent | [Attach a context pack](#attach-a-context-pack) |
| Author or activate the context pack Markdown itself | hand off to `sf-d360-context-pack-author` |

Do not run a different section's writes from the one the user asked for. "View" never
writes; "enable" never attaches; "attach" never authors a pack; and so on. Each step is a
separately confirmed write — see [behavior-contract.md](references/behavior-contract.md).

## Create an agent

Registration collects a fixed, UI-ordered form over as few turns as possible. **Agent Name,
Agent Type, Context Data Space, and Conversation Storage Data Space are required**; an
**Enterprise Agent** also requires a **User Profile Data Model Object**. Everything else is
optional and skippable.

**Ask for Agent Name, Agent API Name, and purpose first, as the opening turn — before any
`search`/`execute` discovery or any picker.** A missing name is a blocker; never defer it behind
a schema lookup. Derive the API name from the Agent Name if omitted and confirm it (immutable
after Save). Agent Type is asked before the User Profile and Real-Time Data Graph fields because
it drives them.

**Preflight (reads only), confirm, create once, verify.** Get the agent by the chosen API name
first: a match = already registered (offer association); not-found = free to create (a missing
agent surfaces as `INTERNAL_ERROR` "Agent Context not found", not a 404). Show every field with
the immutability warnings and, on an explicit yes, `execute` the create op — then **stop** (do
not associate packs in the same turn). Verify by getting the agent by its returned API name and
report status: `ACTIVE` = ready; `PROCESSING` = normal first time, ask them to wait and retry the
get (do not poll); `ERROR` = read setup and, on confirm, re-create setup.

The full field-by-field spec — every Connect mapping, the skip/omit behavior per field, the exact
order of asks, and the preflight/confirm/verify detail — is in
[create-agent-form.md](references/create-agent-form.md). The `configuration` body shape and
setup-repair detail are in [lifecycle.md](references/lifecycle.md).

## View agents

Read-only — never write here.

1. List agents. Show each as **API name, data space, status, purpose** (say "No purpose"
   when `description` is empty). Empty list → say none exist and offer to create one.
2. Ask which agent to open; wait for the pick (do not open one on your own).
3. Get the agent **by API name**. Show every field the body returns; do not drop unknown
   keys. Not-found → say so and return to the list.
4. On request, list the agent's context-pack associations, and get one pack by id if they
   want its detail.

## Update an agent

Editable fields and their Connect mappings:

| Field | Connect field |
|-------|---------------|
| Agent Name | `label` |
| What does this agent do? | `configuration.agentDescription` (empty string clears it) |
| Agent Platform | `configuration.agentPlatform` (uppercase enum; empty clears it) |
| Real-Time Data Graph | `configuration.contextDataSources.dataGraphs` (replaces the set; empty clears) |
| Memory Extraction | `configuration.isMemoryGenerationEnabled` (see [Enable context and memory](#enable-context-and-memory)) |

**Immutable — never send on an update:** Agent API Name (`name`), Agent Type
(`configuration.agentType`), Context Data Space (`configuration.contextDataSpace`),
Conversation Storage Data Space (`dataspaceName`), and the User Profile object
(`configuration.profileDmos`).

**The PATCH rewrites `configuration` from what it receives — round-trip, never send a bare
field.** The update op overwrites the whole `configuration` object, so the association-style
sub-fields (`profileDmos`, `contextDataSources.dataGraphs`, `memoryCategories`) are set to
exactly what the body carries. Sending only `{ configuration: { isMemoryGenerationEnabled } }`
would **wipe** the agent's profile DMO and data graphs. Always:

1. Resolve the agent (by named API name, or list → pick).
2. **Get current values**, including the full `configuration`, and show them.
3. Build the new `configuration` by **starting from the current one** (carry `profileDmos`,
   `contextDataSources.dataGraphs`, `memoryCategories`, `agentType`, `contextDataSpace`
   forward unchanged) and overlaying only the fields the user changed. Collect only the
   changed fields from the user; confirm the diff.
4. `execute` the **update** op with `label` + the full round-tripped `configuration`, then get
   the agent and report the new values.

## Delete an agent

Deregister removes the registry from the Agent Context Engine. It **cannot be
recovered** (the same agent can be registered again later).

1. Resolve the agent (by named API name, or list → pick).
2. Get the agent and show it. Not-found → say so and stop.
3. **Confirm destructively.** Title: "Deregister `<label>`?" with the
   not-recoverable warning. Only an explicit yes proceeds; cancel stops without a write.
4. `execute` the **delete** op by API name. Verify with a get — a not-found result is
   success.

## Enable context and memory

Prepare an **already-registered** agent to use context and memory, after a readiness check.
"Context and memory" maps to the agent's setup being healthy plus
`configuration.isMemoryGenerationEnabled` on the agent. There is no separate "enable context"
op — context readiness is the agent + setup being `ACTIVE`; memory is the config flag.

**Readiness check first (reads only).** The user often asks to "check readiness and show
blockers" or "understand what this will enable" *before* any change. Do that without writing:

1. Resolve and get the agent (by named API name, or list → pick). Not-found → offer create.
2. Report **context readiness** from status:
   - Agent `ACTIVE` → context is ready.
   - Agent `PROCESSING` → setup is still finishing; ask the user to wait and re-read. Not a
     blocker to fix, a state to wait out.
   - Agent `ERROR` → read setup for the Conversation Storage space. If setup is also `ERROR`,
     that is the blocker; offer the setup repair (create setup) **only on explicit confirm**.
3. Report **memory status** from `configuration.isMemoryGenerationEnabled` (On / Off).
4. State plainly **what enabling will do** (memory extraction begins generating conversation
   memory; context becomes usable once the agent is `ACTIVE`) and what the prerequisite is
   (a healthy setup). Recommend the next step.

**Enable, on confirmation.** Only if the user wants memory turned on and it is currently Off:

5. Confirm the single change (Memory Extraction Off → On).
6. `execute` the agent **update** op, setting `configuration.isMemoryGenerationEnabled: true`.
   Follow the [Update an agent](#update-an-agent) round-trip rule: start from the agent's
   current `configuration` (carrying `profileDmos` and `contextDataSources.dataGraphs`
   forward) and overlay only the memory flag — the PATCH rewrites `configuration`, so a bare
   `{ isMemoryGenerationEnabled: true }` would wipe the profile DMO and data graphs. Do not
   send the immutable top-level fields (`name`, `dataspaceName`).
7. Get the agent and read back the final state: status and the memory flag. If the user's
   goal was "ready for Context Pack attachment," confirm context is `ACTIVE` + memory set, then
   **offer** [Attach a context pack](#attach-a-context-pack) as a separate step — do not attach
   automatically.

This section never attaches a pack and never authors one.

## Attach a context pack

Find, compare, choose, and attach an active context pack to an agent, then verify both sides.

**Use exactly one write op: `d360_agent_context_pack_definition_associations_replace`** (alias
`d360_agent_associations_replace`). It is **full desired state — it replaces the whole set and
does not append**, and it is the single lever for *every* association change (attach, detach, and
setting/clearing the starter `initialContextPack`). So **read the current set first with
`d360_agent_context_pack_definition_associations_get` and send it back plus your change**, or the
ones you omit are detached. Do **not** use any other attach/associate op.

**Re-read with `..._associations_get` immediately before you build the desired set and again
immediately after the replace returns — on the *same* turn, every time**, including a quick
follow-up like "now also add X" or "mark Z as the starter." Never answer "what is attached / which
is the starter" from a list shown earlier; a write may have changed it. This overrides the general
"reuse verified conversation state" guidance ([behavior-contract.md](references/behavior-contract.md) §2)
for association state specifically.

**Filter candidates to the agent's *effective* Profile DMO.** A pack is grounded to exactly one
Profile DMO; the agent may carry no usable `profileDmos`, so match on an effective DMO derived
from the agent's **type** — User Agent → the **User** DMO; Enterprise+None → the base
**Individual** DMO; Enterprise+unified → that specific unified DMO — compared by family/suffix,
not a hardcoded name. Only `Active` packs in the agent's data space that match are attachable; an
empty result hands off to `sf-d360-context-pack-author` (naming the Profile DMO to ground to).
Never attach a mismatch or invent a recommendation badge. A live ACE **retrieval test** has no
Connect/MCP surface — route to the Data 360 Agent Setup UI; do not claim to have run one.

The full step-by-step procedure — the effective-Profile-DMO table, candidate presentation,
merge-don't-replace, and both-sides verification — is in
[context-pack-association.md](references/context-pack-association.md). Not-found agent → hand off
to [Create an agent](#create-an-agent); `ERROR` agent → [Enable context and memory](#enable-context-and-memory) first.

## Deliver and report

State what happened plainly. Keep machinery out of the message. Report the stage reached
and the honest status — never convert a facade-accepted response, a timeout, or an empty
result into success. Point the admin to the Data 360 Agent Setup UI for SDK install, live
test conversation, and events, which have no Connect/MCP surface.

<!-- skill-validate: ignore-start -->
<!-- codey:operations start -->
## Operations Reference

Operations this skill uses — routing and dependency reference.

| Operation | Purpose | Status | Call | Depends on |
|-----------|---------|--------|------|------------|
| `list-data-spaces` | discovery | — | `GET /services/data/v{version}/ssot/data-spaces` | — |
| `list-identity-resolutions` | discovery | — | `GET /services/data/v{version}/ssot/identity-resolutions` | `list-data-spaces` |
| `list-data-model-objects` | discovery | — | `GET /services/data/v{version}/ssot/data-model-objects` | `list-data-spaces` |
| `list-data-graphs` | discovery | — | `GET /services/data/v{version}/ssot/data-graphs/metadata` | `list-data-spaces` |
| `list-agents` | read | — | `GET /services/data/v{version}/ssot/agentic/agents` | — |
| `get-agent` | read | — | `GET /services/data/v{version}/ssot/agentic/agent/{agentIdOrApiName}` | — |
| `create-agent` | write | — | `POST /services/data/v{version}/ssot/agentic/agent` | `list-data-spaces`, `get-agent` |
| `update-agent` | write | — | `PATCH /services/data/v{version}/ssot/agentic/agent/{agentIdOrApiName}` | `get-agent` |
| `delete-agent` | delete | — | `DELETE /services/data/v{version}/ssot/agentic/agent/{agentIdOrApiName}` | `get-agent` |
| `get-agent-setup` | read | — | `GET /services/data/v{version}/ssot/agentic/setups/{dataSpaceName}` | `list-data-spaces` |
| `create-agent-setup` | write | — | `POST /services/data/v{version}/ssot/agentic/setups` | `get-agent-setup` |
| `list-context-pack-definitions` | discovery | — | `GET /services/data/v{version}/ssot/agentic/context-pack-definitions` | — |
| `get-context-pack-definition` | read | — | `GET /services/data/v{version}/ssot/agentic/context-pack-definitions/{contextPackIdOrName}` | `list-context-pack-definitions` |
| `replace-agent-associations` | write | — | `PUT /services/data/v{version}/ssot/agentic/agent/{agentIdOrApiName}/context-pack-definition-associations` | `get-agent-associations`, `get-context-pack-definition` |
| `gap-sdk-install` | delegate | — | — | — |
| `gap-test-conversation` | delegate | — | — | — |
| `get-agent-associations` | read | — | `GET /services/data/v{version}/ssot/agentic/agent/{agentIdOrApiName}/context-pack-definition-associations` | `get-agent` |
| `gap-events-and-audit` | delegate | — | — | — |
<!-- codey:operations end -->
<!-- skill-validate: ignore-end -->
