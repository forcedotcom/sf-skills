---
name: compute-observe
description: "Reports the current state of a compute app — deploy status, build output, app detail, config vars, or runtime logs. Read-only. TRIGGER when: a developer asks about a compute app's deploy status, build result, app details, config, or runtime logs — including 'why isn't this responding?' or 'is it healthy?' questions. DO NOT TRIGGER when deploying (compute-deploy), scaling (compute-scale), scaffolding (compute-develop), tearing down an app (compute-teardown), invoking or testing an endpoint from Apex (compute-invoke), or retrieving source from an org (compute-retrieve) is the actual intent."
allowed-tools: Bash
metadata:
  version: "0.5.0"
  internal: true
  relatedSkills:
    - "compute-setup"
    - "compute-deploy"
    - "compute-scale"
  cliTools:
    - tool: ["sf"]
      semver: ">=2.0.0"
---

**Plugin required.** This skill runs commands that ship with its plugin, and a standalone `npx skills add` install doesn't include them. If one of those commands isn't found, or `CLAUDE_PLUGIN_ROOT` is empty, tell the user this skill needs its plugin installed. Don't improvise a replacement for the command. Where a step says what to do when its command fails, do that.

# compute-observe

Reports the current state of one or more compute apps by choosing the right read-only CLI surface for what is actually being asked. Read-only throughout; safe to call proactively, including from within [compute-deploy](../compute-deploy/SKILL.md)'s post-deploy check.

## Step 0 — Resolve org and verify tooling

Resolve the target org first. Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve_org.py" --json`; use `result.default_org` if set, otherwise ask the developer, offering `result.orgs`. Then run the preflight check:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_setup.py" \
  --session-id "${CLAUDE_SESSION_ID}" \
  --target-org <resolved-org> \
  --json
```

If `beta_disclaimer` is set, show it to the developer verbatim, as written, before anything else; it is null once it has been shown in this session.

If `ok` is false, surface `result.error` verbatim and stop. If `plugin_version_ok` is false, warn about the stale plugin version before continuing. (See [compute-setup](../compute-setup/SKILL.md).)

## Step 1 — Choose the right surface

Five read-only CLI surfaces exist. Pick the one that answers the question:

| Surface | Use when |
|---|---|
| `list` | The question is about the org's whole compute-app population, not one named app |
| `build-output` | The question is specifically about the last build's log output |
| `display` | The question is about current status, formation, region, or External Service registration |
| `config` | The question is specifically about config vars (only after at least one successful deploy) |
| `logs` | The question is about runtime behavior, or a deploy surfaces a FAILED app and logs are needed to diagnose |

Don't reach for logs or config by default — they're the heaviest calls. Use `display` first; only pull config when the question is specifically about config vars, and only pull logs when the question is specifically about runtime behavior.

## Step 2 — Run the appropriate observe command

### org-wide inventory (`list`)

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/observe.py" \
  --mode list \
  --target-org <resolved-org> \
  --json
```

Parse `result.apps`. Report name, status, and statusReason per app in a consolidated table.

### build output (`build-output`)

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/observe.py" \
  --mode build-output \
  --name <ServiceName> \
  --target-org <resolved-org> \
  --json
```

Parse `result.log_lines`. Summarize the build outcome — don't paste the raw log unless the developer asks. Empty `log_lines` with `ok: true` and `log_unavailable` set means the build log stream was not yet available from the platform — try again in a few seconds. Empty `log_lines` with `log_unavailable: null` means the build ran but produced no output. If `ok` is false, report `result.error` (e.g. the app failed during creation, so no build ever ran).

### app detail (`display`)

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/observe.py" \
  --mode display \
  --name <ServiceName> \
  --target-org <resolved-org> \
  --json
```

Parse `result.status`, `result.statusReason`, `result.currentBuild`, and `result.externalServiceRegistered`. Report a one-line health statement: e.g. "CreditScore is Active, last deployed 2 minutes ago."

### config vars (`config`)

Config reads go through `config.py`, not `observe.py`. `list` returns the name of every var (never values); `get` needs at least one KEY and returns its value:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/config.py" list --name <ServiceName> --target-org <alias> --json
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/config.py" get <KEY> [<KEY>...] --name <ServiceName> --target-org <alias> --json
```

Parse `result.keys` for `list` and `result.values` for `get`. Values of keys that look like credentials (`KEY`, `SECRET`, `TOKEN`, `PASSWORD`, ...), and values that look like credentials, come back masked as `********`; that is deliberate, so a secret never enters the session. Report that the key is set and don't try to recover the value. If the developer wants to see it, they can run `sf compute get config <KEY> --name <app> --target-org <org>` themselves.

**Config commands only work after at least one successful deploy.** If `result.has_successful_deploy` from the `display` call is false, surface that to the developer and stop — don't run a config lookup that will fail.

### runtime logs (`logs`)

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/observe.py" \
  --mode logs \
  --name <ServiceName> \
  --target-org <resolved-org> \
  [--num <count>] \
  --json
```

