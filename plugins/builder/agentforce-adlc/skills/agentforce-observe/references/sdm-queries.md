# SDM Query Reference — Agentforce Analytics Foundations

Primary Observe path: query the **`sfm_Agentforce_Analytics_Foundations`** semantic model (SDM) over REST. No Apex deploy is needed, and it already provides calculated measures (rates, scores, durations) that the STDM path computes by hand.

Two APIs only, both via `sf api request rest`. `API_VERSION` comes from SKILL.md Phase 0 (`sf org display --json` → `.result.apiVersion`, minimum **67.0**):

| Purpose | Call |
|---|---|
| Discover model + metadata | `GET /services/data/v$API_VERSION/ssot/semantic/models/<MODEL>` |
| Query model data | `POST /services/data/v$API_VERSION/ssot/query-sql?dataspace=<DATA_SPACE>` with `SELECT … FROM semantic_query('<SQ_JSON>')` |

---

## 1. Resolve the model name (`MODEL`)

List the data space's models and take the one ending in `sfm_Agentforce_Analytics_Foundations`. Do not build the name from `DATA_SPACE`: the prefix can differ (space `non_default` → `NDD_sfm_Agentforce_Analytics_Foundations`; the default space has no prefix).

```bash
MODEL=$(sf api request rest "/services/data/v$API_VERSION/ssot/semantic/models?dataspace=$DATA_SPACE" -o <org> \
  | jq -r '[.items[] | select(.apiName|endswith("sfm_Agentforce_Analytics_Foundations")) | .apiName][0] // empty')
```

Availability probe (empty `MODEL` = not available):

```bash
sf api request rest "/services/data/v$API_VERSION/ssot/semantic/models/$MODEL" -o <org> | jq -c '{apiName,dataspace,isQueryable}'
```

`isQueryable: "Queryable"` → use this file. `SEMANTIC_ENTITY_NOT_EXIST` / `DATASPACE_NOT_EXIST` / `FUNCTIONALITY_NOT_ENABLED` → fall back to the STDM path (`stdm-queries.md`).

## 2. Discover metadata (~500 KB; cache it once)

```bash
WORK=$(mktemp -d)   # private (0700) per-run scratch dir; never a fixed /tmp path
sf api request rest "/services/data/v$API_VERSION/ssot/semantic/models/$MODEL" -o <org> 2>/dev/null > "$WORK/sdm_model.json"
jq -e '.semanticCalculatedMeasurements' "$WORK/sdm_model.json" > /dev/null || echo "ERROR: model metadata not cached"
jq -r '.semanticDataObjects[] | "\(.apiName) <- \(.dataObjectName)"' "$WORK/sdm_model.json"          # objects -> DMO
jq -r '.semanticDataObjects[] | select(.apiName=="AI_Agent_Session") | .semanticDimensions[].apiName' "$WORK/sdm_model.json"
jq -r '.semanticCalculatedDimensions[]   | "D \(.apiName) | \(.dataType)"'  "$WORK/sdm_model.json"
jq -r '.semanticCalculatedMeasurements[] | "M \(.apiName) | \(.dataType)"'  "$WORK/sdm_model.json"
jq -r '.semanticCalculatedMeasurements[] | select(.apiName=="Escalation_Rate_clc") | .expression' "$WORK/sdm_model.json"
```

Core objects (each maps to an STDM DMO, see `stdm-schema.md`): `AI_Agent_Session`, `AI_Agent_Session_Participant`, `AI_Agent_Interaction`, `AI_Agent_Interaction_Message`, `AI_Agent_Interaction_Step`, `AI_Agent_Moment`, `AI_Agent_Moment_Tag_Association_lv`, `AI_Retriever_Quality_Metric`, `AI_Agent_Session_Log`. Joins are resolved by the model, so you only name the fields.

Most-used fields:

