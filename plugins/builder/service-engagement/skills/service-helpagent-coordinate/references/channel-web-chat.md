# Channel branch — Web Chat

> **When to read this file.** Load it only when the user has selected **Web Chat** at Checkpoint 3. Voice → `channel-voice.md`. Help Portal → `channel-help-portal.md`. SMS / WhatsApp → `channel-messaging.md`. Read only the branch the user chose.

Web Chat provisions a messaging channel, a V2 Embedded Service Deployment (ESD), its `ESW_*` endpoint site and CORS, and publishes the deployment — **in one Connect API call**. All calls go through the MCP `dispatch` (writes) and `dispatch_readonly` (reads, `method: "GET"`); paths are version-qualified, e.g. `/services/data/v68.0/connect/...`.

## Step A — Ask for the target, then the domain

Ask first where the widget goes: **own website** (recommended, short path) or **Experience Cloud site**. The answer decides `hostDomain`, which ties the deployment to that domain:

- **Own website:** ask for the domain the widget will live on (e.g. `support.acme.com`).
- **Experience Cloud site:** do not ask. Use the org's site host: take the host from any `dispatch` response's `url` and replace `salesforce.com` with `site.com` (for example `acme.my.salesforce.com` → `acme.my.site.com`). This is the same rule as `channel-help-portal.md`.

Pass a bare host (`support.acme.com`), never a URL with `https://`: a scheme makes the deployment step fail after the channel record was already created, leaving an orphan channel bound to the agent with no deployment (`eswConfigId` null). To allow a second domain later, `dispatch` `POST /services/data/v68.0/connect/service/agent-deployment/messaging/channels/enhanced-chat/{eswConfigId}/host-domains` with `{"hostDomain": "<bare host>"}`.

## Step B — Ask who will be chatting

Ask: anonymous only, both anonymous and signed-in (default), or authenticated only. The channel-create call below **has no `authMode` input**, so this answer cannot be applied by this skill. No read-back returns `authMode` either. Record the audience the user gave. The create leaves the channel unverified, which serves anonymous visitors. A channel serves either anonymous or verified users, never both; a new site gets a second, signed-in deployment for this (C.5 "Creating a new site" step 2). Verifying signed-in users is a manual follow-up whenever the audience includes them:
- **Experience Cloud site:** in Setup, *Messaging Settings* → the signed-in channel → *Edit* → select *Add User Verification* (newer orgs can label it *Identified Guest*) → Save; then in Experience Builder, on the *Embedded Messaging* component for that deployment, select *Add credential-based user verification* and publish. Without both, a signed-in user's chat stays blank ("User verification is not enabled for the messaging channel").
- **Own website:** verification needs a signed token (JWT) from the website's own login, set up on the channel in *Messaging Settings* (*Add User Verification*, then its *User Verification Configuration*). This skill does not create keys or tokens.

With verification on, the agent runs as the signed-in customer, so that user, not the agent user, needs the Knowledge and search access from Checkpoint 2. Never claim `authMode` was set by this skill. Never emit a legacy `esw.min.js` snippet.

## Step C — Provision

### C.0 — Accept messaging terms and resolve the escalation queue

1. `dispatch_readonly` `GET /services/data/v68.0/connect/service/agent-deployment/messaging/terms` returns `{accepted}`. If false, show the user that the messaging terms must be accepted and ask; the create call in C.1 records acceptance via `acceptingTerms: true`. Send `acceptingTerms: true` only when the terms are already accepted or the user agreed. If they decline, stop this branch.
2. Find a fallback queue that supports `MessagingSession`: `dispatch_readonly` `GET /services/data/v68.0/query` with `q` = `SELECT Queue.Name, Queue.DeveloperName, Queue.Id FROM QueueSobject WHERE SobjectType='MessagingSession'`. Present each as `{Name} ({DeveloperName})` and let the user pick one; its `Queue.Id` is the queue Id. If none exists, or the user wants a new one, `dispatch` `POST /services/data/v68.0/connect/service/agent-deployment/messaging/escalation/queue` with `{"agentId": "<agentId>"}` (finds or creates the escalation queue with routing config and the `MessagingSession` association). Note the queue is created **with no members**, so escalation falls back to a case until agents are added; tell the user.

Capture the queue Id as `fallbackQueue`.

### C.1 — Create channel + deployment in one call

`dispatch` `POST /services/data/v68.0/connect/service/agent-deployment/messaging/channels/enhanced-chat`:

```json
{
  "acceptingTerms": true,
  "channelDetails": {
    "prefix": "<developerName>_C",
    "agent": "<agentId from Checkpoint 1>",
    "fallbackQueue": "<queue Id from C.0>",
    "masterLabel": "<Agent Name> Chat",
    "routingType": "Agent",
    "deploymentType": "Web",
    "hostDomain": "<domain from Step A>"
  }
}
```

