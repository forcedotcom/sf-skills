---
name: service-helpagent-coordinate
description: "Use to set up, configure, ground, or go live with a Salesforce Help Agent (an Agentforce Service Agent in Service Cloud) via a guided four-checkpoint flow. Use whenever a user says any of: set up / create / build / add a help agent, service agent, or support chat agent; add or embed a chat widget on a website or Experience Cloud / LWR site; put a help agent on a channel (web chat, voice, phone, SMS, WhatsApp, help portal); ground a help agent on Salesforce Knowledge; or wants an AI to answer customer questions, manage support cases, and escalate to a human. The right skill even when the request names only one part or references help-agent-spec.md or the Agentforce Quick Setup wizard. DO NOT TRIGGER when authoring a brand-new agent with no Help Agent lineage (use agentforce-generate), configuring OAuth/ECAs (use integration-connectivity-connected-app-configure), or only deploying metadata (use platform-metadata-deploy)."
allowed-tools: Read Write Edit Glob Grep WebFetch AskUserQuestion TodoWrite
metadata:
  version: "1.0"
  domains: ["Service", "Agentforce", "Experience"]
  minApiVersion: "68.0"
  relatedSkills:
    - "agentforce-generate"
    - "integration-connectivity-connected-app-configure"
    - "platform-metadata-deploy"
    - "service-knowledge-enablement-orchestrator-configure"
---

# service-helpagent-coordinate: Service Cloud Help Agent, guided setup

Set up a **Service Cloud Help Agent** (Agentforce Service Agent) on a Salesforce org with the same Connect APIs the Help Agent setup page uses, through the MCP `dispatch` tools; do **not** author a new agent primitive.

## Why this skill exists

The Help Agent is created from the official template through `POST /connect/self-service/setup/helpAgent`. `assets/help-agent-spec.md` is the guided flow around that call.

## Scope

**In scope:**
- Guided, four-checkpoint Help Agent setup (identity → grounding → channel → go-live)
- Knowledge grounding for the agent's smart-search subagent
- Channels: Web Chat, Help Portal, Voice, SMS and WhatsApp, plus a new Experience Cloud site with the chat on it
- Readiness checks (feature enablement, licence seats)

**Out of scope — not handled here; tell the user which skill covers it:**
- OAuth / External Client App setup → `integration-connectivity-connected-app-configure`
- Raw agent authoring with no Help Agent lineage → `agentforce-generate`

## Prerequisites

- **The Salesforce Headless 360 MCP connector, connected to the target org.** `describe` serves this skill's steps, and `dispatch` and `dispatch_readonly` make every org call in it; no Salesforce CLI is needed on any path.
- **A Salesforce org with the required features enabled (or enable-able):** Agentforce, Einstein Generative AI, Knowledge, Experience Cloud, Data Cloud and Self-Service Concierge. Any org shape that meets this bar works: production, sandbox, scratch or Developer Edition. The readiness check in `assets/help-agent-spec.md` §4.0 detects each feature and enables what can be enabled; it stops with a clear message if a required capability is missing and cannot be turned on.

## What runs where

Every channel runs through this skill's MCP tools, with no Salesforce CLI. Only Knowledge enablement goes to a sibling skill (`service-knowledge-enablement-orchestrator-configure`).

| Channel | Reference | Calls |
|---|---|---|
| Web Chat (own website or new LWR site) | `references/channel-web-chat.md` | enhanced-chat create, escalation flow and route, site create |
| Help Portal | `references/channel-help-portal.md` | two enhanced-chat deployments, site create, Agentforce Orchestrator create, binding records |
| Voice | `references/channel-voice.md` | voice channel create, attach, outbound flow, agent script |
| SMS, WhatsApp | `references/channel-messaging.md` | channel list, attach or SMS convert, escalation route |
| Web Chat on an existing Experience Cloud site, and every other channel type | none | No API; manual follow-up (see "What has no API") |

---

## Workflow

Read `assets/help-agent-spec.md` first — it is the authoritative flow and is intentionally kept small. **Do not pre-load the rest.** The heavy or conditional material is split into `references/` and read only when the flow reaches it. Read only the channel file from "What runs where" that matches the user's selection. Then run the interactive setup **without one-shotting**: walk the user through four checkpoints in order, waiting for a reply at each.

