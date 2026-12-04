# Permission check (Step 0)

Internal only — never narrate this to the user. Step 0 in SKILL.md says when to run this check; this file has the full procedure and the API detail.

## Procedure

Before anything else — including the feature check in Step 1 — make sure the person you're helping can actually author Enablement Programs. If they can't, every create/save/publish call later fails on access, so catch it here rather than part-way through building a program.

Silently:
1. **Resolve the running user's id — and confirm it's the identity the MCP writes as before you trust it.** The id you scope the permission check to must be the identity executing this session's writes, not "some user in the org." Get the caller from the transport's own session context when available (`GET /chatter/users/me` or `/services/oauth2/userinfo`); these 404 on some Headless 360 transports (as they do in the sibling `tiered-partner-loyalty-program` skill's test org), so fall back to a `dispatch_readonly` SOQL read on `User`: `SELECT Id, Name, Username FROM User WHERE Username = '<username>'`. Whichever way you get a candidate, **confirm with the user that this is the identity the MCP authenticates and writes as before you trust the result** — and if more than one Headless 360 MCP is connected, each is authenticated to its own org/user, so run this read against each candidate, show org + username, and confirm the target. Capture the confirmed `Id`. **Do not auto-select a user by login recency** (`ORDER BY LastLoginDate DESC`): that ordering is org-wide and can surface a *different* user than the one authenticated to this session, so trusting it blindly can falsely stop an authorized caller or falsely pass an unauthorized one — use it at most to list candidates for the user to confirm, never as the identity itself. If you can't establish and confirm the acting identity, treat it as a failed check (below) rather than guessing.
2. **Check for the authoring permission — scoped to that user id:**
   ```sql
   SELECT PermissionSet.Id FROM PermissionSetAssignment
   WHERE AssigneeId = '<userId>' AND PermissionSet.PermissionsEnablementAdmin = true
   LIMIT 1
   ```
   SOQL bind variables aren't allowed here (`:UserInfo.getUserId()` → `MALFORMED_QUERY`) — inline the literal id. **Never run this unscoped** (no `AssigneeId` filter): an org-wide query returns rows whenever *any* user holds the permission, so you'd wrongly conclude the running user is covered and then hit an access error on the first write.

Then:
- **One or more rows**: the user has the permission — say nothing about this check and move on to Step 1.
- **Zero rows**: stop. Tell the user plainly (no field names or codes) that they don't have the access needed and an admin has to grant it, e.g.: "It looks like you don't have permission to create Enablement Programs in this org yet — you'll need an admin to give you the Manage Enablement Essentials permission set (or a permission set that includes it) before I can set one up for you." Do not attempt to create anything. Zero rows means it isn't granted to *this* user even if they're a System Administrator — a permission gap, not an org one.
- **The check itself fails** (e.g. the session can't resolve the user or query `PermissionSetAssignment`): don't guess either way, and don't proceed. Tell the user the permission check couldn't complete and **stop** — do not attempt to create anything when you can't confirm the running user is authorized to author programs. Ask an admin to confirm access, then re-run.

This is the earliest gate: run it before the Step 1 feature check.

## API detail

Resolve the running user and **confirm with the user that the resolved identity is the one the MCP authenticates and writes as before you trust it** (the same guardrail the sibling `tiered-partner-loyalty-program` skill uses in its Phase 0 identity read). Prefer a session-identity route (`GET /chatter/users/me` or `/services/oauth2/userinfo`) when the transport exposes one; those 404 on some Headless 360 transports, so fall back to SOQL on `User`:
```sql
SELECT Id, Name, Username FROM User WHERE Username = '<username>'
```
**Do not** auto-select the user with `ORDER BY LastLoginDate DESC LIMIT 1` (or any recency/org-wide ordering): that ordering is org-wide and can return a different user than the one authenticated to this session, so trusting it blindly defeats the check — it can falsely stop an authorized caller or falsely pass an unauthorized one. It may be used only to surface candidates for the user to confirm, never as the identity itself. If more than one Headless 360 MCP is connected, each is authenticated to its own org/user — run the read against each and confirm the target before writing. If you can't establish and confirm the acting identity, treat it as "couldn't check" (below), not as license to guess a user.
Then check the Enablement authoring permission, scoped to that user id:
```sql
SELECT PermissionSet.Id FROM PermissionSetAssignment
WHERE AssigneeId = '<userId>' AND PermissionSet.PermissionsEnablementAdmin = true
LIMIT 1
```
`PermissionsEnablementAdmin` is the *Design and Deliver Enablement Programs* user permission that gates authoring Enablement Programs; it's enabled by default as part of the **Manage Enablement Essentials** permission set (dev name `EnablementAdmin`, provisioned with the Enablement add-on license), or any permission set/group that grants it — so matching on the boolean flag rather than a specific permission-set `Name` keeps this org-portable while still detecting a Manage Enablement Essentials assignment. One or more rows → allowed; zero rows → the user must ask an admin for the Manage Enablement Essentials permission set, and Step 0 stops here. **Always filter on the captured `AssigneeId`** — an unscoped query returns rows whenever any user in the org holds the permission and would produce a false pass. SOQL bind variables (`:UserInfo.getUserId()`) aren't allowed on this transport — inline the literal id. If the query itself errors (no visibility into `User`/`PermissionSetAssignment`), treat it as "couldn't check," not "denied," and surface that to the user rather than hard-blocking.
