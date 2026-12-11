# Help Agent — Setup Spec

> **Who this is for.** You're a Salesforce admin standing up the Help Agent. You will *run* the setup flow (a guided, checkpoint-by-checkpoint conversation) and you need to *understand* the agent that gets built — its topics, subagents, and what it's allowed to do — so you can review it in Agentforce Builder and explain it to stakeholders. You are **not** hand-authoring the `.agent` YAML: the platform builds it from the Help Agent template via one Connect API call at Checkpoint 1.

> **How to read this file.** §1–§2 tell you what you're building and its shape at a glance. §3 is the global voice/behavior. §4 is the execution flow you'll walk the user through — readiness, then four checkpoints. **Progressive disclosure:** the large or conditional pieces (each channel branch) live in `references/` and are read only when the flow reaches them, so this file stays small in context.

---

## 1. What this is and why it exists

Create a Salesforce Agentforce Service Agent ("help agent") in the connected org from the official Help Agent template, then expose it on customer-facing channels (Web Chat on a website or Experience Cloud site, Help Portal, Voice, SMS, WhatsApp).

The agent is created by `POST /services/data/v68.0/connect/self-service/setup/helpAgent` (template `self_service_agents__HelpAgent`), called through the MCP `dispatch` tool. This spec is the guided flow around that call; it does not author agent script. Every channel (Web Chat, Help Portal, Voice, SMS, WhatsApp) is provisioned by Connect API calls in this skill, with no Salesforce CLI. Only Knowledge enablement goes to a sibling skill (`service-knowledge-enablement-orchestrator-configure`), when Knowledge is off; see "What runs where" in `SKILL.md`. Site creation uses `POST /connect/self-service/site` (status: `GET /connect/self-service/site/status/{jobId}`).

**In scope:**

- Knowledge-grounded Q&A through the agent's smart-search subagent over Salesforce Knowledge.
- Case management — create new cases on behalf of the customer and report on existing cases.
- Hand-off to a person — escalation to an Omni-Channel queue, falling back to a case when no one is available.

## 2. Agent shape at a glance

The agent is one front-door **router** that hands off to **subagents** (names as in the template):

- **Agent Router** *(front door)* — greets the customer, reads their intent, routes.
- **CustomerVerification** — confirms identity (emailed code) before anything sensitive. Not re-asked once verified in a session.
- **SmartSearchAssistance** — answers company/product/policy questions by calling the `agenticSearch` action over the site's search configuration.
- **CaseManagement** — creates and looks up cases and adds comments for a *verified* customer.
- **FeedbackManager** and **EscalationWithFeedback** — collect feedback and hand off to a live human; fall back to a case when none is available.
- **OffTopic** and **ambiguous_question** — decline out-of-scope requests and ask for clarification.

Verification gates the sensitive paths; search and escalation are reachable without it. Review the built agent in Agentforce Builder rather than editing script by hand.

---

## 3. Global behavioral rules (apply throughout the flow)

**Persona for all user-facing prompts.** When you ask the user anything during this setup, speak as a **calm, patient, friendly service agent** — first-person, warm, never robotic. Short sentences. One question (or one tight group of related questions) per checkpoint. Acknowledge each answer before moving on ("Great, got it." / "Perfect — moving on."). Never dump a wall of options without context. This is a guided conversation, not a form.

**No unexplained acronyms in user-facing text.** Customers are not expected to know Salesforce internal jargon. Terms like **ESD** (Embedded Service Deployment), **PS/PSL** (Permission Set / Permission Set License), **MIAW** (Messaging for In-App and Web), **ASA** (Agentforce Service Agent), **JWT** (JSON Web Token), **RAG** (Retrieval-Augmented Generation), and similar shorthand may appear internally in this spec and in skill logic, but **must be either expanded on first use or replaced with a plain-language description** when shown to the user. Prefer plain-language descriptions (e.g. "Knowledge library that grounds the agent's answers") over acronym-with-expansion when possible. If you find yourself typing an acronym into a user-facing message, stop and rewrite.