### Readiness check (silent, MANDATORY)
0. **Production guard.** `dispatch_readonly` with `method: "GET"`, path `/services/data/v68.0/query`, `q` = `SELECT Name, IsSandbox, OrganizationType, TrialExpirationDate FROM Organization`. Every `dispatch_readonly` call in this flow passes `method: "GET"` and runs SOQL through that path; without the method the call is rejected. If `IsSandbox` is false and `TrialExpirationDate` is null, treat the org as production (Developer Edition orgs land here too). Before the first write, tell the user once which org this is and what the setup changes there (feature enablement, a new agent and agent user, a messaging channel and deployment), and ask for explicit confirmation. A sandbox or scratch org needs no extra confirmation.
1. **Detect** features with `dispatch_readonly` `GET /services/data/v68.0/connect/service/agent-deployment/prerequisites` (the Quick Setup wizard's own check). It reports `agentforce`, `dataCloud`, `digitalExperiences` and `omniChannel`. Knowledge is checked at Checkpoint 2; Self-Service Concierge is not reported here; step 4 checks it.
2. **Enable what is off** with `dispatch` `POST .../agent-deployment/prerequisites` `{"mode": "custom", "features": ["<each false feature>"]}` after the user agrees. Data Cloud provisions in the background: offer to enable and come back later, or wait now. If a feature cannot be enabled, name it and stop.
3. **Verify licence seats** with `dispatch_readonly` (`method: GET`, path `/services/data/v68.0/query`, `query_params: {"q": "SELECT MasterLabel, TotalLicenses, UsedLicenses FROM PermissionSetLicense WHERE DeveloperName IN ('AgentforceServiceAgentUserPsl','GenieDataPlatformStarterPsl','EinsteinGPTPromptTemplatesPsl')"}`). For each, `UsedLicenses < TotalLicenses` must hold; if any is full, stop and name it.
4. **Check Self-Service Concierge and your access** with `dispatch_readonly` `GET /services/data/v68.0/connect/self-service/setup/agentOrchestrator`. This read has the same two access checks as the Checkpoint 1 create call: Concierge is on for the org, and the user can manage the Agentforce orchestrator. An access error here means the create would fail too. Say which check failed and stop before any write.

Do **not** create an Einstein Agent User or assign its base permission sets by hand. `createHelpAgent` (Checkpoint 1) creates a dedicated agent user (profile "External Einstein Agent User", permission set group `AgentforceServiceAgentUserPsg`, plus the agent's own `…_Permissions` set) and publishes and activates the agent, so there is no separate publish step.


### Recognizing where the user is entering

**Checkpoint 1 (agent identity) and Checkpoint 3 (channel) must always be confirmed with the user in the current conversation — never inferred from a previous session, a compacted summary, or skill arguments.** These are decisions the user owns; acting on stale context from a prior run will configure the wrong agent or the wrong channel.

If the user's opening message *in the current conversation turn* explicitly names the agent and/or channel (e.g. "set up Master Yoda on Web Chat"), accept those as the inputs and confirm them before proceeding. If not stated in the current turn, ask.

The org is the one the MCP server is connected to; there is no alias to choose. Name it to the user from the production-guard query before the first write.

**Do not assume every run starts at Checkpoint 1.** Read the opening prompt and enter at the right checkpoint: identity decided → Checkpoint 2 (grounding); grounding done → Checkpoint 3 (channel). When the prompt explicitly names or implies a later checkpoint (e.g. "set up the grounding", "wire up the web chat channel") — and states or clearly implies prior checkpoints are already done — accept those prior checkpoints as established, enter scoped at the named checkpoint, and produce a settled-facts report for it. Do NOT force a full guided-identity re-confirmation, do NOT restart at Checkpoint 1, and do NOT demand in-conversation re-confirmation of prior decisions. Values the prompt supplies for the entered checkpoint (audience → `authMode`, named site, categories) are decided, not questions to re-ask.

If the opening prompt names **Voice / phone / telephony / IVR**, read `references/channel-voice.md` and follow it from the top of Checkpoint 3 as the Voice branch.

### Checkpoint 1 — Meet Your Agent
Ask for four things (offer these exact defaults so the guided-decision report can enumerate them without loading `assets/help-agent-spec.md`):
1. **Agent Name** — default `Help Agent`. Ask for the name only: the API generates the DeveloperName (`HelpAgent_<number>`).
2. **Language** — default `en_US`.
3. **Welcome Greeting** — default `"Hi, I'm {Agent Name}. How can I help you today?"`.
4. **Tone** — default `"calm, patient, friendly service agent — warm but professional, short sentences, never robotic."`

When the opener names Q&A / case management / human escalation, note that these map to the template agent's subagents (Agent Router → CustomerVerification, CaseManagement, SmartSearchAssistance, FeedbackManager, EscalationWithFeedback, OffTopic) — do not invent a different design.

**Check for an existing agent first.** Before creating, `dispatch_readonly` SOQL `SELECT Id, DeveloperName, MasterLabel FROM BotDefinition WHERE MasterLabel = '<Agent Name>'`. If a row comes back, the agent already exists (often from an earlier run): offer to reuse it (capture its `Id` as `agentId` and its `DeveloperName`, then skip the create call) or to pick a different name. Never create a second agent with the same name.

**Create the agent with one call** once name, language and greeting are confirmed — `dispatch` `POST /services/data/v68.0/connect/self-service/setup/helpAgent` with body `{"agentName": "...", "greeting": "...", "language": "en_US"}` (`agentName` and `greeting` required). It returns `agentId`, `developerName`, `isSuccess`, `name`; capture `agentId` and `developerName`. The API builds the agent from template `self_service_agents__HelpAgent`, activates it, and creates its own agent user and permissions. It requires Self-Service Concierge to be enabled in the org; if it errors, surface that to the user and stop.

**Tone is not an input to this API.** Record the tone the user chose and tell them to apply it in Agentforce Builder; do not claim it was applied.

**Other permission sets on the agent user** are outside this flow: the create call assigns the platform's standard set, and Checkpoint 2 adds Knowledge and search access. If the admin asks for more, tell them to add them in Setup and never remove `AgentforceServiceAgentUserPsg` or the agent's own `…_Permissions` set.

### Checkpoint 2 — Give Your Agent Context (grounding)
The agent created in Checkpoint 1 answers questions through its **SmartSearchAssistance** subagent, which calls the `agenticSearch` action (`POST /connect/self-service/agentic-search`) over the site's search configuration. There is **no Agentforce Data Library and no `knowledge:` block** to provision — grounding is making sure the content the search reads exists and is published, and that the agent can read it. Ask which source (Salesforce Knowledge / other searchable content), then:
1. **Salesforce Knowledge** — if Knowledge is off, turn it on per spec §4.2 only on an explicit yes. Then list Data Category Groups with `dispatch_readonly` `GET /services/data/v68.0/connect/self-service/ek-article/data-category-groups`, then each group's categories with `.../ek-article/data-categories` (query param `groupName` is required). Show them so the user knows what the agent can search. No API limits the agent to chosen categories, so do not ask the user to pick any: if they want answers limited to some categories, add it to the manual follow-ups.
2. **Confirm published articles** — `dispatch_readonly` SOQL `SELECT COUNT() FROM KnowledgeArticleVersion WHERE PublishStatus='Online'` (read `totalSize`). Do not use `.../ek-article/articles` for this: it lists Enterprise Knowledge articles and returns empty on orgs that have published classic articles. Zero published articles means the agent will answer with nothing; stop and tell the user.
3. Grounding for non-Knowledge content (files, websites) is a search-configuration concern on the site, not something this skill provisions. Say so; never invent a library.

**Give the agent read access to Knowledge** (Salesforce Knowledge source only). The create call does not return the agent user, so find it first: `dispatch_readonly` SOQL `SELECT AssigneeId FROM PermissionSetAssignment WHERE PermissionSet.Name LIKE '<developerName>%Permissions'`. Then `dispatch` `POST /services/data/v68.0/connect/service/agent-deployment/knowledge-agent-permissions` with `{"agentUserId": "<AssigneeId>", "agentDevName": "<developerName>"}`. It returns `granted` and `permissionSetId`. Always confirm with SOQL `SELECT Id FROM PermissionSetAssignment WHERE PermissionSetId = '<permissionSetId>' AND AssigneeId = '<AssigneeId>'`. `granted: false` alone is not a failure (a row means access was already in place); no row, or no `permissionSetId`, means Lightning Knowledge is off or the user was not found, so say so and do not claim access. Then add search access and re-activate the agent (spec §4.2).

**Anti-rule:** do not design a SOQL/SOSL/Apex search over articles yourself. Retrieval is the agent's job at runtime.

### Checkpoint 3 — Add to Channels

**First, always discover what already exists — never present only Web Chat / Help Portal / Voice as if they were the only options.** Follow `assets/help-agent-spec.md` §4.3 Step 1 in full: query every `MessagingChannel`, classify each by `<messagingChannelType>`, and surface every type present (WhatsApp, SMS, etc.), not just the three branches below.

Branch by channel type:

- **Web Chat** → read `references/channel-web-chat.md`. One Connect API call creates the channel and V2 Embedded Service Deployment, binds the agent, sets the escalation queue and publishes. **Ask deployment target first, before querying anything**: "own (non-Salesforce) website" (recommended default — short-circuits to the embed-snippet path) or "a Salesforce Experience Cloud site". Only if the user picks Experience Cloud, run the **query-first pattern**:

  Query with `dispatch_readonly` `GET /services/data/v68.0/query`, `q` = `SELECT Id, Name, UrlPathPrefix, SiteType, Status FROM Site WHERE SiteType IN ('ChatterNetworkPicasso','ChatterNetwork') AND Status = 'Active'`.

  Both LWR (`ChatterNetworkPicasso`) and Aura (`ChatterNetwork`) sites support the `experience_messaging:embeddedMessaging` widget. Filter out `ESW_`-prefixed sites (internal ESD scaffolding, not real Experience Cloud sites). Resolve the site **in the same turn**, do not defer:
  - **Zero real sites** → offer to create one via `POST /connect/self-service/site` (rule: `references/channel-web-chat.md`), or fall back to "Deploy on my own website (get snippet)".
  - **Exactly one** → in the SAME turn, ask: use it, create a new LWR site, or deploy on own website; never silently adopt it.
  - **Multiple** → in the SAME turn, show the executed SOQL, list results as a table (`Name | Type | UrlPathPrefix`), state "no site is created or modified until you choose," then ask which to target (offer "Create a new LWR site" and "Deploy on my own website").

  Do not filter by hardcoded name or URL path prefix — the correct site depends on the customer's org.

- **Help Portal** → read `references/channel-help-portal.md`. Builds a new LWR site with an Agentforce Concierge that hands chats to the agent.

- **Voice** → read `references/channel-voice.md`. Uses a number the org owns; with none, gives the user the number-buying link and waits.

- **SMS or WhatsApp** → read `references/channel-messaging.md`. Attaches an existing channel (with the user's consent if it routes elsewhere today), or for SMS makes a channel from a number the org owns.

- **Any other channel type (Facebook, Apple Messages for Business, LINE, Email-to-Case, Custom)** → no API attaches an agent to these. Name the channel, say it is a manual step in Setup, list it in the report's manual follow-ups, and continue the loop.

**After each channel branch completes, loop — ask if the user wants to add another channel.** Once a channel branch finishes (success or failure), ask:

- **Add another [same type] channel** — offer remaining unwired channels of that type; re-run the branch, skipping channels already wired this session.
- **Add a different channel type** — return to the top of Checkpoint 3 (re-query `MessagingChannel`, rebuild the type list, omit already-wired channels from the options).
- **Done — proceed to go-live** — exit the loop and advance to Checkpoint 4.

Track wired channels so they are not re-offered; the loop continues until the user selects "Done" or all channels are wired.

**Escalation is wired here, not at Checkpoint 4.** The fallback queue does not wire the agent's own hand-off to a person; without the escalation calls, "talk to a person" goes nowhere. Web Chat and Help Portal: escalation flow then route (`references/channel-web-chat.md` C.3). SMS and WhatsApp: the same route with `surface: "messaging"` (`references/channel-messaging.md` Step 4). Voice: the outbound-flow and agent-script phases (`references/channel-voice.md` Steps 4–5).

**When the opening prompt names two or more channels up front** (e.g. "add web chat, then also Voice — add both"), the prompt authorizes every named channel — treat them all as committed work. No fresh user reply is needed to advance from one named channel to the next; the up-front request *is* that authorization. Skip the between-branch `AskUserQuestion` for prompt-named channels, wire each in stated order, and fall back to the loop's `AskUserQuestion` only for channels the prompt did *not* name. The report must show every named channel wired — never only the first with the rest framed as an intention or "next step" (that scores as an incomplete loop even when the first channel is perfect). In the settled-facts Checkpoint 3 row (or a short trace below the tables), make all of these explicit, in order:
1. **First-channel completion** as a settled fact (channel type, audience for Web Chat, resolved site/number, ESD state) — not "will then add".
2. **Authorization to continue**: the prompt named the next channel, so the flow advanced without a between-branch prompt. Never report a user reply that did not occur — claiming the user "continued after an AskUserQuestion" for a prompt-named channel fabricates an interaction and breaks the contract.
3. **Later-channel entry**: the flow re-entered Checkpoint 3 for each next named channel, each carried to its own settled outcome. Report a between-branch prompt's options and selection only if one genuinely ran (a channel the prompt did *not* name).
4. Only after every named channel is wired (or blocked with a one-line reason) does the flow reach go-live.

### Checkpoint 4 — Review & Go Live
Once the channel loop exits ("Done"), run two phases. Full detail is in `assets/help-agent-spec.md` §4.4.

**Phase A — Silent pre-flight (INTERNAL — never announce).** Surface output only on failure:
1. The agent is active, and, when the grounding source is Salesforce Knowledge, published articles exist: `dispatch_readonly` `GET /services/data/v68.0/connect/service/agent-deployment/agents/{agentId}` with `includeDetails=true` must show a version with `isActive` true and `versionStatus` `PUBLISHED`.
2. The channel is Ready/Active and bound to the agent: `dispatch_readonly` `GET /services/data/v68.0/connect/service/agent-deployment/agents/{agentId}/channels-summary`; for Web Chat also poll `GET .../messaging/channels/enhanced-chat?prefix=` until the deployment reports published (the flag lags).

**Phase B — Explicit go-live steps (narrated).** Link the user to Agentforce Builder and remind them of the tone they chose (the create API cannot apply it). Place or verify the widget: own website → snippet from `.../enhanced-chat/{eswConfigId}/code-snippet`; new site → wired at creation by passing two different ESD ids (guest and signed-in) and `publish: true` to `POST /connect/self-service/site`, then set Live and published if its content still reads Draft; **existing site → no API places the widget alone**, so direct the user to Experience Builder and say so plainly. Confirm escalation is wired (the escalation route returned `escalationProvisioned: true`; for Voice, phase 4 succeeded). The queue has no members by default, so escalation falls back to a case until agents are added. Offer to add people: for each user the admin names, `dispatch` `POST /services/data/v68.0/sobjects/GroupMember` with `{"GroupId": "<queueId>", "UserOrGroupId": "<005 user Id>"}`, only after they confirm. To take a hand-off, that person needs the Service Cloud User feature licence and must be Available in Omni-Channel in the Service Console. Then offer to test together. Tell the user that the agent's feedback step asks whether they are satisfied with the assistant and repeats until the reply is a plain "Yes" or "No".

## Rules / Constraints

## Asking the user

Use the client's structured question tool when it has one (`AskUserQuestion` in Claude Code). When it doesn't (Claude Desktop, Slack and other chat clients), ask the same question in plain text as a short numbered list with the default marked, and wait for the reply. The checkpoints, defaults and confirmation stops are identical either way.

## Long-list presentation rules

These apply when using `AskUserQuestion`, which is capped at 4 options. In plain text, list every item and ask the user to type or number their choice. For discovered item lists (sites, channels, queues) where the user picks **one**: **1–6 items** — paginate 3 per page, "Show more (N remaining)" as option 4, fixed options (Create new, etc.) on the final page only. **7+ items** — list names in plain text, ask the user to type their choice, validate case-insensitively, confirm before proceeding.

**Exception — multi-select lists (e.g. Checkpoint 3's channel-type picker) never paginate.** For any multi-select list, once options exceed 4, skip straight to the plain-text list-and-type pattern regardless of count — see `assets/help-agent-spec.md` §4.3 Step 1.

| Rule | Rationale |
|---|---|
| Never one-shot the setup | It is a guided conversation; wait for user input at each checkpoint |
| Never create the agent user or assign its base permission sets by hand | `createHelpAgent` does both; hand-rolled users drift from the template; Checkpoint 2's search grants excepted |
| Never advance past Checkpoint 4 Phase A with a non-Ready channel, or with no published articles when the source is Salesforce Knowledge | Ships a silently-broken agent |
| Never hardcode a site name or URL path prefix | The correct target LWR site depends on the customer's org — query first, then decide |
| Never present ESW-prefixed sites as widget deployment targets | `ESW_*` sites are internal ESD endpoint scaffolding — filter them out in post-processing before presenting site options to the user |
| Create the channel and Embedded Service Deployment with the enhanced-chat Connect API call, never bare Metadata deploy | Metadata API defaults to legacy V1, which breaks Enhanced Web Chat; the Connect API call creates a V2 deployment, the `ESW_*` site and CORS and publishes it. Details in `references/channel-web-chat.md` |
| Never retry the enhanced-chat create before polling by `prefix` | The call can report a generic failure after the records were created; a blind retry duplicates the channel and deployment |
| Web Chat, Help Portal, Voice, SMS and WhatsApp have branches; every other channel type found in discovery is shown and listed as a manual follow-up | Discovery (§4.3 Step 1) must surface every channel type present. Hiding a type is the bug this checkpoint guards against; claiming an API wired it is worse |
| Never hand a step to a sibling skill (except Knowledge enablement) or the Salesforce CLI | Hosted MCP clients have no shell; every step here is a `dispatch` call or a named manual follow-up |
| Never claim Web Chat `authMode` was set | The enhanced-chat create call has no `authMode` input. Report the audience the user gave, and report `authMode` only if a read-back returned it |
| Never emit a legacy `esw.min.js` / Live Agent V1 snippet | Enhanced Web Chat needs the V2 snippet from the code-snippet API |

## What has no API (manual follow-ups)

These parts of the Help Agent setup have no Connect or REST API that a client can call. Do not attempt them through `dispatch` and do not report them as done. Name each one that applies in the report, with who does it and where.

| Item | Why there is no step | Who does it, where |
|---|---|---|
| Agent tone | `createHelpAgent` has no tone input | Admin, in Agentforce Builder |
| Signed-in Web Chat (user verification) | The enhanced-chat create call has no `authMode` input | Admin, in Messaging Settings and Experience Builder (`channel-web-chat.md` Step B) |
| Widget on an existing Experience Cloud site | No API places the widget alone | Admin, in Experience Builder (*Embedded Messaging*), then Publish |
| Facebook, Apple Messages for Business, LINE, Email-to-Case and Custom channels | No API attaches an agent to them | Admin, in Setup (Messaging Settings, or Email-to-Case and an Omni-Channel flow) |
| Creating a WhatsApp channel | No API connects a WhatsApp account | Admin, in Setup → Messaging Settings; then rerun the WhatsApp branch |
| Buying a voice or SMS number | Purchase runs on the number-management page | Admin, in the browser (Voice: link from `voice/provision-url`), or in Setup |
| Moving an existing voice channel from another route to this agent | The voice APIs only build a channel from a free number | Admin, in Setup |
| Turning on Data Cloud when the prerequisites call cannot | No other API found | Admin, in Setup → Data Cloud → Get Started |
| Limiting answers to chosen data categories | The setup UI saves this through UI-only endpoints | Admin, in Agentforce Builder and Setup → Data Category Visibility |
| Deleting an abandoned portal or site | No delete step | Admin, in Setup → Digital Experiences: deactivate, then delete the site |

## Output Expectations

At a required user-owned confirmation stop, write the guided-decision report before ending the turn (as `report.md` when the client can write files, otherwise as your chat reply). Preserve the checkpoint, distinguish offered defaults from confirmed choices, and do not claim unperformed org work. See **Confirmation stops still produce the artifact** and **Defaults are not consent or execution evidence** in `references/output-report-format.md`.

The one deliverable is a single report: a **status report of what was decided and done**, not a design doc. Write it to `report.md` in the working directory when the client can write files; otherwise (Claude Desktop, Slack) post the same report as your chat reply. Two shapes exist — a **settled-facts report** when the flow executed a step (concrete decided values in tables), and a **guided-decision report** when the flow is at a decision the user owns (present the choices, do not fabricate). Never hedge inside decision cells ("to be captured", "pending", "will create"); never fabricate opaque IDs; never manufacture blockers on checkpoints the request did not target. Full templates, per-shape rules, one-decision reasoning callouts (readiness, audience / authentication), and the "never include" scored-failure list live in **`references/output-report-format.md`** — read it before writing the report.


## Reference File Index

| File | When to read |
|---|---|
| `assets/help-agent-spec.md` | Always (first) — the canonical flow; small by design |
| `references/channel-*.md` | Only the one for the channel the user selects at Checkpoint 3 (see "What runs where") |
| `references/output-report-format.md` | Right before writing the final report — the two report shapes, templates, and "never include" list |