Parse `result.log_lines` (translated) and `result.metrics` (resource samples extracted from `sample#...` lines).

**Fir apps**: `sf compute get runtime-log` fails with `FirNoLogHistoryError` on Fir-generation apps — log history is not stored. `observe.py` detects this automatically and falls back to `sf compute tail runtime-log`, collecting a bounded window of live output and returning it as `log_lines`.

**Credentials are scrubbed in-process.** `observe.py` and `tail_logs.py` redact bearer tokens, session ids, JWTs, URL userinfo, API-key prefixes and the value of credential-named `key=value` pairs from every log line before it is printed or returned, and `********` marks where a value was removed. Never go around them by running `sf compute get runtime-log` or `sf compute tail runtime-log` yourself, and if a log line still looks like it exposes a secret, don't repeat it; tell the developer to rotate that credential.

**Translation is applied in-process by observe.py.** The script already converts Heroku-specific vocabulary before returning — do not re-translate what comes back. The translations applied:
- "dyno crashed" → "the process stopped unexpectedly"
- "formation" → "process configuration"
- `Error R14 (Memory quota exceeded)` → "the app ran out of memory and was restarted (consider scaling up)"
- `Error R15 (Memory quota vastly exceeded)` → "the app critically exceeded memory limits and was restarted (scale up required)"
- `sample#...` lines → extracted into `result.metrics`; summarize the values in plain language (e.g. "memory usage is holding around 220MB") rather than echoing raw key=value pairs

Report a summary: errors seen, notable patterns, whether metrics are climbing. If `result.ok` is false, report `result.error` rather than an empty log. Offer a live stream if the user wants to watch live: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tail_logs.py" --name <ServiceName> --target-org <resolved-org> --duration <seconds> --json` (it stops after the window).

**Never surface the word "Heroku"** — including in any untranslated log lines observe.py missed (fall back to neutral phrasing).

## Guardrails

- **Run this skill's scripts; don't compose shell commands.** Each step that has a script (`${CLAUDE_PLUGIN_ROOT}/scripts/*.py`) is done by running it with the documented flags. Don't run `sf` directly for something a script covers, and don't chain commands with `&&`, `;`, pipes or `$(...)` — one simple command per call. Never print, fetch or echo an access token or secret value into the session.
- **No confirm-gate** — every command this skill runs is read-only.
- **Don't pull logs or config by default** — they're the heaviest calls and rarely what the question actually needs.
- **`sf compute tail runtime-log` is a live stream, not a bounded call.** If the developer explicitly asks to watch live output, define a stop condition before starting (e.g. a fixed window, then summarize). Never block indefinitely. The Fir fallback in observe.py handles this automatically with a 15-second window — no action needed from the skill.
- **Config requires a prior successful deploy.** Check `display` first if there's any doubt.

## Output shape

Report summaries, not raw CLI dumps:
- Status check: one-line health statement per app, with detail available on follow-up.
- Multi-app status: consolidated table, not one block per app.
- Logs: summarized findings (errors, notable patterns) plus a pointer to `tail_logs.py` for live streaming.
- Build output: build succeeded/failed + key lines from the log, not the full raw stream.

## Error handling

| CLI condition | User-facing response |
|---|---|
| App never deployed | "`<ServiceName>` hasn't been deployed yet. Run a deploy first." |
| App not found in org | "No compute app named `<ServiceName>` was found in `<org>`." |
| No builds yet | "No builds found for `<ServiceName>` yet." |
| App not currently running (logs) | "No logs available — `<ServiceName>` isn't currently running." |
| Config requested before any successful deploy | "`<ServiceName>` hasn't been deployed successfully yet, so there's no config to show. Deploy it first." |

## CLI reference

`observe.py` runs these `sf compute` commands for you (don't run them yourself): `list`, `get build-log`, `display`, `get runtime-log` and `tail runtime-log`, each with `--target-org`, and all but `list` with `--name`.

`list` has no `-n/--name` flag — it isn't scoped to one app.
