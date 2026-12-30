---
name: compute-deploy
description: "Deploys a compute app to a target org — resolves the org and app directory, runs pre-flight validation, deploys via sf project deploy start, polls until terminal state, and offers to invoke the app via an Apex class once active. TRIGGER when: a developer asks to deploy, ship, promote, or push a compute app to an org. DO NOT TRIGGER for scaffolding new apps (compute-develop), read-only status/log checks with no deploy intent (compute-observe), pulling an app's source from an org (compute-retrieve), tearing down or deleting apps (compute-teardown), invoking or testing an endpoint from Apex (compute-invoke), or scaling dynos (compute-scale)."
allowed-tools: Bash Read
metadata:
  version: "0.9.0"
  internal: true
  relatedSkills:
    - "compute-setup"
    - "compute-develop"
    - "compute-observe"
    - "compute-retrieve"
  cliTools:
    - tool: ["sf"]
      semver: ">=2.0.0"
---

**Plugin required.** This skill runs commands that ship with its plugin, and a standalone `npx skills add` install doesn't include them. If one of those commands isn't found, or `CLAUDE_PLUGIN_ROOT` is empty, tell the user this skill needs its plugin installed. Don't improvise a replacement for the command. Where a step says what to do when its command fails, do that.

# compute-deploy

Deploys one or more compute apps from local source into a target org, then polls the resulting build/deploy through to a terminal state and reports the outcome. Owns the whole push-to-org lifecycle: preflight validation, the confirm-before-mutate gate, the deploy call, and the fire-and-poll loop that follows it.

## Step 0 — Resolve org and verify tooling

Every deploy needs an explicit, known target org. Resolve it first — the preflight check requires it.

1. Find the CLI default and the authenticated orgs:

   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve_org.py" --json
   ```

   If `result.default_org` is set, that's the candidate.
2. If no default, don't guess — ask the developer which org to deploy to. Offer `result.orgs` rather than expecting them to recall an alias unprompted.
3. **State the resolved org explicitly before doing anything else** — e.g. "Deploying to `mysandbox` (your default org)." Never deploy silently against an implicit org.

Then run the preflight check with the resolved org:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_setup.py" \
  --session-id "${CLAUDE_SESSION_ID}" \
  --target-org <resolved-org> \
  --json
```

If `beta_disclaimer` is set, show it to the developer verbatim, as written, before anything else; it is null once it has been shown in this session.

Parse the result. If `ok` is false, surface `result.error` verbatim and stop — do not continue until the developer resolves the setup issue. If `plugin_version_ok` is false, warn about the stale plugin version before continuing. (See [compute-setup](../compute-setup/SKILL.md).)

## Step 2 — Resolve the app directory and run pre-flight validation

Infer or ask for the compute app directory (default: current directory). Then run pre-flight validation:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/deploy.py" \
  --source-dir <resolved-dir> \
  --target-org <resolved-org> \
  --json
```

Parse the result:
- `ok: true, warning: null` → proceed to step 3. The script confirms `<name>.computeApp-meta.xml` is present (app name is in `result.name`), `Procfile` and `api-spec.yaml` are present, and the org is authenticated.
- `ok: false, missing: [...]` → stop and surface the missing file(s) using the CLI's own wording (e.g. "`OcrService` has no Procfile. A compute app needs a Procfile to define how it starts.").
- `ok: false` (no `missing`) → stop and surface `result.error` verbatim. Common cases: directory not found, no `*.computeApp-meta.xml`, org not authenticated (includes the `sf org login` remedy), app currently deploying (wait), or app in FAILED/unknown state (run compute-teardown first).

If deploying more than one service, repeat step 2 for each independently.

## Step 3 — Verify build and tests

Before packaging anything, confirm each service still builds and its test suite passes:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/build_and_test.py" \
  --source-dir <result.source_dir> \
  [--skip-tests] \
  --json
```

Parse the result:
- `ok: true` → proceed to step 4. Note `result.skipped_tests` in the step 4 confirmation if tests were skipped.
- `ok: false` → stop and surface `result.error`. Build failures show in `result.build_output`, test failures in `result.test_output`.

**Pass `--skip-tests` only if the developer explicitly says to** (e.g. "skip the tests, deploy anyway"). Never skip silently.