`agent`, `prefix` and `fallbackQueue` are required. `masterLabel` is at most 40 characters; shorten the agent name if needed. Build `prefix` from the agent's DeveloperName plus `_C`, at most 22 characters. A generated DeveloperName such as `HelpAgent_1796035371111785` is already 26 characters, so shorten the word and keep the number: `HA1796035371111785_C`. A fixed prefix collides when a second agent gets Web Chat in the same org. The prefix lookup can match a different prefix that starts the same way (a lookup for `HA1796035371111785_A` returned the `HA1796035371111785_C` deployment), so a second deployment for the same agent must differ in its first letters, for example `HS1796035371111785_A`, and a poll result counts only when its prefix is exactly the one sent. This binds the agent as the session handler; no other call is needed to route chats to it.

**A generic error does not mean it failed.** The call can return "Salesforce request failed" after the records were created. Before any retry, poll `dispatch_readonly` `GET .../messaging/channels/enhanced-chat` with `query_params {"prefix": "<prefix>"}` (or `eswConfigId`). Retrying blindly creates duplicates. If the poll shows `eswConfigId` null while a channel with that prefix exists, the deployment step failed: tell the user, and retry with a new prefix once the input is fixed (add a digit, for example `HA1796035371111785_C2`, still at most 22 characters) (the orphan channel stays in the org and appears as a not-ready node in channels-summary). If the response carries a job, `GET .../enhanced-chat/status/{jobId}` shows progress.

### C.2 — Wait for publish

The `esdPublished` flag lags the create. Poll the GET above until it is true (give it a minute or two) before declaring failure. A status of `Successful` with an `eswConfigId` is not enough on its own: until `esdPublished` is true the publish still holds an org-wide admin lock, so do not start any step that depends on the deployment (a site create, another host domain, the hand-off calls) before then.

### C.3 — Wire the hand-off to a person

The fallback queue does not wire the agent's own escalation. Two calls do, after C.2:

1. `dispatch` `POST /services/data/v68.0/connect/service/agent-deployment/messaging/escalation/flow` with `{"agentId": "<agentId>"}` creates the outbound routing flow that sends a chat to the escalation queue. Capture `outboundFlowId`: it is the flow's API name (for example `<developerName>_Outbound_Messaging_Flow`), not a record Id, so pass it on as returned.
2. `dispatch` `POST /services/data/v68.0/connect/service/agent-deployment/messaging/escalation/route` with `{"agentId": "<agentId>", "outboundFlowId": "<outboundFlowId>"}` connects the agent's escalation to that flow and republishes the agent. The agent must be active.

Both return `escalationProvisioned`, `failedStep` and `errorMessage`. The flow call returns `escalationProvisioned: true` on its own, so only the route call's response shows the hand-off is wired. If the route's `escalationProvisioned` is false, run the flow call again, then the route call. If it is still false, report `failedStep` and `errorMessage` and continue: the chat works, but hand-off to a person does not.

### C.4 — Verify

`dispatch_readonly` `GET /services/data/v68.0/connect/service/agent-deployment/agents/{agentId}/channels-summary` is the single check that the channel is Ready/Active and bound to the agent. (`.../agents/{id}/channels` only accepts channelType SMS or WhatsApp, so it cannot show Web Chat.)

### C.5 — Place the widget

Use the target from Step A.

- **Own website:** `dispatch_readonly` `GET .../messaging/channels/enhanced-chat/{eswConfigId}/code-snippet` returns the embed code, HTML-escaped (`&lt;script&gt;`, `&#39;`): unescape it before giving it to the user, who should paste it as real markup; it goes in the page `<head>` or before `</body>`, over HTTPS.
- **Experience Cloud site:** list real sites with `dispatch_readonly` `GET /services/data/v68.0/query`, `q` = `SELECT Id, Name, MasterLabel, UrlPathPrefix, SiteType, Status FROM Site WHERE Status='Active' AND SiteType IN ('ChatterNetworkPicasso','ChatterNetwork') ORDER BY SiteType, Name`. Drop names starting `ESW_` (internal scaffolding) when presenting. Each real site appears twice (Aura and LWR rows with the same label). Follow the long-list rules in `SKILL.md`. Do not hardcode a site name or prefix.
  - **No suitable site, create one:** see "Creating a new site" below: the site is created with the chat deployments wired in, then set Live and checked that it is published.
  - **Existing site:** no API places the widget on an existing site. Tell the user plainly to do it in Experience Builder: drag *Embedded Messaging* onto the page, choose the deployment named after your `prefix`, then Publish. Do not pretend an API did it.

### Creating a new site

Ask for **site name** (at most 40 characters; say so when asking) and **whether it must be publicly accessible** (`enableForGuest`) before calling. Never invent or default either. Tell the user the site goes live and is published once built. Check the name (step 1) before building anything else.

