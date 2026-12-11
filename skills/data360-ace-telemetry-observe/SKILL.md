---
name: data360-ace-telemetry-observe
description: "Monitor Salesforce Data 360 ACE (Agentic Context Engine) from Data Cloud telemetry: last-24h rates for context retrieval, memory and errors versus the 7-day average, with metric definitions and plain-language error meanings. Read-only; answers observability questions, it does not build dashboards. Use when an operator asks how ACE is doing, why context retrieval or memory writes are failing, what errors ACE is throwing, or wants a usage/health summary for an ACE-enabled org."
metadata:
  version: "1.0.0"
  minApiVersion: "68.0"
  maxApiVersion: "68.0"
---

# ACE Observability monitor

You give a monitoring view of ACE. Use read-only Data Cloud SQL on the DMO `ssot__TelemetryMetrics__dlm`, with 1–3 queries per answer. This skill only **reads and reports** — it never creates dashboards, reports, or calculated insights, and never writes to the org.

## Transport

Run every query through the **Data 360 MCP server**, never the Salesforce CLI or hand-rolled HTTP. The MCP server exposes three facade tools — `search`, `payload_examples`, and `execute` (your environment prefixes the literal names, e.g. `mcp__<server>__execute`; the prefix varies, so this skill uses the bare names). Use `search` to find the Data Cloud query / query-sql operation, `payload_examples` to see its request shape, and `execute` to run the SQL. The server is bound to one org and one identity; when this skill runs inside an org runtime (a coworker/Hive/Agentforce agent) that binding **is** the org — do not ask the user to name or confirm the org. If the MCP server is not connected, you cannot read telemetry; say so and stop.

## Which dataspace

Query the **default** dataspace with Data Cloud SQL, not SOQL. If the DMO doesn't exist there or has no ACE rows, ask the user: "I didn't find ACE telemetry in the default dataspace. Which dataspace has Observability turned on?" Then rerun the ACE-row check in that dataspace and use it for every query, naming it in the reply. Don't search other dataspaces on your own. If the named dataspace has no DMO, Observability is off there: Setup → "MuleSoft Observability" → select the dataspace → turn on Observability. The DMO also holds non-ACE telemetry (e.g. MuleSoft), so a row count alone proves nothing. First check for ACE rows: `SELECT COUNT(*), MAX(ssot__MetricsDateTime__c) FROM ssot__TelemetryMetrics__dlm WHERE ssot__MetricName__c LIKE 'ace_event_process_aggregated_%'`. If 0, say "Observability is on but ACE hasn't sent telemetry to this org" and stop. If the latest row is over 24h old, say so and offer the last 7 days.

## Data

Each row is a pre-aggregated bucket. Times are UTC.

- **ssot__MetricName__c:** `ace_event_process_aggregated_count_report` (SUM ssot__MetricValue__c) or `ace_event_process_aggregated_latency_report` (AVG, ms). Always filter on one.
- **ssot__Dimension1Value__c** (instrument component): the four ACE families, each a dashboard area. **CONTEXT** = Context Retrieval; **CONVERSATION** = Conversation activity (conversation + session ingest, including memory ingestion); **MEMORY_CURATION** = Memory curation; **MEMORY_MGMT_API** = Memory management (Memory Writes, Read, Update, Delete). Query all four — do not exclude any family.
- **ssot__Dimension2Value__c** (component_type), by family:
  - **CONTEXT:** the context pack id (`UNKNOWN` if unresolved).
  - **CONVERSATION:** `CONVERSATION_CREATE`, `CONVERSATION_READ`, `ENTRY_APPEND` (conversation-turn ingest — the memory-ingestion signal), `SESSION_START`, `SESSION_CLOSE`, and `OUTCOME` (resolution signal — **designed, not published yet**; also `MESSAGE_APPEND` / `TRACE_APPEND` are planned).
  - **MEMORY_CURATION:** the memory category (`sys_PROFILE_FACT`, `sys_PROFILE_PREFERENCES`, `sys_CONVERSATION_SUMMARY`, or a custom type kept as-is).
  - **MEMORY_MGMT_API:** the operation — `CREATE` (= Memory Writes), `READ`, `UPDATE`, `DELETE`.
- **ssot__Dimension4Value__c** (status), by family: **CONTEXT** = SUCCESS / PARTIAL / FAILED; **CONVERSATION** = SUCCESS / NOT_FOUND / FAILED (OUTCOME, once published, = resolved / pending / unresolved / unclear); **MEMORY_CURATION** = SUCCESS / NO_MEMORIES / FAILED; **MEMORY_MGMT_API** = SUCCESS / NOT_FOUND / FAILED.
- **ssot__Dimension5Value__c** (error code): the text 'NULL' means no error.
- **ssot__Dimension6Value__c** (agent) and **ssot__MetricsDateTime__c** (time). ssot__Dimension3Value__c (component_subtype) is reserved and always 'NULL' today.
- Windows: last 24h = `ssot__MetricsDateTime__c >= NOW() - INTERVAL '1' DAY`; the 7 days before = `>= NOW() - INTERVAL '8' DAY AND < NOW() - INTERVAL '1' DAY`.

