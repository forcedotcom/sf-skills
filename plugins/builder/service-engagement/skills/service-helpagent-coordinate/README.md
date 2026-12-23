# service-helpagent-coordinate

A skill that stands up a **Service Cloud Help Agent** (Agentforce ASA)
end-to-end on a Salesforce org, following the guided four-checkpoint flow of the
Help Agent Quick Setup wizard.

This is a **`-coordinate`** skill (per sf-skills taxonomy): it walks a canonical spec and calls the
Connect APIs the Help Agent setup page uses — it does **not** author a new agent primitive.

## What's here

| Path | Contents |
|---|---|
| `SKILL.md` | The skill: scope, coordinated skills, and the four-checkpoint workflow |
| `assets/help-agent-spec.md` | The canonical Help Agent spec — the guided flow (source of truth), kept small |
| `references/channel-web-chat.md` | Web Chat channel provisioning detail; loaded only when Web Chat is chosen |
| `references/channel-help-portal.md` | Help Portal (Agentforce Concierge on a new LWR site); loaded only when Help Portal is chosen |
| `references/channel-voice.md` | Voice: an owned number, or a link to buy one, wired to the agent; loaded only when Voice is chosen |
| `references/channel-messaging.md` | SMS and WhatsApp; loaded only when one of them is chosen |
| `references/output-report-format.md` | The two report shapes, templates, and "never include" list; loaded when writing the final report |

The spec is split for **progressive disclosure**: the per-channel branches live in `references/` and are read only when the flow reaches them, keeping the
always-loaded footprint small.

## Environment setup

This skill makes every org call through the Salesforce Headless 360 MCP connector (`discover`, `describe`, `dispatch`, `dispatch_readonly`); no path uses a Salesforce CLI command, and only Knowledge enablement goes to a sibling skill (`service-knowledge-enablement-orchestrator-configure`), when Knowledge is off. Connect the connector to the target org, and confirm Self-Service Concierge is enabled there (the agent-create API requires it).

## Quick start

1. Complete **Environment setup** above.
2. Use the skill from the Headless 360 catalog, or install it where your client loads skills (for Claude Code, copy the folder into `.agents/skills/`).
3. Ask:
   ```text
   I want to add a help agent to my Salesforce org so customers can get answers to
   common questions, manage their support cases, and reach a human agent when needed.
   I want it accessible as a chat widget on our customer website.
   ```
   The skill walks four checkpoints — identity → grounding → channel → go-live — waiting
   for your input at each. Nothing is built without confirmation.

## Status

- Tested on orgs with Data Cloud not yet provisioned — the readiness check enables Data
  Cloud (or hands off to the user to enable it) before proceeding. Any org shape that
  supports Agentforce + Data Cloud + Experience Cloud works.
- Creates the Help Agent from the official template (`self_service_agents__HelpAgent`) via `POST /connect/self-service/setup/helpAgent`.

## Troubleshooting

- **createHelpAgent errors** — Self-Service Concierge is probably not enabled in the org.
- **Channel create reports a generic failure** — the records may exist; poll `GET .../messaging/channels/enhanced-chat?prefix=<prefix>` before retrying.
- **Widget not on an existing site** — no API places the widget alone; add *Embedded Messaging* in Experience Builder.
- **MCP connector not responding** — reconnect it to the org.

## Related

- ECA / OAuth setup skill: `integration-connectivity-connected-app-configure`
- Channels with no API (Facebook, Apple Messages for Business, LINE, Email-to-Case, Custom, and the
  widget on an existing site) are listed as manual follow-ups; see `SKILL.md` "What has no API".
