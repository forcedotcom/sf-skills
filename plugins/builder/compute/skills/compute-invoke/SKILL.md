---
name: compute-invoke
description: "Generates and runs an Apex anonymous script that invokes a deployed compute app via its generated elasticcompute.<AppName> class. TRIGGER when: a developer says they want to invoke, test, or call the app from Apex — phrases like \"invoke the app\", \"test it from Apex\", \"write an Apex class to call it\", \"run it against my org\", \"let's test the endpoint\". DO NOT TRIGGER when: deploying (compute-deploy), checking status/logs (compute-observe), scaling (compute-scale), scaffolding a new app (compute-develop), or tearing down an app (compute-teardown)."
allowed-tools: Bash
metadata:
  version: "0.1.0"
  internal: true
  relatedSkills:
    - "compute-setup"
    - "compute-deploy"
    - "compute-observe"
  cliTools:
    - tool: ["sf"]
      semver: ">=2.0.0"
---

**Plugin required.** This skill runs commands that ship with its plugin, and a standalone `npx skills add` install doesn't include them. If one of those commands isn't found, or `CLAUDE_PLUGIN_ROOT` is empty, tell the user this skill needs its plugin installed. Don't improvise a replacement for the command. Where a step says what to do when its command fails, do that.

# compute-invoke

Generates a ready-to-run anonymous Apex snippet for the deployed compute app and executes it against a target org. All logic for parsing the OpenAPI spec and emitting the correct `elasticcompute.<AppName>` invocation shape is in `generate_apex.py`.

## Preconditions

Only proceed when both conditions are true:
1. App Status is `ACTIVE` (check with `observe.py --mode display --name <name> --target-org <org> --json`)
2. `externalServiceRegistered` is `true` in the display output

If either condition is not met, tell the developer: "The app deployed, but the External Service registration is still pending — once `externalServiceRegistered` shows true, I can generate the Apex invocation."

## Step 0 — Resolve the org and run the preflight

Resolve the target org first. If the developer didn't name one, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve_org.py" --json` and use `result.default_org` if set, otherwise ask, offering `result.orgs`. Then run the preflight check:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_setup.py" \
  --session-id "${CLAUDE_SESSION_ID}" \
  --target-org <resolved-org> \
  --json
```

If `beta_disclaimer` is set, show it to the developer verbatim, as written, before anything else; it is null once it has been shown in this session.

If `ok` is false, surface `result.error` verbatim and stop.

## Step 1 — Resolve app name and source directory

1. If the developer named the app, use that name exactly.
2. If no name was given, check for a `.computeApp-meta.xml` in the current directory or ask.
3. Locate the project source directory (contains `api-spec.yaml`). Default: current working directory.

## Step 2 — List operations (if more than one)

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/generate_apex.py" \
  --source-dir <source-dir> \
  --list \
  --json
```

Parse `result.operations`. If more than one operation is listed, present them to the developer and ask which to invoke. If there is only one, proceed automatically.

## Step 3 — Generate the Apex snippet

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/generate_apex.py" \
  --source-dir <source-dir> \
  --operation <selected-operationId> \
  --json
```

Parse the result:
- `ok: true` — `result.apex_code` contains the generated snippet, written to `result.output_path`.
- `ok: false` — relay `result.error` verbatim and stop.

Show the developer the full generated Apex code before running anything. Explain what it does in one sentence.

## Step 4 — Confirm before running

This executes code against a live org. Require an explicit go-ahead:

```
I'm about to run this Apex against <target-org>:

<apex_code>

Proceed?
```

Do not run until the developer confirms.

## Step 5 — Run the Apex

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/run_apex.py" \
  --file <output_path> \
  --target-org <target-org> \
  --json
```

Don't run `sf apex run` yourself. Parse the result:
- `ok: true` — `result.logs` holds the `USER_DEBUG`, `EXCEPTION_THROWN` and `FATAL_ERROR` lines of the debug log (capped; `result.logs_truncated` says if it was cut). Surface it. Don't fetch the full log.
- `ok: false` — relay `result.error` verbatim (compile errors include the line and column; it's already developer-facing diagnostic text, do not paraphrase). Surface `result.logs` too if present.

## Step 6 — Tail the runtime log

Immediately after the Apex call, stream the runtime log so the developer sees the app's response in real time. Always run this — never skip it or leave the developer to run it manually:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tail_logs.py" \
  --name <app-name> \
  --target-org <target-org> \
  --duration 30 \
  --json
```

Parse the result:
- `ok: true` — `result.lines` contains the captured log output. Show it and narrate that this is the app reacting to the request just sent.
- `ok: false` — relay `result.error` verbatim.

Do not leave the developer to correlate two disconnected commands. The log tail and the Apex invocation are one step.

## Guardrails

- **Run this skill's scripts; don't compose shell commands.** Each step that has a script (`${CLAUDE_PLUGIN_ROOT}/scripts/*.py`) is done by running it with the documented flags. Don't run `sf` directly for something a script covers, and don't chain commands with `&&`, `;`, pipes or `$(...)` — one simple command per call. Never print, fetch or echo an access token or secret value into the session.
- **Never run Apex without explicit confirmation** — always show the generated code and get a go-ahead first.
- **Never guess generated Apex type/method names.** `generate_apex.py` derives them from `api-spec.yaml`. If the developer reports a compile error about a mismatched type name, tell them to verify the actual generated class in Setup → Integrations → External Services → [AppName] → View Classes.
- **Never surface the word "Heroku"** in user-facing prose.
- **Only offer this skill when the app is ACTIVE and externalServiceRegistered is true** — otherwise the generated Apex will fail because the External Service has not been published yet.
- **PermissionSet required**: the platform generates a PermissionSet named after the app on first deploy. If the Apex call fails with a `CalloutException` about inaccessible credentials, re-run `post_deploy.py --name <AppName> --target-org <org> --json`, which assigns it (see compute-deploy step 7a). Don't run `sf org assign permset` yourself.
