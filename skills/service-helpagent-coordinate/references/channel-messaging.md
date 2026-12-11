# Channel branch — SMS and WhatsApp

> **When to read this file.** Load it only when the user has selected **SMS** or **WhatsApp** at Checkpoint 3 of `assets/help-agent-spec.md`. Other branches: `channel-web-chat.md`, `channel-help-portal.md`, `channel-voice.md`.

These calls are the ones the Help Agent setup page makes. All go through `dispatch` (writes) and `dispatch_readonly` (reads, `method: "GET"`); paths start `/services/data/v68.0/connect/service/agent-deployment/`. `channelType` is `SMS` or `WhatsApp`, exactly as written.

## Step 1 — List the channels the agent can use

`dispatch_readonly` `GET .../agents/{agentId}/channels` with `query_params {"channelType": "<SMS|WhatsApp>"}`. The server decides what is eligible: SMS returns active Enhanced Text channels, WhatsApp returns Enhanced or Unified Messaging WhatsApp channels. Each candidate has `channelId`, `label`, `phoneNumber`, `attachedToAgent`, `currentRouting`, `takeoverRequired` and `expectedVersion`. Follow `nextPageToken` until it is absent.

Show each as *"Add agent to: {label} ({phoneNumber})"*, skipping any with `attachedToAgent: true`. If the list is empty:
- **SMS** → go to Step 3 (new SMS channel from a number the org owns).
- **WhatsApp** → no API creates a WhatsApp channel. Tell the user to connect a WhatsApp account in Setup (Messaging Settings) and come back. Stop this branch.

## Step 2 — Attach an existing channel

If the chosen candidate has `takeoverRequired: true`, show the user its `currentRouting` and ask whether to move it to the Help Agent; that routing stops working once they agree. Then `dispatch` `POST .../agents/{agentId}/messaging-channels/{channelId}/attachment`:

```json
{ "channelType": "<SMS|WhatsApp>", "takeoverConfirmed": <true only after the user agreed, else false>, "expectedVersion": "<expectedVersion from Step 1>" }
```

The response gives `sessionHandlerId` (the agent), `fallbackQueueId` and, for SMS, `provisioningStatus`. A version error means the channel changed since Step 1: list it again and repeat. Continue to Step 4.

## Step 3 — New SMS channel from an owned number

`dispatch_readonly` `GET .../messaging/procured-numbers` lists the org's SMS numbers (`id`, `phoneNumber`, `codeType`, `codeStatus`, `country`). Offer only `codeStatus: Live` numbers. If none exist, tell the user to buy an SMS number in Setup and come back; stop this branch.

`dispatch` `POST .../agents/{agentId}/sms-channels` with `{"channelLabel": "<label the user chose>", "senderCodeId": "<id of the number>"}`. One call creates or reuses the channel, attaches the agent with a fallback queue and starts provisioning. It returns `channelId` and `status` (`Pending` while provisioning, `Ready` when done). Repeating the call is safe: it finishes a partial attempt instead of making a second channel. If the number is already routed to another agent, use Step 2 instead.

## Step 4 — Hand-off to a person

Same two calls as Web Chat, with `surface: "messaging"` on the route. Without `surface` the route only wires Web Chat and Help Portal.

1. `dispatch` `POST .../messaging/escalation/flow` with `{"agentId": "<agentId>"}`. Capture `outboundFlowId` (a flow API name). Skip this call if Web Chat already ran it in this session and reuse that `outboundFlowId`.
2. `dispatch` `POST .../messaging/escalation/route` with `{"agentId": "<agentId>", "outboundFlowId": "<outboundFlowId>", "surface": "messaging"}`. Only this response's `escalationProvisioned: true` shows the hand-off is wired.

## Step 5 — Verify

`dispatch_readonly` `GET .../agents/{agentId}/channels-summary` must show the channel Ready/Active. SMS can stay Pending for a few minutes while provisioning finishes: poll, and report Pending rather than Ready if it has not settled.

## Rules / constraints

| Rule | Rationale |
|---|---|
| Set `takeoverConfirmed: true` only after the user agreed | It moves the channel's routing away from whatever uses it today |
| Pass `surface: "messaging"` on the escalation route | Without it the server writes only the Web Chat / Help Portal block |
| Never offer to create a WhatsApp channel | No API does it; the account is connected in Setup |
| Facebook, Apple Messages for Business, LINE, Custom and Email-to-Case are not handled here | No API attaches an agent to them; the admin does it in Setup (see "What has no API" in `SKILL.md`) |