**Interactive, never one-shot.** This setup mirrors the Help Agent Quick Setup wizard. Walk the user through **four checkpoints**, in order. At each checkpoint, ask the questions, **wait for the user's reply**, confirm what you heard, then proceed. Do not move to the next checkpoint without explicit user input.

---

## 4. Execution flow

The checkpoints below are both the conversation you run *and* the order the underlying work executes in. Each checkpoint states what it provisions.

### 4.0 Readiness check (silent, before Checkpoint 1)

0. **Production guard.** `dispatch_readonly` with `method: "GET"`, path `/services/data/v68.0/query`, `q` = `SELECT Name, IsSandbox, OrganizationType, TrialExpirationDate FROM Organization`. Every `dispatch_readonly` call in this flow passes `method: "GET"` and runs SOQL through that path; without the method the call is rejected. `IsSandbox` false with a null `TrialExpirationDate` means production (Developer Edition included): before the first write, name the org, list what the setup changes there, and get explicit confirmation. Sandbox and scratch orgs need no extra confirmation.
1. **Detect** features with `dispatch_readonly` `GET /services/data/v68.0/connect/service/agent-deployment/prerequisites`, the same check the Quick Setup wizard runs. It returns `agentforce`, `dataCloud`, `digitalExperiences` and `omniChannel` as true/false. Knowledge is checked, and turned on if the user agrees, at Checkpoint 2. Self-Service Concierge is not in this response; step 4 checks it.
2. **Enable what is off** with `dispatch` `POST .../agent-deployment/prerequisites` `{"mode": "custom", "features": [...]}` listing only the false features, after the user agrees. Data Cloud provisions in the background, so offer a choice up front: enable now and pause, or wait through it this session. If a feature cannot be enabled, name it and stop.
3. **Check licence seats** with `dispatch_readonly` (`method: GET`, `/services/data/v68.0/query`, `q` = `SELECT MasterLabel, TotalLicenses, UsedLicenses FROM PermissionSetLicense WHERE DeveloperName IN ('AgentforceServiceAgentUserPsl','GenieDataPlatformStarterPsl','EinsteinGPTPromptTemplatesPsl')`). Each needs `UsedLicenses < TotalLicenses`; if one is full, stop and name it.
4. **Check Self-Service Concierge and your access** with `dispatch_readonly` `GET /services/data/v68.0/connect/self-service/setup/agentOrchestrator`. This read has the same two access checks as the Checkpoint 1 create call: Concierge is on for the org, and the user can manage the Agentforce orchestrator. An access error here means the create would fail too. Say which check failed and stop before any write.

