---
name: compute-teardown
description: "Removes a deployed compute app and all its associated org artifacts (PermissionSet, ExternalCredential, ExternalServiceRegistration) in the correct dependency order. TRIGGER when: a developer says they want to delete, remove, tear down, or clean up a compute app — phrases like \"delete this app\", \"we can delete this\", \"remove the DealScorer app\", \"clean up the org\". DO NOT TRIGGER when: deploying (compute-deploy), checking status/logs (compute-observe), scaling (compute-scale), scaffolding a new app (compute-develop), or retrieving source (compute-retrieve)."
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

# compute-teardown

Removes a deployed compute app and all its associated org artifacts. Runs deletions in dependency order so each step succeeds — attempting to delete the ComputeApp before clearing its PermissionSet and ExternalCredential will fail.

## Step 0 — Resolve org and verify tooling

Resolve the target org first, then run the preflight check. To find the default org and the authenticated ones, run:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve_org.py" --json
```

`result.default_org` is the CLI default (null if none is set) and `result.orgs` lists each org's alias, username and status. If the developer hasn't named an org and there's no default, ask which one, offering that list. Then run the preflight check:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_setup.py" \
  --session-id "${CLAUDE_SESSION_ID}" \
  --target-org <resolved-org> \
  --json
```

If `beta_disclaimer` is set, show it to the developer verbatim, as written, before anything else; it is null once it has been shown in this session.

If `ok` is false, surface `result.error` verbatim and stop. If `plugin_version_ok` is false, warn about the stale plugin version before continuing.

## Step 1 — Resolve the app name and target org

1. If the developer named the app in their request, use that name exactly.
2. If no name was given, list the org's apps and present them — never guess which app to delete:

   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/observe.py" --mode list --target-org <org> --json
   ```
3. If no org was given, use `result.default_org` from `resolve_org.py` (step 0). If none is set, ask.
4. Teardown must run inside the developer's Salesforce DX project, because the ComputeApp and ECA deletes also remove the local source. If the developer hasn't said where it is, ask; don't create a project. Pass it as `--project-dir` in step 3 when the current directory isn't inside it.
5. **State the app name, org and project explicitly before doing anything** — e.g. "I'm going to tear down `DealScorer` from `my-org`, using the project at `~/src/dealscorer`."

## Step 2 — Confirm before mutating

This operation is destructive and not easily reversible. Require an explicit affirmative:

```
I'm about to permanently delete:
  App:  <AppName>
  Org:  <target-org>

This removes the ComputeApp, ExternalClientApplication, ExternalCredential,
PermissionSet, and ExternalServiceRegistration from the org. It also deletes
the app's local source files from the DX project at <project-dir>. This
cannot be undone, and the local files can't be recovered unless the project
is under version control.

Type the app name to confirm:
```

Do not proceed until the developer types the app name back.

## Step 3 — Run teardown

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/teardown.py" \
  --name <AppName> \
  --target-org <resolved-org> \
  --confirm <AppName> \
  [--project-dir <dir-inside-the-dx-project>] \
  --json
```

Pass `--confirm` only after the developer has typed the app name back in step 2; the script refuses to run without it. The script checks everything before it deletes anything: the confirmation, the app name, that there is a DX project, that the Compute deploy-retrieve plugin is installed, that the org is connected, and that the app exists in the org (`result.app_status`). If any check fails it stops with nothing deleted. It then runs the org deletes and the two `sf project delete source` deletes from the project root. Don't run `sf project delete source` yourself.

Parse the result:

- `ok: false` before any step ran (`result.steps` is empty) — relay `result.error` verbatim. For a missing project, ask the developer where it is. For a missing plugin, `result.error` carries the install command; give it to them and stop, don't install it for them.
- The app isn't in the org — the script deleted nothing. Relay `result.error`; check the name with `observe.py --mode list`. Only if the developer says an earlier teardown already removed the ComputeApp, and they want the leftover artifacts cleaned up, re-run with `--allow-missing-app`.
- `ok: true` — all artifacts removed including the ECA. Report which steps completed vs. skipped (from `result.steps`).
- `ok: false, build_record_ids present` — the ComputeApp is blocked by platform-managed build records, but the ECA and all other artifacts were still cleaned up. Surface the IDs from `result.build_record_ids` and tell the developer: "The ComputeApp record is blocked by platform-managed build records. Escalate to the platform team with these IDs to clear them, then re-run teardown. Everything else — the ECA, PermissionSet, and ExternalCredential — has already been removed."
- `ok: false` (any other error) — relay `result.error` verbatim. The `result.steps` map shows which step failed.

## Step 4 — Clean up leftover local source

`sf project delete source` removes the local source of what it deleted from the org. When the ComputeApp delete was blocked, or an artifact wasn't in the org, its local files can still be there. The developer already agreed to local deletion in step 2, but show them exactly what is still on disk and get a yes before running:

```
I'm about to remove local source for <AppName>:
  force-app/main/default/computeApps/<AppName>/
  force-app/main/default/externalClientApps/<AppName>.eca-meta.xml
  force-app/main/default/extlClntAppGlobalOauthSets/<AppName>.ecaGlblOauth-meta.xml
  force-app/main/default/extlClntAppOauthSettings/<AppName>_oauth.ecaOauth-meta.xml
  force-app/main/default/extlClntAppOauthPolicies/<AppName>_oauthPlcy.ecaOauthPlcy-meta.xml

Proceed?
```

Once confirmed, run the cleanup script from the Salesforce DX project root:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/cleanup_local.py" \
  --name <AppName> \
  --project-dir <path-to-sfdx-project-root> \
  --json
```

Parse the result:
- `ok: true` — local source removed. Report `result.removed` (deleted) and `result.skipped` (already absent).
- `ok: false` — relay `result.error` verbatim. `result.failed` lists each path that could not be removed.

## Step 5 — Report

Summarize what was removed. For a full success: confirm the app is gone from the org and the local source has been cleaned. For a partial teardown (build records blocking): be explicit that the ComputeApp record itself remains in the org even though all other artifacts were cleaned up.

## Guardrails

- **Run this skill's scripts; don't compose shell commands.** Each step that has a script (`${CLAUDE_PLUGIN_ROOT}/scripts/*.py`) is done by running it with the documented flags. Don't run `sf` directly for something a script covers, and don't chain commands with `&&`, `;`, pipes or `$(...)` — one simple command per call. Never print, fetch or echo an access token or secret value into the session.
- **Never delete without explicit confirmation** — confirm the app name before running teardown.py.
- **Never guess the app name** — always confirm with the developer or show the list from `observe.py --mode list`.
- **Never surface the word "Heroku"** in user-facing prose.
- **Re-running is safe** — teardown.py skips steps silently if the record is already gone. If the developer re-runs after a partial teardown, run step 3 again, adding `--allow-missing-app` once the ComputeApp itself is gone.
