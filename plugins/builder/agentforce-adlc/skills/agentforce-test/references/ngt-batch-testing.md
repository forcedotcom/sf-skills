# Mode B: Agentforce Studio (NGT) Batch Testing — Full Reference

NGT (Next-Generation Testing, runner key `agentforce-studio`) is an **opt-in, beta** Mode B runner; legacy Testing Center (`testing-center`, `AiEvaluationDefinition`) remains the default. Tests are authored as YAML and compiled to `AiTestingDefinition` metadata XML by `sf agent test create --test-runner agentforce-studio`, which deploys the XML to the org and returns a suite handle. Runs and results use the same `sf agent test run` / `sf agent test results` commands as legacy — the runner difference is opaque to those commands.

This file is the self-contained NGT reference: runner choice, detection probe, scorer catalog, schema, multi-agent rules, run/results, and error surface. `SKILL.md` → **NGT Runner** routes here.

- Legacy Testing Center reference — see `references/batch-testing.md`.
- NGT troubleshooting — see `references/troubleshooting.md` → **NGT (Agentforce Studio) Issues**.

## Runner Choice, Detection, and Scorer Catalog

### When to Use NGT (Opt-In)

Mode B has two test runners:

- **`agentforce-studio` (NGT)** -- `AiTestingDefinition` metadata. 11-scorer catalog (topic_sequence_match, action_sequence_match, agent_handoff_match, bot_response_rating, response_match, coherence, conciseness, factuality, completeness, task_resolution, output_latency_milliseconds). Supports multi-input test cases that share one scorer set. Requires project `sourceApiVersion >= 66.0`.
- **`testing-center` (legacy)** -- `AiEvaluationDefinition` metadata. Three coarse assertions: `expectedTopic`, `expectedActions`, `expectedOutcome`. Works on any `sourceApiVersion`.

**Legacy is the default; NGT is beta and opt-in.** Use NGT only when at least one of these holds:

- The user explicitly asks for it — NGT, Next-Generation Testing, Agentforce Studio testing, `agentforce-studio`, or `AiTestingDefinition`.
- The project already has NGT artifacts (`*.aiTestingDefinition-meta.xml` or `specs/*-ngtTestSpec.yaml`) — stay consistent with them.
- The subject is a multi-agent orchestrator and the user needs agent handoffs scored. Legacy has no handoff assertion; `agent_handoff_match` exists only in NGT. Say so, and confirm the user wants the beta runner before switching.

Otherwise author a legacy `AiEvaluationDefinition` spec (`references/batch-testing.md`), even when the project and org would support NGT. When you do opt in, run the detection probe below first; if either gate fails, tell the user and use legacy. NGT's finer-grained scorers and multi-input cases are a reason to *mention* NGT as an option — not to switch runners unasked.

### Detecting NGT Support

NGT deploys against a Metadata API type (`AiTestingDefinition`) that requires **both** a project on API v66.0+ and an org with the Testing Center perm surface enabled. Neither the client-side project version nor the org-side perm state alone is enough to guarantee a deploy will succeed. Probe both:

```bash
# Client gate: sfdx-project.json's sourceApiVersion must be >= 66.0.
# This governs which Metadata API version the CLI will use for the deploy.
ngt_client_ok=true
# Walk up from the current directory to the nearest sfdx-project.json.
PROJECT_JSON=""
d="$PWD"
while [ "$d" != "/" ]; do
  if [ -f "$d/sfdx-project.json" ]; then PROJECT_JSON="$d/sfdx-project.json"; break; fi
  d="$(dirname "$d")"
done
if [ -n "$PROJECT_JSON" ]; then
  API_VERSION=$(jq -r '.sourceApiVersion // "0"' "$PROJECT_JSON")
  # Compare as floats; AiTestingDefinition requires 66.0+
  if [ "$(awk -v v="$API_VERSION" 'BEGIN{print (v+0 >= 66.0)}')" != "1" ]; then
    echo "[client gate FAIL] sfdx-project.json sourceApiVersion is $API_VERSION (need >=66.0)"
    echo "  Fix: edit sfdx-project.json and set \"sourceApiVersion\": \"66.0\" (or higher)"
    ngt_client_ok=false
  fi
else
  echo "[client gate SKIP] no sfdx-project.json found in this directory or its parents — can't validate project API version"
  ngt_client_ok=false
fi

# Org gate: does the target org expose AiTestSuiteDefinition on Tooling API?
# This is the entity backing the Metadata API type. Absent = Testing Center perms
# aren't flipped on this org, and Metadata API will refuse the deploy even if the
# client is on v66.0.
ngt_org_ok=false
if sf data query --target-org <org> --use-tooling-api --json \
  --query "SELECT QualifiedApiName FROM EntityDefinition WHERE QualifiedApiName = 'AiTestSuiteDefinition' LIMIT 1" \
  2>/dev/null | jq -e '.result.totalSize > 0' >/dev/null; then
  ngt_org_ok=true
else
  echo "[org gate FAIL] AiTestSuiteDefinition not visible on <org> — Testing Center perms may be off"
  echo "  Fix: this is an org-level gate. Cannot flip via CLI. See references/troubleshooting.md."
fi

if $ngt_client_ok && $ngt_org_ok; then
  echo "NGT supported — authoring AiTestingDefinition spec."
else
  echo "Falling back to legacy testing-center (AiEvaluationDefinition) for this session."
fi
```

If either gate fails, surface the failing side once and fall back to legacy for the current session. Do not block the user — legacy is the right answer for projects below 66.0 or orgs without Testing Center perms.

