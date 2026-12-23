# Channel branch — Help Portal

> **When to read this file.** Load it only when the user has selected **Help Portal** at Checkpoint 3 of `assets/help-agent-spec.md`. Other branches: `channel-web-chat.md`, `channel-voice.md`, `channel-messaging.md`.

A Help Portal is a new LWR Experience Cloud site with an Agentforce Concierge front door. The Concierge (an Agentforce Orchestrator) greets the visitor and hands each conversation to the Help Agent. This is the call sequence that built a working portal end to end on a test org: the guest page loaded and a chat session started with the orchestrator. All calls go through `dispatch` (writes) and `dispatch_readonly` (reads, `method: "GET"`); paths are `/services/data/v68.0/...`.

## Step A — Ask

Ask for the **portal name** (at most 40 characters) and whether **guests** (not signed in) can use it. Never invent or default either. Say that the create builds the portal, and Step F sets it live and makes sure it is published so guests can see it.

Then check the name: SOQL `SELECT Id, Name, UrlPathPrefix, Status FROM Network WHERE Name = '<portal name>'` (the match ignores case). If a site already has that name, tell the user and ask for another one. If it is the portal already built for this agent in this session, reuse it and go on from Step D. Never create a second site with the same name, and never change the name yourself.

## Step B — Two chat deployments

The portal needs one Web Chat deployment for guests and one for signed-in users. Run `channel-web-chat.md` C.0 to C.2 once for each: same agent and fallback queue, `masterLabel` `<Agent Name> Chat` and `<Agent Name> Chat Signed-In`, two different `prefix` values of at most 22 characters that differ in their first letters (for example `HA<digits>_C` and `HS<digits>_A`, built as in `channel-web-chat.md` C.1; the prefix lookup can match a prefix that only starts the same way), `masterLabel` at most 40 characters, and `hostDomain` set to the org's Experience Cloud host: take the host from any `dispatch` response's `url` and replace `salesforce.com` with `site.com` (for example `acme.my.salesforce.com` → `acme.my.site.com`), bare host with no `https://`. Reuse a deployment already made for this agent in this session instead of creating it again. Capture `guestEswConfigId` and `authEswConfigId`. The poll returns no channel Id, so find the two chat channels with `dispatch_readonly` `GET /connect/service/agent-deployment/agents/{agentId}/channels-summary`: match each `detail.eswConfigId` to `guestEswConfigId` and `authEswConfigId` and capture that node's `detail.channelId`. Look in the `WebChat` nodes first. A channel already bound to the Concierge is listed under the `HelpPortal` node instead; mark it bound and skip it in Step E.3. Do not match on the prefix; a long prefix is shortened in the channel's DeveloperName. A bound channel can also drop out of the summary. If an id is in no node, `dispatch_readonly` `GET /connect/agentic-portal-setup/routed-deployments` and match it to a record's `embeddedServiceConfigId`. If that record's orchestrator lists this agent, the channel is already bound: capture its `messagingChannelId`, mark it bound and skip it in Step E.3. If no record matches, read the summary once more; if the id is still missing, show the user what was found and stop. Do this before Step C, so a missing channel stops the run before the site create. If Web Chat escalation (C.3) has not run for this agent, run it once now; it covers the portal too.

## Step C — Create the site

`dispatch` `POST /connect/self-service/site`:

```json
{ "siteName": "<portal name>", "siteType": "LWR", "enableForGuest": <true|false>, "publish": true,
  "guestEmbeddedServiceConfigId": "<guestEswConfigId>", "embeddedServiceConfigId": "<authEswConfigId>" }
```

Send `publish: true`: with `false` the create never links the site to the chat deployments. It also starts a publish, but the site's content can still be in Draft after the job completes; Step F.3 publishes it.

Poll `dispatch_readonly` `GET /connect/self-service/site/status/{jobId}` until `Complete` (it takes a few minutes; `Queued` and `InProgress` are normal). On `Error`, show the text as returned and stop. Then find the site: SOQL `SELECT Id, Name, UrlPathPrefix, Status FROM Network WHERE Name = '<portal name>'`; capture `networkId`.

## Step D — Create the Concierge

1. `dispatch_readonly` `GET /connect/self-service/setup/agentOrchestrator` lists orchestrators with their `agentIds`. If one already lists this `agentId`, reuse its id and skip step 2.
2. `dispatch` `POST /connect/self-service/setup/agentOrchestrator` with `{"name": "<portal name> Orchestrator", "developerName": "<same, letters, digits and underscores>", "agentId": "<agentId>", "digitalWorkerType": "Concierge", "useDefaultGreetingPrompt": true}`. Capture `orchestratorId` (prefix `1iE`). Without a greeting prompt the Concierge joins the chat but says nothing first.

