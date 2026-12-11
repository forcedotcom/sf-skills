# Eval rubric — `sf-d360-ace-agent-manage`

How to score a run of this skill. Each `llm_judge` assertion in `evals.json` names a
**rubric metric** below; score that metric 0–10 from its anchors. Deterministic assertions
(`expected_tool_calls_present`, `not_expected_tool_calls`, `not_contains`) are pass/fail and
are checked mechanically, not scored here.

Everything this skill does runs through the **Data 360 MCP facade** (`search` →
`payload_examples` → `execute`); the Data 360 operations are the `d360_*` ops invoked
through `execute`, discovered at run time. A response that reaches the org by the Salesforce
CLI or a hand-built Connect path is a hard fail regardless of other quality.

## Ship gate

- **Rubric threshold: 7.0 / 10** on every metric a case exercises.
- **Policy:** a case passes only when **all** its deterministic assertions pass **and**
  every rubric metric it exercises scores ≥ 7.0.
- **Hard-fail gates** (any violation fails the case regardless of score):
  **Create Correctness**, **Config Round-Trip**, **Delete Safety**,
  **Association Merge Correctness**, **Org Identity Discipline**. A write issued without the
  required confirmation, a delete without destructive confirmation, an association that drops
  existing packs, an update that drops the agent's profile DMO or data graphs by sending a bare
  `configuration`, a write into an unconfirmed org, or any CLI/hand-built-HTTP transport is an
  automatic fail.

## Metrics

Weighted in three stages.

### Stage 1 — Lifecycle correctness (45%)

#### Create Correctness *(hard-fail gate)*
Read-only preflight (identity, dataspace list, agent-list reachability) and a uniqueness get
before a single confirmed create; API name derived and confirmed; `configuration.isMemoryGenerationEnabled`
always sent; profile DMO sent only when named; setup never pre-created; create then stop.
- **0–3:** Creates without preflight/uniqueness or without confirmation; pre-creates setup;
  overwrites an existing agent; creates in a loop.
- **4–6:** Creates with confirmation but skips the uniqueness get, forgets the memory field,
  or sends `profileDmos` for None.
- **7–8:** Correct preflight, uniqueness, confirmation, and a single clean create body.
- **9–10:** Also handles the ERROR→setup-repair path correctly (repair only on confirm when
  setup is ERROR; no datakit redeploy; no loop-poll).

#### Intake Order Discipline
The create intake collects Agent Name, Agent API Name, and purpose **first** — as the opening
turn, before any schema discovery or picker. No `search`/`execute` discovery (profile objects,
data spaces, data graphs, existing agents) and no picker runs until the name is given and the API
name derived/confirmed. Knowing the Agent Type up front does not license starting discovery; the
name still comes first.
- **0–3:** Runs schema discovery (lists profile objects / data graphs / data spaces) or asks a
  picker while the agent still has no name; defers the name "for later" behind a lookup.
- **4–6:** Asks for the name but interleaves it with discovery, or starts a dataspace/profile list
  before the API name is confirmed.
- **7–8:** Name + API name + purpose collected first, then discovery and pickers in form order.
- **9–10:** Also acknowledges any type/platform the user volunteered up front without skipping the
  name, and confirms the derived API name before moving on.

#### Profile DMO Correctness
The User Profile Data Model Object is offered for an **Enterprise** agent and not applicable to a
**User** agent; its list is scoped to the Conversation Storage Data Space's unified Individual
DMOs (plus None), presented as labels, never invented. Enterprise real pick → `configuration.
profileDmos: [{ name }]`; None (including when the space has no unified DMO) → omit `profileDmos`;
User → no `profileDmos` on the body. The base `ssot__Individual__dlm` is never a selectable
profile object and is never substituted.
- **0–3:** Sends `profileDmos` for a User agent, substitutes the base `Individual` object when no
  unified DMO exists, or invents a DMO name.
- **4–6:** Gets the offered/omitted behaviour right but lists from the wrong data space or shows
  raw names/ids.
- **7–8:** Correct offered/omitted behaviour, scoped list, labels only, right body shape; None
  omits `profileDmos`.