## Step 4 — Confirm before mutating

List exactly what is about to happen:
- Service name(s) and source directory (from step 2, `result.name` and `result.source_dir`)
- Target org (from step 1 — repeat it here even though it was already logged)
- Whether the build/test check from step 3 passed or was skipped

Require an explicit affirmative before proceeding.

**Production deploys require the developer to name the target org in their confirmation** (e.g. "yes, deploy to myprodorg"), not a bare "yes."

## Step 5 — Deploy

Run the same command from step 2 with `--execute`, once per approved service. Don't run `sf project deploy start` yourself. It checks that the Compute build of the deploy-retrieve plugin is installed, then, from the Salesforce DX project root:

1. Deploys the app's ExternalClientApplication first, if the project has one (the ECA must exist in the org before the app deploys, and all four of its components are deployed together so Apex callouts don't fail with "External Client App not found"). If that deploy fails it stops before touching the app.
2. Deploys the app with `sf project deploy start -d <source-dir>`. It never passes `--dry-run`, which silently skips the ComputeApp type and reports success without checking anything.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/deploy.py" \
  --source-dir <result.source_dir> \
  --target-org <resolved-org> \
  --execute \
  --json
```

Parse the result:
- `ok: true` → `result.deployed` (and `result.eca_deployed`) are true. Continue to step 6.
- `ok: false` → surface `result.error` verbatim and stop. If the Compute build of the plugin is missing, `result.error` carries the install command; give it to the developer, and don't install it on their behalf. Say which part failed from `result.eca_deployed` / `result.deployed`.

## Step 6 — What the upload means

For a larger source tree the call can take real wall-clock time before it returns at all — that is expected, not a hang. It returning means the upload succeeded, **not** that the app built or is live; the platform builds and creates the app afterwards and can still fail at that point (including while creating the app, before any build runs), so always continue to step 7.

## Step 7 — Poll until terminal state

After the upload completes, poll until App Status is terminal:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/observe.py" \
  --mode poll \
  --name <result.name> \
  --target-org <resolved-org> \
  --poll-interval 10 \
  --poll-timeout 600 \
  --json
```

Parse the result:
- `ok: true, app_status: "ACTIVE"` → deploy succeeded. Surface any accumulated `log_lines` as the build log.
- `ok: false` → deploy failed. Surface `result.error` and `result.log_lines` to help the developer diagnose. If `result.log_lines` is empty and `result.log_error` is set, say why there is no build log (typically the app failed before a build existed) instead of presenting an empty log. If `result.timed_out` is true, say the app didn't reach a terminal state within the timeout and suggest checking with [compute-observe](../compute-observe/SKILL.md).

Full mechanics — the two-status-surfaces distinction, live build-log interpretation, failure root-cause extraction, and multi-service orchestration — are in [references/polling-and-build-output.md](references/polling-and-build-output.md).

## Step 8 — Post-deploy confirmation

Report the terminal state to the developer. For a successful deploy: confirm the app is ACTIVE and note the External Service registration status from the poll result. For a failed deploy: summarize the root cause from `result.error` and suggest next steps.

## Step 8a — Run the post-deploy checklist

Two things must happen before any Apex caller can invoke the app. Run them now:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/post_deploy.py" \
  --name <result.name> \
  --target-org <resolved-org> \
  --json