| Object | Fields |
|---|---|
| `AI_Agent_Session` | `AI_Agent_Session_Id`, `Start_Timestamp`, `AI_Agent_Channel_Type`, `Variable` |
| `AI_Agent_Session_Participant` | `AI_Agent_Api_Name`, `AI_Agent_Type`, `AI_Agent_Version_API_Name`, `AI_Agent_Session_Participant_Role` |
| `AI_Agent_Interaction` | `AI_Agent_Interaction_Id`, `Ai_Agent_Interaction_Type` (`TURN`/`SESSION_END`), `Topic_API_Name`, `Start_Timestamp`, `End_Timestamp`, `Telemetry_Trace` |
| `AI_Agent_Interaction_Message` | `AI_Agent_Interaction`, `AI_Agent_Interaction_Message_Type` (`Input`/`Output`), `Content`, `Message_Sent_Timestamp` |
| `AI_Agent_Interaction_Step` | `AI_Agent_Interaction`, `Ai_Agent_Interaction_Step_Type`, `Name`, `Input_Value`, `Output_Value`, `Error_Message`, `Pre_step_Variable`, `Post_step_Variable`, `Generation`, `Start_Timestamp`, `End_Timestamp` |
| `AI_Agent_Moment` | `AI_Agent_Moment_Id`, `AI_Agent_Session`, `AI_Agent_Api_Name`, `Request_Summary_Text`, `Response_Summary_Text`, `Start_Timestamp` |
| `AI_Agent_Moment_Tag_Association_lv` | `AI_Agent_Tag_Association1_Association_Reason` (quality-score reasoning). Use this moment-scoped view, not `AI_Agent_Tag_Association`, whose join fans out and attaches other moments' reasons |

Calculated dimensions (row-level, `*_clc`): `Session_Duration_clc`, `Escalation_Status_clc`, `Abandonment_Status_clc`, `Deflection_Status_clc`, `Quality_Score_clc` (1-5), `Agent_Adherence_Status_clc` (High/Low/Uncertain), `Is_Step_With_Error_clc`, `Is_Interaction_With_Errors_clc`, `Subagent_Label_clc`, `Tool_Label_clc`, `Task_Resolution_Status_clc`.

Calculated measures (aggregates, `*_clc`): `Unique_Sessions_clc`, `Unique_Interactions_clc`, `Unique_Moments_clc`, `Abandonment_Rate_clc`, `Deflection_Rate_clc`, `Escalation_Rate_clc`, `Error_Rate_clc`, `Total_Errors_clc`, `Average_Quality_Score_clc`, `Average_Session_Duration_clc`, `Average_Agent_Interaction_Latency_clc`, `High_Adherence_Response_Rate_clc`, `Task_Resolution_Rate_clc`, `Average_Answer_Faithfulness_Score_clc`, `Average_Answer_Relevance_Score_clc`, `Average_Context_Relevance_Score_clc`, `Time_To_First_Agent_Token_P50_clc`/`_P95_clc`. Rates are **0-1 ratios**.

**Optional, absent in some model versions:** `High_Adherence_Response_Rate_clc`, `Agent_Adherence_Status_clc`, `Task_Resolution_*`, `Average_Answer_Faithfulness_Score_clc`, `Average_Answer_Relevance_Score_clc`, `Average_Context_Relevance_Score_clc`, `Time_To_First_Agent_Token_*`. Treat the cached metadata as the capability map: the helper's `--model-json` option drops any `_clc` field the model lacks and prints `SKIPPED: <name>` to stderr. If the suffix depends on a dropped field (names it, or sorts/groups by column position), or every requested measure is dropped, the helper skips the whole recipe: `SKIPPED_RECIPE: …` on stderr, empty stdout, exit 3, and no query sent. Report skipped measures and recipes as "not available in this model", and use STDM (`stdm-queries.md`) when the diagnosis depends on them.

## 3. Query helper (use for every query below)

Building the SQL by hand means escaping JSON inside a SQL string inside a request body. Let Python do it. The helper ships with this skill as `assets/scripts/sdmq.py`; run it from there, never copy it into `/tmp`. Always invoke it with `python3 -I`: isolated mode keeps the script's directory and the current directory off `sys.path`, so a stray `json.py` beside it cannot be imported in place of the stdlib.

```text
API_VERSION=<ver> python3 -I <skill-dir>/assets/scripts/sdmq.py [--dataspace DS] [--model-json "$WORK/sdm_model.json"] [--no-context] \
    <org> <MODEL> '<spec-json>' ['<outer SQL suffix>']
spec = {"fields":[...], "filters":[...]}   compact field forms:
  "Table.Field"  -> table_field, grouped
  "Name_clc"     -> semantic_field, grouped    (calculated dimension)
  "=Name_clc"    -> semantic_field, aggregated (calculated measure)
```

`<skill-dir>` is the directory holding this skill's `SKILL.md` (for example `~/.claude/skills/agentforce-observe`). Set it once as `SDMQ=<skill-dir>/assets/scripts/sdmq.py`.