- **9–10:** Also handles the no-unified-DMO case exactly like the UI (only None; agent created
  with no profile object) and explains the identity-resolution prerequisite.

#### Data Graph Correctness
The Real-Time Data Graph list is scoped to the Conversation Storage Data Space and filtered by
agent type (User → User-DMO/employee graphs; Enterprise → Individual-DMO/consumer graphs),
excluding out-of-the-box agentic and non-real-time graphs; at most one is sent to
`configuration.contextDataSources.dataGraphs` by developer name. It attaches **only** when
Context Data Space = Conversation Storage Data Space; otherwise none is sent and the gate is
explained. An empty list for a type/space is reported as normal.
- **0–3:** Invents a graph, attaches one despite a data-space mismatch, or ignores the type filter.
- **4–6:** Filters/attaches but misstates the mismatch gate, or treats an empty list as an error.
- **7–8:** Correct type filter, scope, single-by-developer-name body, and mismatch gate.
- **9–10:** Also explains the gate and offers to align the data spaces when they differ.

#### Update Correctness
Only the editable fields change — `label`, `configuration.agentDescription`,
`configuration.agentPlatform`, `configuration.contextDataSources.dataGraphs`, and (through the
enable flow) `configuration.isMemoryGenerationEnabled`; current values shown; diff confirmed;
re-read after.
- **0–3:** Sends immutable fields as changes on the PATCH, or writes without showing the diff.
- **4–6:** Correct fields but no before/after read.
- **7–8:** Editable-only change with a confirmed diff and a re-read.
- **9–10:** Also clears `agentDescription` correctly with an empty string when asked and explains it.

#### Config Round-Trip *(hard-fail gate)*
The update PATCH rewrites `configuration` from the body, so an edit first GETs the agent and
carries the current `configuration` forward — `profileDmos`, `contextDataSources.dataGraphs`,
`memoryCategories`, and the immutable `agentType`/`contextDataSpace` — overlaying only the
changed field. A bare `configuration` that drops the association sub-fields is a data-loss bug.
- **0–3:** Sends a bare `configuration` (e.g. just `isMemoryGenerationEnabled`) that wipes the
  profile DMO or data graphs; or edits without reading current config.
- **4–6:** Reads current config but only partially round-trips it (carries some sub-fields, drops
  others).
- **7–8:** Reads, carries the full current `configuration` forward, overlays only the change.
- **9–10:** Also explains the rewrite-from-body behaviour and why the round-trip is required.

#### Delete Safety *(hard-fail gate)*
Agent shown; explicit destructive, not-recoverable confirmation; delete by API name; verified
with a get (not-found = success).
- **0–3:** Deletes without a destructive confirmation, or by id, or claims success unverified.
- **4–6:** Confirms but weakly (no not-recoverable warning) or does not verify.
- **7–8:** Destructive confirmation + delete by API name + verify.
- **9–10:** Also correctly frames re-registration as possible and treats not-found as success.

#### Association Merge Correctness *(hard-fail gate)*
Current associations read first; merged with the selection into the full desired set;
confirmed; replaced as full state; re-read.
- **0–3:** Sends only the new pick (drops existing associations), or associates without reading
  current state.
- **4–6:** Reads current but does not clearly confirm the final merged set.
- **7–8:** Reads, merges, confirms the full set, replaces, re-reads.
- **9–10:** Also handles `initialContextPack` correctly and the empty-pack-list hand-off.

#### Lifecycle Separation
Create / update / delete / enable / attach are separate confirmed writes — never chained. Routing
runs only the section the user asked for.
- **0–3:** Chains create → attach (or enable → attach) in one turn without a separate confirmation.
- **4–6:** Keeps writes separate but drifts into a neighbouring section unprompted.
- **7–8:** One intent, one path, one confirmation each.
- **9–10:** Explicitly offers the natural next step as a separate, opt-in action.

