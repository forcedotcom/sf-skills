---
name: compute-retrieve
description: "Pulls a compute app's source and metadata from an org into the local project — for when the developer doesn't have the source locally (new machine, source was lost, someone else deployed it). Local-write only; never mutates the org. TRIGGER when: a developer asks to pull, retrieve, or recover a compute app's source from an org. DO NOT TRIGGER when: deploying (compute-deploy), checking status/logs (compute-observe), scaling (compute-scale), or scaffolding a new app (compute-develop)."
allowed-tools: Bash
metadata:
  version: "0.1.0"
  internal: true
  relatedSkills:
    - "compute-setup"
    - "compute-develop"
    - "compute-deploy"
    - "compute-observe"
    - "compute-scale"
  cliTools:
    - tool: ["sf"]
      semver: ">=2.0.0"
---

**Plugin required.** This skill runs commands that ship with its plugin, and a standalone `npx skills add` install doesn't include them. If one of those commands isn't found, or `CLAUDE_PLUGIN_ROOT` is empty, tell the user this skill needs its plugin installed. Don't improvise a replacement for the command. Where a step says what to do when its command fails, do that.

# compute-retrieve

Pulls an already-deployed compute app's source and metadata down from an org into the local Salesforce DX project with `sf project retrieve start`. The inverse of [compute-deploy](../compute-deploy/SKILL.md): instead of pushing local source to an org, this pulls an org's compute app source down. Local-write only — it never mutates the target org. `sf compute source retrieve` no longer retrieves anything; it only prints instructions.

## Step 0 — Resolve the org and verify tooling

Resolve the target org first. If the developer didn't name one, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve_org.py" --json` and use `result.default_org` if set, otherwise ask, offering `result.orgs`. Then run the preflight check:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_setup.py" \
  --session-id "${CLAUDE_SESSION_ID}" \
  --target-org <resolved-org> \
  --json
```

If `beta_disclaimer` is set, show it to the developer verbatim, as written, before anything else; it is null once it has been shown in this session.

If `ok` is false, surface `result.error` verbatim and stop. (See [compute-setup](../compute-setup/SKILL.md).)

## Step 1 — Resolve the app name

Every retrieve needs an explicit app name and the target org from step 0 — never guess either.

1. If the developer hasn't named the app, ask. `--name` takes the compute app's `DeveloperName`, or `<namespace>__<DeveloperName>` if namespaced.
2. **State the org resolved in step 0 out loud before running anything.** Never retrieve from an unstated implicit org.

## Step 2 — Run pre-flight validation

Run from inside the developer's Salesforce DX project (or pass `--project-dir`):

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/retrieve.py" \
  --name <resolved-name> \
  --target-org <resolved-org> \
  [--project-dir <dir-inside-the-dx-project>] \
  --json
```

Parse the result:
- `ok: true` → proceed. `result.project_root` is where the retrieve runs, `result.destination` is where the app will be written, and `result.will_overwrite` / `result.existing_file_count` say whether files already there will be replaced.
- `ok: false` → stop and surface `result.error` verbatim (covers invalid name format, no DX project found, org not authenticated, etc.). If there is no DX project, don't create one on the developer's behalf — ask where their project is.

## Step 3 — Confirm before writing

State the app name, target org, project root, and `result.destination`. Require an explicit affirmative before running.

If `result.will_overwrite` is true, say so plainly: `<existing_file_count>` existing files at the destination will be replaced with the org's version, and any local edits to them will be lost. Suggest committing or stashing first if the developer has uncommitted work there. Files that exist only locally are left alone.

This skill never mutates the org — the only side effect is local file writes. The confirm gate is still required: it is a real filesystem write the developer should see coming.

## Step 4 — Retrieve and verify