Run every query as `python3 -I "$SDMQ" --dataspace "$DATA_SPACE" --model-json "$WORK/sdm_model.json" <org> "$MODEL" …` (export `API_VERSION` first); the examples below omit the two options for brevity. Never interpolate user or agent-supplied values into the outer SQL suffix. Put them in `filters` values, which are JSON-encoded.

### Complete working example (single bash session)

Variables don't persist between separate bash invocations. Set all variables and run queries in the same session:

```bash
#!/bin/bash
ORG="<org>"
AGENT_API_NAME="<agent-api-name>"
SDMQ="<skill-dir>/assets/scripts/sdmq.py"
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT

# Setup (all in one block)
API_VERSION=$(sf org display --json -o "$ORG" | jq -r .result.apiVersion)
DATA_SPACE="default"
MODEL=$(sf api request rest "/services/data/v$API_VERSION/ssot/semantic/models?dataspace=$DATA_SPACE" -o "$ORG" \
  | jq -r '[.items[] | select(.apiName|endswith("sfm_Agentforce_Analytics_Foundations")) | .apiName][0] // empty')

# Cache metadata
sf api request rest "/services/data/v$API_VERSION/ssot/semantic/models/$MODEL" -o "$ORG" 2>/dev/null > "$WORK/sdm_model.json"

# Date range
START_DATE=$(date -u -v-7d '+%Y-%m-%dT00:00:00Z' 2>/dev/null || date -u -d '7 days ago' '+%Y-%m-%dT00:00:00Z')
END_DATE=$(date -u '+%Y-%m-%dT23:59:59Z')

# Health dashboard
API_VERSION="$API_VERSION" python3 -I "$SDMQ" --dataspace "$DATA_SPACE" --model-json "$WORK/sdm_model.json" "$ORG" "$MODEL" \
  '{"fields":["=Unique_Sessions_clc","=Abandonment_Rate_clc","=Error_Rate_clc","=Average_Quality_Score_clc"],"filters":[{"fieldName":"AI_Agent_Session.Start_Timestamp","operator":"Between","values":["'"$START_DATE"'","'"$END_DATE"'"]},{"fieldName":"AI_Agent_Session_Participant.AI_Agent_Api_Name","operator":"In","values":["'"$AGENT_API_NAME"'"]}]}' \
  2> "$WORK/sdm_warnings.log" | jq .

# Session list (dimensions only)
API_VERSION="$API_VERSION" python3 -I "$SDMQ" --dataspace "$DATA_SPACE" --model-json "$WORK/sdm_model.json" "$ORG" "$MODEL" \
  '{"fields":["AI_Agent_Session.AI_Agent_Session_Id","AI_Agent_Session.Start_Timestamp","Session_Duration_clc","Abandonment_Status_clc"],"filters":[{"fieldName":"AI_Agent_Session.Start_Timestamp","operator":"Between","values":["'"$START_DATE"'","'"$END_DATE"'"]},{"fieldName":"AI_Agent_Session_Participant.AI_Agent_Api_Name","operator":"In","values":["'"$AGENT_API_NAME"'"]},{"fieldName":"AI_Agent_Interaction.Ai_Agent_Interaction_Type","operator":"Equals","value":"TURN"}]}' \
  'ORDER BY "Start_Timestamp" DESC LIMIT 5' 2> "$WORK/sdm_warnings.log" | jq .
```

**Output contract**: stdout is the complete result or nothing. The helper waits out `Running`/`Unspecified` (about 60 s; a slow query answers the POST with `Unspecified`, a partial first chunk and a partial `rowCount`), takes the final `rowCount` from the status endpoint, pages in every row, and exits non-zero with an `ERROR:` line when the query never reaches `Finished`/`ResultsProduced`, no `rowCount` is reported, or rows are missing. Stderr otherwise carries only `SKIPPED:` and `CONTEXT:` notices, so `2> "$WORK/sdm_warnings.log"` keeps them out of jq. Empty stdout is never "no data": `[]` is zero rows, so read the log before concluding (a piped `jq` hides the exit code).

## 4. Query rules

### Dimensions vs measures

