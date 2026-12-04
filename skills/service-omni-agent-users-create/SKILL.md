---
name: service-omni-agent-users-create
description: "Create reusable agent users for Omni-Channel setup and routing validation. TRIGGER when users ask to create Omni agents, provision Omni test users, seed sandbox users for routing, create Omni-Channel routing agents, or repair missing demo agents. DO NOT TRIGGER for queue membership, permission-set assignment, or supervisor-user creation."
metadata:
  version: "1.1"
  domains: ["Service"]
  minApiVersion: "66.0"
  relatedSkills:
    - "service-omni-base-settings-configure"
    - "service-omni-channel-setup-coordinate"
    - "service-omni-permission-set-assign"
    - "service-omni-queue-members-assign"
    - "service-omni-supervisor-users-create"
  accessCheck: "OrgPermissions.LightningService"
  cliTools:
    - tool: ["jq"]
      semver: ">=1.6"
    - tool: ["python3"]
      semver: ">=3.8"
    - tool: ["sf"]
      semver: ">=2.139.6"
---

# service-omni-agent-users-create

Create N agent users on a Salesforce org through H360 REST dispatch so Omni-Channel has agents to route work to. Usernames follow a deterministic per-org pattern, detection is SOQL-based, and the skill inserts only the users that are missing — so it is safe to re-run. It is invoked by `service-omni-channel-setup-coordinate` after `service-omni-base-settings-configure` enables Omni-Channel; assigning permission sets (`service-omni-permission-set-assign`) and adding users to queues (`service-omni-queue-members-assign`) are separate leaves. Supervisor users come from `service-omni-supervisor-users-create`.

## Inputs

Confirm once, up front:

- Explicit target org (required, no default) — use its authenticated H360 connection.
- User count (optional, default `3`, range `1..10`).
- Profile name (optional, default `Standard User` for portability). The coordinator overrides this to a Service Cloud profile so agents consume Service Cloud licenses; on many CDOs the Salesforce license pool is saturated while Service Cloud has free slots.

Usernames and passwords are never accepted from the operator — both are generated (usernames from the org suffix, passwords in the execution client’s memory). Operator-supplied credentials would break re-run detection and risk weak or leaked secrets.

## Preconditions and safety

- An authenticated H360 connection to the explicit target org and enough licenses for the missing users. Resolve the exact Profile and its UserLicense; do not substitute another profile after a license error.
- The executing user has `PermissionsModifyAllData` and `PermissionsManagePasswordPolicies` (standard on System Administrator).
- **Production guardrail:** compute `safe_to_write` as `IsSandbox` OR `TrialExpirationDate != null` OR `OrganizationType` in {Developer Edition, Base Edition}, and the skill blocks with no override when it is false. CDOs, scratch orgs, and dev orgs are permitted.

**Password handling (fail-closed).** Set passwords only for users created in this run, using `POST /services/data/v66.0/sobjects/User/{userId}/password` with `NewPassword`; HTTP 204 confirms success. Generate passwords only in a client that keeps secret request fields out of transcripts, traces and logs and can deliver them securely. Otherwise skip this step, keep the new user ACTIVE and report `password_status:"reset_required"` with a Setup → Users → Reset Password handoff. The generated `@example.com` address is not a deliverable mailbox; the admin must arrange delivery. Never reset a reused user's password, print credentials, delete logs, or fall back to Anonymous Apex or CLI when an endpoint is blocked.

## Run

Always include `method: "GET"` in `dispatch_readonly` calls, including queries and describe. Pass SOQL using the query-parameter argument declared by the connected tool (`query_params: {"q": "..."}` on the local H360 server).

Use H360 `dispatch_readonly` for reads and `dispatch` for writes. Pass `userType: "builder"` as a top-level tool argument on every call: this is administrator setup, and normal API authorization still applies. Do not put it in the User body or HTTP headers.

- **Plan:** query Organization, Profile, UserLicense and the requested usernames. Return missing users and license availability without writes.
- **Run:** after the requested changes are approved, repeat those checks, create only missing users, optionally set their passwords through the resource above, and verify the saved records.

