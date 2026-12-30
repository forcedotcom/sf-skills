# App Teardown

Referenced from [../SKILL.md](../SKILL.md).

## How to tear down a compute app

Run the bundled teardown script. It removes all org artifacts in the correct dependency order and gives actionable output at each step:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/teardown.py" \
  --name <AppName> \
  --target-org <org> \
  --confirm <AppName> \
  --json
```

`--confirm` takes the app name and is passed only after the developer has agreed to the teardown. The script also refuses when the app isn't in the org (add `--allow-missing-app` only to finish a partial teardown).

Parse the result:
- `ok: true` — all artifacts removed successfully.
- `ok: false, error: "...platform-managed build records..."` — `PlatformComputeAppBuild` records exist and cannot be deleted via any API. The error includes their IDs. Escalate to the platform team with those IDs to clear them, then re-run teardown.
- `ok: false` (any other error) — relay `result.error` verbatim. The `result.steps` map shows exactly which step failed so the developer knows where to pick up.

## What the script deletes (in order)

| Step | Object | Notes |
|---|---|---|
| 1 | `PermissionSetAssignment` | Revokes the app's PermissionSet from all assigned users |
| 2 | `PermissionSet` | The app's generated permission set |
| 3 | `NamedCredentialParameter` | Child records of the ExternalCredential |
| 4 | `ExternalCredential` | The app's credential store |
| 5 | `ExternalServiceRegistration` | The External Service registration (if present) |
| 6 | `ComputeApp` | Via `sf project delete source --metadata ComputeApp:<name>` |
| 7 | `ExternalClientApplication` + 3 child types | All four ECA components deleted together; skips if not found |

Each step skips silently if the record doesn't exist, so re-running after a partial teardown is safe.

Step 7 always runs even when step 6 is blocked by `PlatformComputeAppBuild` records — the org is cleaned as thoroughly as possible before escalation.

## Known limitation: PlatformComputeAppBuild records

`PlatformComputeAppBuild` records are created by the platform for each build and are platform-managed — they cannot be deleted via the Tooling API or `sf project delete source`. If they exist, the ComputeApp delete fails with:

```
This platform compute app is referenced elsewhere in Salesforce.
Remove the usage and try again. : Platform Compute App Build - <id>.
```

The script extracts and surfaces the build record IDs. Escalate to the platform team with those IDs.

## Discouraging name-retry loops

Each deploy to a new name leaves behind a permanent set of org artifacts. Accumulating orphaned apps per retry clutters the org and can hit org limits. If a deploy failed at spec-publish due to a name collision, tear down the existing name before retrying rather than deploying under a new name.

## PermissionSet revoke

`teardown.py` revokes the PermissionSetAssignment records itself, as its first step. If it can't run, don't hand-run `sf data` commands. Tell the developer it's unavailable; they can revoke the assignments in Setup → Users → Permission Set Assignments.