Mark every calculated **measure** (the `semanticCalculatedMeasurements` list, section 2) with `=`. Never mark a dimension (base `Table.Field`, or a `semanticCalculatedDimensions` entry). With that rule followed, any mix of dimensions and measures is valid. Measures are aggregated per distinct combination of the selected dimensions, so:
- ✅ No dimensions: `["=Unique_Sessions_clc","=Error_Rate_clc"]` → 1 summary row (5.1)
- ✅ Dimensions + measures: `["AI_Agent_Session.AI_Agent_Session_Id","Session_Duration_clc","=Total_Errors_clc"]` → one row per session with its error count (5.2, 5.5)
- ✅ Dimensions only: `["AI_Agent_Session.AI_Agent_Session_Id","Session_Duration_clc","Quality_Score_clc"]` → per-session rows
- ✅ Dimensions at different grains (session-level `Abandonment_Status_clc` + interaction-level `Is_Interaction_With_Errors_clc`) can share a query

What actually fails:
- ❌ Measure without `=` (`"Total_Errors_clc"`) → `field … cannot be both in grouping and aggregation`
- ❌ Same field with and without `=` → `Fields or aliases names must be unique`
- ⚠️ Dimension with `=` (`"=Session_Duration_clc"`) → no error, but the column is **silently missing** from the rows

**Count at the grain of the dimension.** Rows split at the finest grain you select. A count of coarser things (sessions, interactions) grouped by a finer dimension overlaps across rows, and the per-row counts no longer add up to the total. Example: `Agent_Adherence_Status_clc` is per step, so grouping `=Unique_Interactions_clc` by it puts each interaction in several rows (see the adherence distribution in 5.1).

### Field and operator rules

- `*_clc` → `semantic_field {name}`. `calculated_field` fails (`Expression cannot be null or empty`).
- Base fields → `table_field {name, table_name}`. Without `table_name`: `Table name does not contain table type suffix` / `No possible join path`.
- `row_grouping: true` = dimension (GROUP BY). Omit it for measures. Selecting **only** measures returns one aggregate row.
- **Filter on fields you don't select, or before aggregation → `flatten_filter`** inside `structured_semantic_query`: `{"filters":[{"fieldName":"Table.Field","operator":"…","value(s)":…}],"filterLogic":"1 AND 2"}`. Verified operators: `Equals`, `In` (`values:[…]`), `Between` (`values:[from,to]` or `value:"from|to"`), `GreaterThan`, `LessThan`, `IsNotNull`. Use `values` (an array) for `In`, because a comma-joined `value` silently matches nothing. `GreaterOrEqual`/`NotEqual` are rejected, so express those in the outer SQL.
- **The helper moves the session date into `contextFilter` on its own.** A context filter also narrows the FIXED/LOD calcs before they run, so heavy queries finish faster with the same rows and values. Only `AI_Agent_Session.Start_Timestamp` with `Between`/`GreaterThan`/`LessThan` moves (stderr says `CONTEXT: …`). Everything else stays in `flatten_filter`, because those filters drop rows *inside* a session that the per-session calcs depend on. Measured when each was forced into context:

  | Filter in context | Effect |
  |---|---|
  | `AGENT` | `Escalation_Rate_clc` 0.0625 → 0 (drops the SESSION_END rows the escalation LOD reads) |
  | `TURN` | escalation 0.055 → 0, `Session_Duration_clc` 380 → 393 s |
  | `AI_Agent_Interaction.Start_Timestamp` | interaction and moment counts shift |

  So never put an agent, interaction-type, step-type or interaction/step timestamp filter in context. `--no-context` keeps every filter in `flatten_filter`. Use it to compare when a number looks off. To compare the two, use a closed past window, because counts in the last few days drift between runs as Data Cloud ingests.
- `structured_semantic_query.filters` does not exist. The outer SQL `WHERE` can reference **selected** columns only (`unknown column` otherwise). Use it for sort/limit/negation: `WHERE "Error_Message" <> 'NOT_SET' ORDER BY "Start_Timestamp" DESC LIMIT 20`.
- `querySettings.timeout` is rejected; send `{}`.
- Empty text fields come back as the `NOT_SET` sentinel **or** `null` (e.g. sessions with no agent participant, such as Builder/preview traffic, group under `AI_Agent_Api_Name: null`). Exclude both: `WHERE "X" <> 'NOT_SET'` already drops nulls, but `IS NOT NULL` alone keeps `NOT_SET`. Affected: `AI_Agent_Api_Name`, `Error_Message`, `Topic_API_Name`, `Generation`, `AI_Agent_Channel_Type`.
- Outer SQL can aggregate too: `SELECT "AI_Agent_Api_Name", COUNT(DISTINCT "AI_Agent_Session_Id") … GROUP BY 1`.

