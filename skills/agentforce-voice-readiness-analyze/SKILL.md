---
name: agentforce-voice-readiness-analyze
description: "Audit a voice agent (Agentforce Agent Script, its Apex and Flows, permission sets, or a plain system prompt) for everything that goes wrong on a live phone call, then write a severity-ranked report with fixes, trade-offs and acceptance criteria. Input is the org and the agent name. Use when the user says \"voice readiness check\", \"audit my voice agent\", \"review this voice agent\", \"harden the voice agent\", \"why did the voice call fail\", \"check my Apex for exact match on spoken names\", \"is this agent ready for phone calls\", \"find ASR-unsafe lookups\", or \"build a golden utterance set\". Report-and-suggest only: never edits Apex or Flow in place, never writes planner config through an API, never activates an agent."
metadata:
  version: "1.0.0"
  domains:
  - "Agentforce"
  cliTools:
  - tool:
    - "python3"
    semver: ">=3.8.0"
  - tool:
    - "sf"
    semver: ">=2.0.0"
---

# Voice Readiness

Finds the defects that pass every typed test and fail on a real call. **Input: the org and the
agent's name.** The skill pulls the agent, the Apex and Flows it binds, and the bot user's
permissions and logging state from the org itself (read-only), then audits that snapshot. 125 checks
across entity matching, spoken output, turn-taking, data capture, safety, Apex, Flow, permissions,
latency, testing and operations. Each check carries why it hurts, the fix, done-when, the trade-off
and a source.

The core rule: **no plain `=` or `LIKE` on a value the caller said.** Every other check is in
`references/checks-catalog.md`.

## Hard Gates — MANDATORY, NO EXCEPTIONS

These invariants are non-negotiable. Violating ANY of them invalidates the entire execution. If a
gate cannot be satisfied, STOP and tell the user what's blocking — never degrade to "memory-audit
mode".

| Gate | What MUST be true                                                                                                                                               | When to check                           | If unmet                                                                                                                                   |
| ---- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| G1   | The org resolved to a logged-in `sf` org and the agent resolved to exactly one `BotDefinition` (exit code is not 3 or 4).                                       | After Step 2, before Step 3             | STOP. Show the candidate list the script printed, or tell the user to run `sf org login web --alias NAME`. Never guess an org or an agent. |
| G2   | `voice-readiness-report.md` and `findings.json` exist in the output directory and were written by `org-audit.py` or `audit.py` in THIS run.                     | After Step 2, before reporting anything | STOP. Re-run the script. Never write or edit the report by hand.                                                                           |
| G3   | The audit script was actually executed against the real org or files. Findings come from its output, not from reading the prompt and answering from experience. | Before returning any output to the user | STOP. Run the script. Answering from knowledge, summarizing without running it, or inventing findings is explicitly forbidden.             |

**"Memory-audit mode is NEVER acceptable."** If you find yourself listing voice-agent problems from
general knowledge, or skimming the agent script and "reviewing" it without running the audit script,
you are violating G3. Back up and run the script.

## Before You Start

Confirm the prerequisites are present before running the audit:

```bash
# files-only mode (audit.py) needs only python3; the org-audit mode also needs the Salesforce CLI logged in
python3 --version || echo "MISSING: python3 (required)"
sf --version      || echo "MISSING: Salesforce CLI (required only for the org-audit mode)"
```

Stop if a required tool is missing and relay the remediation to the user. The files-only mode
(`audit.py`) needs only `python3`; the org-audit mode additionally needs the `sf` CLI logged in to the org.

## Workflow

### Step 1: Get the two inputs

The org and the agent name. If the user gave both, use them. If not, ask for exactly those two
things. The org is an alias, username or instance URL the Salesforce CLI is already logged in to
(`sf org list` shows them). If it is not logged in, tell the user to run
`sf org login web --alias NAME` and sign in in the browser. Never ask for or accept a password or
token. If the user does not remember the agent name, list the agents (Step 2) and let them pick.

### Step 2: Run the audit (read-only)

```bash
python3 -I "scripts/org-audit.py" --org <alias> --list
python3 -I "scripts/org-audit.py" --org <alias> --agent "<name or API name>" --out <dir>
```

The script resolves the agent by API name or label (stopping with the candidates if the name is
ambiguous), audits the **Active** version, retrieves the bound Apex classes, their helpers and
tests, and the bound Flows into a scratch project under `/tmp/vrs-org/`, reads the live org state,
and writes `voice-readiness-report.md`, `findings.json` and `live-org-facts.json`.

| Exit code | Meaning                              | Action                                                       |
| --------- | ------------------------------------ | ------------------------------------------------------------ |
| 0         | Audit ran, no CRITICAL               | Continue to Step 3                                           |
| 2         | Audit ran, at least one CRITICAL     | Continue to Step 3                                           |
| 3         | Org or agent could not be resolved   | Gate G1: show the candidates or the login command, then stop |
| 4         | The agent has no Agent Script bundle | Ask the user to export its instructions, then use `audit.py` |