1. **Check the name.** SOQL `SELECT Id, Name, UrlPathPrefix, Status FROM Network WHERE Name = '<site name>'` (the match ignores case). If a site already has that name, tell the user and ask for another name, or offer to use that site as an existing site (C.5). Never create a second site with the same name, and never change the name yourself.
2. **Second deployment.** The site needs one deployment for guests and a different one for signed-in users; the same Id in both fields is rejected ("Select different deployments for guest and authenticated users"). The C.1 deployment is the guest one. Run C.1 and C.2 again with the same agent, fallback queue and `hostDomain`, `masterLabel` `<Agent Name> Chat Signed-In` (at most 40 characters) and a prefix that differs in its first letters (`HS<digits>_A`). C.3 already covers this deployment.
3. **Create.** `dispatch` `POST /services/data/v68.0/connect/self-service/site`:

   ```json
   { "siteName": "<user's name>", "siteType": "LWR", "publish": true, "enableForGuest": <true|false>,
     "guestEmbeddedServiceConfigId": "<C.1 eswConfigId>", "embeddedServiceConfigId": "<signed-in eswConfigId>" }
   ```

   Send `publish: true`. With `false` the create stops after building the site: it never links the site to the chat deployments, so the chat page loads blank. `true` also starts a publish, but the site's content can still be in Draft after the job completes; step 8 checks it.
4. **Wait.** The call is asynchronous: poll `dispatch_readonly` `GET /services/data/v68.0/connect/self-service/site/status/{jobId}` until `Complete` (`Queued` and `InProgress` are normal; it takes a few minutes). On `Error`, show the text verbatim, stop, and offer the own-website snippet or a retry. Never retry while the job runs: that builds a second site.
5. **Go live.** SOQL `SELECT Id, UrlPathPrefix, Status FROM Network WHERE Name = '<site name>'`. A new site starts Under Construction; if `Status` is not `Live`, `dispatch` `PATCH /services/data/v68.0/sobjects/Network/{networkId}` with `{"Status": "Live"}`. The site URL is the site host plus `/<UrlPathPrefix>/s/`.
6. **Search.** Attach the search configuration, or the agent's search fails with "Missing required input parameter: searchConfig". `dispatch_readonly` `GET /services/data/v68.0/connect/search/manager/configurations` with `query_params` `{"channel": "CustomChannel"}` lists the configurations the setup wizard offers. One: use its `id`. Several: ask the user which. None: tell the user to create one in Setup (*Search Configuration*) and stop. Then Tooling SOQL (`GET /services/data/v68.0/tooling/query`) `SELECT Id, SearchCustomizationId FROM NetworkSelfServiceExtension WHERE NetworkId = '<networkId>'`. If `SearchCustomizationId` is empty, `dispatch` `PATCH /services/data/v68.0/tooling/sobjects/NetworkSelfServiceExtension/{Id}` with `{"SearchCustomizationId": "<configuration id>"}`. The field is set only through Tooling, the same write the setup wizard makes, and it takes effect for new chats.
7. **Concierge.** The search configuration alone is not enough: the Concierge is what passes the site's search configuration into each chat, so without it the search still fails with "Missing required input parameter: searchConfig". Find the two chat channels as in `channel-help-portal.md` Step B (match `channels-summary` `detail.eswConfigId` to the guest and signed-in `eswConfigId`), then run its Step D (find or create the orchestrator) and Steps E.1 to E.3 (bind the site and both channels to it).
8. **Published.** SOQL `SELECT ManagedContentKey FROM ManagedContentVariant WHERE ContentTypeFullyQualifiedName = 'sfdc_cms__site' AND Name = '<site name>'`, then `dispatch_readonly` `GET /services/data/v68.0/connect/cms/contents/{ManagedContentKey}`. If `status` is `Draft`, tell the user the site is being published, `dispatch` `POST /services/data/v68.0/connect/communities/{networkId}/publish` (no body), poll SOQL `SELECT Status FROM BackgroundOperation WHERE Id = '<jobId>'` until `Complete` (on `Error`, show it and stop), and read the content again. Until it reads `Published`, a guest is sent to the login page.

Requires Self-Service Concierge. `POST /connect/communities`, hand-built site metadata and generation skills are last resorts, only if the user declines the alternatives and approves.

## Step D.8 — Post-setup next steps

**Experience Cloud site:** a new site is live and published after C.5 steps 5 and 8. Open the site URL in a private window; the agent should join and greet the visitor. On an existing site the user places the widget first (C.5). Ask a question from the knowledge source. Say *"I need to speak to a human"* to test escalation. **Signed-in users need manual steps:** (1) a site this skill creates has only the System Administrator profile as a member, so customers cannot sign in until an admin adds their profile or permission set in Setup (*Digital Experiences* → the site → *Administration* → *Members*); add the same profile to the signed-in deployment's `ESW_…` site too, or the signed-in chat loads blank; (2) turn on user verification for the signed-in channel (Step B). Tell the user; this skill does not add members, as which customers get access is the org's choice. The person taking the chat must be a member of the fallback queue (it has no members by default), have the Service Cloud User feature licence, and be Available in Omni-Channel in the Service Console. Presence ends when that console tab closes, and a chat transferred while nobody is Available gets "agents are not available".

**Own website:** give the code-snippet and where to put it.

**Checklist (both):** 1. agent answers a greeting; 2. answers a question from published articles; 3. escalates when asked; 4. widget closes and reopens without losing the session.

The agent's feedback step asks whether the user is satisfied with the assistant and repeats until the reply is a plain "Yes" or "No". Tell the user before they test.

## Handoff

Return to the spec's Checkpoint 4. Do not re-implement its checks here.
