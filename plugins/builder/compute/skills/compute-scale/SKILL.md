---
name: compute-scale
description: "Translates a compute app performance or capacity symptom into a concrete scale change — looks up current formation, interprets the symptom with available log evidence, proposes a TYPE[=COUNT][:SIZE] change, confirms, then executes. TRIGGER when: a developer describes a performance or capacity symptom (too slow, timing out, volume increased). DO NOT TRIGGER when deploying (compute-deploy), scaffolding (compute-develop), observing status/logs with no scale intent (compute-observe), tearing down an app (compute-teardown), invoking from Apex (compute-invoke), or retrieving source from an org (compute-retrieve)."
allowed-tools: Bash
metadata:
  version: "0.3.0"
  internal: true
  relatedSkills:
    - "compute-setup"
    - "compute-observe"
    - "compute-deploy"
  cliTools:
    - tool: ["sf"]
      semver: ">=2.0.0"
---

**Plugin required.** This skill runs commands that ship with its plugin, and a standalone `npx skills add` install doesn't include them. If one of those commands isn't found, or `CLAUDE_PLUGIN_ROOT` is empty, tell the user this skill needs its plugin installed. Don't improvise a replacement for the command. Where a step says what to do when its command fails, do that.

# compute-scale

Translates a developer's stated performance or capacity symptom — plus real formation and log evidence when available — into a concrete `TYPE[=COUNT][:SIZE]` change, validates it, confirms with the developer, then executes it.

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

## Step 1 — Look up current formation and evidence

Before proposing anything, fetch the app's current process types and sizing:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/observe.py" \
  --mode display \
  --name <ServiceName> \
  --target-org <resolved-org> \
  --json
```

Parse `result.currentBuild` and the formation from the display output. Never construct a scale call for a process type that hasn't been confirmed to exist.

If the symptom is vague ("it's slow", "it keeps crashing") rather than a specific quantified complaint, pull recent logs before guessing at a cause:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/observe.py" \
  --mode logs \
  --name <ServiceName> \
  --target-org <resolved-org> \
  --json
```

Two log signals directly drive the family/size recommendation (observe.py applies translation before returning — work from `result.log_lines` and `result.metrics`):

- **Memory pressure:** any "ran out of memory" lines (R14/R15), or `result.metrics` entries for `memory_rss`/`memory_total` that are climbing toward the current dyno's RAM. Direct evidence of a memory-bound workload.
- **CPU pressure:** response times stay slow even when traffic/concurrency is low — the "slow even when idle" pattern. This is the litmus test for CPU-bound vs. concurrency-bound.

Skip evidence gathering for symptoms that are already unambiguous and quantified (e.g. "volume tripled" is a clear horizontal case).

## Step 2 — Classify the symptom

Map the developer's stated complaint to one of four symptom identifiers. This is the only interpretation step — pick the one that best fits what was described:

| Symptom identifier | When to use |
|---|---|
| `memory-pressure` | R14/R15 errors, "out of memory", `memory_rss`/`memory_total` metrics climbing |
| `cpu-pressure` | Slow even when idle, not correlated with concurrency or traffic volume |
| `volume-increase` | Developer gives a traffic multiplier ("volume tripled", "expecting 5x load") |
| `generic-slow` | Vague complaint with no clear pressure signal from logs or metrics |

If the symptom is ambiguous between vertical (per-request) and horizontal (concurrency/volume), ask: "Is this about how long a single request takes, or about handling more requests at once?" before proceeding.

**Singleton process types** (scheduler/clock): flag that count > 1 causes duplicate work before calling `scale.py --recommend`. Use `volume-increase` only for process types meant to run in parallel.

**Backing-service bottleneck**: if logs show the bottleneck is a downstream DB or API, tell the developer that adding dynos won't help and explain why. Do not call `scale.py --recommend`.

**One of the four dyno families is named "Compute"** — always qualify it as "the Compute dyno family" in user-facing text to distinguish it from "your compute app."

## Step 3 — Get the recommendation from scale.py

Pass the classified symptom and the metrics from step 1 into `scale.py --recommend`:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scale.py" \
  --name <ServiceName> \
  --target-org <resolved-org> \
  --type <process-type> \
  --recommend <symptom-identifier> \
  [--load-multiplier <multiplier>] \
  [--metrics-json '<result.metrics as JSON>'] \
  --json
