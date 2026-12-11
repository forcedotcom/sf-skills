---
name: service-de-headless-channel-configure-inputs
description: "Load when you need the full input list for the headless channel setup orchestrator — the base MESSAGE_TYPE/ORG_ALIAS prompt plus the type-specific fields required for WhatsApp, LINE, AppleBusinessChat, Facebook, and Text (SMS). Covers exactly which fields are required vs optional per channel type and the prompt text shown when MESSAGE_TYPE is omitted. DO NOT load for Stage 0's preflight-key derivation logic, which lives inline in the parent skill."
metadata:
  version: "1.0"
  related-skills: service-de-headless-channel-configure
---

# Inputs (from user)

- `{MESSAGE_TYPE}` — one of `WhatsApp`, `Line`, `AppleBusinessChat`, `Facebook`, `Text` (`Text` is the enum value for SMS — there is no `SMS` type). If omitted, the orchestrator prompts:
  ```text
  Which channel type are you setting up?
    1) WhatsApp
    2) Line
    3) AppleBusinessChat
    4) Facebook
    5) Text (SMS)
  Pick [1-5]:
  ```
- `{ORG_ALIAS}` — optional. `sf` CLI target-org alias. Defaults to `sf config get target-org`.
- Plus the type-specific inputs, which are forwarded to the dispatcher:

## If `MESSAGE_TYPE=WhatsApp`
- `{WABA_ID}` — WhatsApp Business Account ID
- `{PHONE_NUMBER_ID}` — Meta phone number ID (not the display number)
- `{CHANNEL_NAME}` — optional
- `{ISO_COUNTRY_CODE}` — optional, default `US`

## If `MESSAGE_TYPE=Line`
- `{LINE_CHANNEL_ID}` — numeric LINE channel id
- `{LINE_CREDENTIALS_FILE}` — path to a local file the user creates that holds the LINE channel
  secret and access token. Forward **only the path**. Never ask for, accept, or repeat the secret
  or token in chat, and never read the file in this orchestrator — `service-de-channel-create`
  reads it at the moment it builds the request. If the user pastes either value, don't echo or
  forward it; tell them to reissue it in the LINE Developers Console and put the new value in the
  file. File format and setup prompt: `service-de-channel-create` → `references/line.md`.
- `{CHANNEL_NAME}` — optional

## If `MESSAGE_TYPE=AppleBusinessChat`
- `{APPLE_BC_ID}` — Apple Business Chat Account ID
- `{CHANNEL_NAME}` — required

## If `MESSAGE_TYPE=Facebook`
- `{PAGE_ID}` — optional. Facebook Page ID (numeric string). If not provided, the insertion skill runs OAuth, fetches available pages, and prompts for selection.
- `{CHANNEL_NAME}` — optional. If not provided, the insertion skill prompts for it.

## If `MESSAGE_TYPE=Text` (SMS)
- `{SMS_NUMBER}` — the phone number / short code / toll-free number the channel sends from, already provisioned to the org. It's the platform key. **Required.**
- `{SMS_PROVIDER}` — optional. The code provider for the number (e.g. `Sinch`). The insertion skill always sends the `smsProvider` key to satisfy the Connect request shape (omitting it trips a `400`), but the value is neither validated nor persisted — it leaves no observable trace on the record. If the caller doesn't supply one it defaults to `""`; pass a real value only when you have it, since nothing downstream reads it.
- `{CHANNEL_NAME}` — optional. Falls back to the number if omitted.
- `{ISO_COUNTRY_CODE}` — optional, default `US`. Pass the real country if the number is non-US.

The orchestrator validates type-specific inputs upfront; missing ones raise a prompt before we burn a Stage 0 SOQL.

## Input formats (checked in Stage 0, before any query)

Stage 1 puts `{PLATFORM_KEY}`, `{MESSAGE_TYPE}`, and `{CHANNEL_ID}` straight into SOQL string
literals, and `{ORG_ALIAS}` into every command. Check each value against this table. If it doesn't
match exactly, re-prompt for it (or halt with `{ok:false, kind:"invalid-input", field, hint}` when
running unattended). Don't trim, escape, or reformat a bad value to make it fit.

| Input | Required format (whole value) |
| --- | --- |
| `{MESSAGE_TYPE}` | exactly one of `WhatsApp`, `Line`, `AppleBusinessChat`, `Facebook`, `Text` |
| `{ORG_ALIAS}` | `^[A-Za-z0-9._@-]+$` (an alias or a username) |
| `{PHONE_NUMBER_ID}`, `{WABA_ID}` | `^[0-9]{5,20}$` |
| `{LINE_CHANNEL_ID}` | `^[0-9]{5,20}$` |
| `{APPLE_BC_ID}` | a GUID: `^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$` |
| `{PAGE_ID}` | `^[0-9]{5,20}$` |
| `{SMS_NUMBER}` | `^\+?[0-9]{3,15}$` — ask for the number exactly as provisioned rather than rewriting it |
| `{ISO_COUNTRY_CODE}` | `^[A-Z]{2}$` |
| `{CHANNEL_ID}`, `{MCU_ID}` (read back from the org) | a Salesforce id: `^[A-Za-z0-9]{15}([A-Za-z0-9]{3})?$` |

`service-de-channel-create` repeats these checks (Stage 0.1) so it stays safe when invoked directly.

## Optional, any type

- `{QUEUE}` — a routing queue the user named (label, DeveloperName, or `00G` Id). Forwarded to `service-de-channel-routing-configure`, which validates it instead of prompting.
- `{REQUESTED_SETTINGS}` — not a field the user fills in; extract it from the request in Stage 0. One item per thing asked for:

| User says (examples) | Item | Facet / leaf input |
| --- | --- | --- |
| "initial response: 'Thanks for reaching out…'" | `auto-response:InitialResponse` | `auto-responses`, `TextResponse` with that text |
| "when an agent engages: '…'" | `auto-response:AgentEngagedResponse` | `auto-responses` |
| "when the customer goes idle, after 10 minutes: '…'" | `auto-response:EndUserIdleResponse` | `auto-responses`, `responseTimeoutInMins=10` |
| "when the conversation ends / customer stopped responding: '…'" | `auto-response:AgentEndEngagementResponse` / `auto-response:EndUserInactiveResponse` | `auto-responses` |
| "implicit opt-in consent with STOP, END as opt-out keywords" (keywords given with a consent type) | none — these are consent inputs, not a separate item | Stage 3.5: forwarded as the language-keyword record's `OptOutKeywords` / `OptInKeywords` |
| "a Help keyword 'help'", "add OptOut keywords STOP, END" (no consent type) | `keywords:<Help\|OptOut\|OptIn>:<language>` | `keywords` |
| "session idle timeout 15 minutes", "end inactive sessions after 20" | `inactivity:endUserIdleTimeOut` / `inactivity:endInactiveSessionTimeOut` | `inactivity` (MIAW-only → `notApplicable` here) |
| "reset the timer when an agent replies" | `inactivity:isAgentMessageResetInactivityEnabled` | `inactivity` (Apple/Facebook only) |
| "use explicit / double opt-in" | `consent:<ConsentType>` | Stage 3.5, not Stage 4.5 |

Response text that references an existing messaging component by name (`ConversationMessageDefinition`) uses the `MessageDefinition` shape instead of `TextResponse` — the settings leaf handles both. Don't create messaging components from this orchestrator.
