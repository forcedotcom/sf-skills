---
name: agentforce-observe
description: "Analyze production Agentforce agent behavior using the Agentforce Analytics Foundations semantic model, session traces, and manage Agent Health Monitoring (AHM) alerts. TRIGGER when: user queries agent session data via the semantic model (SDM), STDM, or Data Cloud trace records; investigates production agent failures, regressions, or performance issues; asks about session traces, conversation logs, or agent metrics; wants to reproduce a reported production issue in preview; runs findSessions or trace analysis queries; creates, lists, updates, or deletes an AHM data alert on an agent metric (escalation rate, deflection, etc.); asks why an alert is not firing or wants to check whether alerts have fired (notification counts, or the per-alert Incidents view). DO NOT TRIGGER when: user creates, modifies, or debugs .agent files during development (use agentforce-generate); writes or runs test specs (use agentforce-test); uses sf agent preview for local development iteration; deploys or publishes agents."
allowed-tools: Bash Read Write Edit Glob Grep
metadata:
  relatedSkills:
    - "agentforce-generate"
    - "agentforce-test"
  version: "0.9"
  domains: ["Agentforce", "Data 360"]
  cliTools:
    - tool: ["git"]
      semver: ">=2.0.0"
    - tool: ["jq"]
      semver: ">=1.6.0"
    - tool: ["python3"]
      semver: ">=3.10.0"
    - tool: ["sf"]
      semver: ">=2.136.8"
---


# Agentforce Observability

Improve Agentforce agents using session trace data and live preview testing.

**Three-phase workflow:**
- **Observe** -- Query the `sfm_Agentforce_Analytics_Foundations` semantic model (Phase 1); else STDM via Apex (Phase 1-ALT); else test suites + preview with local traces (Phase 1-ALT2)
- **Reproduce** -- Use `sf agent preview` to simulate problematic conversations live
- **Improve** -- Edit the `.agent` file directly, validate, publish, verify

---

## Platform Notes

- Shell examples below use bash syntax. On Windows, use PowerShell equivalents or Git Bash.
- Replace `python3` with `python` on Windows.
- Replace `/tmp/` with `$env:TEMP\` (PowerShell) or `%TEMP%\` (cmd).
- Replace `jq` with `python -c "import json,sys; ..."` if jq is not installed.

---

## Routing

Gather these inputs before starting:

- **Org alias** (required) -- must be authenticated (else `sf org login web`)
- **Agent API name** (required for preview and deploy; ask if not provided)
- **Agent file path** (optional) -- path to the `.agent` file, typically `force-app/main/default/aiAuthoringBundles/<AgentName>/<AgentName>.agent`. Auto-detect if not provided.
- **Session IDs** (optional) -- analyze specific sessions; if absent, query last 7 days
- **Days to look back** (optional, default 7)
- **Alert owner user** (optional, alerts only) -- user whose alerts to list/manage; defaults to the current user

Determine intent from user input:

- **No specific action** -> run all three analysis phases: Observe -> surface issues -> ask if user wants to Reproduce and/or Improve
- **"analyze" / "sessions" / "what's wrong"** -> Phase 1 only, then suggest next steps
- **"reproduce" / "test" / "preview"** -> Phase 2 (run Phase 1 first if no issues in hand)
- **"fix" / "improve" / "update"** -> Phase 3 (run Phase 1 first if no issues in hand)
- **"create alert" / "set up monitoring" / "alert me when"** -> AHM (create). **Defaults: schedule every 10 min, lookback last 15 min.** Use 1 hour / 1 day only when the user explicitly asks; state what you used. See reference "Default schedule and lookback".
- **"list alerts" / "show my alerts" / "update alert" / "delete alert"** -> AHM (list / update via PUT / delete)
- **"get / list notifications" / "notifications for a specific alert" / "have my alerts fired" / "why isn't my alert firing"** -> AHM: fetch notifications with header `X-UNS-Type-Filter: all`, report status + list; for a specific alert, filter by alertId from `targetPageRef.state.c__alertId` (15/18-char-safe), not metricId (+ Incidents view + metric verify)
- **"eval / evaluate alert" / "check if <alert> is breached"** -> AHM: `/run` the one alert, read `triggered`. `false` -> reply **"No threshold breached"** (alert name, condition, window), stop. `true` -> fetch the just-fired notification and summarize the breach with the current value. `/run` fires real notifications. Flow: reference "Force-evaluate an alert".

### Resolve agent name

Before any session query, resolve the user-provided agent name against the org to get the exact `MasterLabel` and `DeveloperName`:

```bash
sf data query --json -o <org> --query "SELECT Id, MasterLabel, DeveloperName FROM GenAiPlannerDefinition" \
  | jq '[.result.records[] | {Id, MasterLabel, DeveloperName}]' > /tmp/planners.json
