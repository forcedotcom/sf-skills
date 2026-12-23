---
name: service-de-channel-activate
description: "Activate an Enhanced `MessagingChannel` (WhatsApp/Apple/Facebook/SMS/RCS) by PATCHing `MessagingChannelUsage.DeploymentStatus` from `Disabled` to `Provisioning` via the REST sobject endpoint. The UDD save-hook dispatches by `MessageType` for the external callout (`WHATS_APP`→Meta `/register`, `FACEBOOK`→`subscribeFacebookPage`, `TEXT`→`registerCsotSms`; Apple/LINE need none), writes the terminal `Active`/`Error`, and flips `IsActive`. Synchronous on the HTTP response — WhatsApp returns 204 after Meta confirms (~15-21s); no-callout channels are near-instant. No Aura RPC, no CSRF cookies. Use to activate an already-inserted Enhanced channel headlessly via REST. Do not use for full end-to-end setup — use `service-de-headless-channel-configure`."
metadata:
  version: "1.1"
  minApiVersion: "67.0"
  domains: ["Service"]
  cliTools:
    - tool: ["jq"]
      semver: ">=1.6.0"
    - tool: ["node"]
      semver: ">=20.0.0"
    - tool: ["sf"]
      semver: ">=2.0.0"
  relatedSkills:
    - "service-de-channel-create"
    - "service-de-channel-routing-configure"
    - "service-de-channel-settings-configure"
    - "service-de-headless-channel-configure"
---

# Activating a Messaging Channel

## What this skill does

Given a `{CHANNEL_ID}`, reads the channel's `MessagingChannelUsage.Id`, then fires `PATCH /services/data/v{V}/sobjects/MessagingChannelUsage/{MCU_ID}` with body `{"DeploymentStatus":"Provisioning"}`. The server validates the transition, then a post-commit observer dispatches by `MessageType` for the external callout (`WHATS_APP` → Meta `/register`, `FACEBOOK` → page subscribe, `TEXT` → SMS registration; `AppleBusinessChat`, `Line` and everything else take the `default` branch with no callout), writes the terminal `Active` or `Error` (with `ErrorReason` and `ErrorDetails`), and flips `MessagingChannel.IsActive` on `Active`. It is all synchronous within the PATCH: WhatsApp returns after ~15-21s, Apple / LINE in ~1s. Full chain and code references: `references/server-chain.md`.

## Reference File Index

| Reference file | Load when |
| --- | --- |
| `references/phone-verification.md` | Stage 3 comes back `Error` on a WhatsApp channel with `ErrorDetails` containing `NUMBER_NOT_VERIFIED` or `REVERIFICATION` — the phone-number OTP verification sub-flow. |
| `references/worked-examples.md` | You want a reference run of the WhatsApp happy-path, Apple activation, a readiness failure, or the already-active no-op. |
| `references/server-chain.md` | You need the validator / save-hook / observer detail, the per-type callout dispatch, or why REST PATCH equals the old Apex path. |
| `references/gotchas.md` | Troubleshooting an unexpected result, or before modifying this skill — the eleven known gotchas. |

## When NOT to use this skill

- **The channel is already `IsActive=true`.** Re-firing is blocked by the API transition validator (`Active → Provisioning` is not in `getValidAPIStatusTransitions()`) — the PATCH would return 400. The Stage 1 precondition check catches this: it emits `noop:true` when the MCU is also `Active`, and `state-mismatch` otherwise.
- **Routing isn't configured.** `activateChannelUsage` used to fail with `LiveMessageSetupException` / `nullQueueId` at the Apex entry point. With the REST path the same guard lives in `validateChannelReadinessOnProvisioning` — write with `SessionHandlerId=null && FallbackQueueId=null` → 400 `FIELD_INTEGRITY_EXCEPTION`. Run `service-de-channel-routing-configure` first. The Stage 1 check still runs defensively.
- **The MCU doesn't exist.** Can't PATCH a row that's missing. Run the insertion skill first — it always creates the MCU as a side-effect of `addChannel`.

## Inputs (from caller)

- `{CHANNEL_ID}` — a 15- or 18-char `MessagingChannel.Id` (prefix `0Mj`). The channel must already exist with a non-null `SessionHandlerId` or `FallbackQueueId`. If the caller gives the channel's `DeveloperName` instead (`{DEVELOPER_NAME}`), Stage 0 resolves the Id.
- `{ORG_ALIAS}` — optional; the `sf` CLI target-org alias. Default: whatever `sf config get target-org` returns. Used for OAuth and SOQL reads.
- `{API_VERSION}` — optional; REST API version. Default: `68.0`. Any version where `MessagingChannelUsage` is addressable as a standard sobject is fine (v50+ should work; not exhaustively tested).

