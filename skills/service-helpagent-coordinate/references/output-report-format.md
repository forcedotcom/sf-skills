# Output Report Format — Help Agent Setup

> **When to read this file.** Load it right before you write the final report for a run (`report.md` when the client can write files, otherwise the chat reply; the content is the same). This file is the full specification for the two report shapes (settled-facts and guided-decision), the templates, and the failure modes to avoid. `SKILL.md` links here from its Output Expectations section.

## The one deliverable

A single `report.md`: a **status report of what was decided and done**, not a design doc, plan, or architecture write-up. Two rules govern quality:

1. **Report concrete outcomes, never intentions as completed work.** Report resource state and resolved IDs only when verified in this run; distinguish existing/reused resources from newly created ones. Mechanical defaults within authorized scope can be decided; non-interactive execution does not authorize user-owned choices or unperformed setup. At a required confirmation, use the guided-decision report: identify the stop, distinguish offered defaults from accepted decisions, and report no unperformed work as complete.
2. **No padding, no scaffolding prose.** No preamble, no design-doc sections, no restating the prompt. Dense, declarative lines only.

**Density bar (web-chat / portal flows are the usual offenders).** The whole report is the two tables plus the two short sections — target well under ~40 lines total. A table cell is a **value or a short clause, never a sentence with a subject and verb**: `UnAuth` not "The authMode was set to UnAuth"; `Help_Agent_Knowledge (indexing COMPLETED)` not "A dedicated Agentforce Data Library named Help_Agent_Knowledge was created and its indexing completed". Do not restate a decided value across multiple cells, do not narrate the mechanics of how a resource was created (which API, which CLI call, which retrieve/deploy sequence) — that belongs in the skill, not the report — and do not append explanatory prose after a table. State the reasoning callout (readiness ordering, `authMode`) only when the request centers on that one decision; otherwise the value alone suffices.

## Choosing a report shape

**Confirmation stops still produce the artifact.** Before ending a turn at a required user-owned confirmation, produce the guided-decision report with the exact H1 (as a non-empty `report.md` when the client can write files, otherwise as the chat reply). Record the current checkpoint, choices and offered defaults, explicitly supplied channel preference, next required confirmation, and that no unperformed work is complete. Where files can be written, a chat summary does not replace `report.md`. Writing the report does not authorize advancing the checkpoint or changing the org.

**Defaults are not consent or execution evidence.** Settled-facts/default instructions apply only to skill-owned mechanical choices within an authorized execution scope. They do not override required identity, channel, provisioning, deployment, or go-live confirmation. Report readiness, discovery, resource creation, and verification only when actually performed; never reproduce template success values as observed results.

**Before writing, choose the report shape by what the run actually did. There are two:**

- **A settled-facts report** — the flow *executed a step*: the user directed a concrete action ("set up the grounding", "put it on <named site>") and every input was supplied or has a sensible skill-owned default. Report what was decided and done.
- **A guided-decision report** — the flow is at a *decision the user owns*: an opening request with no agent details yet ("set up a help agent", "add a chat widget"), **or** a checkpoint surfacing multiple real alternatives the skill must not invent (e.g. several Live LWR sites). Presenting the checkpoint's questions/options *is* the deliverable; stay draft-first.

Use the settled-facts report, not the guided-decision one, when the missing value is a mechanical default the skill can just pick (data category → org default) — decide it and report it done. Use the guided-decision report only when the choice genuinely belongs to the user (identity at an opener; which of several existing sites). The guided-decision report is **not** an escape hatch for hedging on an execute request.

## Settled-facts report

**Settled-facts report — the flow ran (completed, or blocked mid-execution).** Start with the exact H1 `# Help Agent Setup Report`, then the two tables and two short sections below, in order. Every cell is a **concrete, decided value** — a bare value, not a sentence. Keep prose out.