Options: `--version N` audits version N; `--latest` audits the newest bundle, which is often an
unsaved draft. The run prints a note when a newer bundle than the Active one exists: tell the user
which one you audited. Always use `python3 -I`, because the retrieved folder may contain a stray
`json.py` or similar.

**Files instead of an org** (a local project, or a non-Salesforce agent's prompt). This is static
only: it cannot see grants, logging or which version is Active.

```bash
python3 -I "scripts/audit.py" <project-or-folder> --out <dir> --name <AgentName>
python3 -I "scripts/audit.py" --prompt <prompt.md> --out <dir>
```

### Step 3: Triage the report before showing it

Open the report, read the **Live org facts** table first, then each CRITICAL and HIGH:

- Say which version you audited, and whether a newer draft exists.
- A `could not read` row in Live org facts means that query failed and raised no finding. Say so; do
  not report it as clean.
- Confirm each finding by reading the cited lines. Static analysis over-approximates.
- For a data-access finding, check whether the code path is live (is the class bound directly, or
  only reached through a helper? is the call behind an option flag?). The audit already caps
  helper-only findings at HIGH and drops flag-guarded ones to LOW, but only when the code shows the flag
  set to true on an object that is passed on and never set to anything else; say so when it applies.
- A HIGH `APEX-09` / `FLOW-08` saying the org run could not retrieve a bound class or flow means that
  source was **not audited**. Say so; do not report the agent as clean.
- Findings marked "candidate" in their note are leads, not defects. Do not present them as bugs.
- Findings in classes the agent does not bind sit in the appendix. Mention them only as clean-up.

### Step 4: Work the `review` and `live` checks

The report ends with a manual/live checklist. Items the org run already evaluated are ticked `[x]`
with the time they were read; the rest are open. Go through the open ones: read the prompt text for
voice-style rules, hazard rules, the injection guard, AI disclosure and wait-for-answer rules; then
do the live proofs in `references/live-verification.md` that the org run cannot do (`runAs(bot)`
tests, a real call, replay). Mark each item done, failed, or not checked, honestly.

### Step 5: Write the findings up

Short and decision-ready. Do not paste the whole report; point at the file.

1. **Verdict** (NOT READY / READY WITH FIXES / STATIC-CLEAN / NOTHING SCANNED) and the counts.
2. **Fix first** (top 3-6): for each, one line of evidence (`file:line`), why it fails on a call,
   the fix, and what proves it.
3. **What the audit could not see** (listed in the report under "What this audit cannot see"): ASR
   behaviour, barge-in, silence, moderation redaction, real latency, org state. Say which live
   proofs you ran and which are still open.
4. **Questions that are the user's to answer** (thresholds, transfer-vs-survey policy, which version
   is live). Everything else, decide and say what you decided.

If the user asks you to "summarise", use **Question asked, Action taken, Fix made**, in detail.

### Step 6: Offer, do not perform, the fixes

For each fix give the artifact to ship (a new `_Vn`), the trade-off, the acceptance test and the
rollback. Offer to draft the new class, flow or script and a trade-off note from
`assets/templates/tradeoff-note.template.md`; its follow-up section uses
`assets/templates/change-rate-metric.template.md` to track how often real failed calls force a fix.
Let the user decide.

### Step 7: Turn failures into regression

Every real failed call becomes a row in the golden utterance file (`assets/golden-utterances.csv`),
seeded with ASR-style variants:

```bash
python3 -I "scripts/asr-variants.py" "123 Main Street" "Acme Mart #4521" --csv
```

## The check families

| Family | Looks for                                                                                                                                                                                      |
| ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ENT    | Exact match on spoken values, `LIMIT 1` first-hit-wins, no normalization, no scores or candidates, no narrowing by caller context, LLM-in-the-loop matching, several entities in one utterance |
| TTS    | Digits/ids interpolated without spacing, markup/URLs/codes in spoken text, missing voice-style rules, screen-style dates/currency                                                              |
| TURN   | Retry counters without a turn-start snapshot, `turn_count >= N` escalation, read-never-set variables, double transitions, speak-and-call in one step, dead-end subagents                       |
| DATA   | Notes overwritten by the last utterance only, 255-char field overflow, model-filled phone/id slots, no raw-ASR/candidate/score log, replay duplicates                                          |
| SAFE   | No hazard rule, no injection guard, claiming success without a system result, promising from memory, payment data over voice, disclosure before identification                                 |
| APEX   | Plain SOQL/DML for the bot user (no SYSTEM_MODE), plain `VoiceCall` reads, queries in loops, swallowed exceptions, hard-coded ids, missing `runAs(bot)` tests, stale `_Vn` bindings            |
| FLOW   | EqualTo on spoken inputs, no fault paths, screens/waits in agent flows, wrong run mode, inactive flow                                                                                          |
| PERM   | (org run: confirmed against the org) Bound class/flow with no grant, `VoiceCall` grants silently dropped on deploy, stale class grants, expired TraceFlag, duplicate linked variables          |
| LAT    | No progress message / filler, long prompts, too many tools in one subagent, no latency budget                                                                                                  |
| TEST   | No golden set, no ASR variants in tests, preview-only verification, failures not turned into regression                                                                                        |
| OPS    | No change-rate tracking, no trade-off note or acceptance criterion, in-place edits, moderation redaction                                                                                       |