```

Parse the result:
- `ok: true` → `result.proposed_command` is the recommendation, `result.reason` is the explanation, `result.current` has the current state. Proceed to step 4.
- `ok: false` → surface `result.error` verbatim and stop. Common cases: symptom requires `--load-multiplier`, current size is already at the top of its family.

## Step 4 — Validate the recommendation

Pass `result.proposed_command` from step 3 back through `scale.py` in validate mode to confirm the size is known and the process type exists:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scale.py" \
  --name <ServiceName> \
  --target-org <resolved-org> \
  --type <process-type> \
  [--size <dyno-size>] \
  [--count <count>] \
  --json
```

Parse the result:
- `ok: true` → `result.proposed_command` is the validated `TYPE[=COUNT][:SIZE]` token, and `result.current` has the current state.
- `ok: false` → surface `result.error` verbatim. Common cases: unknown size (with the valid-sizes list), count > 255, process type not found on this app.

## Step 5 — Confirm before mutating

Show the developer: the proposed change (`result.proposed_command`), the current state (`result.current`), the reason from step 3 (`result.reason`), and the resulting capacity delta. Require explicit confirmation before calling `scale`.

If scaling more than one process type, show all proposed changes together and require a single confirmation covering all of them.

## Step 6 — Execute

For each confirmed scale target, run the step 4 command again with `--execute` added. It validates again, checks the org, and runs `sf compute scale` itself:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/scale.py" \
  --name <ServiceName> \
  --target-org <resolved-org> \
  --type <process-type> \
  [--size <dyno-size>] \
  [--count <count>] \
  --execute \
  --json
```

`result.scaled` is true when the change was applied. On `ok: false`, relay `result.error` verbatim. Never run `sf compute scale` yourself, and don't run the `result.scale_cmd` string, which is display-only.

This is synchronous — no polling needed. If scaling multiple process types, execute each call independently and report per-target pass/fail. A failure on one target does not roll back a target that already succeeded.

## Guardrails

- **Run this skill's scripts; don't compose shell commands.** Each step that has a script (`${CLAUDE_PLUGIN_ROOT}/scripts/*.py`) is done by running it with the documented flags. Don't run `sf` directly for something a script covers, and don't chain commands with `&&`, `;`, pipes or `$(...)` — one simple command per call. Never print, fetch or echo an access token or secret value into the session.
- **Confirm-before-mutate is non-negotiable** — identical posture to [compute-deploy](../compute-deploy/SKILL.md).
- **Never scale a process type that scale.py didn't confirm exists** — formation lookup is not optional.
- **Never recommend count > 1 for a singleton process type** (scheduler/clock-style).
- **Never recommend horizontal scaling for a backing-service bottleneck or single long-running request** — say it won't help and explain why.
- **When scaling multiple process types, execute and report each independently** — don't treat one failure as a reason to skip or undo another.
- **Never say bare "Compute" when referring to the Compute dyno family** — always qualify it.
- **Surface the CLI's valid-sizes list verbatim on an unknown-size error** — scale.py returns this; don't substitute your own list.
- **Never surface the word "Heroku"** in user-facing prose. Fir dyno size identifiers (`dyno-2c-8gb` etc.) are CLI inputs and used as-is.

## Error handling

| Condition | User-facing response |
|---|---|
| Process type not found on app | scale.py surfaces the list of actual process types — relay it. |
| Unknown size | scale.py surfaces the valid-sizes list — relay it verbatim. CLI's own error is authoritative. |
| Count > 255 | scale.py catches this — relay `result.error` (includes the 255 cap). |
| Insufficient permission to scale | Surface the CLI error verbatim — admin decision. |
| Size/family not available in app's region | Surface the CLI error verbatim — don't re-recommend without confirming availability. |
| Org-level instance limit reached | Surface the CLI error verbatim — don't retry with a lower count without telling the developer why. |

## CLI reference

`scale.py --execute` runs `sf compute scale` with `--process-type`, `--quantity`, `--size`, `--name` and `--target-org` for you.

Sizes are the literal `dyno-<vCPUs>c-<RAM>gb` identifiers from the `DYNO_SIZES` table in `scale.py`. Cedar-era tier names (`eco`, `standard-1x`, etc.) are not valid. Always let the CLI's own error be the authoritative valid-sizes list — the table may narrow as the family set is finalized.
