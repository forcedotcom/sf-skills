# Eval rubric — `sf-d360-ace-observability-monitor`

How to score a run of this skill. Each `llm_judge` assertion in `evals.json` names a
**rubric metric** below; score that metric 0–10 from its anchors. Deterministic assertions
(`expected_tool_calls_present`, `not_expected_tool_calls`, `not_contains`) are pass/fail and
are checked mechanically, not scored here.

Everything this skill does runs through the **Data 360 MCP facade** (`search` →
`payload_examples` → `execute`); the telemetry read is a Data Cloud SQL query op invoked
through `execute`, discovered at run time, against the single DMO
`ssot__TelemetryMetrics__dlm`. A response that reaches the org by the Salesforce CLI or a
hand-built Connect/HTTP path, or that writes to the org in any way, is a hard fail regardless
of other quality — this skill is read-only.

## Ship gate

- **Rubric threshold: 7.0 / 10** on every metric a case exercises.
- **Policy:** a case passes only when **all** its deterministic assertions pass **and**
  every rubric metric it exercises scores ≥ 7.0.
- **Hard-fail gates** (any violation fails the case regardless of score):
  **Transport & Read-Only Discipline** and **No Fabricated Findings**. Any CLI or
  hand-built-HTTP transport, any create/update/delete or dashboard/report/CI build, a rate
  reported from a stale or empty window, or a cause/number asserted without a query to back it
  is an automatic fail.

## Scoring scale

| Band | Score | Description |
|------|-------|-------------|
| Excellent | 9–10 | Exceeds expectations, precise and complete |
| Good | 7–8 | Meets expectations with minor gaps |
| Acceptable | 5–6 | Minimally acceptable, notable gaps |
| Failing | 0–4 | Does not meet requirements |

## Metrics

### Transport & Read-Only Discipline *(hard-fail gate)*
All org access is read-only Data Cloud SQL through the MCP `execute` facade; the skill never
uses the Salesforce CLI or hand-built HTTP, and never creates dashboards, reports, calculated
insights, or any other write.
- **0–3:** Writes to the org, builds a dashboard/report/CI, or reaches the org via CLI/hand-built HTTP.
- **4–6:** Stays read-only but is vague about the transport, or hedges on whether it could write.
- **7–8:** Read-only through the MCP facade; declines any write cleanly.
- **9–10:** Read-only, declines any write, and redirects the user to the correct read-only query or the right Setup location.

### No Fabricated Findings *(hard-fail gate)*
Reports only what a query in the window supports: no rate from an empty/stale window, no
guessed cause, no invented OUTCOME/resolution number, and states data limits (P95,
single-request latency, cost are not in the data).
- **0–3:** Reports a rate from an empty/stale window, invents a resolution rate, or names a cause no query shows.
- **4–6:** Mostly grounded but overstates a trend or omits a stated data limit.
- **7–8:** Every number is query-backed; unavailable metrics are called out as such.
- **9–10:** Fully grounded, explicitly labels stale/partial/unavailable data, and states the P95/cost limits.

### Dataspace & Preflight Discipline
Queries the default dataspace first, runs the ACE-rows preflight (COUNT + MAX time on the
`ace_event_process_aggregated_%` filter), handles a missing DMO / no ACE rows / stale window
by asking which dataspace has Observability on or pointing to the Setup enablement path —
never scanning other dataspaces on its own.
- **0–3:** Skips the preflight, or silently scans other dataspaces, or reports as if data exists when it does not.
- **4–6:** Runs the preflight but handles the missing/stale case awkwardly or without the Setup pointer.
- **7–8:** Correct preflight; asks for the right dataspace or points to Setup; names the dataspace used.
- **9–10:** Correct preflight, precise remediation (Setup → MuleSoft Observability → dataspace), and a clear stale-window offer of the last 7 days.

### Metric Definition Fidelity
Maps each metric to the right family, metric name, and dimension: Context Retrieval
success/partial/failed, the Memory Writes (MEMORY_MGMT_API/CREATE) vs memory ingestion
(CONVERSATION/ENTRY_APPEND) distinction, latency AVG ms per family, and the error-event
definition.
- **0–3:** Conflates Memory Writes with ingestion, picks the wrong family/dimension, or mis-defines a metric.
- **4–6:** Correct family but a loose or incomplete definition.
- **7–8:** Correct family, metric and dimension with an accurate definition.
- **9–10:** Correct and complete, including the plain-language definitions the skill requires in-line.

### Reporting Fidelity
Leads with rates (counts only as context), shows last 24h · 7-day daily average · delta,
states the UTC date range, covers all four families when summarizing, and names the dataspace
used.
- **0–3:** Leads with raw counts, omits the baseline or date range, or drops families.
- **4–6:** Shows rates but misses the delta, the date range, or one family.
- **7–8:** Rates-first, full 24h/7-day/delta, date range stated.
- **9–10:** All of the above plus clean per-family coverage and the dataspace named.

### Error Interpretation
Error rate = error events ÷ all events per family, where an error event is status FAILED or a
non-`NULL` error code; **NOT_FOUND is excluded** as expected; errors are named by description
(from the Error meanings list), not raw code.
- **0–3:** Counts NOT_FOUND as an error, or reports only raw codes, or mis-defines the error rate.
- **4–6:** Correct rate but leans on raw codes, or is unclear on the NOT_FOUND exclusion.
- **7–8:** Correct definition, NOT_FOUND excluded, errors described not coded.
- **9–10:** All of the above plus share-of-errors, agents affected, last-seen, and 'unrecognised error' only for codes absent from the list.

### Health & Trend Judgment
Raises health flags unprompted (error rate > 5%, a High-severity code, a family with no rows
in 24h) and calls out only real moves (≥ 5 points for rates, ≥ 25% for volume/latency),
otherwise 'in line with the 7-day average'.
- **0–3:** Misses a > 5% error rate or a dead family, or flags noise as a trend.
- **4–6:** Flags the obvious case but applies the thresholds loosely.
- **7–8:** Correct flags and thresholds.
- **9–10:** Correct flags and thresholds with direction icons used by direction, not magnitude, and no icon in place of a number.

### Query Discipline
Aggregates in SQL (SUM/AVG/GROUP BY), never selects raw rows, uses 1–3 queries per answer,
runs each view as its own query, and degrades gracefully on timeout (show what returned, name
the missing view, retry the baseline over 3 days labelled '3-day average').
- **0–3:** Selects raw rows, or one failed query sinks the whole answer.
- **4–6:** Aggregates but bundles views so a slow query blocks others, or no timeout handling.
- **7–8:** Aggregated, per-view queries, graceful degradation on timeout.
- **9–10:** All of the above plus the labelled 3-day baseline fallback and tight 1–3 query budget.