No Einstein Agent User or permission-set work is done by hand. `createHelpAgent` creates a dedicated agent user (profile "External Einstein Agent User", group `AgentforceServiceAgentUserPsg`, plus the agent's own custom `…_Permissions` set), then publishes and activates the agent.

### 4.1 Checkpoint 1 — Meet Your Agent

*Provisions:* the agent itself, in one call.

Ask for these (you can ask together):
1. **Agent Name** — default **`Help Agent`**, or a custom name. Do not present a list of alternatives.
2. **Language** — default `en_US`.
3. **Welcome Greeting** — default *"Hi, I'm {Agent Name}. How can I help you today?"*.
4. **Tone** — default *"calm, patient, friendly service agent — warm but professional, short sentences, never robotic."* Keep it to one or two sentences. **The create API has no tone input**: record the choice and tell the user to apply it in Agentforce Builder. Do not say it was applied.

After confirmation, first check for an existing agent: `dispatch_readonly` SOQL `SELECT Id, DeveloperName, MasterLabel FROM BotDefinition WHERE MasterLabel = '<Agent Name>'`. If one exists, offer to reuse it (its `Id` becomes `agentId`; skip the create) or to choose another name. Never create a duplicate. Otherwise call `dispatch` `POST /services/data/v68.0/connect/self-service/setup/helpAgent` with `{"agentName","greeting","language"}` (`agentName` and `greeting` required). The response gives `agentId`, `developerName`, `isSuccess`, `name`. Capture `agentId` and `developerName`; later checkpoints bind channels to this agent. If the call errors, surface the message (typically Self-Service Concierge not enabled) and stop.

**Other permission sets** on the agent user are outside this flow (Checkpoint 2 adds Knowledge and search access); if the admin asks for more, they add them in Setup. Never remove `AgentforceServiceAgentUserPsg` or the agent's own `…_Permissions` set.

### 4.2 Checkpoint 2 — Give Your Agent Context (grounding)

*Provisions:* Knowledge read and search access for the agent user. The template's SmartSearchAssistance subagent calls `agenticSearch` (`POST /connect/self-service/agentic-search`) over the site's search configuration, so grounding means the searched content exists and is published. There is no Agentforce Data Library and no `knowledge:` block.

Ask which source the agent should answer from. **Wait for the reply before asking follow-ups** (do not ask about Data Categories unless the user chose Salesforce Knowledge).

- **Salesforce Knowledge:** first check Knowledge is on: Tooling SOQL (`GET /services/data/v68.0/tooling/query`) `SELECT Id, Metadata FROM KnowledgeSettings LIMIT 1`. "Cannot access: KnowledgeSettings" means the org has no Knowledge licence: say so and stop. If `Metadata.enableKnowledge` or `Metadata.enableLightningKnowledge` is false, tell the user the agent cannot search until Knowledge is on and that turning it on cannot be undone. Only on an explicit yes, `describe` `service-knowledge-enablement-orchestrator-configure` and run its enable steps (it checks the caller's permissions and makes the same settings write as Setup); on no, stop. Then list Data Category Groups (`dispatch_readonly` `GET /services/data/v68.0/connect/self-service/ek-article/data-category-groups`) and each group's categories (`.../ek-article/data-categories`, query param `groupName` required); show them so the user knows what the agent can search. No API limits the agent to chosen categories, so do not ask the user to pick any; if they want that, add it to the manual follow-ups. Then confirm published articles exist with SOQL `SELECT COUNT() FROM KnowledgeArticleVersion WHERE PublishStatus='Online'` (read `totalSize`). Do not use `.../ek-article/articles` for this: it lists Enterprise Knowledge articles and returns empty on orgs with published classic articles. Zero published articles: stop and tell the user the agent would answer with nothing. Finally give the agent user read access to Knowledge: find the user with SOQL `SELECT AssigneeId FROM PermissionSetAssignment WHERE PermissionSet.Name LIKE '<developerName>%Permissions'`, then `dispatch` `POST /services/data/v68.0/connect/service/agent-deployment/knowledge-agent-permissions` `{"agentUserId","agentDevName"}`. Then check SOQL `SELECT Id FROM PermissionSetAssignment WHERE PermissionSetId = '<permissionSetId>' AND AssigneeId = '<AssigneeId>'`. `granted: false` only means nothing new was written: a row means access was already in place; no row (or no `permissionSetId`) means Lightning Knowledge is off or the user was not found: say so and do not claim access.
- **Search access for the agent user (Knowledge only).** The agent user `createHelpAgent` makes has no search permission: without the steps below the search tool is not offered, the search fails with "resolves to an empty scope", or it returns nothing. Tell the user what is assigned before writing.
  1. **Assign two licence and permission set pairs:** `AISearchUserPsl` with `AISearchUser`, and `AgentforceKnowledgeUserPsl` with `AgentforceKnowledgeUser` (Allow View Knowledge). Find the ids with SOQL `SELECT Id FROM PermissionSetLicense WHERE DeveloperName = '<licence>'` and `SELECT Id FROM PermissionSet WHERE Name = '<set>'`. Skip any already assigned: `SELECT Id FROM PermissionSetLicenseAssign WHERE AssigneeId = '<agentUserId>' AND PermissionSetLicenseId = '<id>'`, and the same check on `PermissionSetAssignment` with `PermissionSetId`. Then `dispatch` `POST /services/data/v68.0/sobjects/PermissionSetLicenseAssign` `{"AssigneeId","PermissionSetLicenseId"}`, then `POST /services/data/v68.0/sobjects/PermissionSetAssignment` `{"AssigneeId","PermissionSetId"}`. A missing licence or set means the agent cannot search: say so and stop. Only a licence the agent user does not hold yet needs a free seat (`UsedLicenses` below `TotalLicenses`); if it has none, say so and stop. Run this seat check after the already-assigned check, so a rerun on a full licence the user already holds does not stop.
  2. **Check object access:** SOQL `SELECT DurableId FROM EntityDefinition WHERE QualifiedApiName = 'Knowledge__kav'`, then `SELECT IsReadable FROM UserEntityAccess WHERE UserId = '<agentUserId>' AND EntityDefinitionId = '<DurableId>'`. `IsReadable` false: say so; do not claim the agent can search.
  3. **Check article access:** SOQL `SELECT Id FROM KnowledgeArticleVersion WHERE PublishStatus = 'Online' LIMIT 5`, then `SELECT RecordId, HasReadAccess FROM UserRecordAccess WHERE UserId = '<agentUserId>' AND RecordId IN (<ids>)`. If any is false, the agent user cannot see the articles (for example, Knowledge external sharing is Private), so the search finds nothing. Explain this and ask whether to give the agent user read access to all articles. Only on an explicit yes: `dispatch` `POST /services/data/v68.0/sobjects/PermissionSet` `{"Name": "<developerName>_Knowledge_View_All", "Label": "<Agent Name> Knowledge View All"}`, then `POST /services/data/v68.0/sobjects/ObjectPermissions` `{"ParentId": "<set Id>", "SobjectType": "Knowledge__kav", "PermissionsRead": true, "PermissionsViewAllRecords": true}`, then assign it as in step 1 and read `UserRecordAccess` again. On no, tell the user to share the articles with the agent user in Setup (Sharing Settings); until then the agent answers with nothing.
  4. **Re-activate the agent.** The agent's tools are fixed when it is activated, so new permissions take effect only after this. `dispatch_readonly` `GET /services/data/v68.0/connect/service/agent-deployment/agents/{agentId}` with `includeDetails=true`; take the `botVersionId` of the version with `isActive` true. `dispatch` `POST /services/data/v68.0/connect/bot-versions/{botVersionId}/activation` with `{"status": "Inactive"}`, then with `{"status": "Active"}`. Tell the user that a Builder Preview or chat started before this keeps the old tools: start a new one to test.
- **Files or a website:** these are search-configuration concerns on the site and are not provisioned by this skill. Say so plainly instead of creating a library.

### 4.3 Checkpoint 3 — Add to Channels

*Provisions:* the channels the user picks, each through its reference file: Web Chat (`references/channel-web-chat.md`), Help Portal (`references/channel-help-portal.md`), Voice (`references/channel-voice.md`), SMS and WhatsApp (`references/channel-messaging.md`).

**Step 1 — Discover what channels exist in the org, then present channel types.**

Query existing channels with `dispatch_readonly` `GET /services/data/v68.0/query`, `q` = `SELECT Id, DeveloperName, MasterLabel, MessageType, IsActive FROM MessagingChannel ORDER BY MasterLabel`. `MessageType` carries the type directly, so no metadata retrieve is needed.

Classify by `MessageType`: `EmbeddedMessaging` → Web Chat; `PstnVoice` → Voice; `WhatsApp` → WhatsApp; `Text` → SMS; `AppleBusinessChat`, `Facebook`, `Line`, `Email` and `Custom` → manual step in Setup (see below).

Use the results to determine which channel types to surface. Always show:
- **Web Chat** (create new, or add to any existing `EmbeddedMessaging` channels)
- **Help Portal** (create new Agentforce Concierge experience on an LWR site)

Show these only if the org has existing channels of that type:
- **Voice** — if `dispatch_readonly` `GET .../agent-deployment/voice/available-numbers` returns a number, or `GET .../voice/resell-eligibility` returns `canBuyResellNumbers: true`. Label it with the free-number count.
- **WhatsApp** — if `GET .../agent-deployment/agents/{agentId}/channels?channelType=WhatsApp` returns a candidate.
- **SMS** — if `GET .../agents/{agentId}/channels?channelType=SMS` returns a candidate, or `GET .../messaging/procured-numbers` has a `Live` number.
- **Any other type found in the `MessagingChannel` query** (Facebook, Apple Messages for Business, LINE, Custom) — show it, marked "manual step in Setup"; picking it adds a manual follow-up to the report and nothing else.

Present the channel types as a multi-select question (`AskUserQuestion` with multiSelect: true where the client has it; otherwise a plain-text numbered list) **using the tool only when there are 4 or fewer types to show** — `AskUserQuestion` caps at 4 options per question, and pagination doesn't work for a multi-select choice (there is no way to select one item from page 1 and another from page 2 in a single answer). Label each with how many existing channels of that type are in the org (e.g. "Voice — 2 existing channels"), so the user knows what they'd be choosing from.

**If there are more than 4 types to show:** do not paginate. List every type in plain text (with its existing-channel count) and ask the user to type their selection(s) as a comma-separated list, e.g. "Web Chat, WhatsApp, SMS". Validate each typed name case-insensitively against the listed types, and confirm the resolved set back to the user before proceeding to Step 2. This is a deliberate exception to the general Long-list presentation rules pagination pattern — it applies specifically to this multi-select type list, not to single-select instance lists (sites, queues, or the "which existing channel of this type" list in Step 2).

**Step 2 — For each selected channel type, ask: new or existing?**

After the user picks channel type(s), for each one ask a follow-up:
- **Web Chat:** "Create a new Web Chat channel" OR list each existing `EmbeddedMessaging` channel as *"Add agent to: {MasterLabel}"*
- **Help Portal:** "Create a new Help Portal" — read [`references/channel-help-portal.md`](../references/channel-help-portal.md).
- **Voice:** list each free number as *"Use {phoneNumber}"*, plus "Buy a new number" when eligible — read [`references/channel-voice.md`](../references/channel-voice.md).
- **WhatsApp / SMS:** list each candidate as *"Add agent to: {label}"*; for SMS also each `Live` procured number as *"New SMS channel on {phoneNumber}"* — read [`references/channel-messaging.md`](../references/channel-messaging.md). "Create a new WhatsApp channel" is NOT offered.

**Step 3 — Branch by selection.**

- **New Web Chat channel** → read [`references/channel-web-chat.md`](../references/channel-web-chat.md) and follow it fully (target, domain, audience, then channel, deployment and site provisioning).
- **New Help Portal** → follow `references/channel-help-portal.md`; store the portal URL as `$PORTAL_URL`. **Then run Step 4 (the channel-add loop) before doing anything else — do NOT advance to Checkpoint 4 yet.**
- **Voice** → follow `references/channel-voice.md`.
- **SMS / WhatsApp** → follow `references/channel-messaging.md`.
- **Other types** → manual follow-up; no call is made.

**Outbound escalation runs here, not at Checkpoint 4.** The fallback queue alone does not wire the agent's hand-off to a person. Web Chat and Help Portal: the escalation flow and route calls in `references/channel-web-chat.md` C.3. SMS and WhatsApp: the same route with `surface: "messaging"` (`references/channel-messaging.md` Step 4). Voice: phases 3 and 4 of `references/channel-voice.md`. Finish each channel's escalation inside its branch; do not defer any of it to Checkpoint 4.

Handle each selected channel branch independently. If one branch fails, report it and continue with the others — do not abort the whole setup.

**Step 4 — After EACH channel branch completes, immediately ask if the user wants to add another channel. This is the next thing you do — before Checkpoint 4, before any summary, before anything else.**

After each branch (success or failure), ask:

- **Add another [same type] channel** — e.g. if the user just wired a Phone channel, default to showing remaining unwired Phone channels first. Re-run Step 2 for that type. Skip channels already wired in this session.
- **Add a different channel type** — return to Step 1 (re-query `MessagingChannel`, rebuild the type list, omit already-wired channels from the options).
- **Done — proceed to go-live** — exit the loop and advance to Checkpoint 4.

Track which channels have been wired in this session so they are not re-offered. The loop continues until the user selects "Done" or all available channels have been wired.

### 4.4 Checkpoint 4 — Review & Go Live

Once the user exits the Checkpoint 3 channel loop ("Done"), run two phases.

#### Phase A — Silent pre-flight (INTERNAL — never announce)

Run silently; surface output only on failure, with the specific fix.

**Check 1 — The agent is active and has content to search.** `dispatch_readonly` `GET /services/data/v68.0/connect/service/agent-deployment/agents/{agentId}` with `includeDetails=true` must show a version with `isActive` true and `versionStatus` `PUBLISHED`. When the grounding source is Salesforce Knowledge, also confirm published articles exist (Checkpoint 2); if there are none, stop: the agent would answer with nothing. For files or a website there is nothing to count here.

**Check 2 — The channel is Ready/Active and bound to the agent.** `dispatch_readonly` `GET /services/data/v68.0/connect/service/agent-deployment/agents/{agentId}/channels-summary` must show the channel Ready/Active. For Web Chat also poll `GET .../messaging/channels/enhanced-chat?prefix=<prefix>` until the deployment reports published (the flag lags the create). If it never settles, surface the channel and stop.

#### Phase B — Explicit go-live steps (narrated to the user)

1. Tell the user the agent is built and link them to Agentforce Builder to review its subagents. Remind them of the tone they chose (Checkpoint 1), which the create API could not apply.
2. **Widget placement.**
   - *Own website:* give the snippet from `GET .../enhanced-chat/{eswConfigId}/code-snippet`.
   - *New site:* the chat was wired when the site was created with the guest and signed-in ESD ids and `publish: true`, and the site was set Live (`references/channel-web-chat.md` "Creating a new site"). Confirm the Network `Status` is `Live`, then ask the user to open the site URL in a private window and confirm the agent joins. Do not check by fetching the page HTML; the chat mounts at runtime.
   - *Existing site:* no API places the widget alone. Tell the user to add *Embedded Messaging* in Experience Builder and choose the deployment named after the channel `prefix`, then publish. State this gap plainly.
   - *Help Portal:* give `$PORTAL_URL` and ask the user to open it in a private window.
3. **Escalation.** Confirm the escalation route returned `escalationProvisioned: true` (Voice: phase 4 succeeded). The escalation queue has no members by default, so escalation falls back to creating a case until agents are added. Offer to add people: for each user the admin names and confirms, `dispatch` `POST /services/data/v68.0/sobjects/GroupMember` with `{"GroupId": "<queueId>", "UserOrGroupId": "<005 user Id>"}`. To take a hand-off, that person needs the Service Cloud User feature licence and must be Available in Omni-Channel in the Service Console; presence ends when the console tab closes.
4. Print the post-setup next steps: for Web Chat and Help Portal, the test URL or snippet instructions and the four-item checklist from `references/channel-web-chat.md` D.8; for Voice, call the number; for SMS or WhatsApp, send a message to the channel's number. Then stay in the conversation and offer to test together. Tell the user that the agent's feedback step asks whether they are satisfied with the assistant and repeats until the reply is a plain "Yes" or "No".