```

Read `/tmp/planners.json` and match the user's name against `MasterLabel` and `DeveloperName` yourself (case-insensitive); if several match, ask. **Never put the user-supplied name into a shell variable, `jq` filter, or SOQL** -- a quote in it breaks or escapes the command. Take every later value from the matched record, and guard it before shell use: `[[ "$AGENT_API_NAME" =~ ^[A-Za-z][A-Za-z0-9_]*$ ]] || exit 1`.

- `MasterLabel` = display name used by STDM `findSessions` and Agent Builder UI (e.g. "Order Service")
- `DeveloperName` = API name with version suffix used in metadata (e.g. "OrderService_v9")
- The `--api-name` flag for `sf agent preview/activate/publish` uses `DeveloperName` **without** the `_vN` suffix (e.g. "OrderService")

Store these variables:
- `AGENT_MASTER_LABEL` -- for `findSessions()` agent filter (Phase 1-ALT)
- `AGENT_API_NAME` -- `DeveloperName` without `_vN` suffix, for `sf agent` CLI commands and the SDM `AGENT` filter (Phase 1; confirm against the SDM's agent list, `references/sdm-queries.md` query 5.0)
- `PLANNER_ID` -- the Salesforce record ID for this agent

### Locate the .agent file

**Step 1 -- Search locally:**

```bash
find <project-root>/force-app/main/default/aiAuthoringBundles -name "*.agent" 2>/dev/null
```

If the user provided an agent file path, use that directly. Otherwise, search for files matching `AGENT_API_NAME`.

**Step 2 -- If not found locally, retrieve from the org:**

```bash
sf project retrieve start --json --metadata "AiAuthoringBundle:<AGENT_API_NAME>" -o <org>
```

> **Known bug:** `sf project retrieve start` creates a double-nested path: `force-app/main/default/main/default/aiAuthoringBundles/...`. Fix it immediately after retrieve:

```bash
if [ -d "force-app/main/default/main/default/aiAuthoringBundles" ]; then
  mkdir -p force-app/main/default/aiAuthoringBundles
  cp -r force-app/main/default/main/default/aiAuthoringBundles/* \
    force-app/main/default/aiAuthoringBundles/
  rm -rf force-app/main/default/main
fi
```

**Step 3 -- Validate the retrieved file:**

Read the `.agent` file and verify it has proper Agent Script structure:
- `system:` block with `instructions:`
- `config:` block with `developer_name:`
- `start_agent` or `subagent` blocks with `reasoning: instructions:`
- Each subagent should have distinct `instructions:` content (not identical across subagents)

Store the resolved path as `AGENT_FILE` for Phase 3.

---

## Phase 0: Discover Data Space

Resolve the org's API version once and use it in every REST path (`/services/data/v$API_VERSION/...`):

```bash
API_VERSION=$(sf org display --json -o <org> | jq -r .result.apiVersion)
```

Minimums: **67.0** for the SDM (Phase 1; below it skip to Phase 1-ALT), **66.0** for AHM. 

Then determine the Data Cloud Data Space API name:

```bash
sf api request rest "/services/data/v$API_VERSION/ssot/data-spaces" -o <org>
```

Note: `sf api request rest` is a beta command -- do not add `--json` (that flag is unsupported and causes an error).

The `name` field is the data space API name (the `dataspace` query parameter and the `AgentforceOptimizeService` argument). It is not always the SDM model prefix, so look up the model in the next step.

**Decision logic:**
- If the command fails (e.g. 404 or permission error), fall back to `'default'` and note it as an assumption.
- Filter to only `status: "Active"` entries.
- If exactly one active Data Space exists, use it automatically and confirm to the user: "Using Data Space: `<name>`".
- If multiple active Data Spaces exist, show the list (label + name) and ask the user which to use.

Store the selected `name` value as `DATA_SPACE` for all subsequent steps.

### Choose the Observe path

Probe in order. Every probe is read-only:

1. **SDM (Phase 1)** -- find the model in the data space (its prefix can differ from the space name, e.g. space `non_default` -> `NDD_sfm_...`), then check it is queryable:
   ```bash
   MODEL=$(sf api request rest "/services/data/v$API_VERSION/ssot/semantic/models?dataspace=$DATA_SPACE" -o <org> \
     | jq -r '[.items[] | select(.apiName | endswith("sfm_Agentforce_Analytics_Foundations")) | .apiName][0] // empty')
   sf api request rest "/services/data/v$API_VERSION/ssot/semantic/models/$MODEL" -o <org> | jq -c '{apiName,isQueryable}'
   ```
   `isQueryable: "Queryable"` -> Phase 1. Empty `MODEL`, `SEMANTIC_ENTITY_NOT_EXIST` / `DATASPACE_NOT_EXIST` / an error -> step 2.
2. **STDM (Phase 1-ALT)** -- run the read-only Apex probe in `references/stdm-queries.md` "Probe STDM Availability" **before** deploying anything. `STDM_CHECK:OK` -> Phase 1-ALT (deploy the helper per that reference's "Deploy Helper Class", only after the user approves). `STDM_CHECK:FAIL` -> step 3.
3. **Fallback (Phase 1-ALT2)** -- inform the user:
   > Neither the Agentforce Analytics semantic model nor STDM (Session Trace Data Model) is available in this org. To enable: Setup -> Data Cloud -> Data Streams and verify "Agentforce Activity" is active. **Proceeding with fallback: test suites + local traces.**

| Data source | When to use | Pros | Cons |
|---|---|---|---|
| SDM (Phase 1) | Production analysis, default | Pure REST, no deploy; ready-made rates, scores, durations | No LLM prompt text; Data Cloud lag |
| STDM (Phase 1-ALT) | SDM missing, or deeper evidence needed (LLM prompt text, a measure this model lacks) | Raw DMOs incl. LLM prompt/response | Apex deploy; Data Cloud lag (~15 min) |
| Test suites + local traces (Phase 1-ALT2) | Dev iteration, no Data Cloud | Instant, full LLM prompt, variable state | Preview only, no real user data |

---

## Phase 1: Observe -- Query the Semantic Model (SDM)

**MANDATORY CHECKPOINT:** Before any SDM query, read `references/sdm-queries.md` (model resolution, the bundled `assets/scripts/sdmq.py` helper, run with `python3 -I` from the skill dir, query rules, troubleshooting). Run its queries in order: 5.1 health dashboard (start here) -> 5.2 sessions with real turns -> 5.3 conversation details (up to 5 sessions) -> 5.4 moment insights -> 5.5-5.7 action errors, slow actions, RAG.

**LLM prompt/response is not in the SDM.** For LOW adherence, use STDM `getLlmStepDetails()` (Phase 1-ALT): run the read-only probe first if it hasn't run yet. If the probe fails, use local traces (Phase 1-ALT2 / Phase 2).

If 5.2 returns no rows, check the agent name against query 5.0 and widen the range; if still empty, switch to Phase 1-ALT2. Then continue with **Analyze Findings** below.

---

## Phase 1-ALT: Observe -- Query STDM (Alternative)

Use when the SDM is unavailable, or when the diagnosis needs deeper evidence than the SDM holds (LLM prompt text, or a measure absent from this model version; see `references/sdm-queries.md` section 5), after `STDM_CHECK:OK`. Follow `references/stdm-queries.md`: helper deployment (only with the user's approval), every method, and response parsing.

---

## Phase 1-ALT2: Observe Without SDM or STDM (Fallback)

When neither the SDM nor STDM is available, run existing test suites (or utterances derived from the `.agent` file) through `sf agent preview --authoring-bundle` and diagnose the local traces. Follow `references/observe-preview.md`, then continue with **Analyze Findings** below.

---

## Analyze Findings (all Observe paths)

### A.1 Reconstruct conversations

Render a turn-by-turn timeline per session: from the three SDM detail queries (Phase 1, joined by interaction id) or from `ConversationData` JSON (Phase 1-ALT). Template: `references/stdm-queries.md` "Reconstruct Conversations".

### A.2 Identify issues

> Full issue pattern table and classification categories: see `references/issue-classification.md`

Check each session for: action errors, subagent misroutes, missing actions, wrong inputs, variable capture failures, no transitions, slow actions, LOW adherence, abandoned sessions, dead subagents, publish drift, dead hub anti-pattern, entry answering directly, and safety issues.

**Voice agents (has `modality voice:` block):** Also check for:
- Response verbosity — flag any agent response over 3 sentences (voice UX anti-pattern; also a silence/nudge-timer trigger)
- Visual formatting in responses — lists, links, markdown that don't render in speech
- Missing confirmation patterns — actions modifying data without repeating back key details
- Missing voice wiring — voice agent lacks a `VoiceCallId` linked variable (`@VoiceCall.Id`) or the `connection customer_web_client:` block, or someone added a non-existent `connection voice:` block
- **Latency anti-patterns** — cross-reference trace step durations against the field-verified patterns in `/agentforce-generate` [`references/voice-latency-heuristics.md`](references/_vendored/voice-latency-heuristics.md): synchronous writes on the live-call path, bulky retrieval returned raw to the reasoning LLM, chained external callouts, over-decomposed subagent routing, and slow actions with no ack phrase. Latency fixes are **flag-only** unless purely instructional (ack phrase, turn-length, spoken-form rule).
- **TTS garble / missing spoken-form rule** — action outputs or responses that surface prices, phone numbers, or IDs without a spoken-form instruction rule.

Priority: P1 = action errors, misroutes, LOW adherence; P2 = missing actions, variable bugs, knowledge gaps; P3 = performance, abandoned sessions, voice UX issues, voice latency anti-patterns.

### A.3 Present findings and agent config evidence

Present sessions analyzed, issues grouped by root cause category, and uplift estimate. Then automatically proceed to analyze the `.agent` file to confirm root causes.

> Full structural analysis checks, cross-reference procedures, and publish drift detection: see `references/issue-classification.md`

Retrieve the `.agent` file from the org, run automated checks (subagent count vs action blocks, dead hub detection, orphan actions, cross-subagent variable dependencies), and cross-reference observed symptoms against the file structure.

---

## Phase 2: Reproduce -- Live Preview

> Full preview procedures, trace diagnosis commands, and classification criteria: see `references/reproduce-reference.md`

Build one test scenario per confirmed issue from Phase 1. Run each through `sf agent preview` with `--authoring-bundle` (generates local traces). Run each scenario **3 times** and classify:

| Verdict | Criteria |
|---|---|
| `[CONFIRMED]` | Same failure in 3/3 runs |
| `[INTERMITTENT]` | Failure in 1-2 of 3 runs |
| `[NOT REPRODUCED]` | Passes in 3/3 runs |

Only `[CONFIRMED]` and `[INTERMITTENT]` issues proceed to Phase 3.

Use `start` / `send` / `end` with `--authoring-bundle` on all three, from the Salesforce project directory; `start` also needs `--simulate-actions` or `--use-live-actions` (rejected by `send`/`end`). Exact commands: `references/reproduce-reference.md` "Run a Preview Session".

**Trace location:** `.sfdx/agents/{Name}/sessions/{sessionId}/traces/{planId}.json`

---

## Phase 3: Improve -- Edit .agent File Directly

> Full procedures for pre-flight checks, fix mapping, instruction principles, regression prevention, deployment chain, verification, safety re-verification, and test case creation: see `references/improve-reference.md`

### 3.0 Pre-flight

Verify all action targets exist and are registered in the org before editing. If targets are missing, present options: deploy stubs, remove actions, register via UI, or proceed with routing-only fixes.

### 3.1-3.3 Map issue, edit, and follow instruction principles

Map each confirmed issue to a fix location in the `.agent` file (description, instructions, actions, bindings, transitions). Use the Edit tool for targeted changes. Follow instruction principles: name actions explicitly, state pre-conditions, scope tightly, keep persona in `system:` only.

### 3.4 Regression prevention

Establish baseline before editing. Make minimal edits. Test immediately after each edit. One fix per publish cycle. Check cross-subagent dependencies. Test adjacent subagents.

### 3.5 Apply fixes

Read the `.agent` file, edit with the Edit tool, and show the diff. Preserve the file's existing structural indentation (never partially convert a tab-indented file); see `references/improve-reference.md`.

### 3.6 Validate, deploy, publish, activate

```bash
# Validate (dry run)
sf agent validate authoring-bundle --json --api-name <AGENT_API_NAME> -o <org>

# Publish (compile + deploy + activate)
sf agent publish authoring-bundle --json --api-name <AGENT_API_NAME> -o <org>
```

If publish fails, use deploy + activate fallback (note: incomplete -- does not propagate `reasoning: actions:` to live metadata).

### 3.7 Verify

Run Phase 2 scenarios post-fix. Check trace for correct routing, grounding, tools, and variables. After 24-48 hours, re-run Phase 1 to compare against baseline.

### 3.7b Safety re-verification (required)

Re-run safety review (`Section 15 of /agentforce-generate`) on the modified `.agent` file. Revert any changes that introduce BLOCK findings.

### 3.8 Update Testing Center test cases

Create regression test cases from confirmed issues in Testing Center YAML format. Deploy with `sf agent test create` and verify all previously-broken scenarios pass.

---

## Agent Health Monitoring (AHM)

> Full AHM alert procedures -- POST schema, enums, SDM/metric/agent discovery, thresholds, metric verification, troubleshooting: see `references/ahm-alerts.md`

Proactive complement to the reactive Observe phases: **AHM data alerts** fire when an agent metric (escalation, deflection, etc.) crosses a threshold. Driven through `sf api request rest` against `tableau/dataAlerts` (`dataAlertType: "agenthealthmonitoring"`) -- there is no `sf agent alert` subcommand yet. Reuse **Phase 0** for `dataspace`. Build the POST body and discover the SDM, its `_mtc` metric id, and the agent filter value **per the reference first**, then:

```bash
# List/describe -- resolve owner id first (required); single-alert GET is 405 => list + filter client-side
USER_ID=$(sf org display user --target-org <org> --json | python3 -c 'import sys,json;print(json.load(sys.stdin)["result"]["id"])')
sf api request rest "/services/data/v$API_VERSION/tableau/dataAlerts?ownerId=$USER_ID" -o <org>
# Create / PUT update-in-place / delete (204). PUT & DELETE are addressed by $ALERT_ID in the path; PUT takes the full POST-style body. Bodies per reference into a 0600 mktemp file.
sf api request rest "/services/data/v$API_VERSION/tableau/dataAlerts" -X POST -H "Content-Type: application/json" -b "@$body" -o <org>
sf api request rest "/services/data/v$API_VERSION/tableau/dataAlerts/$ALERT_ID" -X PUT -H "Content-Type: application/json" -b "@$body" -o <org>
sf api request rest "/services/data/v$API_VERSION/tableau/dataAlerts/$ALERT_ID" -X DELETE -o <org> --include
# Notifications REQUIRE header X-UNS-Type-Filter: all (else custom-types-only => AHM empty = false 0). Report status + list.
sf api request rest "/services/data/v$API_VERSION/connect/notifications/status" -H "X-UNS-Type-Filter: all" -o <org>
sf api request rest "/services/data/v$API_VERSION/connect/notifications"        -H "X-UNS-Type-Filter: all" -o <org>
# AHM notifications: type=templatized_data_alert; no per-alert endpoint. Attribute by alertId in targetPageRef.state.c__alertId (15/18-char-safe), NOT metricId (collides).
# Eval ONE alert: POST .../dataAlerts/$ALERT_ID/run with body {} (empty body => CLI "No 'mode'"); HTTP 201 => {"triggered":bool}. NOT a dry run -- a breach fires real notifications. See reference "Force-evaluate an alert".
printf '{}' | sf api request rest "/services/data/v$API_VERSION/tableau/dataAlerts/$ALERT_ID/run" -X POST -H "Content-Type: application/json" -b "-" -o <org>
```

**Three silent-failure traps to carry into any alert work:**
- **Thresholds are raw 0-1 ratios**, not display percentages -- 5% is `"0.05"`, `"1"` means 100%.
- **POST field names/casing differ from GET** -- POST uses `utterance` (not `alertName`) and PascalCase `type` discriminators, so copying a GET response back into a POST fails.
- **Notifications need `X-UNS-Type-Filter: all`** -- without it `connect/notifications*` returns custom types only, so AHM notifications (type `templatized_data_alert`) come back empty; an empty list is a false negative, not "never fired."

---

## Reference Files

| Reference | Contents |
|---|---|
| `references/sdm-queries.md` | Phase 1 semantic model (SDM): model + data-space prefix resolution, metadata navigation, `semantic_query` helper, SDM queries (5.0–5.7), filter rules, troubleshooting |
| `references/stdm-queries.md` | Phase 1-ALT STDM query procedures, Apex service deployment, response parsing |
| `references/observe-preview.md` | Phase 1-ALT2 fallback: test suites, preview with local traces, trace diagnosis |
| `references/ahm-alerts.md` | AHM data-alert create/list/update/delete, trigger history, SDM/metric/agent discovery, threshold schema, metric verification |
| `references/issue-classification.md` | Issue pattern table, root cause categories, structural analysis checks |
| `references/reproduce-reference.md` | Phase 2 preview procedures, trace diagnosis, classification criteria |
| `references/improve-reference.md` | Phase 3 editing, deployment chain, verification, safety, test cases |
| `references/stdm-schema.md` | DMO field schemas, data hierarchy, quality notes, agent name resolution |