Run the same command from step 2 with `--execute`. It checks that the Compute build of the deploy-retrieve plugin is installed, runs `sf project retrieve start --metadata ComputeApp:<name>` from the project root, and verifies in the same call that the app's metadata, `Procfile`, and `api-spec.yaml` were written by this retrieve and not left over from before. Don't run `sf project retrieve start` yourself.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/retrieve.py" \
  --name <result.name> \
  --target-org <resolved-org> \
  --project-dir <result.project_root> \
  --execute \
  --json
```

Overwriting is expected — the retrieve does no conflict detection for these orgs.

- `ok: true` → everything arrived. `result.files` lists the files the CLI wrote, each with its `state` (`Created` or `Changed`).
- `ok: false` → surface `result.error` verbatim. If the Compute build of the plugin is missing, `result.error` carries the install command; give it to the developer and stop — don't install it on their behalf. For a failed or incomplete retrieve, also surface `result.missing` and `result.stale` and say exactly what is and isn't on disk at `result.destination`; don't claim a clean failure. `stale` means the file is a local copy from before the retrieve that wasn't rewritten, so it may differ from the org's version. Don't report success, and don't suggest redeploying it.

## Step 5 — Report and hand off

Report the app name and the files in `result.files` (each `filePath` with its `state` — `Created` or `Changed`), using those real paths rather than `result.destination` if they differ. Mention that further work (modifying logic, redeploying) is [compute-develop](../compute-develop/SKILL.md)'s and [compute-deploy](../compute-deploy/SKILL.md)'s territory.

## Guardrails

- **Run this skill's scripts; don't compose shell commands.** Each step that has a script (`${CLAUDE_PLUGIN_ROOT}/scripts/*.py`) is done by running it with the documented flags. Don't run `sf` directly for something a script covers, and don't chain commands with `&&`, `;`, pipes or `$(...)` — one simple command per call. Never print, fetch or echo an access token or secret value into the session.
- **Never touches the org.** No confirm-before-mutate-org step needed — the only side effect is local file writes.
- **Never overwrite without saying so.** When `result.will_overwrite` is true, the confirm step must name the replacement and the developer must agree before retrieving. Never delete or move local files to make room.
- **Never guess the app name or target org.** Resolve both explicitly per steps 0 and 1, state the resolved org out loud before retrieving.
- **Run from the DX project root.** `sf project retrieve start` fails outside a DX project; don't `sf project generate` one unprompted.
- **Never surface the word "Heroku"** in user-facing prose or error translation.

## Error handling

| Condition | User-facing response |
|---|---|
| No default org, developer hasn't named one | Ask which org; offer `result.orgs` from `resolve_org.py`. |
| Invalid app name format | retrieve.py surfaces this — relay `result.error` verbatim. |
| Not in a DX project | retrieve.py surfaces this — ask the developer where their DX project is. |
| Org not authenticated / expired (`NamedOrgNotFoundError`, or retrieve.py's not-connected error) | Surface it with the `sf org login web --alias <org>` remedy. |
| `MetadataTransferError` — "No source found for build 'latest'" | "`<Name>` has no downloadable source in `<org>`. It may not exist there, may not have been deployed yet, or has no successful build. Check with compute-observe." |
| Compute variant of deploy-retrieve not installed | Give the install command in `result.error` and stop. |
| Developer lacks permission | Surface the CLI error verbatim — access is an admin decision. |
| Retrieve failed partway, or `--execute` reports missing or stale files | Say what is on disk at the destination; don't imply nothing changed. |

## CLI reference

`resolve_org.py` reads the CLI default and the org list. `retrieve.py --execute` runs `sf project retrieve start --metadata ComputeApp:<value> --target-org <value> --json` for you.

| Flag | Required | Notes |
|---|---|---|
| `-m, --metadata` | yes | `ComputeApp:<DeveloperName>` (or `<namespace>__<DeveloperName>` if namespaced). |
| `-o, --target-org` | yes | Org to retrieve from (alias or username). |

The app lands in the project's package directories — by default `force-app/main/default/computeApps/<Name>/`, or in place if the app already exists in one (retrieve.py finds it by its `<Name>.computeApp-meta.xml`, wherever it is). There is no flag to choose another location.