## 5. STDM → SDM equivalents

**Recommended order** (SKILL.md Phase 1 steps → queries below):

| Step | Query |
|---|---|
| 1.1 Health dashboard (start here): sessions, abandonment/deflection/escalation/error rates, quality, adherence, RAG averages, top intents | 5.1 |
| 1.2 Find sessions with real turns (`TURN` filter), ranked by errors / quality | 5.2 |
| 1.3 Conversation details: turns, messages, steps (up to 5 sessions) | 5.3 |
| 1.4 Moment insights: intent summaries, quality score 1-5 + reasoning | 5.4 |
| 1.5 Action errors, slow actions, RAG by subagent | 5.5-5.7 |

**The SDM is the triage layer, not the whole analysis.** When the diagnosis needs evidence the SDM lacks (an optional measure absent from this model version, see section 2, or LLM prompt text), go on to STDM (SKILL.md Phase 1-ALT, `stdm-queries.md`) if its probe passed, else local traces (Phase 1-ALT2, `observe-preview.md`).

Common filter vars (copy into `filters`). `DATE`, `AGENT`, `TURN`, `SESS` and `ACTION_STEP` below are shorthand, not valid JSON: replace each name with its full object and fill the `<…>` values before running.

```text
DATE       = {"fieldName":"AI_Agent_Session.Start_Timestamp","operator":"Between","values":["<START_ISO>","<END_ISO>"]}
AGENT      = {"fieldName":"AI_Agent_Session_Participant.AI_Agent_Api_Name","operator":"In","values":["<AGENT_API_NAME>"]}
TURN       = {"fieldName":"AI_Agent_Interaction.Ai_Agent_Interaction_Type","operator":"Equals","value":"TURN"}
SESS       = {"fieldName":"AI_Agent_Session.AI_Agent_Session_Id","operator":"In","values":["<SID1>","<SID2>"]}
ACTION_STEP = {"fieldName":"AI_Agent_Interaction_Step.Ai_Agent_Interaction_Step_Type","operator":"Equals","value":"ACTION_STEP"}
```

`AGENT` matches `ssot__AiAgentApiName__c`, the agent **API name** (e.g. `My_Service_Agent`), **not** the `MasterLabel` that `findSessions` takes. List the valid values with query 5.0.

**5.0 Agents with sessions (pick `AGENT` value)**
```bash
python3 -I "$SDMQ" --dataspace "$DATA_SPACE" --model-json "$WORK/sdm_model.json" <org> "$MODEL" '{"fields":["AI_Agent_Session_Participant.AI_Agent_Api_Name","=Unique_Sessions_clc"],"filters":[DATE]}' \
  'WHERE "AI_Agent_Api_Name" <> '"'"'NOT_SET'"'"' ORDER BY "Unique_Sessions_clc" DESC'
```

**5.1 `getAggregatedMetrics` — health dashboard (one row)**
```text
fields: =Unique_Sessions_clc =Unique_Interactions_clc =Unique_Moments_clc =Abandonment_Rate_clc =Deflection_Rate_clc
        =Escalation_Rate_clc =Error_Rate_clc =Average_Quality_Score_clc =Average_Session_Duration_clc
        =High_Adherence_Response_Rate_clc =Average_Answer_Faithfulness_Score_clc =Average_Answer_Relevance_Score_clc
        =Average_Context_Relevance_Score_clc
filters: [DATE, AGENT]
```
- Quality distribution: `["Quality_Score_clc","=Unique_Moments_clc"]` + `[DATE, AGENT]`, suffix `ORDER BY 1`
- Adherence distribution: adherence is scored **per step**, so count steps, not interactions (an interaction with scored and unscored steps would land in both the `High` and `null` rows). Fields `["AI_Agent_Interaction_Step.AI_Agent_Interaction_Step_Id","Agent_Adherence_Status_clc"]` + `[DATE, AGENT]`, then `jq 'map(select(.Agent_Adherence_Status_clc != null)) | group_by(.Agent_Adherence_Status_clc) | map({(.[0].Agent_Adherence_Status_clc): length}) | add'`. High / (all non-null) equals `High_Adherence_Response_Rate_clc`. For a per-interaction view, also select `AI_Agent_Interaction_Step.AI_Agent_Interaction` and count interactions with any `Low`
- Top intents: `["AI_Agent_Moment.Request_Summary_Text","=Unique_Moments_clc"]`, suffix `ORDER BY "Unique_Moments_clc" DESC LIMIT 10`
- Per-agent comparison: prepend `AI_Agent_Session_Participant.AI_Agent_Api_Name` to the measure list. The `null` row is sessions with no agent (preview/Builder); report it separately

