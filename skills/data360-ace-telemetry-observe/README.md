# Data 360 ACE Observability Monitor Skill

A read-only, customer-facing skill that **answers ACE (Agentic Context Engine) observability questions** from Data Cloud telemetry. It reports; it does not build dashboards, reports, or calculated insights, and it never writes to the org.

## What This Is

ACE emits pre-aggregated telemetry to the Data Cloud DMO `ssot__TelemetryMetrics__dlm`. This skill reads that DMO with Data Cloud SQL (through the Data 360 MCP server) and answers questions like "how is ACE doing?", "why are context retrievals failing?", or "what errors is ACE throwing?" with:

- **Context Retrieval** — success / partial / failure rates and calls per day
- **Memory Write** — writes per day, failure rate, conversations created
- **Memory (curation)** — memories created, memories per conversation, category mix
- **Latency** — average response time per service
- **Errors** — top errors by plain-language description (never a bare code), share of errors, agents affected, last seen

The default view is **last 24h vs the 7-day daily average**, leading with rates, not raw counts.

## How It Differs From Dashboard Tooling

This skill is intentionally lightweight: it gives an answer in chat, not a built artifact. It creates nothing in the org — no calculated insights, no reports, no dashboards — so there is no setup wait, no credit consumption, and no teardown. Every call is a read.

## File Structure

```text
sf-d360-ace-observability-monitor/
├── SKILL.md    # The full monitoring workflow, data model, and error meanings
└── README.md   # This file
```

## Transport

All org access goes through the **Data 360 MCP server**'s three facade tools — `search`, `payload_examples`, and `execute`. The skill uses `search` to find the Data Cloud query operation, `payload_examples` for its request shape, and `execute` to run read-only Data Cloud SQL. The literal tool names are prefixed by your server (e.g. `mcp__<server>__execute`); the prefix varies by environment, so the skill uses the bare names. No Salesforce CLI, no hand-rolled HTTP, no tokens handled by the skill.

## Prerequisites

- The Data 360 MCP server is connected and bound to the intended org.
- Observability is turned on for a dataspace (Setup → "MuleSoft Observability" → select the dataspace → turn on Observability).
- ACE is already sending telemetry to the org.

The skill queries the **default** dataspace first and asks which dataspace to use only if the default has no ACE telemetry. Because `ssot__TelemetryMetrics__dlm` also holds non-ACE telemetry (e.g. MuleSoft), it proves ACE rows exist before reporting, and never searches other dataspaces on its own.

## Limits (stated honestly in replies)

- P95, single-request traces, and cost are not in the data — the skill says so rather than guessing.
- Error codes are only named as a cause when a query shows them in the window; the skill never infers a cause.
- Unrecognised error codes are reported as-is, labelled "unrecognised error".

## Compatibility

- **API version:** Connect v68.0.
- **Org reads:** require the Data 360 MCP server (`search` / `payload_examples` / `execute`), connected and bound to the intended org. The MCP server signs requests with session-bound credentials, so this skill never handles tokens, org aliases, or instance URLs.

## License

Provided for use with Salesforce Data 360 products.
