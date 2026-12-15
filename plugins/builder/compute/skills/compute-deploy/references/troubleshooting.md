# Deploy Failure Diagnosis

Referenced from [../SKILL.md](../SKILL.md).

## Deploy stage table

A compute deploy goes through five distinct stages. Knowing which stage failed narrows the root cause.

| Stage | What happens | Common failures |
|---|---|---|
| **Pre-upload** | deploy.py pre-flight: validates meta XML, Procfile, api-spec.yaml, org auth, name collision, build artifacts | Missing files, unauthenticated org, `node_modules/` in source dir, name already taken |
| **Metadata deploy** | `sf project deploy start` uploads source to the org | Wrong metadata type (`ComputeApp` vs old name), missing deploy-retrieve plugin (`@salesforce/plugin-deploy-retrieve@compute`), sfdx-project.json not found |
| **Build** | Platform builds the app from source | Compile errors, missing dependencies, Procfile misconfiguration — check the build output with `observe.py --mode build-output` |
| **Spec publish** | Platform registers the OpenAPI spec as an External Service | HTTP 400 on a **first deploy**: usually a name collision — an `ExternalServiceRegistration` already exists. Check `observe.py --mode list` first. |
| **Post-active** | App is running but Apex callouts fail | Missing PermissionSet assignment, TLS cert mismatch (Fir apps only) |

## First debug steps (run in order)

1. **App status and External Service state**:
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/observe.py" --mode display --name <App> --target-org <org> --json
   ```
   Returns: status, statusReason, externalServiceId, currentBuild fields, release number.

2. **Name collision check** (if spec-publish HTTP 400 occurred on a first deploy):
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/observe.py" --mode list --target-org <org> --json
   ```
   If an app with the same name already exists, either tear it down or deploy under a different name.

3. **Build log** (if app failed during build):
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/observe.py" --mode build-output --name <App> --target-org <org> --json
   ```
   Compile output, dependency errors, Procfile issues.

4. **ExternalServiceRegistration check** (if spec publish failed):
   Query via Tooling API to confirm whether an ESR with that name already exists in the org before retrying with the same name.

## Escalation checklist

Collect these fields before escalating to the platform team:

- Request ID (from CLI output or `sf compute display` response)
- Build ID (`currentBuild.id` from `sf compute display --verbose --json`)
- Compute App ID (`id` from `sf compute display --json`)
- External Service ID (`externalServiceId` from `sf compute display --verbose --json`)
- The exact error message or HTTP status code returned
- Whether this is a first deploy or a re-deploy to an existing app name

## Known limitations

**TLS cert mismatch (Fir apps)**: Apex callouts fail with `certificate doesn't match any subject alternative names`. This is a platform/space routing issue, not a skill or code problem. Report to the platform team with both app names and the error message.

**App deletion blocked**: `sf project delete source --metadata ComputeApp:<name>` fails when platform-managed build records exist (error: "This platform compute app is referenced elsewhere"). No `sf compute` app-delete command exists. Use `teardown.py` — it runs deletion in dependency order, continues to ECA cleanup even when the ComputeApp is blocked, and surfaces the build record IDs to escalate to the platform team. See [teardown.md](teardown.md) for the full script call and escalation path.

**HTTP 400 at spec-publish — first deploy**: The plugin swallows the response body. On a first deploy a 400 usually means a name collision — an `ExternalServiceRegistration` with the same name already exists in the org. Check `observe.py --mode list` before retrying.

**`node_modules/` in source bundle**: Including `node_modules/` in the deploy dir causes the upload to fail or time out. `sf template generate compute` adds `node_modules/` and the other build folders to the `.forceignore` at the project root. If deploying a manually scaffolded app, ensure `.forceignore` includes `node_modules/` before running `sf project deploy start`.