**5.2 `findSessions` — recent sessions with real turns**
```text
fields: AI_Agent_Session.AI_Agent_Session_Id AI_Agent_Session.Start_Timestamp AI_Agent_Session.AI_Agent_Channel_Type
        Session_Duration_clc Escalation_Status_clc Abandonment_Status_clc Deflection_Status_clc Quality_Score_clc
filters: [DATE, AGENT, TURN]
suffix: ORDER BY "Start_Timestamp" DESC LIMIT 20
```
`TURN` drops preview/builder pings with no conversation. To rank by errors or quality, run a separate query at session grain (session id + measures only), because the outer `WHERE`/`ORDER BY` needs the measure columns:
```text
fields: AI_Agent_Session.AI_Agent_Session_Id =Total_Errors_clc =Average_Quality_Score_clc
filters: [DATE, AGENT, TURN]
suffix: WHERE "Total_Errors_clc" > 0 ORDER BY "Total_Errors_clc" DESC LIMIT 20
```
Then fetch details for the returned session IDs (query 5.3).

**5.3 `getConversationDetails` — three queries, joined client-side by interaction id** (filter `[SESS]`, suffix `ORDER BY "<timestamp_field>"`). Every set leads with `AI_Agent_Session.AI_Agent_Session_Id`, so rows from several sessions split back into separate conversations.
```text
turns:    AI_Agent_Session.AI_Agent_Session_Id  AI_Agent_Interaction.AI_Agent_Interaction_Id  .Ai_Agent_Interaction_Type  .Topic_API_Name  .Start_Timestamp  .End_Timestamp  .Telemetry_Trace
          suffix: ORDER BY "Start_Timestamp"
messages: AI_Agent_Session.AI_Agent_Session_Id  AI_Agent_Interaction_Message.AI_Agent_Interaction  .AI_Agent_Interaction_Message_Type  .Content  .Message_Sent_Timestamp
          suffix: ORDER BY "Message_Sent_Timestamp"
steps:    AI_Agent_Session.AI_Agent_Session_Id  AI_Agent_Interaction_Step.AI_Agent_Interaction  .Ai_Agent_Interaction_Step_Type  .Name  .Start_Timestamp  .End_Timestamp
          .Input_Value  .Output_Value  .Error_Message  .Pre_step_Variable  .Post_step_Variable  .Generation
          suffix: ORDER BY "Start_Timestamp"
```
⚠️ **ORDER BY requires the field to be selected**. Session variables: `AI_Agent_Session.Variable`. The SDM has no session end-type or end timestamp; use `Abandonment_Status_clc`/`Escalation_Status_clc` and `Session_Duration_clc` instead.

**5.4 `getMomentInsights` — per-moment quality**
```text
fields: AI_Agent_Moment.AI_Agent_Session  AI_Agent_Moment.AI_Agent_Moment_Id  AI_Agent_Moment.Start_Timestamp
        AI_Agent_Moment.Request_Summary_Text  AI_Agent_Moment.Response_Summary_Text  Quality_Score_clc
        AI_Agent_Moment_Tag_Association_lv.AI_Agent_Tag_Association1_Association_Reason
filters: [SESS]  or  [DATE, AGENT]
suffix: WHERE "Quality_Score_clc" <= 3 ORDER BY "Start_Timestamp" DESC
```
⚠️ **ORDER BY requires the field to be selected**. A moment can carry more than one reason row, and some are `''`, so skip the empty ones.

**5.5 Action errors (P1)**
```text
fields: AI_Agent_Session.AI_Agent_Session_Id  AI_Agent_Interaction_Step.Name  AI_Agent_Interaction_Step.Error_Message  Is_Step_With_Error_clc
filters: [DATE, AGENT, ACTION_STEP]
suffix: WHERE "Is_Step_With_Error_clc" = TRUE LIMIT 50
```
Drop `ACTION_STEP` to see all step errors (LLM, routing), not just actions.
Error count per session: `["AI_Agent_Session.AI_Agent_Session_Id","=Total_Errors_clc"]`, suffix `WHERE "Total_Errors_clc" > 0 ORDER BY 2 DESC`.