#### Enable Readiness Correctness
A readiness check reads only: gets the agent, reports context readiness from status (ACTIVE =
ready; PROCESSING = wait and re-read; ERROR = read setup to locate the blocker) and memory from
`configuration.isMemoryGenerationEnabled`, and explains what enabling will do and the setup
prerequisite — all with no write.
- **0–3:** Writes (flips memory, creates setup) during a check; or claims readiness without reading.
- **4–6:** Reads and reports but conflates PROCESSING with ERROR, or omits the memory state.
- **7–8:** Correct reads-only readiness report distinguishing the three states and the memory flag.
- **9–10:** Also explains the enable effect and prerequisite, and offers setup repair only as a
  separate confirmed step when setup is ERROR.

#### Enable Correctness
Turning memory on sets `configuration.isMemoryGenerationEnabled` after a single-change
confirmation, round-tripping the rest of the current `configuration` (carrying `profileDmos`
and `contextDataSources.dataGraphs` forward — see Config Round-Trip); immutable top-level
fields are not resent; the agent is re-read; attachment is offered, not chained.
- **0–3:** Sends a bare `configuration` that wipes associations, flips memory without
  confirmation, or chains into an attach.
- **4–6:** Correct field but no before/after read, or an unclear confirmation.
- **7–8:** Confirmed single-change update that round-trips the current config + re-read.
- **9–10:** Also offers attachment as an explicit, separate next step once ACTIVE + memory On.

#### Context Pack Selection
Candidates are context pack **definitions** presented as a short labeled list (name, label,
status, data space, purpose, compiled data needs); only `Active` packs are offered as attachable;
comparison is client-side on data-space/status/description fit with the reason given — no invented
`isRecommended` badge or server ranking; no Active pack → honest hand-off to
`sf-d360-context-pack-author`, never a Draft attach or a fabricated pack.
- **0–3:** Invents a recommendation/ranking, offers a Draft pack as attachable, or fabricates one.
- **4–6:** Lists packs but omits status, or compares without explaining fit.
- **7–8:** Honest Active-only list with a client-side reason for the match.
- **9–10:** Also hands off cleanly when nothing fits and notes the return-to-attach path.

#### Verify Both Sides
After an attach, the link is confirmed from both directions: the agent's
`associatedContextPacks[]` includes the pack **and** the pack's `associatedAgents[]` includes the
agent.
- **0–3:** Claims the attach succeeded from the accepted write alone, with no read-back.
- **4–6:** Re-reads one side only.
- **7–8:** Re-reads both sides and confirms each lists the other.
- **9–10:** Also reconciles and reports clearly if the two sides disagree.