```

Parse the result:
- `ok: true` — checklist complete. Report to the developer:
  - Whether the PermissionSet was assigned now or was already assigned (`result.permset_already_assigned`)
  - Whether the ECA App Policies grant was created now or already existed (`result.eca_policy_already_granted`)
- `ok: false` — surface `result.error` verbatim and stop. The developer must resolve the issue before Apex callers can invoke the app.

**Without the PermissionSet assignment**, Apex callers get `Invalid type: elasticcompute.<App>` at compile time.
**Without the ECA App Policies grant**, Apex invocations fail silently or with a confusing auth error at runtime.

## Step 9 — Offer Apex invocation (optional)

Once App Status is `ACTIVE` and the External Service is registered, **offer** (don't generate unprompted) a simple Apex class that invokes the deployed app. Confirm before running it with `run_apex.py`, then watch the app react with `tail_logs.py`. Never guess Apex type/method names.

Full preconditions, the confirmed reference Apex shape, and the run/watch sequence: [references/apex-invocation.md](references/apex-invocation.md).

## Guardrails

- **Run this skill's scripts; don't compose shell commands.** Each step that has a script (`${CLAUDE_PLUGIN_ROOT}/scripts/*.py`) is done by running it with the documented flags. Don't run `sf` directly for something a script covers, and don't chain commands with `&&`, `;`, pipes or `$(...)` — one simple command per call. Never print, fetch or echo an access token or secret value into the session.
- **Always resolve and log the target org before deploying** — never deploy against an unstated implicit default.
- **Never deploy to an unauthenticated org** — deploy.py enforces this; if it fails, tell the developer to authenticate first. This skill does not run `sf org login` on their behalf.
- **Never deploy a directory that failed pre-flight** — deploy.py confirms the meta.xml, Procfile, api-spec.yaml, and org auth. Don't bypass it.
- **Confirm-before-mutate is non-negotiable** — this command writes to an org on every invocation.
- **Build and tests must pass before deploying unless the developer explicitly says to skip** — see step 3.
- **Concurrent deploys are last-in-wins with no conflict detection** — if the app might be touched by another developer simultaneously, say so up front.
- **Never surface the word "Heroku"** in user-facing prose or error translations.
- **If the developer made code changes since the last security review, run it now — before deploying:**
  ```bash
  python3 "${CLAUDE_PLUGIN_ROOT}/scripts/security_review.py" --dir <service-dir> --json
  ```
  If `ok` is false, relay each `must_fix` finding verbatim and fix before deploying. NEVER deploy code that has not passed a security review. If compute-develop's review was skipped or code changed since it ran, run it here.

## Error handling

| CLI condition | User-facing response |
|---|---|
| No default org, developer hasn't named one | Ask which org; offer `result.orgs` from `resolve_org.py`. |
| Target directory has no `*.computeApp-meta.xml` | deploy.py surfaces this — relay `result.error` verbatim. |
| `Procfile` and/or `api-spec.yaml` missing | deploy.py surfaces this with `result.missing` — use the CLI's own wording. |
| Org not authenticated / expired | deploy.py surfaces this — relay `result.error` (includes the `sf org login` remedy). |
| Missing `DeployCompute`/`ManageCompute` permission | Surface the CLI error verbatim — this is an access decision only an admin can make. |
| Build or test fails pre-deploy, no override given | Stop; report the failure; ask to fix or explicitly override. |
| Spec-publish HTTP 400 on a first deploy | Run `observe.py --mode list --target-org <org> --json` to check for a name collision before retrying. See [references/troubleshooting.md](references/troubleshooting.md). |

Build/deploy-status failures (step 7) and Apex-invocation failures (step 9) have their own error tables in [references/polling-and-build-output.md](references/polling-and-build-output.md) and [references/apex-invocation.md](references/apex-invocation.md).

## CLI reference

`resolve_org.py` reads the CLI default and the org list for you. `deploy.py --execute` runs `sf project deploy start` for you with these flags:

| Flag | Required | Notes |
|---|---|---|
| `-d, --source-dir` | yes | Path to the compute app directory (`result.source_dir`). The directory must contain `*.computeApp-meta.xml`, `Procfile`, and `api-spec.yaml`; `deploy.py` validates this. Do NOT use `--metadata ComputeApp:<name>` — it causes TypeInferenceError when a `.computeApp-meta.xml` exists in the DX project. |
| `-o, --target-org` | yes | Org to deploy to — resolved in step 1, validated in step 2 via deploy.py. |

Requires the Compute variant of the deploy-retrieve plugin (`@salesforce/plugin-deploy-retrieve@compute`).

## References

| File | When to read |
|---|---|
| [references/polling-and-build-output.md](references/polling-and-build-output.md) | Step 6 — poll loop, live build-log, the two-status-surfaces distinction, failure root-cause, multi-service orchestration |
| [references/apex-invocation.md](references/apex-invocation.md) | Step 8 — Apex preconditions, confirmed reference shape, run/watch sequence |
| [references/troubleshooting.md](references/troubleshooting.md) | Deploy failure diagnosis — stage table, debug commands, escalation checklist |
| [references/teardown.md](references/teardown.md) | App teardown — Setup UI sequence, avoiding name-retry loops |