Unlike the old Aura-based version of this skill, there are no `{POLL_TIMEOUT_S}` / `{POLL_INTERVAL_S}` inputs — the PATCH is synchronous end-to-end.

## Output (to caller)

**Success — channel is live:**
```json
{"ok": true, "channelId": "0Mj...", "mcuId": "0gL...", "deploymentStatus": "Active", "isActive": true, "messageType": "WhatsApp", "durationMs": 20934}
```

**Success — no-op (already active):**
```json
{"ok": true, "noop": true, "channelId": "0Mj...", "mcuId": "0gL...", "deploymentStatus": "Active", "isActive": true, "message": "Channel already active"}
```

**Failure — precondition not met:**
```json
{"ok": false, "kind": "no-routing",     "hint": "run service-de-channel-routing-configure first"}
{"ok": false, "kind": "no-mcu",         "hint": "no MessagingChannelUsage row for this channel — run the insertion skill first"}
{"ok": false, "kind": "channel-missing","hint": "MessagingChannel id not found"}
{"ok": false, "kind": "channel-not-found", "developerName": "..."}
{"ok": false, "kind": "invalid-input", "field": "developerName"}
{"ok": false, "kind": "state-mismatch", "channelId": "0Mj...", "isActive": true, "deploymentStatus": "Disabled|Error|null", "hint": "..."}
```

**Failure — validator or server-side provisioning error:**
```json
{"ok": false, "kind": "readiness-failed", "errorCode": "FIELD_INTEGRITY_EXCEPTION",
 "message": "...", "hint": "validateChannelReadinessOnProvisioning rejected the write — most commonly missing consent; run service-de-channel-settings-configure first"}
{"ok": false, "kind": "provisioning-error", "mcuId": "0gL...", "errorReason": "ProvisioningError", "errorDetails": "WhatsAppNumberRegistrationError__..."}
{"ok": false, "kind": "verification-failed", "hint": "WhatsApp phone number verification failed or was declined by user"}
{"ok": false, "kind": "verification-request-failed", "errorCode": "...", "message": "...", "hint": "Could not request verification code from Meta"}
```

**Failure — auth / transport:**
```json
{"ok": false, "kind": "auth",      "hint": "OAuth token invalid / expired — run 'sf org login web'"}
{"ok": false, "kind": "transport", "status": 500, "message": "..."}
```

---

## Stage 0: Resolve the channel Id (only when given a DeveloperName)

Skip this stage when the caller passed `{CHANNEL_ID}`. Otherwise check `{DEVELOPER_NAME}` against `^[A-Za-z][A-Za-z0-9_]{0,79}$` before it goes into SOQL; if it doesn't match, emit `{ok:false, kind:"invalid-input", field:"developerName"}` and stop. Then look the channel up:

```bash
sf data query --target-org '{ORG_ALIAS}' \
  --query "SELECT Id, DeveloperName FROM MessagingChannel WHERE DeveloperName = '{DEVELOPER_NAME}'" \
  --json > /tmp/amc-resolve.json
```

One record → `{CHANNEL_ID} = records[0].Id`, continue to Stage 1. Zero records → emit `{ok:false, kind:"channel-not-found", developerName}` and stop; don't guess another channel.

## Stage 1: Precondition checks

