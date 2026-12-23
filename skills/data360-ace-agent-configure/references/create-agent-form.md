# Create an agent — form fields, order, and verify

The full field-by-field registration spec for [Create an agent](../SKILL.md#create-an-agent).
The registration form order is fixed and matches the UI. Collect in as few turns as
possible. **Agent Name, Agent Type, Context Data Space, and Conversation Storage Data Space
are required**; for an **Enterprise Agent** a **User Profile Data Model Object** is also
required. Everything else is optional.

**First, before any schema discovery, ask for Agent Name, Agent API Name, and purpose
(fields 1–3) — this is the opening turn and nothing precedes it.** Do **not** run any `search`
or `execute` discovery (listing profile objects, data spaces, data graphs, existing agents) and
do **not** ask about pickers until the user has given the name and you have derived/confirmed the
API name. If the user named the agent type or platform up front, acknowledge it but still collect
name + API name + purpose before moving on; never skip them or defer them behind a schema lookup.
A missing name is a blocker, not something to fill in "in a moment" after discovery.

Nearly every form field maps to a real Connect field — most of them under `configuration`.
The only thing the form never sends is None/Loading placeholder values.

1. **Agent Name** (required). Display name, e.g. "Support Agent". Connect `label`.
2. **Agent API Name** (required). Connect `name`. Pattern `^[A-Za-z0-9][A-Za-z0-9_]*$`,
   max 60 chars, matched **case-insensitively** against existing agents; **immutable after
   Save**. Omitted → derive from Agent Name (spaces/hyphens → `_`, drop other chars, collapse
   repeats) and confirm the derived value.
3. **What does this agent do?** (optional — always offer a **Skip** option). Connect
   `configuration.agentDescription` (there is no top-level `description` on the body).
   **Skipped → send it as a blank string (`agentDescription: ""`)** — do not omit the field.
4. **Agent Platform** (optional picker — always offer a **Skip** option). One of Claude Agent SDK,
   Google ADK, LangGraph, Microsoft Foundry, OpenAI Agents SDK, Other. **A real field** →
   `configuration.agentPlatform`, sent as the canonical uppercase enum (`CLAUDE_AGENT_SDK`,
   `GOOGLE_ADK`, `LANGGRAPH`, `MICROSOFT_FOUNDRY`, `OPENAI_AGENTS_SDK`, `OTHER`).
   **Skipped → omit the field entirely from the request body (null / not present).**
5. **Agent Type** (required radio). **User Agent** or **Enterprise Agent**. **A real field**
   → `configuration.agentType` as the uppercase enum (`USER_AGENT` / `ENTERPRISE_AGENT`).
   **Immutable after Save.** This choice drives the User Profile and Real-Time Data Graph
   fields below — ask it before them.
6. **User Profile Data Model Object** — behaviour depends on Agent Type:
   - **Enterprise Agent.** **List the unified Individual** profile objects of the
     **Conversation Storage Data Space** and let the user pick, plus **None**; present labels
     only (never ask them to recall a name). A real pick →
     `configuration.profileDmos: [{ name: <dmo> }]`; **None → omit `profileDmos`** entirely.
     **If the space has no unified Individual DMO, None is the only option — set it to None and
     create the agent with no profile object**, exactly like the UI (the picker shows only
     None). **Never fall back to the base `Individual` object (`ssot__Individual__dlm`) at
     registration** — that is used only internally to match identity-resolution rules and is *not* a
     selectable profile object *for an agent's `profileDmos`* — and never invent a DMO name. (This
     ban is registration-only; the base Individual DMO **is** a valid Profile DMO to ground a
     *context pack* to, and is the effective match target for an Enterprise+None agent at attach
     time — see [context-pack-association.md](context-pack-association.md).) When None is used because
     nothing exists, say so plainly and mention that defining an Identity Resolution ruleset would
     create one later.
   - **User Agent → not applicable.** The field is disabled and nothing is sent; do not ask
     for it or put `profileDmos` on the body.
7. **Context Data Space** (required picker — no Skip). The data space context packs and business
   context come from. **A real field** → `configuration.contextDataSpace`. **Immutable after Save.**
   **It is not `dataspaceName`.** **Always list the org's data spaces and let the user pick** from
   that list; the default data space (`default`) is preselected, so a user who just accepts the
   default still gets `default`. Never ask them to recall a name.
