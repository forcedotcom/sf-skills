# Simple Deploy Error Handling

Connect errors arrive as `CODE:message`. Read the code, explain the cause in plain language, state the fix, and stop. Never retry in a loop and never fabricate a `requestId` or result.

| Code / symptom | Cause | Fix |
|---|---|---|
| 403 / no access | User lacks `userHasDevopsSimpleDeployApiAccess`. | Ask an admin for DX Inspector deploy access. |
| `TARGET_ORG_NAMED_CREDENTIAL_NOT_AUTHENTICATED` | Named credential exists but OAuth was never completed. | Complete the OAuth flow for the environment (`connect-org.md`), then retry. |
| `TARGET_ORG_SESSION_EXPIRED` | Credential returned 401 or 403. | Reconnect the target org (`connect-org.md`), then retry. |
| `DEPLOY_TARGET_ORG_CONNECTION_FAILED` with `Bad_OAuth_Token` | The environment's stored OAuth token is stale or revoked (seen live). | Reconnect that environment (`connect-org.md`); try another environment only if the user asks. |
| `DEPLOY_TARGET_ORG_CONNECTION_FAILED` with an HTML error page | The target org is gone or unreachable (for example an expired sandbox; seen live). The message carries a full HTML page. | Say the target org is unreachable or expired. Do not paste the HTML. |
| `DEPLOY_TARGET_ORG_CONNECTION_FAILED` | Credential service or target unreachable, or "Target environment does not match the named credential". | Re-resolve the pair from the same `DevopsEnvironment` row (`list-orgs.md`). |
| `VALIDATION_REQUIRES_METADATA` | Validate run with no `changes`. | Add at least one metadata component. |
| `QUICK_DEPLOY_NOT_AVAILABLE` / `QUICK_DEPLOY_NOT_DEPLOYABLE` | No successful, still-valid validation for this target. | Re-run validate, then quick deploy the new `0Af` id. |
| `QUICK_DEPLOY_ALREADY_DONE` / `QUICK_DEPLOY_ALREADY_IN_PROGRESS` | The validation was already used or is running. | Check status of the earlier request instead. |
| `QUICK_DEPLOY_VALIDATE_ONLY_MUTUALLY_EXCLUSIVE` | Both `isCheckDeploy` and `isQuickDeploy` set. | Send only one. |
| `VALIDATE_QUICK_DEPLOY_FEATURE_NOT_ENABLED` | Validate/quick deploy kill switch is closed. | Use a plain deploy, or ask the platform team. |
| 400 with a Zod message | cliaas schema rule (see `request-body.md`): blank `fullName`/`type`/`operation`, bad `testOptions`, `changes` with quick deploy, bad `0Af` id. | Fix the named field and resubmit once. |
| `DEPLOY_UNKNOWN_ERROR` | Unexpected server error. | Report the message; do not retry blindly. |
| Status `FAILED` (or `DevopsRequestInfo` `ERROR`) | Deploy ran and failed. | Show the failed `step` and the reason: `errorDetail` (component and test failures, coverage shortfall) when present, else `activityMessage`. Details in `deploy.md`, Step 7. |
| Status `NOT_FOUND` | Unknown id, or older than ~2 days. | Confirm the id; resubmit only if the user asks. |

## Manifest deploy errors

The manifest calls (`deploy.md`, Guided deploy) return `MANIFEST_*` codes. Branch on the code before the colon. Simple-deploy errors from the target (bad credential, target connection) come back unchanged: use the table above.

| Code | Cause | Fix |
|---|---|---|
| 403 / no access | The org lacks DX Inspector, or the user is a portal user or lacks deploy access. | Say the user cannot deploy from this org and to ask an admin. |
| `MANIFEST_DEPLOY_IN_PROGRESS` | A deploy is already running for this user. | Say so. Submit nothing; offer to check its status if the user has the request id. |
| `MANIFEST_NOTHING_TO_DEPLOY` | The manifests contain no components. | List again (`deploy.md`, G2); if empty, say nothing is waiting. |
| `MANIFEST_NOT_DEPLOYABLE` | An id is no longer pending (already deployed, deploying, or abandoned). | List again (G2) and ask before using the new list. |
| `MANIFEST_NOT_FOUND` | The id does not exist or belongs to another user. | List again (G2). |
| `MANIFEST_IDS_LIMIT_EXCEEDED` | More than 100 manifests are waiting. | Say too many are waiting for one deploy and offer to deploy the components from this chat or named components instead. |
| `MANIFEST_DEPLOY_INPUT_INVALID` | No ids, blank `namedCredential`, unknown `testLevel`, or `tests` missing or not allowed. | Fix the field and resubmit once. `tests` only with `RunSpecifiedTests`. |
| `MANIFEST_XML_INVALID` | A saved manifest cannot be parsed. | Report it and stop; ask the user to save the changes again in Builder Central, and offer the chat or named components instead. |
| `MANIFEST_MERGE_FAILED` / `MANIFEST_DEPLOY_FAILED` | Unexpected server error. | Report the message; do not retry blindly. |