Use `GET /services/data/v66.0/query` with SOQL in that query-parameter argument for the Organization safety, Profile/UserLicense and User checks; escape SOQL literals. Read `GET /services/data/v66.0/sobjects/User/describe` before writing, and use only createable fields and supported locale values.

## Behavior

**Detection.** Read Organization through `dispatch_readonly`; derive an 8-char suffix from the 18-character `Organization.Id` (`substring(10,18)`, lowercased), resolve the profile by name, and query `User` for `agent{i}.<suffix>@example.com` to find which of the `count` slot indexes are occupied. A stable, deterministic pattern is what makes re-runs idempotent — the suffix is never a timestamp or UUID.

**Insertion.** Re-read each exact username before `POST /services/data/v66.0/sobjects/User`. Set `Username` and `Email` to `agent{i}.<suffix>@example.com`, `LastName` to `Omni Agent {i}`, `Alias` to `agent{i}`, `CommunityNickname` to `agent{i}<suffix>`, the resolved `ProfileId`, `IsActive=true`, and supported values for `TimeZoneSidKey`, `LocaleSidKey`, `EmailEncodingKey` and `LanguageLocaleKey` (normally `America/Los_Angeles`, `en_US`, `UTF-8`, `en_US`). Require HTTP 201 and `success=true`. Never assume `UserPermissionsSupportUser` is writable; if the required Service Cloud feature cannot be set through a discovered supported API, report the remaining Setup → Users action rather than claiming the user is routing-ready.

On duplicate or uncertain responses, re-read the exact username and reuse it only if it exists in this org. Stop on permission or license errors and report any users already created. Do not change usernames, replay uncertain writes or fall back to a blocked endpoint.

**Verification.** After insertion, re-query the requested usernames and require `missing_count == 0`; otherwise the skill fails (the create returned success but the users did not persist).

## Output contract

Return a single JSON object with `status` ∈ `created` | `partial` | `reused` | `action_needed` | `blocked`, plus `detect` (mirrors the detector), `create` (mirrors the inserter, `null` when nothing was created), top-level `reused_users`, `created_count`, `reused_count`, `total_present_after`, `users_needing_password_reset`, `action_required`, and `safe_to_write`. The coordinator combines `reused_users` with newly created users so mixed runs configure presence and skills for the complete requested agent set.

- `created` — every missing index landed with a working password.
- `partial` — some landed but not all, or any user needs a manual password reset, or inactive occupants were found.
- `reused` — all requested users already existed; nothing created.
- `action_needed` — plan mode only; reports missing indexes without writing.
- `blocked` — precondition failed (`safe_to_write=false`, unresolved profile/suffix, or nothing inserted).

Report `password_status` without including password values in the result. Credentials for newly created users may be stored only through an approved secret channel, such as a private `CREDENTIALS.json` (mode 0600); redact them from all other artifacts. If password setup is skipped or fails, retain the user, report `reset_required` and do not claim login-ready credentials. Reused users and inactive occupants are never modified.

## Limitations

- Username pattern and org suffix are fixed and never operator-configurable — that determinism is what enables idempotent re-runs.
- Creates only agent users on the given profile; it never deletes, deactivates, or mutates existing users.
- Common User errors (`DUPLICATE_USERNAME`, `INVALID_EMAIL`, `LICENSE_LIMIT_EXCEEDED`) are translated into operator-friendly messages rather than surfaced raw.

## Legacy CLI references

The existing scripts, Apex templates and references below are retained for local compatibility only. They are not H360 execution steps and must not be used as a dispatch fallback.

| File | When to read |
|---|---|
| `references/apex-patterns.md` | Before running the Apex — Apex structure, User field defaults, password policy, and the profile-localization risk |
| `references/apex-template-notes.md` | When user creation returns a duplicate, license, or password error — explains template substitutions and retry behavior |
| `assets/create-users.apex.template` | Loaded by `scripts/run-create.sh` when missing agent users must be inserted |
| `scripts/detect-existing.sh` | Loaded by the canonical entry point for the read-only org, profile, safety, and existing-user checks |
| `scripts/tests/test_user_create_security.py` | Run after changing the user-creation scripts to verify production refusal and password-handling contracts |