**What "org gate PASS" actually guarantees:** the org's Metadata API knows about `AiTestingDefinition` (the entity is registered). It does **not** guarantee the running user can deploy — that requires per-user metadata deploy permissions — and the specific test-suite deploy requires an active `BotVersion` for the subject bot. Those are separate errors the CLI will surface cleanly at deploy time if the org gate passes.

**Note on the entity name:** The Metadata API type is `AiTestingDefinition` (`-ing`). The underlying Tooling API entity is `AiTestSuiteDefinition` (`-Suite`). Both refer to the same feature; the org gate probes the Tooling name.

### Scorer Catalog

The 11 OOTB NGT scorer names below are the source of truth for what `scorer.name` values `sf agent test create --test-runner agentforce-studio` will accept. The catalog is **not exposed via any SF CLI command, REST endpoint, or Tooling API describe** — the server validates scorer names against a fixed catalog at deploy time. No org-side probe returns the list.

Catalog (verified against `@salesforce/plugin-agent@1.32.16` shipped in `sf` CLI 2.131.0):

| Scorer | `needsExpected` | `grade` | Notes |
|---|:-:|---|---|
| `topic_sequence_match` | yes | `PASS_FAIL` | `expected` = GenAiPlugin DeveloperName |
| `action_sequence_match` | yes | `PASS_FAIL` | `expected` = Python-list string of action names |
| `agent_handoff_match` | yes | `PASS_FAIL` | `expected` = target Bot API name |
| `bot_response_rating` | yes | `LLM_PASS_FAIL` | LLM judges response against `expected` rubric |
| `response_match` | yes | `LLM_PASS_FAIL` | LLM judges semantic match to `expected` text |
| `coherence` | no | `LLM_0_100` | Quality scorer; no `expected` field |
| `conciseness` | no | `LLM_0_100` | Quality scorer; no `expected` field |
| `factuality` | no | `LLM_0_100` | Quality scorer; no `expected` field |
| `completeness` | no | `LLM_0_100` | Quality scorer; no `expected` field |
| `task_resolution` | no | `LLM_0_5` | **Requires `conversationHistory`** on the test case |
| `output_latency_milliseconds` | no | `NUMERIC` | Numeric scorer; no `expected` field |

Row shape: `{ needsExpected: boolean, grade: 'PASS_FAIL' | 'LLM_PASS_FAIL' | 'LLM_0_100' | 'LLM_0_5' | 'NUMERIC', requiresConversationHistory?: true }`.

**Drift detection.** This table can go stale if Core ships a new OOTB scorer between plugin-agent releases. Two failure modes to watch:

- **Deploy fails with `unknown scorer name: <name>`** — the user typed a name not in the enum. Either a typo, or the catalog above is stale. Check `salesforcecli/plugin-agent`'s changelog for a "new scorer" entry near the target org's release; if a new OOTB scorer landed, file a doc-update issue against this skill.
- **User references a scorer name from a Salesforce release note that isn't in the table above** — don't assume it's invalid. Offer to try it and let the org-side validator confirm. Report the outcome so the skill maintainer can update the table.

**No preflight validation of scorer names** — because there's no queryable surface, the skill can't warn the user that a scorer name is bad before the deploy attempt. The deploy error is the validation.

Scorers split into two enforcement classes:

