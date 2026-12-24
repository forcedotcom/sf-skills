# Polling until terminal state, with live build output

Referenced from [../SKILL.md](../SKILL.md) - step 6, "Poll until terminal state." Covers the fire-and-poll pattern used after every `sf project deploy start --metadata ComputeApp:<name>` call, including how to surface the build log itself while polling.

There is no existing precedent elsewhere for this fire-and-poll pattern - it is authored here from scratch and is intended to be a reusable reference for other async `sf` plugins with the same shape.

After each deploy call, poll with `observe.py --mode poll` (see the SKILL), which calls `sf compute display --json` on an interval for you.

**Poll `display`, not `get build-log`.** `get build-log` is a one-shot fetch of the compile log as it exists right now (not a blocking stream) - it's the right call to fetch the compile log itself (e.g. once you need to show the customer why a build failed), but its `buildStatus` is not the app's overall status; only `display` carries that. `display --json` is the state check to poll; `get build-log` is a log-content fetch you reach for once, after you already know (from `display`) that there's something worth reading.

**Status casing.** The CLI reports title-case values (`Active`, `Failed`), while this doc and the types use upper case. Always compare case-insensitively; `observe.py --mode poll` normalizes to upper case, and a hand-rolled check that compares against `ACTIVE`/`FAILED` literally will never see a terminal state and poll until its timeout.

There is no documented fixed timeout for a Compute build - use a reasonable poll interval (a few seconds) and a generous overall bound, and if that bound is exceeded, tell the user the build is still running rather than silently giving up.

## Streaming the build log while polling

**While the build is running, also surface the build log itself to the developer, not just the status.** Once `display --json` first reports `currentBuild.buildStatus` as `BUILDING` (or later), periodically fetch the build log with `observe.py --mode build-output --name <ServiceName> --target-org <alias> --json` alongside the `display` poll and print any new log lines since the last fetch (`get build-log` returns the full log as it exists right now, not an incremental stream, so track how many lines were already shown and print only the delta - don't reprint the whole log every poll). The `log` field is absent until output exists. This gives the developer visibility into the build as it happens, not just a final pass/fail. Stop this extra fetch once the build reaches a terminal `buildStatus`, at which point a final `get build-log` call ensures nothing was missed.

**Don't swallow log-fetch errors.** If `get build-log` fails (e.g. the app failed during creation, before any build existed), report that reason instead of presenting an empty log. `observe.py --mode poll` returns it as `log_error`.

**Always parse `--json` output.** Never scrape the human-readable table or log text to determine build state. **`--verbose` only changes which extra tables get printed in human-readable mode - it has no effect on the `--json` payload at all.** `display --json`'s output always includes the full `currentBuild` object (id, buildStatus, timestamps, error) and `externalServiceId`/`externalServiceRegistered`, whether or not `--verbose` is passed - so there's no need to add `--verbose` to a `display --json` call in this skill; it's a no-op on the data you're parsing. (`--verbose` still matters if a human is reading the plain table output directly, since that's the flag gating the extra "Current Build"/"External Service"/"Latest Deployment" tables there - just not for anything this skill itself reads.)

## Two status surfaces exist, and they answer different questions

- **Build Status** (the `currentBuild.buildStatus` field in `display --json`) is the current build attempt's own state: `PENDING` -> `BUILDING` -> `SUCCEEDED`/`FAILED`. This tells you whether the build itself compiled - it's the thing to watch first.
- **App Status** (`display --json`, top-level `status` field) is the app's overall disposition: `DEPLOYING` -> `ACTIVE`/`FAILED`. This is the authoritative "is the app actually live" signal.

**A succeeded build does not guarantee a successful deploy.** After a build succeeds, the platform still has to finish wiring the app up (registering it, connecting it, bringing it online) before it's actually reachable - that wiring step can fail even when the build itself was clean. So: watch Build Status to know when there's a compile log worth reading, but treat App Status as the real terminal signal for "is this deploy done" - a build reporting `SUCCEEDED` while the app is still `DEPLOYING` is a legal, expected in-between state, not a bug to report on.

**Don't stop the instant Build Status goes terminal - keep polling `display --json` until App Status itself reaches `ACTIVE` or `FAILED`.** This matters even when the build fails: the app's own `status` can lag the build's `FAILED` result by a brief moment while the platform reconciles the two, and the failure detail you want to hand the customer often isn't populated until that reconciliation completes. Only report a final result once App Status itself is terminal.

## Reporting a failure

**When you report a failure, always lead with the actual reason, read from data you already have - never send the customer to run another command just to find out why:**
- **Build failed:** pull `currentBuild.error` from `display --json`. This is a build failure - the compile/dependency step itself didn't finish. Fall back to the compile log via `get build-log` only if `error` is empty.
- **Build succeeded, but App Status is `FAILED`:** pull `statusReason` from that same `display --json` output. This is a deploy (post-build wiring) failure, not a build failure - don't point the customer at the build log, it won't explain it.

**Translate before you quote.** `currentBuild.error` and `statusReason` are free-text fields, not the CLI's own curated user-facing error strings - they can contain internal platform vocabulary (e.g. a wiring step's internal name). Run them through the same neutral-phrasing translation [compute-observe](../../compute-observe/SKILL.md) applies to raw log lines before repeating them to the customer. This is distinct from the "surface CLI error text verbatim" guardrail in the router's Guardrails section, which applies only to the CLI's own curated, already-customer-facing error strings (like the missing-Procfile message) - not to these two fields.

## Metadata API status, if you need it directly

`sf project deploy start` reports the metadata deploy's own job id, which `deploy.py --execute` handles. Checking that job separately normally isn't needed here - the poll loop in this file already tracks build/app status end-to-end via `get build-log`/`display`. Reach for `sf project deploy report --job-id <deployId>` only if you want to check the metadata-deploy leg specifically, independent of this skill's own poll loop (e.g. troubleshooting alongside an admin, or confirming the upload itself completed before the app-status poll catches up), not as the default monitoring mechanism.

## Multi-service orchestration

If deploying more than one service, loop over all of them - don't stop at the first failure unless the user asked for that. Report one consolidated summary at the end, and **lead with the failures, each with its own inlined root cause** (from the `currentBuild.error`/`statusReason` data already gathered above, translated per this file's guidance) - not a bare pass/fail count: "OCR service failed to deploy - AppLink couldn't provision a connection (quota exceeded); the other 3 services deployed successfully." Only fall back to `observe.py --mode build-output` for services where the root cause text wasn't informative enough to inline.

