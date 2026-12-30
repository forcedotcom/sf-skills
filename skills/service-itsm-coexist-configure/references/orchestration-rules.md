# Orchestration rules — full detail

Reference for the Rules section in SKILL.md. The six rule headings there are
load-bearing summaries; the full bodies are below.

## Rule 1: Tick each card step as soon as it is done

See the [Card ticks](../SKILL.md#card-ticks) section of SKILL.md for the tick
API calls. Don't batch the ticks at the end of a run — a step that moves the
card from `3/6` to `4/6` is ticked before the next step starts. The
`manageServiceNowConnection` step is system-computed and uses a recalculate
call instead of a PUT, see the same section.

## Rule 2: One approval up front, then run seamlessly

At the very start of the run — right after inputs are collected in Step 0 —
show the runner the full list of org-wide / hard-to-undo actions the skill
will take, and ask **one** question: proceed with all of them, or stop. If
they approve, do not ask again for any of those actions — just execute.

The actions covered by the upfront approval:

- Feature enables (`service-cloud-itsm-setup`,
  `service-cloud-itsm-coexist`,
  `service-cloud-it-service-employee-agent`,
  `service-cloud-itsm-notification`).
- ServiceNow OAuth app create or patch in ServiceNow's `oauth_entity`
  (sub-case 1 or 2 in Step 5a).
- AuthProvider + ExternalCredential + NamedCredential + PermissionSet deploy.
- Agentforce Employee Portal create, publish, activate, member grant.
- BYOC connection create (`POST /connect/external-services/connections`).
- `deploy-coexist-flows` (the Coexist flow suite).
- Agent create + publish + activate (ServiceNow IT Assistance).
- Salesforce catalog items (`bulk-template-deployment`).
- Notification channel flips (Slack / Teams org prefs).
- Data Cloud ServiceNow connection + the two data kits.

The only mid-run `AskUserQuestion` that is still allowed is a true **branch
choice** the runner alone can make. Examples of real branch choices:

- "The existing shared SNow OAuth app points at a different org — reset the
  shared app's secret for this org, create a second app, or stop?"
- "Enable Salesforce catalog items?"
- "Slack, Teams, or both?" (Step 13 channel selection)
- "Add more users (UEL / employees) to the principal permission set?"
  (Step 15)

Never ask "shall I continue", "proceed with the next step", or any
confirmation of an action already covered by the upfront approval.

**When you must ask a branch choice, ask about the action, not the step
number.** "Reset the shared ServiceNow OAuth app's secret for this org?" —
not "I'm at Step 5a sub-case 3. Shall I…". The runner is answering a
business decision, not navigating a document.

## Rule 3: No mid-run status reports

Don't print "status so far" tables, per-step summaries, or "what's coming
next" previews between actions. The final report at the end of the run is
the only summary. Transient one-line progress updates are fine (and required
for long-running work — see Rule 6), but never a multi-section report that
invites the runner to decide something they've already decided.

## Rule 4: Never write secrets to the repo or the chat

Keep the ServiceNow admin password and the OAuth client secret in `umask 077`
files under `/tmp`, source them in the subshell that makes the API call, and
delete the AuthProvider metadata file after it's deployed (it contains the
secret). Never print a secret value in the chat transcript; never commit one
to the repo.

## Rule 5: Never invent names

Use the defaults listed in SKILL.md's
[Inputs to collect](../SKILL.md#inputs-to-collect) section unless the runner
gives others. Read real values (org ID, My Domain, site URL) from the org
rather than guessing them.

## Rule 6: Keep long-running work visible without being noisy

Any poll loop that can last more than ~2 minutes (kit deploys, portal
publish, flow deploy, agent activation, long BackgroundOperations) must
surface updates — but one short line per real state change, and a heartbeat
only if nothing has moved for a while.

Rules:

- **At kickoff**, one line: what was started, job id / deploy id, polling
  cadence.
- **One line on every state change**: `Scheduled` → `Running` → each child
  job (`PRE_VALIDATE` → `DEPLOY_V2` → `DEPLOY_V2_POLLING`) → terminal.
  Mention elapsed time and any error text if it appears.
- **If nothing has moved for 10 minutes**, send a one-line heartbeat ("still
  `<state>` after `<n>` min"). No 5-minute drumbeat, no multi-paragraph
  recap, no "what's already usable" asides — the runner can see the agent
  works whenever they want.
- **On the terminal state**, one line: outcome, total elapsed, what moved.
  Then move straight to the next action without pausing or asking.
- These are progress lines, never `AskUserQuestion` calls.
