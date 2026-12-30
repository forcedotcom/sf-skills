---
name: service-omni-supervisor-users-create
description: "Use to create N Omni-Channel supervisor users on a Salesforce org through H360 REST dispatch, using the supervisor{i}.<suffix>@example.com pattern with SOQL-based idempotency (re-runs skip existing usernames). Passwords use the standard User Password REST resource only with a secret-safe client; otherwise the user stays ACTIVE and reset_required. Triggers: create supervisor users, provision supervisor accounts, scaffold supervisor personas. Do not use on production customer orgs (blocked by the safe_to_write guard), to bind supervisors to OmniSupervisorConfig (service-omni-supervisor-config-deploy), or to assign the ContactCenterSupervisor permission set (service-omni-supervisor-permset-assign)."
metadata:
  version: "1.1"
  domains: ["Service"]
  minApiVersion: "66.0"
  relatedSkills:
    - "service-omni-agent-users-create"
    - "service-omni-supervisor-config-deploy"
    - "service-omni-supervisor-permset-assign"
  accessCheck: "OrgPermissions.LightningService"
  cliTools:
    - tool: ["jq"]
      semver: ">=1.6"
    - tool: ["sf"]
      semver: ">=2.139.6"
---

# service-omni-supervisor-users-create

Create N supervisor users on a Salesforce org for the classic Omni-Channel Supervisor Configuration (`OmniSupervisorConfig`), which binds named user records via `OmniSupervisorConfigUser`. Users follow a deterministic `supervisor{i}.<suffix>@example.com` pattern so the coordinator can rediscover them across runs. It is the supervisor counterpart to `service-omni-agent-users-create` and shares its detection, password, and idempotency model; the only differences are the username/alias prefixes. Binding these users into a config (`service-omni-supervisor-config-deploy`) and granting them supervisor access (`service-omni-supervisor-permset-assign`) are separate leaves.

## Inputs

Confirm once, up front:

- Explicit target org (required, no default) — use its authenticated H360 connection.
- Supervisor count (optional, default `1`, range `1..5`; the coordinator typically requests 1).
- Profile name (optional, default `Standard User`). The coordinator overrides this to a Service Cloud profile so supervisors consume Service Cloud licenses; supervisor access itself comes from the standard `ContactCenterSupervisor` permission set assigned later.

Usernames and passwords are never accepted from the operator — both are generated (usernames from the org suffix, passwords in the execution client’s memory).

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

**Detection.** Read Organization through `dispatch_readonly`; derive an 8-char suffix from the 18-character `Organization.Id` (`substring(10,18)`, lowercased), resolve the profile by name, and query `User` for `supervisor{i}.<suffix>@example.com`, splitting occupied slots into active `existing_users` and `inactive_users`.

**Insertion.** Re-read each exact username before `POST /services/data/v66.0/sobjects/User`. Set `Username` and `Email` to `supervisor{i}.<suffix>@example.com`, `LastName` to `Omni Supervisor {i}`, `Alias` to `super{i}`, `CommunityNickname` to `supervisor{i}<suffix>`, the resolved `ProfileId`, `IsActive=true`, and supported values for `TimeZoneSidKey`, `LocaleSidKey`, `EmailEncodingKey` and `LanguageLocaleKey` (normally `America/Los_Angeles`, `en_US`, `UTF-8`, `en_US`). Require HTTP 201 and `success=true`. Never assume `UserPermissionsSupportUser` is writable; if the required Service Cloud feature cannot be set through a discovered supported API, report the remaining Setup → Users action rather than claiming the user is routing-ready.

On duplicate or uncertain responses, re-read the exact username and reuse it only if it exists in this org. Stop on permission or license errors and report any users already created. Do not change usernames, replay uncertain writes or fall back to a blocked endpoint.

**Inactive occupants.** An inactive user occupying a supervisor slot is not a reusable supervisor and cannot be recreated (usernames are globally unique). It is surfaced as a required manual reactivation and never counted toward the requested slots — counting it would under-provision the config.

**Verification.** After insertion, re-query the requested usernames and require `missing_count == 0`.

## Output contract

Return a single JSON object with `status` ∈ `created` | `partial` | `reused` | `action_needed` | `blocked`, plus `detect`, `create` (`null` when nothing was created), `created_count`, `reused_count`, `total_present_after`, `users_needing_password_reset`, `action_required`, and `safe_to_write`.

- `created` — every missing index landed with a working password.
- `partial` — some landed but not all, any password setup failed (kept ACTIVE, listed in `users_needing_password_reset`), or a slot is occupied by an inactive user needing reactivation.
- `reused` — all requested slots already existed; no writes.
- `action_needed` — plan mode only.
- `blocked` — precondition failed.

Report `password_status` without including password values in the result. Credentials for newly created users may be stored only through an approved secret channel, such as a private `CREDENTIALS.json` (mode 0600); redact them from all other artifacts. If password setup is skipped or fails, retain the user, report `reset_required` and do not claim login-ready credentials. Reused users and inactive occupants are never modified.

## Limitations

- Username pattern and org suffix are fixed and never operator-configurable — that determinism is what enables idempotent re-runs.
- Creates only supervisor users; it never deletes or deactivates users, including orphaned supervisors from prior runs.
- Common User errors (`DUPLICATE_USERNAME`, `INVALID_EMAIL`, `LICENSE_LIMIT_EXCEEDED`) are translated into operator-friendly messages rather than surfaced raw.

## Legacy CLI references

The existing scripts, Apex templates and references below are retained for local compatibility only. They are not H360 execution steps and must not be used as a dispatch fallback.

| File | When to read |
|---|---|
| `references/apex-patterns.md` | Before running the Apex — Apex structure, User field defaults, password policy, and the profile-localization risk |
| `references/apex-template-notes.md` | When creation returns a duplicate, license, password, or trace-safety error |
| `assets/create-supervisors.apex.template` | Loaded by `scripts/run-create.sh` when missing supervisor users must be inserted |
| `scripts/detect-existing.sh` | Loaded by `scripts/detect-and-create.sh` for the read-only org, profile, safety, and existing-user checks |
| `scripts/run-create.sh` | Internal writer loaded by `scripts/detect-and-create.sh` only after guard checks pass |