- **Deterministic** (`grade: PASS_FAIL`) — `topic_sequence_match`, `action_sequence_match`, `agent_handoff_match`. Exact-match checks against a known `expected:` value. Cheap, fast, no LLM call.
- **LLM-judged** (`grade: LLM_PASS_FAIL` / `LLM_0_100` / `LLM_0_5`) — all the rest except `output_latency_milliseconds`. An LLM call is made per test case per scorer to render a judgement. Use these when the assertion is about *quality* of the response (was it coherent? complete? factual? did the user's task actually get resolved?) and an exact-match doesn't apply.

Scorer-selection rules when authoring a spec:
- Always pick at least one **deterministic** scorer so topic/action regressions are caught even when the judge is flaky.
- Add **LLM-judged** scorers for the dimensions you actually care about. The four `LLM_0_100` quality scorers (`coherence`, `conciseness`, `factuality`, `completeness`) and the two `LLM_PASS_FAIL` matchers (`bot_response_rating`, `response_match`) are all equally LLM-driven — pick by what they measure, not by cost.
  - `factuality` / `completeness` — does the response say true things, and all the things it should?
  - `coherence` / `conciseness` — is the response well-structured and not bloated?
  - `bot_response_rating` — the response judged against an `expected:` rubric the test author writes.
  - `response_match` — the response judged for semantic match to an `expected:` exemplar.
- Use `task_resolution` for multi-turn flows — graded 0–5 on whether the user's underlying ask got resolved. **Requires `conversationHistory`** on the test case; the CLI will refuse to scaffold it otherwise.
- `output_latency_milliseconds` is the only numeric scorer — it reports a raw millisecond figure, so threshold comparison happens downstream of the runner.
- Unknown scorer names are **not rejected at the CLI** — local spec validation only emits a warning. The server-side metadata validator is the authoritative gate, so a typo will fail at deploy, not at author time.

## Phase 1: Create Test Spec YAML

NGT uses a different YAML shape than legacy. The two are not interchangeable — passing an NGT YAML to legacy tooling (or vice versa) fails at validation, not silently.

Default spec path, so other tooling can find it: `specs/<AgentApiName>-ngtTestSpec.yaml` (legacy: `specs/<AgentApiName>-testSpec.yaml`).

> **CRITICAL — `name:` must be a valid DeveloperName.** The top-level `name:` becomes the test suite's `<name>` XML element, which Salesforce treats as the **DeveloperName** (alphanumeric + underscore, starts with a letter, no double underscores, no trailing underscore, **no spaces**). NGT rejects violations at deploy with `The AI Test Suite Definition API Name can only contain underscores and alphanumeric characters...`. Use `description:` for human-readable text.
>
> **CRITICAL — `name:` must match `--api-name` on `sf agent test create`.** The CLI uses `--api-name` as the metadata filename (`<api-name>.aiTestingDefinition-meta.xml`) but does NOT overwrite the YAML's `name:` in the generated XML. If the two diverge, deploy fails with the misleading error `duplicate value found: <unknown> duplicates value on record with id: <unknown>` even when neither name exists on the org. Always pass `--api-name <same value as YAML name:>`.
>
> **CRITICAL — `description:` is capped at 100 characters.** It compiles down to `MasterLabel` on the deployed metadata, which has a 100-char hard limit. Exceeding it fails deploy with `Label: data value too large: <value> (max length=100)`. Keep `description:` short; put longer rationale in code comments or commit messages.

```yaml
# /tmp/<AgentApiName>-ngt-test-spec.yaml
name: OrderService_Smoke_Tests       # DeveloperName: alphanumeric + underscore only; equals --api-name
description: "Routing, quality, and latency smoke tests."
subjectType: AGENT
subjectName: OrderService            # BotDefinition DeveloperName (single-agent subject)
subjectVersion: v1                   # Pin to the active BotVersion (see "Pinning subjectVersion" below)

# Every case carries the SAME scorer set (see "Scorers apply to the whole suite"):
#   topic_sequence_match (deterministic, needs expected:)
#   factuality           (LLM-judged, no expected:)
#   output_latency_milliseconds (NUMERIC; threshold checked downstream)
testCases:
  # Single-input case
  - inputs:
      - utterance: "Where is my order #12345?"
    scorers:
      - name: topic_sequence_match
        expected: order_status
      - name: factuality
      - name: output_latency_milliseconds

  # Multi-input case — one scorer set, multiple utterances
  # All inputs run against the SAME scorers (saves authoring effort
  # when the assertion shape is identical and only the utterance varies)
  - inputs:
      - utterance: "What's my order status?"
      - utterance: "Track order 99887"
      - utterance: "Where is my package?"
    scorers:
      - name: topic_sequence_match
        expected: order_status
      - name: factuality
      - name: output_latency_milliseconds

  # Multi-turn case — prior turns supplied as conversationHistory
  - inputs:
      - utterance: "Yes, my email is john@example.com"
        conversationHistory:
          - role: user
            message: "I need to check my mortgage status"
          - role: agent
            topic: identity_verification
            message: "Sure -- what is your email address on file?"
    scorers:
      - name: topic_sequence_match
        expected: identity_verification
      - name: factuality
      - name: output_latency_milliseconds

  # Context-variable injection
  - inputs:
      - utterance: "Show me my open cases"
        contextVariables:
          - name: UserId
            value: "005000000000123"
          - name: TenantRegion
            value: "us-east-1"
    scorers:
      - name: topic_sequence_match
        expected: case_lookup
      - name: factuality
      - name: output_latency_milliseconds
```

Scorers that only fit some cases go in their own suite, again with one scorer set on every case:

- `action_sequence_match` needs an `expected:` action list on every case (e.g. `"['lookup_order']"`, a Python-list string literal).
- `task_resolution` requires `conversationHistory` on every case.
- `agent_handoff_match` is only accepted on a multi-agent subject, where it is required on every case; see **Multi-Agent Subjects** below.

### Required Fields

| Field | Required | Description |
|-------|----------|-------------|
| `name` | Yes | **DeveloperName** for the test suite. Becomes the `<name>` XML element, which Salesforce uses as the metadata API name. Alphanumeric + underscore only, starts with a letter, no double underscores, no trailing underscore, no spaces. **Must match the `--api-name` value passed to `sf agent test create`** — the CLI does not reconcile them, and a mismatch fails deploy with a misleading `duplicate value found` error. Put human-readable text in `description:` instead. |
| `subjectType` | Yes | Always `AGENT` |
| `subjectName` | Yes | Agent BotDefinition DeveloperName (API name) |
| `subjectVersion` | Recommended | Pin to the active `BotVersion.fullName` (e.g. `v2`). The field is technically optional and the CLI defaults to `v1` when omitted — but for any agent published as `v2` or later, that default silently deploys against a nonexistent version. Symptom: deploy succeeds, `sf agent test run` returns `status: COMPLETED` with `testCases: []` (same shape as the "no Active BotVersion" trap in `references/troubleshooting.md`). See "Pinning `subjectVersion`" below for detection. |
| `description` | No | Free-form description. **Max 100 characters** — compiles to `MasterLabel` on the deployed metadata. |
| `testCases` | Yes | At least one entry. Empty list fails `ngtMissingTestCases`. |
| `testCases[].inputs` | Yes | At least one entry. Empty list fails `ngtTestCaseMissingInputs`. |
| `testCases[].inputs[].utterance` | Yes | User input message |
| `testCases[].inputs[].contextVariables` | No | List of `{name, value}` pairs injected as session context |
| `testCases[].inputs[].conversationHistory` | No | List of prior turns; see below |
| `testCases[].scorers` | Yes | At least one entry. Empty list fails `ngtTestCaseMissingScorers`. |
| `testCases[].scorers[].name` | Yes | Scorer name from the catalog (see **Scorer Catalog** above) |
| `testCases[].scorers[].expected` | Conditional | Required when the catalog says `needsExpected: true` |

### Pinning `subjectVersion`

Always resolve the currently-active `BotVersion` and pin it, rather than relying on the `v1` default. Two detection paths, cheapest first:

**1. From the local aiAuthoringBundle metadata** (works if the bundle has been retrieved):

```bash
# Reads the <target> element, e.g. "OrderService.v2" → "v2"
xmlstarlet sel -N x=http://soap.sforce.com/2006/04/metadata -t \
  -v "substring-after(/x:AiAuthoringBundle/x:target, '.')" \
  force-app/main/default/aiAuthoringBundles/<Bundle>/<Bundle>.bundle-meta.xml
```

**2. From the org via SOQL** (works even with no local bundle):

```bash
sf data query \
  --query "SELECT FullName FROM BotVersion WHERE BotDefinition.DeveloperName='<SubjectName>' AND Status='Active' LIMIT 1" \
  --use-tooling-api -o <org> --json \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['result']['records'][0]['FullName'])"
```

If both are available, prefer path 1 — it names the version the bundle *intends* to publish, which is what the test should target. Path 2 tells you what's *currently active*, which may lag if the bundle hasn't been published yet.

Only omit `subjectVersion` when authoring for a genuinely brand-new agent whose first-ever publish will produce `v1`.

### Multi-agent subjects

If the subject is a multi-agent orchestrator (its `.agent` file declares `connected_subagent` blocks), every test case must carry an `agent_handoff_match` scorer **and** a `topic_sequence_match` scorer. See **Multi-Agent Subjects** below for the rules and the authoring shape.

### Multi-Input Test Cases (NGT-Only)

NGT's biggest authoring win over legacy is the multi-input case: one `scorers:` set applies to many `inputs:`. Use this when the *assertion shape* is identical across utterances and only the *prompt wording* varies — typical for paraphrase coverage, regional spelling, or short-utterance/long-utterance pairs.

```yaml
testCases:
  - inputs:
      - utterance: "What's my balance?"
      - utterance: "Show me my account balance"
      - utterance: "balance"
      - utterance: "how much money do I have"
    scorers:
      - name: topic_sequence_match
        expected: account_overview
      - name: factuality
```

At the XML layer this fans out to N `<testCase>` elements sharing the scorer set; `<number>` increments globally across the document.

### Scorer Selection by Grade Class

The scorer catalog (**Scorer Catalog** above) splits scorers into three enforcement classes. Each class implies a different authoring contract:

**Deterministic (`grade: PASS_FAIL`)** — `topic_sequence_match`, `action_sequence_match`, `agent_handoff_match`.
- `expected:` REQUIRED. Missing → `ngtScorerMissingExpected`.
- `expected` shape per scorer:
  - `topic_sequence_match`: GenAiPlugin DeveloperName (e.g. `order_status`)
  - `action_sequence_match`: Python-list-string literal (e.g. `"['lookup_order', 'verify_customer']"`). Use **Level 2 invocation names** from `reasoning: actions:`, NOT Level 1 definition names.
  - `agent_handoff_match`: target Bot API name (e.g. `BillingAgent`)
- No LLM call. Cheap, fast, deterministic.

**LLM-judged (`grade: LLM_PASS_FAIL` / `LLM_0_100` / `LLM_0_5`)** — `bot_response_rating`, `response_match`, `coherence`, `conciseness`, `factuality`, `completeness`, `task_resolution`.
- `expected:` required only for `bot_response_rating` and `response_match` (the matchers); the four quality scorers and `task_resolution` are unconditional.
- LLM call per case per scorer. Cost scales with case count × scorer count.
- `task_resolution` ADDITIONALLY requires `conversationHistory` on at least one input — missing → `ngtTaskResolutionRequiresConversationHistory`.

**Numeric (`grade: NUMERIC`)** — `output_latency_milliseconds`.
- No `expected:`. No LLM call.
- Reports a raw millisecond figure in results; threshold enforcement is the caller's job, downstream of the runner.

### `conversationHistory` Format

```yaml
conversationHistory:
  - role: user
    message: "I need help with my order"
    index: 0                     # Optional; all-or-nothing per case
  - role: agent
    topic: order_status          # Required on agent turns
    message: "Sure, what's the order number?"
    index: 1
  - role: user
    message: "12345"
    index: 2
```

**Rules:**
- Two role values only: `user`, `agent`.
- `agent` turns MUST include a `topic:` (the agent's subagent at that point).
- `index:` is all-or-nothing per case: either every turn has one, or none do. Mixing fails `ngtConversationHistoryIndexAllOrNothing`.
- `task_resolution` requires at least one input to have a non-empty `conversationHistory`.

### Multi-Agent Subjects

Agentforce has two kinds of agent-to-agent routing, and NGT tests them with different scorers:

| Routing type | Boundary | `.agent` syntax | NGT scorer |
|---|---|---|---|
| **Intra-agent subagent** | Within one agent | `@utils.transition to @subagent.X` | `topic_sequence_match` |
| **Cross-agent handoff** | Crosses into a different agent | `connected_subagent <Name>` (router action `@connected_subagent.<Name>`) | `agent_handoff_match` |

The keyword in `.agent` files is `subagent` (`topic` is a backward-compatible alias). NGT scorer names keep the older `topic_*` spelling and still mean intra-agent routing.

**Is the subject multi-agent?** The server decides at deploy time, from whether the *published* agent version has connected-agent references. A quick local check:

```bash
grep -c '^connected_subagent ' \
  force-app/main/default/aiAuthoringBundles/<Bundle>/<Bundle>.agent
# >0 → multi-agent orchestrator
```

**Server-enforced rules (deploy time):**

- **Multi-agent subject:** every `testCase` must include `agent_handoff_match` with a non-empty `expected:`. Missing scorer → `Multi-agent testing requires 'agent_handoff' scorer to validate agent handoff behavior`; missing value → `'agent_handoff' scorer requires an expectedValue`. (The server calls it `agent_handoff`; the YAML name is `agent_handoff_match`.) The rule applies per `testCase` after multi-input fan-out, so one entry in a multi-input case's `scorers:` covers all of its inputs.
- **Single-agent subject:** `agent_handoff_match` is rejected with `scorer 'agent_handoff_match' is only supported for multi-agent orchestrators`. If you see this on an agent that *does* declare `connected_subagent`, see `references/troubleshooting.md` → **NGT (Agentforce Studio) Issues**.

**Authoring rules:**

1. **Always pair `agent_handoff_match` with `topic_sequence_match` in the same case.** A suite whose only scorer is `agent_handoff_match` deploys but fails at run start (the CLI reports a misleading `TestNotFound` / `Failed to run test suite`). The topic scorer also asserts where the conversation actually ended up.
2. **`expected:` on `agent_handoff_match` is the target agent's API name** (its `BotDefinition` DeveloperName, labeled "Expected Agent" in the Testing Center UI) for cases that should hand off.
3. **Cases that should stay inside the orchestrator** (greetings, off-topic, ambiguous) still need the scorer with a non-empty `expected:`. Use the connected agent's name, because the server rejects an empty or null value. No handoff happens, so the handoff scorer **always fails** on these cases (Studio UI: `Fail`; result JSON: `actualValue: null`). That failure is expected: judge the case by `topic_sequence_match` (e.g. `expected: off_topic`). Put that reason in a YAML comment on those cases. In the report, quote the expected value exactly as the spec has it (e.g. `BillingAgent`, actual `null`), call the failure expected, and never write "expected: null".
4. **Use the same scorer set on every case** (see **Scorers apply to the whole suite** below).
5. **On a handoff case, `topic_sequence_match` reports `topic_selector`**, the orchestrator's routing step. It does not report the connected agent's subagent, or the `start_agent` block's own name. Set `expected: topic_selector` and let `agent_handoff_match` assert where the conversation went.

```yaml
testCases:
  # Should hand off to the BillingAgent
  - inputs:
      - utterance: "I need a billing specialist for a refund dispute"
    scorers:
      - name: topic_sequence_match
        expected: topic_selector          # Handoff cases report the routing step (see rule 5)
      - name: agent_handoff_match
        expected: BillingAgent            # Target agent's API name
      - name: bot_response_rating
        expected: "Hands off to billing and acknowledges the refund dispute"

  # Should stay in the orchestrator
  - inputs:
      - utterance: "Give me a pizza recipe"
    scorers:
      - name: topic_sequence_match
        expected: off_topic
      - name: agent_handoff_match
        expected: BillingAgent            # Required non-empty; no handoff, so this fails as expected (see rule 3)
      - name: bot_response_rating
        expected: "Declines and redirects to supported topics"
```

**Where to scope tests:** test the orchestrator and each connected agent as **independent suites**, one per agent. A connected agent is a complete agent on its own and can be tested directly as a single-agent subject (no `agent_handoff_match`). Two suites let you triangulate failures:

| Orchestrator suite | Connected-agent suite | Likely cause |
|---|---|---|
| FAIL | PASS | Orchestrator routing / handoff target wrong, or the orchestrator fails before handoff |
| FAIL | FAIL | Defect in the connected agent (the orchestrator sees its bad response after handoff) |
| PASS | FAIL | Defect on inputs the orchestrator doesn't exercise, or the orchestrator masks it |
| PASS | PASS | Healthy |

### Scorers apply to the whole suite

At run time each distinct scorer becomes one evaluation column across **every** test case in the suite, not only the cases that declare it. A case that doesn't declare a scorer still gets a cell for it, with no expected value, and LLM-judged scorers can fail evaluation on those cells (`Bot Response Rating evaluator failed`). Failed evaluation cells also slow the run down (see `references/troubleshooting.md` → **NGT (Agentforce Studio) Issues**).

Rule: **give every case in a suite the same scorer set**, each with a meaningful `expected:` where the scorer needs one. If two groups of cases need different scorers, split them into two suites.

## Phase 2: Deploy and Run Tests

The CLI surface is identical to legacy. The only NGT-specific bit is passing `--test-runner agentforce-studio` to `sf agent test create`.

```bash
# Step 1: Confirm runner availability (see **Detecting NGT Support** above).

# Step 2: Deploy the test suite as AiTestingDefinition.
sf agent test create --json \
  --test-runner agentforce-studio \
  --spec /tmp/<AgentApiName>-ngt-test-spec.yaml \
  --api-name <TestSuiteName> \
  -o <org>

# Deployed metadata lands at:
# force-app/main/default/aiTestingDefinitions/<TestSuiteName>.aiTestingDefinition-meta.xml

# Step 3: Run the tests. Runner is auto-detected from the suite name; pass
# --test-runner only when a name collides across both metadata types
# (the AmbiguousTestDefinition error tells you when this is needed).
sf agent test run --json \
  --api-name <TestSuiteName> \
  --wait 10 \
  --result-format json \
  -o <org> | tee /tmp/test_run.json

# Step 4: Extract job ID
JOB_ID=$(python3 -c "import json; print(json.load(open('/tmp/test_run.json'))['result']['runId'])")

# Step 5: Get detailed results
sf agent test results --json \
  --job-id "$JOB_ID" \
  --result-format json \
  -o <org> | tee /tmp/test_results.json
```

### Updating an Existing NGT Test Suite

```bash
sf agent test create --json \
  --test-runner agentforce-studio \
  --spec /tmp/<AgentApiName>-ngt-test-spec.yaml \
  --api-name <TestSuiteName> \
  --force-overwrite \
  -o <org>
```

### Retrieving an Existing NGT Definition

```bash
sf project retrieve start --json --metadata "AiTestingDefinition:<TestSuiteName>" -o <org>
# Retrieved to: force-app/main/default/aiTestingDefinitions/<TestSuiteName>.aiTestingDefinition-meta.xml
```

### Preview Without Deploying

```bash
sf agent test create \
  --test-runner agentforce-studio \
  --spec /tmp/spec.yaml \
  --api-name <TestSuiteName> \
  --preview \
  -o <org>
# Writes <TestSuiteName>-preview-<ISO timestamp>.xml to cwd. Does NOT deploy.
```

## Phase 3: Analyze Results

NGT result shape differs from legacy. Map the key axes before parsing:

| Axis | Legacy (`AiEvaluationDefinition`) | NGT (`AiTestingDefinition`) |
|------|-----------------------------------|------------------------------|
| Per-case assertions container | `testCases[].testResults[]` | `testCases[].testScorerResults[]` |
| Assertion identifier | `name` is one of three fixed values | `scorerName` is any name from the scorer catalog |
| Pass/fail field | `result: PASS / FAILURE / ERROR` | `scorerResponse` (string; shape depends on `grade`) |
| Agent's actual response | `generatedData.outcome` | `subjectResponse` (sibling of `testScorerResults`) |
| Agent's runtime topic | `generatedData.topic` | Not directly exposed; infer from `topic_sequence_match` scorer's response |
| Actions invoked | `generatedData.actionsSequence` (stringified list) | Not directly exposed; infer from `action_sequence_match` scorer's response |
| Per-case index | `testNumber` (sequential) | `testNumber` (sequential, fans out across multi-input cases) |

### `subjectResponse` and `scorerResponse` Shapes

Both fields are **JSON-encoded strings** — not freeform text. Always `json.loads()` before reading. Parsing the string with `.split()` or `[:N]` slicing will yield wrapper characters (`{"status":`), not the values you want.

`subjectResponse` parses to an object with at minimum:
- `userInput` — the utterance the agent was asked to respond to (mirrored from the test case input)

`scorerResponse` parses to an object with this shape, populated per-scorer:

| Field | Present on | Meaning |
|---|---|---|
| `status` | LLM scorers only | `"Pass"` or `"Fail"` (mixed case; compare case-insensitively) |
| `score` | LLM scorers (`LLM_0_5`, `LLM_0_100`) | Numeric judge score |
| `reasoning` | LLM scorers | Free-text judge rationale |
| `actualValue` | Deterministic scorers (`PASS_FAIL`) and `NUMERIC` | What the agent actually did (topic name, action list, handoff target, or latency ms) |
| `expectedValue` | Deterministic scorers | The `expected:` value from your YAML, echoed back for diff display |

**Deterministic scorers (`topic_sequence_match`, `action_sequence_match`, `agent_handoff_match`) have no `status` in the result JSON**, only `actualValue` and `expectedValue`. Decide pass/fail by comparing the two. `sf agent test results --result-format human` reads only `status`, so it shows every deterministic row as **Fail**, even when the values match. Don't report those rows as failures. The Agentforce Studio UI scores them correctly; use it, or its CSV export, as the source of truth for a report.

For `NUMERIC` scorers (`output_latency_milliseconds`), the raw millisecond figure is in `actualValue`; apply your own threshold.

### Pass/Fail Summary

The CLI's built-in formatters are fine for LLM scorers. For deterministic scorers, use the parser below or the Studio UI (see above).

```bash
# Human-readable table (Scorer / Result / Expected / Actual / Reasoning)
sf agent test results --job-id "$JOB_ID" --result-format human -o <org>

# JUnit XML
sf agent test results --job-id "$JOB_ID" --result-format junit -o <org> > results.xml

# Raw JSON envelope, when you need to walk results programmatically
sf agent test results --json --job-id "$JOB_ID" -o <org> | tee /tmp/results.json
```

When you do walk the JSON envelope, parse the per-scorer payload — it's a JSON-encoded string, not freeform text:

```bash
python3 -c "
import json, sys

data = json.load(open('/tmp/test_results.json'))
failures = []
for tc in data['result']['testCases']:
    for sr in tc.get('testScorerResults', []):
        parsed = json.loads(sr.get('scorerResponse') or '{}')
        if 'status' in parsed:  # LLM scorer
            failed = parsed['status'].upper() != 'PASS'
        else:                   # deterministic scorer: compare values
            failed = parsed.get('actualValue') != parsed.get('expectedValue')
        if failed:
            failures.append((tc['testNumber'], sr['scorerName'], parsed.get('actualValue'), parsed.get('expectedValue')))
for n, name, actual, expected in failures:
    print(f'Test #{n} {name}: expected={expected!r} actual={actual!r}')
sys.exit(1 if failures else 0)
"
```

A stay-in-orchestrator case shows up here as an `agent_handoff_match` failure with `actual=None`. That failure is expected (see **Multi-Agent Subjects**, rule 3).

### Filtering by Grade Class

When deciding what to fail the run on, key on the catalog `grade`, not on the scorer name. A common policy:

- **Fail the run** if any deterministic scorer (`PASS_FAIL`) returns `FAIL`. These are exact-match assertions on routing/actions/handoffs — there's no judgement.
- **Warn** if an LLM-judged scorer is below threshold. Pick thresholds per scorer based on what you actually need:
  - `LLM_PASS_FAIL`: fail on `FAIL`, but expect LLM flakiness — use a small retry budget or accept variance with a margin of error.
  - `LLM_0_100`: warn below 70, fail below 50 (tune to your agent, and pick thresholds with enough margin to absorb judge variance).
  - `LLM_0_5`: warn below 3, fail below 2.
- **Report** numeric scorers (`output_latency_milliseconds`) against whatever latency threshold matters for your use.

The catalog row's `grade` field is the right join key for this policy logic. Read it from the **Scorer Catalog** table above; no runtime probe returns it.

## Phase 4: Fix Loop

NGT failures fall into three diagnostic buckets by scorer class. The fix recipes differ from legacy because there's no `expectedTopic` / `expectedActions` / `expectedOutcome` axis — there's an axis per scorer.

### Deterministic Scorer Failed

1. **`topic_sequence_match` FAIL** — compare `expected` (your YAML) with the agent's runtime topic.
   - Runtime topic isn't on the result root; you'll need to re-run with `--verbose` (which surfaces `generatedData` analogues in NGT) or open the run in Agentforce Studio UI.
   - Topic-name resolution rules from legacy still apply — see **Topic Name Resolution** below.
   - Fix: correct the YAML `expected:` value, OR fix the `.agent` file subagent description if the wrong subagent is being chosen.

2. **`action_sequence_match` FAIL** — the agent invoked a different action list.
   - The `expected:` value must be a Python-list string of **Level 2 invocation names** (from `reasoning: actions:`), not Level 1 definitions.
   - Unlike legacy's superset match, NGT's `action_sequence_match` is order-sensitive: the actual sequence must equal the expected sequence position-for-position. If you need a looser check, drop this scorer and use `response_match` or `bot_response_rating` instead.

3. **`agent_handoff_match` FAIL** — wrong handoff target Bot, or no handoff fired.
   - Verify the multi-agent subject is configured with handoff edges to the expected target.
   - Confirm the target Bot's API name (case-sensitive).

### LLM-Judged Scorer Failed

1. **`bot_response_rating` / `response_match` FAIL** — the LLM judge said the response didn't match the `expected:` rubric / exemplar.
   - Read the rationale in `scorerResponse` (appended after `PASS` / `FAIL`).
   - Either rewrite the `expected:` value to be more lenient/specific, or tighten the subagent instructions in `.agent`.

2. **`coherence` / `conciseness` / `factuality` / `completeness` low score** — quality dimension below your threshold.
   - These are unconditional (no `expected:`), so the fix is on the agent side: rephrase subagent instructions, add examples, or constrain output format.
   - `factuality` and `completeness` are the most useful here — they catch hallucinations and missing-detail responses. `coherence` and `conciseness` mostly catch verbose models.

3. **`task_resolution` low score** — the agent didn't actually solve the user's underlying ask.
   - Graded 0–5 on a multi-turn flow. Read the rationale; common causes are early escalation, asking redundant clarifying questions, or stopping before the action that resolves the task.
   - Confirm your `conversationHistory` actually represents the state you intended — `task_resolution` reads the full multi-turn trajectory and judges resolution against the final agent state.

### Numeric Scorer Threshold Failed

1. **`output_latency_milliseconds` over threshold** — agent took too long.
   - This isn't a content problem. Investigate slow actions (Flow / Apex callouts), long planner steps, or oversized prompts in the `.agent` file.
   - The scorer never "fails" in the result data — it always reports a number. Threshold comparison is the caller's responsibility, downstream of the runner.

### Redeploy and Re-Run

```bash
# Redeploy agent (changes to .agent file)
sf agent publish authoring-bundle --json --api-name <AgentApiName> -o <org>

# Re-run NGT suite
sf agent test run --json \
  --api-name <TestSuiteName> \
  --wait 10 \
  --result-format json \
  -o <org>
```

If you edited the YAML, re-create with `--force-overwrite`. If you only edited the `.agent` file, no re-create is needed — same metadata, new agent behavior.

## Reverse XML → YAML

`sf agent generate test-spec --from-definition` does not accept NGT XML yet. Through `@salesforce/plugin-agent` 1.42.1 it rejects `.aiTestingDefinition-meta.xml` with `InvalidAiEvaluationDefinitionError` (see **Known Gaps and Workarounds**). To round-trip a deployed NGT suite back to YAML, keep the authored `*-ngtTestSpec.yaml` under version control and treat it as the source; if only the XML exists, transcribe it by hand. `--from-definition` works for legacy `.aiEvaluationDefinition-meta.xml` files.

`--from-definition` for NGT XML lands in `@salesforce/plugin-agent@1.43.0` (PR #450). For legacy XML it has been shipped longer. Passing `--test-runner` alongside `--from-definition` is optional; if you pass it and it disagrees with the extension, the CLI raises `RunnerMismatch` with a remediation message.

## Error Surface

Validation errors thrown by the CLI's local spec validation (raised at `sf agent test create` time, before deploy):

| Error key | Cause | Fix |
|---|---|---|
| `ngtMissingTestCases` | `testCases:` is empty or missing | Add at least one test case |
| `ngtTestCaseMissingInputs` | Test case has no `inputs:` entries | Add at least one input |
| `ngtTestCaseMissingScorers` | Test case has no `scorers:` entries | Add at least one scorer |
| `ngtScorerMissingExpected` | Scorer with `needsExpected: true` has no `expected:` | Add the value, or pick a different scorer |
| `ngtTaskResolutionRequiresConversationHistory` | `task_resolution` scorer on a case with no `conversationHistory` | Add `conversationHistory` to one input, OR drop `task_resolution` |
| `ngtMultiAgentMissingHandoff` | Multi-agent subject case missing `agent_handoff_match` with `expected:` | Add an `agent_handoff_match` scorer with the target Bot API name |
| `ngtConversationHistoryIndexAllOrNothing` | Mixed turns with and without `index:` | Set `index:` on every turn or none |
| `ngtLooksLikeLegacySpec` | YAML uses top-level `utterance:` / `expectedTopic:` (legacy shape) | Re-author against NGT shape, OR pass `--test-runner testing-center` for legacy |

Unknown scorer names do **not** throw — the CLI's local spec validation emits a warning and lets the deploy proceed. The server-side metadata validator is the authoritative gate, so a typo in a scorer name fails at deploy, not at author time.

Runtime errors thrown elsewhere in the flow:

| Error name | Cause | Fix |
|---|---|---|
| `AmbiguousTestDefinition` | Test name exists in BOTH `AiEvaluationDefinition` and `AiTestingDefinition` in the same org | Pass `--test-runner` explicitly to `sf agent test run` / `results` to disambiguate |
| `RunnerMismatch` (1.43.0+) | `--from-definition` extension and `--test-runner` flag disagree | Match the flag to the file extension, or drop `--test-runner` and let extension inference handle it |

## Topic Name Resolution

NGT inherits the same topic-name quirks as legacy because both runners report the agent's runtime topic the same way:

| Subagent type | Name to use in `expected:` | Example |
|---|---|---|
| Standard topics | `localDeveloperName` (short name) | `Escalation`, `Off_Topic` |
| Custom subagents | Short name from `.agent` file | `home_search`, `warranty_service` |
| Promoted topics | Full runtime `developerName` with hash suffix | `p_16jPl000000GwEX_Topic_16j8eeef13560aa` |

**Discovery workflow when `topic_sequence_match` FAILs unexpectedly:**

1. Run the test with best-guess names.
2. Re-run with `--verbose` to surface the runtime topic the agent actually chose (NGT exposes this via `generatedData` analogues in verbose mode).
3. Update `expected:` with the actual runtime name.
4. Redeploy with `--force-overwrite` and re-run.

**Topic hash drift**: runtime topic hash suffix changes after each agent republish for promoted topics. Re-run discovery after each `sf agent publish authoring-bundle`.

## Auto-Generation from `.agent` File

The same heuristics that derive a legacy spec from `.agent` apply to NGT, with two differences:

1. **Scorer mix per case**, not three fixed assertion fields. A reasonable default scorer set per generated case:
   - `topic_sequence_match` with the subagent name (deterministic regression gate)
   - `factuality` (quality)
   - `completeness` (quality)
   - Add `action_sequence_match` when the case is action-triggering, with the Level 2 names
   - Add `task_resolution` + boilerplate `conversationHistory` for multi-turn flows
2. **Multi-input grouping**: collapse paraphrase variations of a single subagent test into one multi-input case rather than emitting N separate cases.

The Level 1 vs Level 2 action-name rule from legacy still applies — use the names from `reasoning: actions:`, not from `subagent: actions:`. Same root cause: the runtime reports invocation names, not definition names. See `references/batch-testing.md` → **Level 1 vs Level 2 Action Names** for the full callout.

## Differences from Legacy at a Glance

| Axis | Legacy (`testing-center`) | NGT (`agentforce-studio`) |
|------|---------------------------|----------------------------|
| Metadata type | `AiEvaluationDefinition` | `AiTestingDefinition` |
| Min Metadata API | (any current version) | `66.0` |
| YAML root | `testCases[].utterance` directly | `testCases[].inputs[].utterance` |
| Assertion model | 3 fixed fields (`expectedTopic`, `expectedActions`, `expectedOutcome`) | 11-row scorer catalog (see **Scorer Catalog** above) |
| Multi-input per case | No (one utterance per case) | Yes (N inputs share one scorer set) |
| Action-match semantics | Superset (extra actions OK) | Order-sensitive sequence |
| Quality grading | Numeric metrics under `metrics:` | First-class quality scorers (`factuality`, `coherence`, `completeness`, `conciseness`) |
| Result container | `testResults[]` with fixed names | `testScorerResults[]` with scorer-defined names |
| Custom evaluations | `customEvaluations:` with JSONPath operators | Not exposed in NGT YAML — hand-edit XML for `<scorer scorerType="Custom">` blocks |
| Topic hash drift | Yes | Yes (same root cause) |
| Subject version | Not modeled | `subjectVersion` field, defaults to `v1` |

## Known Gaps and Workarounds

| Gap | Severity | Workaround |
|-----|----------|------------|
| `sf agent generate test-spec --from-definition` for NGT XML not yet released (PR #450 merged but unshipped as of 1.42.1) | Low | Round-tripping deployed NGT XML back to YAML is currently a manual exercise. `--from-definition` for legacy XML already works. Authoring NGT YAML from scratch is the primary path either way. |
| Custom scorers (`scorerType="Custom"`) not exposed in NGT YAML | Medium | Hand-edit the deployed XML; document the `<scorer>` block separately |
| Runtime `topic` / `actionsSequence` not on result root | Low | Re-run with `--verbose`, or open the run in Agentforce Studio UI |
| Unknown scorer names emit only a warning at validate time | Low | Don't rely on local validation for scorer-name correctness; expect deploy-time failure on typos |
| `task_resolution` scoring depends heavily on `conversationHistory` accuracy | Low | When auto-generating, hand-review every `task_resolution` case before deploy |