Read the channel, then its MCU, as two separate SOQL calls. A combined subquery would be cheaper but fails on orgs where the child relationship is unnameable (see gotcha #4).

```bash
sf data query --target-org '{ORG_ALIAS}' \
  --query "SELECT Id, DeveloperName, MessageType, IsActive, SessionHandlerId, FallbackQueueId, MessagingPlatformKey FROM MessagingChannel WHERE Id = '{CHANNEL_ID}'" \
  --json > /tmp/amc-precheck-channel.json

sf data query --target-org '{ORG_ALIAS}' \
  --query "SELECT Id, DeploymentStatus, DeploymentType, ErrorReason, ErrorDetails FROM MessagingChannelUsage WHERE MessagingChannelId = '{CHANNEL_ID}'" \
  --json > /tmp/amc-precheck-mcu.json
```

Let `channel = /tmp/amc-precheck-channel.json records[0]` and `mcu = /tmp/amc-precheck-mcu.json records[0]`:

| Condition | Envelope |
| --- | --- |
| Channel query returned 0 records | `{ok:false, kind:"channel-missing", hint:"MessagingChannel id not found"}` |
| `channel.IsActive === true` and `mcu.DeploymentStatus === "Active"` | `{ok:true, noop:true, channelId, mcuId, deploymentStatus:"Active", isActive:true, message:"Channel already active"}` — return |
| `channel.IsActive === true` but the MCU is missing or not `Active` | `{ok:false, kind:"state-mismatch", channelId, isActive:true, deploymentStatus:<mcu.DeploymentStatus or null>, hint:"the channel says active but its MessagingChannelUsage doesn't — check the channel in Setup → Messaging Settings before retrying"}` — return; don't PATCH |
| `channel.SessionHandlerId == null && channel.FallbackQueueId == null` | `{ok:false, kind:"no-routing", hint:"run service-de-channel-routing-configure first"}` |
| MCU query returned 0 records | `{ok:false, kind:"no-mcu", hint:"no MessagingChannelUsage row for this channel — run the insertion skill first"}` |
| Otherwise | Record `{MCU_ID} = mcu.Id`, `{MESSAGE_TYPE} = channel.MessageType`, `{MESSAGING_PLATFORM_KEY} = channel.MessagingPlatformKey`, `{INITIAL_MCU_STATUS} = mcu.DeploymentStatus` and continue to Stage 2. An MCU left in `Error` by an earlier attempt is not a blocker: `Error → Provisioning` is a valid retry (gotcha #2), so re-fire the PATCH and classify the new terminal state. |

Also record `{T0}` (epoch ms at start of Stage 2) so the final envelope can report `durationMs`.

### Stage 1.1: Fast path for already-provisioning MCU

If `{INITIAL_MCU_STATUS} === "Provisioning"`, another write is still mid-flight: skip Stage 2 and go to Stage 3. Don't fire a second PATCH. (A rare race: the observer is synchronous, so `Provisioning` is normally invisible from outside.)

---

## Stage 2: PATCH `MessagingChannelUsage.DeploymentStatus = "Provisioning"`

Use `sf api request rest` so authentication stays inside the CLI's transport — no OAuth token is ever extracted into shell state.

Fire the PATCH. **This call can take 15-30 seconds for WhatsApp.** Before the 204 comes back, the server synchronously runs `validateChannelReadinessOnProvisioning` → save-hook → post-commit observer `runProvisioning` → `WHATS_APP` dispatch → Meta `/register` (proxied through the Admin API) → terminal `Active`/`Error` write → `IsActive` sync. `sf api request rest` has no separate client-side timeout to raise; it waits on the underlying HTTP call.

```bash
sf api request rest \
  "/services/data/v{API_VERSION}/sobjects/MessagingChannelUsage/{MCU_ID}" \
  --method PATCH \
  --target-org '{ORG_ALIAS}' \
  --header 'Content-Type: application/json' \
  --body '{"DeploymentStatus":"Provisioning"}' \
  --include \
  > /tmp/amc-patch-response.txt 2>&1
HTTP_CODE=$(grep -m1 -oE '^HTTP/[0-9.]+ [0-9]{3}' /tmp/amc-patch-response.txt | awk '{print $2}')
```

`--include` prints the HTTP status/headers block ahead of the (typically empty, on 204) body. Match the `HTTP/x.y NNN` status line itself — **not** `head -1`: with `2>&1`, the CLI's `Warning: @salesforce/cli update available from 2.150.6 to 2.154.4` line can come first, and a bare 3-digit grep then returns `150`.

Classify by HTTP status:

| Status | Body | Handling |
| --- | --- | --- |
| 204 | empty | Success. The observer ran to completion; MCU is `Active` or `Error`. Continue to Stage 3 to read the terminal state. |
| 400 | `[{errorCode:"FIELD_INTEGRITY_EXCEPTION", message:"..."}]` | Validator rejection. See table below. |
| 400 | `[{errorCode:"INVALID_FIELD_FOR_INSERT_UPDATE" or "MALFORMED_ID", ...}]` | Skill bug — the MCU_ID from Stage 1 was wrong, or the body shape is off. Emit `{ok:false, kind:"transport", status:400, message}`. |
| 401 | (usually empty) | Bearer token invalid. Emit `{ok:false, kind:"auth", hint:"OAuth token invalid / expired — run 'sf org login web'"}`. |
| 403 | `[{errorCode:"INSUFFICIENT_ACCESS"}]` | User lacks perm to write `DeploymentStatus`. Emit `{ok:false, kind:"business", errorCode:"INSUFFICIENT_ACCESS", message}`. |
| 5xx | varies | Transport. The observer may have partially committed — Stage 3's SOQL is the source of truth. Read MCU state; if it's `Active`, continue to Stage 4 and add `"warning": "activation PATCH returned {status}; success confirmed by read-back"` to the envelope only if Stage 4 confirms `IsActive=true`. If `Error` or still `Disabled`, classify as `{ok:false, kind:"transport", status, message}`. |

**Known 400 `FIELD_INTEGRITY_EXCEPTION` messages:**

| Message fragment | Meaning | Envelope |
| --- | --- | --- |
| "invalid deployment status transition" | The current status doesn't allow `→ Provisioning` (e.g. MCU is already `Active` — Stage 1 should have caught this, but there's a race window). | Re-read MCU; if now `Active`, go to Stage 4 and emit the success-noop envelope only if Stage 4 confirms `IsActive=true`. If `Provisioning`, Stage 3 poll. Otherwise emit `{ok:false, kind:"readiness-failed", ...}`. |
| "consent" / "keyword" / mentions of STOP/HELP | `validateChannelReadinessOnProvisioning` rejected — channel doesn't have required consent configured. | `{ok:false, kind:"readiness-failed", errorCode:"FIELD_INTEGRITY_EXCEPTION", message, hint:"channel requires a ConsentType and a matching MsgChannelLanguageKeyword record (opt-out keyword + confirmation) before activation — run service-de-channel-settings-configure"}`. |
| "routing" / "queue" / "SessionHandler" | Routing precondition (Stage 1 should have caught, but the validator re-checks). | `{ok:false, kind:"no-routing", message, hint:"run service-de-channel-routing-configure first"}`. |
| other | Unrecognized validator error. | `{ok:false, kind:"readiness-failed", errorCode, message}`. |

---

## Stage 3: Read the terminal MCU state

The PATCH is synchronous, so by the time we're here the MCU is `Active` or `Error` — no polling. Read once:

```bash
sf data query --target-org '{ORG_ALIAS}' \
  --query "SELECT Id, DeploymentStatus, ErrorReason, ErrorDetails FROM MessagingChannelUsage WHERE Id = '{MCU_ID}'" \
  --json > /tmp/amc-poststate-mcu.json
```

| Status | Handling |
| --- | --- |
| `Active` | Continue to Stage 4. |
| `Error`, WhatsApp, `ErrorDetails` contains `NUMBER_NOT_VERIFIED` or `REVERIFICATION` | Phone number needs OTP verification with Meta. Continue to Stage 3.2. (`ErrorReason` is just `ProvisioningError` here — the verification signal is only in `ErrorDetails`; see gotcha #9.) `ErrorDetails` is capped at 255 chars, so the Meta message at the end will usually be cut off mid-sentence — that's expected and harmless. All you need is the `NUMBER_NOT_VERIFIED (code 100, subcode 2593005)` part near the start, which always survives. |
| `Error` (other) | Emit `{ok:false, kind:"provisioning-error", mcuId, errorReason, errorDetails}`, with `errorDetails` verbatim — it is the actual cause; surface it to the user, not just `errorReason` (gotcha #8). |
| `Provisioning` | Unexpected — the observer was supposed to terminate before the PATCH returned 204. Fall through to a defensive poll (see Stage 3.1). |
| `Disabled` | The PATCH returned 204 but the write didn't take? Emit `{ok:false, kind:"transport", message:"PATCH returned 204 but MCU is still Disabled — observer didn't commit"}`. |

### Stage 3.2: WhatsApp phone number verification (only if `ErrorDetails` contains `NUMBER_NOT_VERIFIED` or `REVERIFICATION`)

This sub-flow only runs for WhatsApp channels whose activation failed because Meta hasn't verified the phone number. **If the MCU comes back `Error` with `ErrorDetails` containing `NUMBER_NOT_VERIFIED` or `REVERIFICATION` (WhatsApp only), load `references/phone-verification.md` and follow it** to drive the phone-number verification sub-flow (request code → prompt user → validate code → retry activation once). Move into it directly — don't emit `provisioning-error` for this case. Its terminal envelopes are the Stage 4 success, `verification-declined`, `verification-request-failed`, or `verification-failed`.

### Stage 3.1: Defensive poll (only if Stage 3 saw `Provisioning`)

`runProvisioning` has no async step for any message type, so this should not happen in steady state (possible causes: an exception between the callout and the terminal write, or an unaccounted-for MessageType). If Stage 3 returned `Provisioning`, loop:

```bash
for i in 1 2 3 4 5 6 7 8 9 10; do
  sleep 3
  STATUS=$(sf data query --target-org '{ORG_ALIAS}' \
    --query "SELECT DeploymentStatus FROM MessagingChannelUsage WHERE Id='{MCU_ID}'" --json \
    | node -e 'console.log(JSON.parse(require("fs").readFileSync(0,"utf8")).result.records[0].DeploymentStatus)')
  case "$STATUS" in
    Provisioning) continue ;;
    Active|Error) break ;;
  esac
done
```

Max wait: 30s. If still `Provisioning` after the loop: emit `{ok:false, kind:"timeout", mcuId, lastStatus:"Provisioning", elapsedS:30}`. Verified on WhatsApp/wadtesting 2026-04-30: this loop should never actually iterate.

---

## Stage 4: Verify `MessagingChannel.IsActive`

The observer flips `IsActive` inside the same callback as the status terminal write. In principle this is set by the time the PATCH returns. Confirm:

```bash
sf data query --target-org '{ORG_ALIAS}' \
  --query "SELECT Id, IsActive FROM MessagingChannel WHERE Id = '{CHANNEL_ID}'" --json > /tmp/amc-verify-channel.json

sf data query --target-org '{ORG_ALIAS}' \
  --query "SELECT Id, DeploymentStatus, ErrorReason, ErrorDetails FROM MessagingChannelUsage WHERE Id = '{MCU_ID}'" --json > /tmp/amc-verify-mcu.json
```

Both reads are fresh — don't reuse a status from an earlier stage, including after the phone-verification retry. **This is the only place the skill emits a success envelope** (apart from the Stage 1 no-op, which applies the same two checks): a 204, a 5xx followed by a good MCU read, or a successful retry is not proof on its own.

If MCU `DeploymentStatus === "Active"` and `IsActive === true`: compute `durationMs = Date.now() - T0` and emit success with both read-back values. If the MCU is no longer `Active`, emit `{ok:false, kind:"provisioning-error", mcuId, errorReason, errorDetails}` from this read. If `IsActive !== true` despite MCU `Active`: the `IsActive` sync pass skipped (e.g. `isTransitioningStatus` was true when the observer ran, which shouldn't happen post-terminal). Emit:

```json
{"ok": false, "kind": "provisioning-error", "mcuId": "...", "errorReason": "mcu-active-but-channel-inactive",
 "errorDetails": "MCU DeploymentStatus=Active but MessagingChannel.IsActive=false — observer's IsActive sync pass didn't run. Inspect MessagingChannelUsageFunctionsHelper.handlePostSave."}
```

---

## Stage 5: Report to caller

Build the success envelope:

```json
{"ok": true, "channelId": "{CHANNEL_ID}", "mcuId": "{MCU_ID}", "deploymentStatus": "Active",
 "isActive": true, "messageType": "{MESSAGE_TYPE}", "durationMs": 20934}
```

If this skill is the leaf (user invoked it directly), render:

- `Success — Activated — MessagingChannel {CHANNEL_ID} ({messageType}) is now live. MCU DeploymentStatus=Active, IsActive=true. (~{durationMs/1000}s)`
- `Info: Already active — MessagingChannel {CHANNEL_ID} is IsActive=true. No changes.` (no-op path)
- `Error: Routing not configured — run 'service-de-channel-routing-configure' skill first.` (no-routing)
- `Error: No MessagingChannelUsage row — run the insertion skill first.` (no-mcu)
- `Error: Channel {CHANNEL_ID} reports IsActive=true but its MessagingChannelUsage is {deploymentStatus} — check it in Setup before retrying.` (state-mismatch)
- `Error: Readiness check failed: {message} — if it mentions consent/keywords, run 'service-de-channel-settings-configure' first.` (readiness-failed)
- `Error: Activation failed: {errorReason} — {errorDetails}` (provisioning-error)
- `Error: WhatsApp phone number verification failed: {hint}` (verification-failed)
- `Error: Could not request verification code: {message}` (verification-request-failed)
- `Timeout: Activation timed out after {elapsedS}s with MCU.DeploymentStatus={lastStatus}. Defensive-poll limit hit; this is unusual. Check MCU {mcuId} in Setup.` (timeout)

---

## Worked examples

For end-to-end activation traces (WhatsApp happy-path, Apple activation, a readiness-validator failure, and the already-active no-op), see `references/worked-examples.md`.

---

## Gotchas

Eleven known gotchas — synchronous PATCH timing for WhatsApp, valid API status transitions, the `IsActive` sync pass, relationship-name variance across orgs, consent preconditions, `DeploymentStatus` picklist casing, the REST-vs-Apex equivalence, reading failures from `ErrorDetails` (not `ErrorReason`), detecting the OTP-verification case, OAuth token extraction, and the Status-code-409 Admin API conflict. Before troubleshooting an unexpected result or modifying this skill, load `references/gotchas.md` and follow it.
