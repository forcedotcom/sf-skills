# Channel branch — Voice

> **When to read this file.** Load it only when the user has selected **Voice** at Checkpoint 3 of `assets/help-agent-spec.md`. Web Chat → `channel-web-chat.md`. Help Portal → `channel-help-portal.md`. SMS / WhatsApp → `channel-messaging.md`.

Voice puts the Help Agent on a phone number with four Connect API calls, the same ones the Help Agent setup page makes. All calls go through `dispatch` (writes) and `dispatch_readonly` (reads, `method: "GET"`); paths start `/services/data/v68.0/connect/service/agent-deployment/voice/`. Run the phases in order and one at a time: each phase makes one Tooling write, which is why the server splits them.

## Step 1 — Find a number

1. `dispatch_readonly` `GET .../voice/channels` with `query_params {"agentId": "<agentId>"}` lists the voice channels already on this agent (`agentAttached`, `phoneNumber`). Do not offer those numbers again.
2. `dispatch_readonly` `GET .../voice/available-numbers` lists numbers the org already owns that are not on any voice channel (`phoneNumber`, `numberType`). If any come back, let the user pick one (long-list rules in `SKILL.md`) and continue to Step 2.
3. **No free number.** `dispatch_readonly` `GET .../voice/resell-eligibility`:
   - `canBuyResellNumbers: true` → `dispatch_readonly` `GET .../voice/provision-url` returns a signed link to the number-management page. Give the user the link; buying the number happens on that page, in their browser, not through this skill. When they say it is done, call `available-numbers` again and continue.
   - `false` → the org cannot buy numbers here. Tell the user to get a number in Setup (Feature Settings → Service → Contact Center) and come back. Stop the Voice branch.

A voice channel that already exists in the org but is not on this agent and is not returned by `available-numbers` cannot be moved to the agent by an API. Tell the user to change its routing in Setup and do not report it as wired.

## Step 2 — Create the channel (phase 1)

`dispatch` `POST .../voice/channels` with `{"agentId": "<agentId>", "phoneNumber": "<E.164 number>"}`. Leave `queueId` and `routingConfigId` out unless the user picked a queue: the server reuses or creates the agent's queue. Capture `channelId`, `queueId` and `routingConfigId` from the response. If `failedStep` or `errorMessage` is set, show it and stop the branch.

## Step 3 — Inbound routing (phase 2)

`dispatch` `POST .../voice/channels/{channelId}/attach` with `{"agentId": "<agentId>", "queueId": "<queueId>", "routingConfigId": "<routingConfigId>"}`. Passing both Ids from phase 1 avoids a second queue. `agentAttached: true` means calls now route to the agent.

## Step 4 — Hand-off to a person (phase 3)

`dispatch` `POST .../voice/channels/{channelId}/outbound-flow` with `{"agentId": "<agentId>"}` creates the escalation flow. Capture `outboundFlowApiName` (a flow API name, not a record Id).

## Step 5 — Add the voice blocks to the agent (phase 4)

`dispatch` `POST .../voice/channels/{channelId}/agent-script` with `{"agentId": "<agentId>", "outboundFlowApiName": "<from phase 3>"}`; add `escalationMessage` if the user gave one. Agents made from the Help Agent template have no telephony block, so without this call the number rings but never reaches the agent.

If any phase returns `failedStep`, report the phase and `errorMessage`, and rerun from that phase only. Do not rerun phase 1: it would make a second channel. `DELETE .../voice/channels/{channelId}` removes a half-built channel if the user wants to start again.

## Step 6 — Verify

`dispatch_readonly` `GET .../voice/channels?agentId=<agentId>` must list the number with `agentAttached: true`, and `GET .../agents/{agentId}/channels-summary` must show it Ready/Active. The queue has no members by default, so a call that escalates falls back until agents are added (Checkpoint 4).

## Step 7 — Loop

Return to the Checkpoint 3 loop: offer another channel or go-live.

## Rules / constraints

| Rule | Rationale |
|---|---|
| Run the four phases in order, one call each | Each phase makes one Tooling write; the server rejects more in one request |
| Never rerun phase 1 after it returned a `channelId` | It creates a second channel for the same number |
| Never claim a number was bought | Buying happens on the number-management page in the user's browser; only `available-numbers` proves it arrived |
| Never report an existing voice channel on another route as wired | No API moves it; the admin changes it in Setup |