## Guardrails specific to this phase

- **The deploy command returning means the upload succeeded, not that the app is live** - the build and app creation are async (build times aren't deterministic - platform load-dependent), so this poll loop is the only way to get a synchronous-feeling result.
- **No `--force`/overwrite flag exists on the deploy path itself** - if a deploy fails because of a missing Procfile or similar packaging error, surface the CLI's own curated error text directly (it's already user-actionable and already customer-facing), don't paraphrase it into something vaguer. **This does not apply to the `currentBuild.error`/`statusReason` fields** - those are free-text platform internals, not curated CLI errors, and must be translated per this file's "Reporting a failure" section before being repeated to the customer.

## Error handling

| CLI condition | User-facing response |
|---|---|
| Build fails (terminal, non-zero) | Report as a build failure; inline the (translated) `currentBuild.error` from `display --json`. Fall back to `observe.py --mode build-output` for the full log only if `error` is empty. Continue polling/reporting on remaining services. |
| Build succeeds but App Status resolves to `FAILED` | Report as a deploy (not build) failure - the build log won't explain it; inline the (translated) `statusReason` from `display --json` directly in the failure message. |
| App never deployed before | No special-case needed - the deploy creates the org-side metadata on first run. |
| App creation fails before any build exists (`get build-log` errors, `log_error` set) | Report as a deploy failure with the app's `statusReason`/`error`; say there is no build log because no build ran. |

## CLI reference

`observe.py` runs `sf compute get build-log` and `sf compute display` with `--json`, so the agent doesn't run them itself. There is no script for `sf project deploy report`; if a metadata-deploy job needs troubleshooting beyond what `deploy.py --execute` reports, tell the developer rather than running it by hand.