## Step E — Bind the portal to the Concierge

1. SOQL `SELECT Id, AgenticCtxtDecorDefinitionId FROM NetworkSelfServiceExtension WHERE NetworkId = '<networkId>'`. The site create made this row.
2. `dispatch` `PATCH /services/data/v68.0/sobjects/NetworkSelfServiceExtension/{Id}` with `{"AgenticCtxtDecorDefinitionId": "<orchestratorId>"}`.
3. For each `channelId` found in Step B that is not marked bound, `dispatch` `PATCH /services/data/v68.0/sobjects/MessagingChannel/{channelId}` with `{"SessionHandlerId": "<orchestratorId>"}`. Chats now reach the Concierge first, which routes them to the Help Agent.
4. Attach the search configuration, or the agent's search fails with "Missing required input parameter: searchConfig". `dispatch_readonly` `GET /services/data/v68.0/connect/search/manager/configurations` with `query_params` `{"channel": "CustomChannel"}` lists the configurations the setup wizard offers. One: use its `id`. Several: ask the user which. None: tell the user to create one in Setup (*Search Configuration*) and stop. Then Tooling SOQL (`GET /services/data/v68.0/tooling/query`) `SELECT Id, SearchCustomizationId FROM NetworkSelfServiceExtension WHERE NetworkId = '<networkId>'`. If `SearchCustomizationId` is empty, `dispatch` `PATCH /services/data/v68.0/tooling/sobjects/NetworkSelfServiceExtension/{Id}` with `{"SearchCustomizationId": "<configuration id>"}`. The field is set only through Tooling, the same write the setup wizard makes.

## Step F — Make it live

1. SOQL `SELECT Status FROM Network WHERE Id = '<networkId>'`. If it is not `Live`, `dispatch` `PATCH /services/data/v68.0/sobjects/Network/{networkId}` with `{"Status": "Live"}` (only after telling the user the portal goes live).
2. `dispatch_readonly` `GET /connect/self-service/personalisation/site/{networkId}/status`. If `enabled` is false, `dispatch` `PATCH /services/data/v68.0/sobjects/Network/{networkId}` with `{"OptionsSlfSrvcPersonalizationEnabled": true}`.
3. Publish the site (only after telling the user the portal is being published). Even with `publish: true` the site create can leave the site's content in Draft, and until it is published a guest is sent to the login page even though guest access is on. `dispatch` `POST /services/data/v68.0/connect/communities/{networkId}/publish` (no body) returns a job id. Poll SOQL `SELECT Status FROM BackgroundOperation WHERE Id = '<jobId>'` until `Complete`; on `Error`, show it and stop.

## Step G — Verify

- `dispatch_readonly` `GET /connect/service/agent-deployment/agents/{agentId}/channels-summary` shows the Help Portal Active.
- `dispatch_readonly` `GET /connect/agentic-portal-setup/routed-deployments` lists both deployments routed to the orchestrator.
- The site is published: SOQL `SELECT ManagedContentKey FROM ManagedContentVariant WHERE ContentTypeFullyQualifiedName = 'sfdc_cms__site' AND Name = '<portal name>'`, then `dispatch_readonly` `GET /services/data/v68.0/connect/cms/contents/{ManagedContentKey}` shows `status` `Published`. If it is `Draft`, run Step F.3 again.
- **Signed-in users need manual steps.** (1) The new site has only the System Administrator profile as a member, so customers cannot sign in until an admin adds their profile or permission set in Setup (*Digital Experiences* → the site → *Administration* → *Members*); add the same profile to the signed-in deployment's `ESW_…` site too, or the signed-in chat loads blank. (2) Turn on user verification for the signed-in channel, in Setup and in Experience Builder, as in `channel-web-chat.md` Step B. Tell the user; this skill does not add members, as which customers get access is the org's choice.
- Store the portal URL as `$PORTAL_URL`: the site domain plus `/<UrlPathPrefix>/s/`. Ask the user to open it in a private window and start a chat. The chat runs in a cross-origin frame, so do not judge it by fetching the page HTML.

Then return to the Checkpoint 3 loop.

## Rules / constraints

| Rule | Rationale |
|---|---|
| Never create a second orchestrator for an agent that already has one | Two orchestrators split the portal's routing |
| Bind both the site record and both chat channels to the orchestrator | If either is missing, the portal loads but chats reach the agent with no Concierge, or nobody |
| Check the portal name before the site create | A site with the same name makes the create fail after minutes of polling, or leaves two sites the user cannot tell apart |
| Never retry the site create before the status poll settles | The job keeps running; a retry builds a second site |
| Delete is manual | If a build is abandoned, tell the user to deactivate and delete the site in Setup; there is no delete step here |