8. **Conversation Storage Data Space** (required — no Skip). Connect top-level `dataspaceName`.
   **Immutable after Save.** "Managed for me (Recommended)" = `default`, preselected. This space
   scopes **both** the User Profile object list **and** the Real-Time Data Graph list. **Always
   list the org's data spaces** (with "Managed for me (Recommended)" offered as the default) and
   let the user pick.
9. **Real-Time Data Graph** (optional, single pick — always offer **None / Skip**). A
   customer-created real-time data graph attached as context →
   `configuration.contextDataSources.dataGraphs: [{ name }]` (by developer name; this form sends
   at most one). **List the available real-time data graphs and let the user pick one**, with
   **None** as a selectable option; the pick list is scoped to the **Conversation Storage Data
   Space** and **filtered by Agent Type**:
   - **User Agent** → graphs rooted on the **User** DMO (employee profile graphs).
   - **Enterprise Agent** → graphs rooted on the **Individual** DMO (consumer profile graphs).
   The platform's out-of-the-box agentic graphs are **excluded**; only customer real-time graphs
   appear. **None / Skipped → omit `contextDataSources.dataGraphs`** (send no data graph).
   **Gate:** this field is only asked when **Context Data Space = Conversation Storage Data Space**.
   If they differ, the field is disabled and None is sent — tell the user that matching the two
   data spaces is the prerequisite. If the space has no graph for this type, the field is
   empty/disabled (that is normal, not an error).

Memory extraction is **not asked at create** — the form has no toggle and the create always
sends `configuration.isMemoryGenerationEnabled: true`. Turning it off is a separate
[Enable context and memory](../SKILL.md#enable-context-and-memory) step. **It is not a form field, so do
not list it as a field row in the create confirmation summary** (that implies it was set or is
settable here). It is fine to mention memory once, in prose, only if the user asks about it — as
a note that the platform always enables it at create and it can be turned off later — but keep it
out of the field table.

**Order of asks:** Agent Name + API Name + purpose **first, together, as the opening turn**;
then Platform + **Agent Type** (pickers — Type first drives what follows); then Context +
Conversation Storage data spaces (after one dataspace list); then — after the storage pick — the
User Profile object (Enterprise only) and the Real-Time Data Graph (only when the two data spaces
match). **Do not list or discover data spaces, profiles, graphs, or existing agents — and do not
ask any picker — before you have the Agent Name, the confirmed API Name, and the purpose (or an
explicit Skip on purpose).** Knowing the Agent Type is not enough to start schema discovery; the
name and API name come first. If you catch yourself about to call a `search`/`execute` to look up
profile objects or graphs while the agent still has no name, stop and ask for the name instead.

**Optional fields are always skippable.** For purpose, Agent Platform, and Real-Time Data Graph,
present a clear **Skip** (or **None**) option alongside the real choices so the user can move on
without supplying a value — never block the create on an optional field. The required fields
(Agent Name, Agent Type, Context Data Space, Conversation Storage Data Space, and — for an
Enterprise agent — User Profile object) have no Skip. Honor the documented skip behavior per
field: **purpose skipped → `agentDescription: ""`** (blank string, still sent); **Agent Platform
skipped → omit `agentPlatform`** (not present in the body); **Real-Time Data Graph None/skipped →
omit `contextDataSources.dataGraphs`**.

**Preflight + uniqueness (reads only).** Confirm identity, the dataspace list, and that
the agent-list/get op reaches the API. Then get the agent by the chosen API name: a
match = already registered (report it and offer association); not-found = free to create.
A missing agent surfaces as an `INTERNAL_ERROR` "Agent Context not found", **not** a 404 —
treat that as "does not exist", not an outage.

**Confirm, then create once.** Show every field and the immutability warnings (API name,
Agent Type, Context Data Space, and Conversation Storage Data Space). On an explicit yes,
`execute` the agent **create** op.
The create also provisions setup for the conversation space — do **not** pre-create setup.
Then **stop**; do not associate packs in the same turn.

**Verify.** Get the agent by the API name returned from create (not the id — the path
resolves API names only). Report status:

| Status | Say / do |
|--------|----------|
| `ACTIVE` | Ready. Offer to associate context packs or view the agent. |
| `PROCESSING` | Normal the first time for a data space. Ask them to wait and retry the get. Do not poll in a loop. |
| `ERROR` | Read setup for the Conversation Storage space; if setup is also `ERROR`, re-create setup **only after the user confirms**, then get the agent once more. |

See [lifecycle.md](lifecycle.md) for the create + setup-repair detail and the
`configuration` body shape.