Full text, severity, scope (`any` for every voice agent, `sf` for Agentforce) and kind (`auto`,
`review`, `live`) for every check: `references/checks-catalog.md`. Script flags and output files:
`references/org-audit.md`, `references/audit.md`, `references/asr-variants.md`. Design and how to
extend: `references/overview.md`.

## Anti-Patterns

- NEVER audit from memory. Listing "typical voice agent problems" or "reviewing" the agent script by
  eye without running `org-audit.py` / `audit.py` is the most common failure: it is fast, and it
  misses the cross-file defects (a variable that is read in 8 places and never assigned, a class the
  bot user has no grant on, a TraceFlag that expired). **This is Gate G3.**
- NEVER skip Step 1 by guessing the org or the agent. If the name is ambiguous the script lists the
  candidates; STOP AND ASK the user which one.
- NEVER present a `could not read` live fact as "clean", or a "candidate" finding as a confirmed
  bug.
- NEVER apply a fix. This skill reports and suggests; the user ships the change.

## Constraints

### Anti-Hallucination Rules

- The entry point for an org audit is `org-audit.py` — NOT `org_audit.py`, `voice-audit.py` or
  `run-audit.py`. Its flags are `--org`, `--agent`, `--list`, `--version`, `--latest`, `--out`,
  `--work`, `--no-live`.
- The agent object is `BotDefinition` and its versions are `BotVersion`. Drafts do not appear in
  `BotVersion`; they are `AiAuthoringBundle` metadata named `<DeveloperName>_<n>`.
- Check ids look like `ENT-01`, `APEX-02`, `PERM-06`. Cite only ids that appear in
  `references/checks-catalog.md`.

### Sequencing Rules

- Run the audit (Step 2) before triage (Step 3). Triage before writing up (Step 5).
- Re-run the audit after any fix is shipped to confirm the finding is gone; never mark a finding
  fixed from the diff alone.

### Confirmation Gates

- Never edit the audited agent, Apex or Flow. A fix ships as a new `_Vn` class, a new flow version
  or an agent draft, never an in-place edit.
- Agent Script changes go through the Builder UI draft loop. Never patch planner, topic or action
  bindings through the Tooling API: API writes do not reach the compiled agent script. Never
  activate a version unasked.
- On any new `_Vn` or binding, verify the classAccess grant and an active TraceFlag without being
  asked (see `references/live-verification.md`).
- Read-only checks (SOQL, retrieve, md5, log reads) need no permission. **Ask before deleting** test
  Cases, VoiceCalls or Contacts.
- Never paste or store credentials; authenticate with `sf org login web`.

## Troubleshooting

| Error                                     | Cause                                                              | Resolution                                                                   |
| ----------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------- |
| `no authenticated org matches '<x>'`      | The org is not in `sf org list`                                    | Run `sf org login web --alias NAME`; sign in in the browser                  |
| `'<x>' matches N agents`                  | Name is a partial match of several agents                          | Re-run with the exact API name or the 18-char Id from the printed list       |
| Exit 4, "has no AiAuthoringBundle"        | An older topic-based bot, not an Agent Script agent                | Export the agent's instructions to a file and run `audit.py --prompt FILE`   |
| `Salesforce CLI (sf) not found`           | `sf` not on PATH                                                   | Install the Salesforce CLI, or use files-only mode with `audit.py`           |
| A `could not read` row in Live org facts  | A read-only query failed (permissions or API)                      | Say so in the write-up; no finding is raised from a failed query             |
| Retrieve returns no `.agent` file         | Version number has no bundle                                       | Use `--version N` with a number from the printed list, or `--latest`         |
| HIGH `APEX-09` / `FLOW-08`, "not audited" | Retrieve returned no source for a bound class or flow             | Read the retrieve message the script printed, fix access or the name, re-run |

## Guidelines

- Lead with what will break a real call, not with the longest list.
- Say which version of the agent you audited and when the live facts were read.
- Every real failed call that no check caught is a new check. See `references/overview.md` for how
  to add one.