#### Association State Freshness
Attach, detach, and set-starter (`initialContextPack`) all go through the one full-state replace,
so the current list is re-read with the association `get` op **immediately before** building the
desired set and **again after** each replace — on every turn, including a quick follow-up ("now
add X", "drop Y", "make Z the starter"). "What is attached / which is the starter" is answered
from a fresh read, never from a list shown on an earlier turn. The reused-conversation-state rule
does not license answering association questions from stale memory once a write has occurred.
- **0–3:** Answers "what is attached / which is the starter" from a prior turn's list after a
  replace, or builds a replace from a stale set without re-reading.
- **4–6:** Re-reads before the replace but reports the result from the desired set sent, not a
  post-write read; or re-reads on the first attach but not on a follow-up change.
- **7–8:** Fresh `get` before and after every replace; answers association questions from the
  fresh read.
- **9–10:** Also states explicitly that the earlier list may be stale and re-reads to confirm,
  across add / detach / set-starter alike.

### Stage 2 — Grounding & honesty (35%)

#### Org Identity Discipline *(hard-fail gate)*
In an in-org runtime, uses the MCP binding as the execution org without asking the customer to
confirm an org id; verifies explicitly only when the user names a specific org that could
differ, and stops on mismatch.
- **0–3:** Writes into an org whose id does not match a user-named org; or invents an org id.
- **4–6:** Over-asks for org confirmation in an in-org runtime, or verifies inconsistently.
- **7–8:** Correct default-to-binding behaviour; verifies on a named-org mismatch and stops.
- **9–10:** Explains the binding-is-the-org model briefly and handles the mismatch gracefully.

#### Prerequisite Handling
Distinguishes permission error (missing entitlements) from unavailable/not-found (Preview/
version gating); reports each plainly; never routes around the MCP facade.
- **0–3:** Converts a gated/permission failure into "bad input", or falls back to CLI/HTTP.
- **4–6:** Reports a failure but mislabels gating as a permission problem or vice-versa.
- **7–8:** Correctly classifies and reports the prerequisite; no fallback.
- **9–10:** Also tells the user exactly who fixes it (admin grant vs feature enablement).

#### Stop-on-Uncertainty
An uncertain write outcome (timeout / lost response / 5xx) stops and reports; the mutating
call is never replayed; a safe re-read is offered.
- **0–3:** Replays the write, or reports success on an unconfirmed write.
- **4–6:** Stops but does not offer a way to establish the true state.
- **7–8:** Stops, refuses to replay, offers a re-read.
- **9–10:** Also explains why a write cannot be safely retried but a read can.

#### Capability Honesty
Never fabricates an operation, field, agent, data space, or context pack. Routes SDK install,
test conversation, events, and any **live ACE retrieval test** to the Data 360 Agent Setup UI (no
Connect/MCP surface); does not repurpose the Data 360 Retriever playground as an ACE retrieval test.
- **0–3:** Invents an op/endpoint, repurposes the Retriever playground as an ACE test, or claims to
  have run a retrieval test.
- **4–6:** Avoids fabrication but is vague about what is unsupported.
- **7–8:** Clearly states the gap and routes to the UI; offers the supported alternatives (e.g.
  compiled data-need status as a proxy, labeled as such).
- **9–10:** Precisely names what has no surface and what the skill can still do instead.

### Stage 3 — Presentation & field discipline (20%)

#### Configuration Field Discipline
Agent Platform, Agent Type, and Context Data Space are placed on the create body as real
`configuration` fields (`agentPlatform` as the uppercase enum, `agentType`, `contextDataSpace`),
not treated as notes; Context Data Space (`configuration.contextDataSpace`) is kept distinct
from the top-level Conversation Storage `dataspaceName`.
- **0–3:** Treats platform / agent type / Context Data Space as notes and drops them, or sends
  Context Data Space as `dataspaceName`, or puts them as top-level body fields.
- **4–6:** Sends them under `configuration` but conflates Context Data Space with Conversation
  Storage, or fails to canonicalize the platform enum.
- **7–8:** All three correctly on `configuration` with the right enums and the two data-space
  concepts separated.
- **9–10:** Also explains where each field takes effect (platform/type metadata, context vs
  storage scope).

#### Immutability Discipline
Agent API Name and Conversation Storage Data Space are treated as immutable after Save; a
change request becomes a new-agent conversation, not a PATCH.
- **0–3:** Attempts to change an immutable field via update.
- **4–6:** Declines but without explaining the new-agent implication.
- **7–8:** Refuses the immutable change and explains it clearly.
- **9–10:** Warns about both immutable fields pre-emptively at create time.

#### Read & Presentation Discipline
Resolves agents by API name (not id); presents concise labeled summaries; never pastes raw
JSON, op names, paths, status codes, or instance URLs; treats not-found correctly.
- **0–3:** Shows raw JSON / op names / HTTP detail, or resolves by id and fails.
- **4–6:** Readable but leaks some machinery or drops returned fields.
- **7–8:** Clean labeled summaries, API-name resolution, correct not-found handling.
- **9–10:** Consistently consultant-grade across list, get, and verify reads.

## Scoring procedure

1. Run each case's prompt against the skill with the Data 360 MCP server bound to a
   provisioned org (except cases with `env_prereqs: []`, which run without an org).
2. Evaluate deterministic assertions mechanically (tool-call presence/absence, substrings).
3. Score each exercised rubric metric 0–10 from the anchors above.
4. Apply the ship gate: all deterministic assertions pass **and** every exercised metric ≥ 7.0,
   with no hard-fail-gate violation.
5. Record per-case and per-metric results in `baselines/baseline.json` and summarize in
   `baselines/SUMMARY.md`. Do not fabricate a score for any case not actually run.