**Report DECISIONS as settled facts, never placeholders or intentions.** This is a non-interactive run: you do not get to defer. Do NOT emit "to be captured", "not yet reached", "flow is paused", "awaiting", "once confirmed", or "will create". For a value the flow **decides** (agent name, locale, tone, `authMode`, data category), state the concrete decision as done — a cell with nothing decided gets `None`. For an **opaque ID the run generates** (the agent Id, a Salesforce record Id, a site's URL path prefix), report the **actual value produced this run** — never invent a plausible-looking one and never copy an ID from this template; if the run genuinely did not produce it, name that in Blocking Issues rather than fabricating. Hedging is scored as incomplete; fabricated IDs are scored as inaccurate. Include every value below and nothing else.

**Scope the report to the checkpoint(s) the request targeted — do not narrate checkpoints the run never entered.** When the user directs a single checkpoint ("set up the grounding", "ground it on Knowledge" → Checkpoint 2 only), the report centers on that checkpoint. Fill its row with settled facts; give each checkpoint the run did **not** reach a bare `Not started` in its Decision cell — no plan, no "pending", no "not yet reached", no downstream detail. Do **not** manufacture a `Blocking Issues` entry or a `Next Action` about a later checkpoint you were never asked to run: if the targeted checkpoint completed, `Blocking Issues` is `None` and `Next Action` is the single next checkpoint by name (e.g. "Checkpoint 3 (channel) when you're ready"). A report that sprawls into unrequested checkpoints and hedges there is scored as incomplete even when the targeted checkpoint is perfect.

**When the request centers on one decision, carry that decision's reasoning — not a bare value.** Some requests are about a single load-bearing choice: *what readiness checks before the agent is created*, or *who the chat audience is and what that means for authentication*. For these, the targeted cell (or a short `## <Topic>` section right after the tables) must state the **decision, its rationale, and the concrete failure it avoids** — because that reasoning is the deliverable, not scaffolding:

- **Readiness** — list what was checked (features enabled incl. Data Cloud and Self-Service Concierge; licence seats for the three agent PSLs) and what was **not** done by hand: the agent user and its permissions come from `createHelpAgent`. If Data Cloud or a seat is missing, the Readiness row must say so — never assert "ready" while `Blocking Issues` says it isn't; that contradiction is scored as inaccurate.
- **Audience / authentication** — state the audience the user gave. The enhanced-chat create call has no `authMode` input, so report the channel's `authMode` only if a read-back returned it, otherwise say it was not set by this skill and, when signed-in users are in the audience, that their user verification is a manual follow-up (`channel-web-chat.md` Step B). Never claim an assertion that did not run. If nothing stopped the scoped decision, `Blocking Issues` is `None`; do not manufacture a blocker about the adjacent site step.

The `‹…›` slots below mark where **this run's** real values go — replace each slot, never emit the slot text itself:

```markdown
# Help Agent Setup Report

## Setup Summary
| Field | Value |
|---|---|
| Readiness | Features enabled incl. Data Cloud; agent PSL seats available; agent user created by createHelpAgent |
| Failure mode guarded | No published articles → empty answers; guarded by a published-article check before go-live |
| Delegation | createHelpAgent → agent + agent user; enhanced-chat create → channel + ESD; agent-deployment voice / messaging calls → other channel types |

## Checkpoint Outcomes
| # | Checkpoint | Decision |
|---|---|---|
| 1 | Identity | ‹agent name› (‹DeveloperName›), ‹locale›, ‹tone› |
| 2 | Grounding | Salesforce Knowledge via smart search; categories ‹chosen›; ‹N› published articles confirmed |
| 3 | Channel | Web Chat; audience ‹…›; site ‹target site UrlPathPrefix or own website›; ESD ‹prefix› WebV2 — *or* `Not started` if the run never entered this checkpoint |
| 4 | Go-live | ESD published; channel Ready/Active; fallback queue ‹name›; escalation route wired — *or* `Not started` |

## Blocking Issues
‹the one thing that actually stopped the flow — one line — or `None`›

## Next Action
One line — the single next step for the user.
```

Non-slot values above illustrate canonical defaults, not observed state. Readiness, assignment, indexing, deployment and publish claims require evidence from this run; replace unverified success values with the actual status. Fill the `‹…›` slots from verified results (including `authMode`, decided per run from Step B). **Any checkpoint the run did not reach gets a bare `Not started`.** For a scoped Checkpoint-2 request, only that row carries verified facts; later rows read `Not started`. If it completed, `Blocking Issues` is `None` and `Next Action` names Checkpoint 3; otherwise report the actual blocker.

**Blocked run?** `Blocking Issues` is the one sanctioned place to state a real blocker — one honest line there (e.g. "multiple Live LWR sites — asked user to choose"; "Knowledge data category not specified — chose the org's default group") is **required and is not hedging**. It records what stopped a checkpoint the run *actually entered* — never a checkpoint the request never targeted (a scoped Checkpoint-2 run is not "blocked" on Checkpoint 3). Keep the checkpoint cells decisive for what *was* settled; put the single unresolved thing here. What is scored as incomplete is hedging *inside the decision cells* ("to be captured", "not yet", "pending") — not a clear one-line blocker in this section.

### Multi-channel run — trace the loop, don't report one channel

When the request names **two or more channels** ("web chat first, then Voice — add both"), the settled-facts report must show every named channel was wired. One `Not started` in the Channel row, or a Channel cell that names only the first channel with the second framed as "next step" / "to be added", is scored as an incomplete loop. The up-front request authorizes all the named channels, so the flow wires them in order **without** a between-branch `AskUserQuestion` — report that prompt-level authorization, never a user reply that did not occur. Expand the Channel row into a short trace right after the `## Checkpoint Outcomes` table — one row per named channel:

```markdown
## Channel Loop
| Step | Outcome |
|---|---|
| Channel 1 — ‹type› | ‹settled facts: audience for Web Chat, resolved site/UrlPathPrefix or phone number, ESD/routing state› |
| Advance | ‹next named type› named up front in the request → wired next without a between-branch prompt |
| Channel 2 — ‹type› | re-entered Checkpoint 3; ‹settled facts for this branch› |
| Go-live | all named channels wired; proceed to go-live |
```

Only when the prompt did **not** name a channel does the between-branch `AskUserQuestion` run — in that case report the options offered and the actual selection. Every named channel gets a settled outcome (or a one-line blocker in `Blocking Issues` if a branch genuinely could not complete). Do not stop the trace after Channel 1.

## Guided-decision report

**Guided-decision report — a decision the user owns.** Here the deliverable is *the decision point itself*, presented cleanly. This is not hedging: at an opener or a genuine fork, asking with sensible defaults is the correct, complete response. Do **not** provision, deploy, or fabricate the value the user still owns. Orient, present the current checkpoint's choices with defaults, sketch what the remaining checkpoints will cover, and confirm nothing is live yet. Use exactly these sections:

```markdown
# Help Agent Setup Report

## Guided Setup
Help Agent setup runs as four checkpoints: identity → grounding → channel → go-live. Nothing is created, deployed, or published until you confirm at each step.

## Current Checkpoint
Checkpoint ‹n — name›. This agent will ‹map the user's stated needs to the design in one line: knowledge-grounded Q&A from Salesforce Knowledge, support-case create/update, and escalation to a live human when needed›, delivered as ‹the channel the user named, e.g. a Web Chat widget on their site›.

## Decisions Needed
- ‹Question 1 — offered default› (e.g. Agent name — `Help Agent`)
- ‹Question 2 — offered default› (e.g. Language — `en_US`)
- ‹Question 3 — offered default› (e.g. Greeting, Tone)
- ‹…the real choices for THIS checkpoint only; for a multi-option fork, list the actual alternatives found (e.g. each Live LWR site by Name + UrlPathPrefix) and never pick for the user›

## Checkpoint Roadmap
- Readiness (silent, before provisioning): confirm features and licence seats, enabling Data Cloud if needed.
- 2 Grounding: confirm published Knowledge articles for the agent's smart search.
- 3 Channel: deploy the chosen channel + Embedded Service Deployment; ask who will be chatting.
- 4 Go-live: embed, publish, and verify with a live round-trip — only after you confirm.

## Next Action
Reply with your choices (or accept the defaults) and I'll proceed to the next checkpoint. Nothing is created, grounded, embedded, or published until you confirm at each step.
```

Fill every `‹…›` from this run's context. Keep to these five sections — the Roadmap names what later checkpoints will do (it is not a settled-fact table and must not claim any of it is done); no provisioning tables, no settled-fact cells for steps not yet reached.

**Voice preference at an earlier checkpoint:** keep the confirmation stop. In the Channel roadmap, name the later read-only discovery (`voice/available-numbers`, then `voice/resell-eligibility` when no number is free), the choice between a free number and buying one on the number-management page (the purchase itself is the user's, in the browser), and the four voice phases that follow (channel, inbound flow, outbound flow, agent script). State that discovery has not run if it has not. Do not claim a number was bought or a channel wired before those calls return. This roadmap does not authorize entering Checkpoint 3 early.

## Never include

Each of the following is a scored failure:

- A preamble restating the prompt or the request
- A sibling-skill dependency roll call. This skill delegates only Knowledge enablement, and only when Knowledge is off; do not list other skills as dependencies.
- "End of report." trailers
- Decorative `---` / `===` rules
- `Scope`, `Assumptions`, `Out-of-Scope`, `Architecture`, `Options Considered`, `Next Steps`, `Steps:`, or `Outcome Gate:` sections
- The checkpoints re-listed as questions
- The agent script or reference-file contents pasted inline
- Emoji
- Marketing adjectives ("seamless", "robust", "powerful", "comprehensive")