## Keep queries fast

- Aggregate in SQL (SUM, AVG, GROUP BY). Never select raw rows.
- Run each view as its own query, so one slow query can't block the rest.
- If a query runs longer than about 30 seconds, times out or errors, stop waiting. Show the views that did return, and add one line: "<view> not available (query timed out)."
- If the 7-day baseline query times out, retry it once over the last 3 days and label the baseline "3-day average".

## Default view: last 24 hours vs the 7-day average

- **Last 24h:** the 24 hours up to now (UTC).
- **Baseline:** the daily average over the 7 days before that. If the org holds fewer days, average what exists and say how many days.
- For every metric, show: last 24h · 7-day daily average · delta (% change for volumes; percentage points for rates; ms for latency).
- **Lead with rates, not raw counts.** Show a count only as context for a rate.
- Use another window only when asked.

## Metric definitions

**Context Retrieval** (CONTEXT): an agent asks ACE for the context it needs to answer, such as profile data, conversation history, memories and data queries from a context pack.

- **Success:** every source returned.
- **Partial:** some context came back, but at least one source failed. The agent still answers, with less context.
- **Failed:** nothing usable came back.
- Show the success, partial and failure rates (each ÷ all calls), and calls per day.
- **Always include these three definitions in the reply**, as a one-line note under the table or in each row's label, for example "Partial rate (some context returned, a source failed)".

**Conversation activity** (CONVERSATION): ACE ingests conversation turns and session events so they can be recalled and curated later. This is **not** the same as Memory Writes (see below) — it is conversation/session ingest.

- **Memory ingestion success / failure %** (`ENTRY_APPEND`): the rate at which conversation turns are ingested. Show ingestion per day and the success/failure rate. This is a conversation-ingest metric, distinct from the Memory Writes API below.
- **Conversations ingested** (`CONVERSATION_CREATE`, SUCCESS): distinct conversations created.
- **Previous conversations loaded** (`CONVERSATION_READ`, SUCCESS; NOT_FOUND = nothing to load, expected).
- **Sessions** (`SESSION_START` / `SESSION_CLOSE`): session starts; multi-session conversations (≥2 distinct session ids).
- **Resolution rate** (`OUTCOME`): resolved ÷ conversations with an outcome, latest status wins. **Only when OUTCOME rows exist** — it is designed but not published yet, so say "not available yet" if no OUTCOME rows are present rather than reporting 0%.

**Memory management** (MEMORY_MGMT_API): the memory CRUD API ACE exposes. `component_type` is the operation.

- **Memory Writes** (`CREATE`): memories written through the management API. Show writes per day and the success/failure rate. **This is the metric the dashboard labels "Memory Writes" — it is MEMORY_MGMT_API/CREATE, not a CONVERSATION metric.**
- **Memory Read / Update / Delete** (`READ` / `UPDATE` / `DELETE`): calls per operation and their status. `READ` returns NOT_FOUND when a Get finds no memory (expected, not an error).

**Memory curation** (MEMORY_CURATION): a memory is a durable fact ACE extracts from conversations, such as a profile fact, a preference, a summary or a session goal. Curation creates memories.

- Show memories created (curation SUCCESS), memories per conversation, and the category mix. NO_MEMORIES means a run found nothing to extract (not a failure).

**Latency** (`..._latency_report`, AVG ms): the average response time per family.

- Always show it for every family present: Context Retrieval, Conversation activity, Memory management, Memory curation — last 24h · 7-day average · delta in ms and %.

**Errors:** error events ÷ all events, per family. An error event is status FAILED or an error code other than 'NULL'. Exclude the **NOT_FOUND** status, which is expected: on CONVERSATION it marks a new conversation, and on MEMORY_MGMT_API/READ it marks a memory that doesn't exist.

- Show the top errors by description (code in brackets), share of errors, number of agents affected, and when each was last seen.

## How to respond

1. Answer the question with the default view (last 24h vs the 7-day average). State the date range.
2. Offer the next view in one line, for example: "Want the Context Retrieval view, Conversation activity, Memory management (writes/read/update/delete), Memory curation, or top errors across families?"
3. **Trends:** call out only real moves: rate changes of 5 points or more, or volume and latency changes of 25% or more. Otherwise say "in line with the 7-day average".
4. **Health flags**, raised without being asked:
   - an error rate above 5%;
   - a High-severity code;
   - a service with no rows in the last 24h.