**5.6 Slow actions (P3)** — the action step's own duration, as in STDM (`step.duration_ms` > 10 000)
```text
fields: AI_Agent_Interaction_Step.AI_Agent_Interaction_Step_Id  AI_Agent_Interaction_Step.Name
        AI_Agent_Interaction_Step.Start_Timestamp  AI_Agent_Interaction_Step.End_Timestamp
filters: [DATE, AGENT, ACTION_STEP]
suffix: WHERE "End_Timestamp" - "Start_Timestamp" > INTERVAL '10' SECOND ORDER BY "End_Timestamp" - "Start_Timestamp" DESC LIMIT 20
```
Duration = `End_Timestamp` − `Start_Timestamp`. Drop the `WHERE` to list the slowest steps even when none crosses 10 s. Selecting the step id keeps one row per step. Not the same thing: `["AI_Agent_Interaction_Step.Name","=Average_Agent_Interaction_Latency_clc"]` is the average **turn** duration of turns that called the action. Use it for context, not as the action's time.

**5.7 `runObservabilityQuery` — RAG by subagent** (KnowledgeGap / Hallucination / Leaderboard)
```text
fields: AI_Agent_Interaction.Topic_API_Name  =Average_Answer_Faithfulness_Score_clc  =Average_Answer_Relevance_Score_clc  =Average_Context_Relevance_Score_clc
filters: [DATE, AGENT]
suffix: WHERE "Average_Answer_Faithfulness_Score_clc" IS NOT NULL ORDER BY "Average_Answer_Faithfulness_Score_clc"
```
Hallucination: faithfulness < 0.8. AnswerRelevancy: relevance < 0.7. Add `AI_Agent_Session_Participant.AI_Agent_Api_Name` for the per-agent leaderboard. All three return `null` when the agent has no retriever.

**5.8 `getLlmStepDetails` — not in the SDM.** The SDM gives `AI_Agent_Interaction_Step.Generation` (the generation id) but not the prompt/response text (`GenAIGatewayRequest__dlm.prompt__c`). For LOW-adherence prompt inspection, fall back to the STDM Apex `getLlmStepDetails()` or local preview traces.

## 6. Troubleshooting

| Symptom | Fix |
|---|---|
| Response has `metadata` but no `data` | 0 rows. Widen `DATE`, and check `AGENT` against 5.0 (agents can be idle for weeks) |
| `unknown column 'X'` | Outer `WHERE`/`ORDER BY` on an unselected column → move to `flatten_filter` or select it |
| `field … cannot be both in grouping and aggregation` | A calculated measure selected without `=`. Prefix it (`=Total_Errors_clc`); see section 4 |
| `Fields or aliases names must be unique` | Same field selected twice (e.g. with and without `=`) |
| A selected `_clc` column is missing from every row | A calculated dimension was given `=`. Drop the prefix |
| `Cannot find field: <k> in message …StructuredSemanticQuery` | Unknown key, e.g. `filters` → use `flatten_filter` |
| `Invalid enum value: … SemanticFilterOperatorTypeEnum` | Unsupported operator → use one from section 4, or the outer SQL |
| `Failed to resolve semantic field` | Wrong `_clc` name; list it from metadata (section 2) |
| `API name is blank` / `ERROR: set API_VERSION` | Variable not set in current bash session — see complete example in section 3 |
| Duplicate rows per session (same ID, different calc dimension values) | Expected due to SDM joins. Deduplicate client-side: `jq 'group_by(.AI_Agent_Session_Id) \| .[] \| .[0]'` |
| All-null RAG measures | No retriever data in range; not an error |
| `SKIPPED_RECIPE: not available in this model (…)`, exit 3 | The model lacks a field the recipe filters, sorts on, or measures. Report "not available in this model"; use STDM if the diagnosis needs it |
| `ERROR: query did not complete (completionStatus=Running…)` | Still running after ~60 s. Narrow `DATE`, add `LIMIT`, or drop fields, then retry |
| `ERROR: query did not complete (completionStatus=Unspecified…)` or `None` | Query failed or returned no status. Treat as no result, and do not report numbers from it |
| `ERROR: fetched N of M rows` | Paging stopped early. Retry; if it repeats, add `LIMIT` |