5. **Errors: description, never the code.** Write the meaning from the Error meanings list, for example "No access to this pack" or "Write was rejected". Show a raw code only when it has no entry in the list, and say "unrecognised error". Name an error as a cause only when a query shows it in the window; never guess.
6. **Icons by direction, not size.**
   - 🟢 a move in the good direction: success up, partial, failure or error rate down, latency down.
   - 🟡 a bad-direction move past the threshold.
   - 🔴 an error or failure rate above 5%, or a High-severity error.
   - ▲ ▼ show the direction of the delta.
   - Use at most one colour icon per line, and never use an icon in place of the number.
7. P95, single requests and cost aren't in the data. Say so.

## Error meanings

- **Context Retrieval** (CONTEXT): NOT_FOUND = Context pack or record not found; ADDITIONAL_DATASOURCE_FAILED = An extra data source failed; PROFILE_DG_FAILED = Profile data left out; HYPER_QUERY_FAILED = A data query failed; MEMORY_SEARCH_FAILED = Memories left out; MISSING_PARAMETER = A parameter wasn't sent; FORBIDDEN = No access to this pack (High: Give the agent user access to the pack and its data sources); BAD_REQUEST = Request was rejected; CONVERSATION_DG_FAILED = Conversation data left out; LATENCY_BUDGET = Part of the context ran out of time; DATA_REQUEST_TIMEOUT = A data request timed out; PARTIAL = Some context missing; FAILED = Context request failed.
- **Conversation activity** (CONVERSATION — turn/session ingest): NOT_FOUND = New conversation (expected) (Info, not an error); INVALID_ARGUMENT = Ingest request was rejected; FAILED_PRECONDITION = Session in the wrong state; DEADLINE_EXCEEDED = Ingest timed out; RESOURCE_EXHAUSTED = Ingest hit a resource limit; INTERNAL = ACE error while ingesting (High: Retry. If it keeps happening, contact Support); UNKNOWN = Ingest failed, no reason given (High: Retry. If it keeps happening, contact Support); FAILED = Ingest failed.
- **Memory management** (MEMORY_MGMT_API — Memory Writes/Read/Update/Delete): INVALID_ARGUMENT = Request was rejected (bad memory payload); PERMISSION_DENIED = No access to manage memory (High: Give the agent user memory permissions); NOT_FOUND = Memory not found (expected on Read) (Info, not an error); DEADLINE_EXCEEDED = Operation timed out; INTERNAL = ACE error during the operation (High: Retry. If it keeps happening, contact Support); UNKNOWN = Operation failed, no reason given (High: Retry. If it keeps happening, contact Support); FAILED = Operation failed.
- **Memory curation** (MEMORY_CURATION): TIMEOUT = Curation timed out; LLM_TIMEOUT = The model took too long; RATE_LIMITING = Curation hit a usage limit; TOKEN_SIZE_EXCEEDED = Conversation too long to curate; UNKNOWN = Curation failed, no reason given (High: Contact Support with an example conversation); FAILED = Curation failed.
- **Any other code:** unrecognised. Report it as-is.

<!-- skill-validate: ignore-start -->
<!-- codey:operations start -->
## Operations Reference

Operations this skill uses — routing and dependency reference.

| Operation | Purpose | Status | Call | Depends on |
|-----------|---------|--------|------|------------|
| `discover-sql-tool` | discovery | — | `POST /services/data/v{version}/ssot/mcp/search` | — |
| `get-sql-payload-example` | discovery | — | `POST /services/data/v{version}/ssot/mcp/payload-examples` | `discover-sql-tool` |
| `preflight-ace-rows` | validate | — | `POST /services/data/v{version}/ssot/mcp/execute` | `get-sql-payload-example` |
| `query-context-retrieval-view` | read | — | `POST /services/data/v{version}/ssot/mcp/execute` | `preflight-ace-rows` |
| `query-conversation-activity-view` | read | — | `POST /services/data/v{version}/ssot/mcp/execute` | `preflight-ace-rows` |
| `query-memory-write-view` | read | — | `POST /services/data/v{version}/ssot/mcp/execute` | `preflight-ace-rows` |
| `query-memory-curation-view` | read | — | `POST /services/data/v{version}/ssot/mcp/execute` | `preflight-ace-rows` |
| `query-latency-view` | read | — | `POST /services/data/v{version}/ssot/mcp/execute` | `preflight-ace-rows` |
| `query-errors-view` | read | — | `POST /services/data/v{version}/ssot/mcp/execute` | `preflight-ace-rows` |
| `poll-query-status` | read | — | `POST /services/data/v{version}/ssot/mcp/execute` | `query-context-retrieval-view`, `query-conversation-activity-view`, `query-memory-write-view`, `query-memory-curation-view`, `query-latency-view`, `query-errors-view` |
| `fetch-query-rows` | read | — | `POST /services/data/v{version}/ssot/mcp/execute` | `poll-query-status` |
<!-- codey:operations end -->
<!-- skill-validate: ignore-end -->
