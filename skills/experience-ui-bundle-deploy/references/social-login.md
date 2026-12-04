# Social login — auth-provider linking, external profiles, community access

Detail for the **socialLogin** step (SKILL.md step 6b). Source of truth: reference
`org-setup.mjs` `loadSocialLoginConfig` (547-555), `enableExternalProfiles`
(569-617), `enableAuthProvidersForSite` (638-833), `addCommunityMemberProfile`
(847-917), `assignPermsetToCommunityUsers` (929-991), and the `main()` social-login
step (2124-2168). Config schema: `org-setup-config-schema.mjs` (65-81, strict).

Verbatim assets this step applies (do not hand-write — parity with the self-reg /
data steps): `assets/Communities.settings-meta.xml` (sub-step 1) and
`assets/social-login-auth-providers.apex` (sub-step 2). Sub-steps 3–4 are plain
`sf data query`/`create record` calls, given below.

Run this step **only** when `socialLogin` is configured in `org-setup.config.json`.
If the block is absent, `loadSocialLoginConfig` returns null and the step is hidden
— no-op cleanly. **Ask first unless already authorized.** This step changes org and
site configuration, and the config only proposes those changes. Before running any
sub-step, check whether the user has already explicitly authorized these writes in
this conversation, naming the org, site, setting, providers, profiles and affected
users. If so, state the writes below and proceed. If not (a general "deploy and set
it up" is not enough), show the user the target org, site, providers
(`authProviderNames`), `communityMemberProfile`, and `communityUserPermset`, and list
each write it will make: (1) enable "Allow standard external profiles" org-wide,
(2) link the providers to the site's `AuthConfig`, (3) add the profile to the site's
`NetworkMemberGroup`, (4) assign the permset (which grants `ApiEnabled`) to the users
listed in sub-step 4. Proceed only after the user confirms. Sub-steps are idempotent
(safe to re-run), but that is not a substitute for consent.

## Why this is programmatic (not a Setup click-path)

On React (Site Container) Experience sites the SSO admin UI is hidden, so auth
providers cannot be linked to the site by clicking through Setup → Login &
Registration. The linking is done by creating `AuthConfigProviders` junction
records that tie each `AuthProvider`/`SamlSsoConfig` to the site's `AuthConfig`.
DML is not allowed on `AuthConfigProviders`, so the linking is done via Anonymous
Apex issuing REST callouts — shipped verbatim as
`assets/social-login-auth-providers.apex` (ported from `enableAuthProvidersForSite`,
638-833). `AuthConfig.AuthOptionsAuthProvider` auto-flips to true when the
junctions are inserted — no separate update needed.

Apply the `assets/` templates **verbatim**, exactly like the self-reg and data
steps — the Apex encodes the all-or-nothing pre-check, REST-callout insert
(DML-not-allowed workaround), and idempotency that are easy to get wrong by hand.
Do NOT invent your own social-login Apex.

Once linked, the site's built-in Social Login component (shipped in 264) renders a
button per configured provider on the React login page.

## Config shape

```json
{ "socialLogin": {
    "communityMemberProfile": "Customer Community User",
    "authProviderNames": ["Google", "My_SAML_Provider"],
    "communityUserPermset": "myapp_Guest_User_Api_Access"
} }
```

- **`communityMemberProfile`** (required) — profile added to
  `NetworkMemberGroup` so SSO-registered users can access the community. Also the
  profile whose community users receive `communityUserPermset` (if set).
- **`authProviderNames`** (required, non-empty) — the **DeveloperNames** of
  `AuthProvider` (OAuth) and/or `SamlSsoConfig` (SAML) records to link. These are
  DeveloperNames, not friendly labels.
- **`communityUserPermset`** (optional) — permset assigned to SSO-created community
  users so `getCurrentUser()` (`/chatter/users/me`, via `/sf/api/`) works; the
  standard community profile lacks `ApiEnabled`. Typically the app's
  `*_Guest_User_Api_Access` permset.

There is **no `siteName`** — the site is derived (below). All three string values
are validated against the SOQL-name whitelist before use in any query or generated
Apex (same guard the permset/self-reg paths use); a `'`, `\`, or control char is a
config error.

## Site derivation (`deriveSiteName`, 418-441)

The site is the base name of the **single** `*.network-meta.xml` under
`<packageDir>/main/default/networks/`. Zero or more than one → STOP (ambiguous; the
reference throws rather than guessing).

`AuthConfig.Url` is built from `Network.UrlPathPrefix`, not the Network name. For
generated sites the prefix is `{prefix}vforcesite` (see
`experience-ui-bundle-site-generate/references/configure-metadata-network.md`), so
the file name alone misses default sites. Read the prefix from the same file:

```bash
SITE_PREFIX=$(scripts/derive-site-name.sh --prefix)   # <urlPathPrefix>, else the base name
```

The script trims whitespace, falls back to the base name when the element is absent
or empty, and exits non-zero if the value is not `^[A-Za-z0-9_-]+$`. Use this
`SITE_PREFIX` as the apex `<siteName>` placeholder. The Apex matches `AuthConfig.Url`
path-exactly (ends in `/<prefix>`, or contains `/<prefix>/` or `/<prefix>?`), escaping
LIKE wildcards (`\`, `_`, `%`) and using bind variables; it must yield exactly one row.
Use the plain name (no prefix) only for `Network.Name` lookups (sub-steps 3-4).

## Enablement sequence (mirrors `main()` 2124-2168)

Runs **after** self-registration (step 6) and **before** data import / GraphQL.
Every sub-step is idempotent — run its query first and skip work that already
exists. Substitute `<org>` with the target-org alias throughout. All three config
string values (`communityMemberProfile`, each `authProviderNames` entry,
`communityUserPermset`) MUST be validated against the SOQL-name whitelist before
use in any query/Apex below — reject any value containing `'`, `\`, or a control
char (same guard the permset/self-reg paths use); such a value is a config error.

### 1. Enable "Allow standard external profiles" (`enableExternalProfiles`, 569-617)

An org setting required so SSO registration handlers can create users on standard
community profiles; without it, auth providers return `FIELD_INTEGRITY_EXCEPTION`
on user insert. It deploys via Metadata API (REST/Tooling approaches fail on many
org types), so the `CommunitiesSettings` file needs a minimal throwaway sfdx
project. Read `assets/Communities.settings-meta.xml` (in this skill's directory) and
stage it in a temp dir **under the current project directory**, then run the deploy from
inside it — a staging dir outside the project (such as the default `$TMPDIR`) can fail
with `UnsafeFilepathError`:

```bash
TMP=$(mktemp -d "$PWD/stg.XXXXXX")   # not a bare `mktemp -d`
mkdir -p "$TMP/force-app/main/default/settings"
printf '{"packageDirectories":[{"path":"force-app","default":true}],"sourceApiVersion":"68.0"}' > "$TMP/sfdx-project.json"
cp <skill-dir>/assets/Communities.settings-meta.xml \
   "$TMP/force-app/main/default/settings/Communities.settings-meta.xml"
PROJ="$PWD"; cd "$TMP" && sf project deploy start --target-org <org> --source-dir force-app --json
cd "$PROJ" && rm -rf "$TMP"
```

A deploy warning that the setting is already active is a **non-fatal skip** — the
setting may already be on. Continue to sub-step 2.

### 2. Link Auth Providers to the site `AuthConfig` (`enableAuthProvidersForSite`, 638-833)

Apply `assets/social-login-auth-providers.apex` **verbatim** — do not hand-write
this. Substitute its placeholders: `<siteName>` (the **URL path prefix**, `SITE_PREFIX`
from above — already validated; do not escape it by hand, the Apex escapes and binds
it), `<ProviderNamesList>`
(the whitelisted `authProviderNames` as a comma-separated single-quoted list, e.g.
`'Google', 'My_SAML_Provider'` — identical in both the `IN (...)` clauses and the
requested-name loop), and `<ApiVersion>` (e.g. `62.0`). Then run it as ONE call:

```bash
sf apex run --target-org <org> --file assets/social-login-auth-providers.apex
```

Read the `|DEBUG|` output lines (match `|DEBUG|` only — `sf apex run` echoes the
source, which would otherwise false-positive):

| `|DEBUG|` line | Meaning → action |
|----------------|------------------|
| `ERROR_NO_AUTHCONFIG` | No `AuthConfig` for the site → **fail**: "no AuthConfig found for site `<siteName>`". Publish/activate the site; confirm the prefix matches `SELECT UrlPathPrefix FROM Network`. |
| `ERROR_AMBIGUOUS_AUTHCONFIG:<url1>,<url2>` | More than one `AuthConfig` Url matched the site path → **fail**: "ambiguous AuthConfig for site `<siteName>`: `<url1>`, `<url2>`". Nothing was linked (the check runs before any insert/callout). Ask the user which is correct / clean up the duplicate; do not guess. |
| `ERROR_NO_PROVIDERS` | None of the names resolved → **fail**: none found for those names; create them in Setup first. |
| `MISSING_PROVIDERS:<names>` | Strict subset resolved → **fail**: "some configured auth providers were not found: `<names>`". Nothing was linked (all-or-nothing; the check runs before any insert). Create/fix them or fix the DeveloperName(s) and re-run. |
| `INSERT_FAILED:<name>:<type>:<code>:<body>` | A junction insert failed → **fail** after reporting each; `<code>`/`<body>` explain why. |
| `INSERTED:<name>:<type>` | Newly linked (report `+ <name>`). |
| `ALREADY_LINKED:<name>:<type>` / `ALL_ALREADY_LINKED` | Idempotent skip — already linked; report and continue. |
| `TOTAL_INSERTED:<n>` | Success — `<n>` providers newly linked. |

Matching is **case-insensitive** (SOQL `DeveloperName IN (...)` is), so a stored
name differing only in case is not "missing."

### 3. Add the community member profile to `NetworkMemberGroup` (`addCommunityMemberProfile`, 847-917)

Without it, users created by the SSO registration handler hit `NO_ACCESS: User was
not authorized for the community`. Resolve the Network + Profile Ids, skip if the
membership already exists, else create it (idempotent):

```bash
# Resolve Ids (<siteName> = plain name from derive-site-name.sh, NOT the prefix; <communityMemberProfile> from config)
sf data query --target-org <org> --json \
  --query "SELECT Id FROM Network WHERE Name = '<siteName>'"                 # -> <NetworkId>
sf data query --target-org <org> --json \
  --query "SELECT Id FROM Profile WHERE Name = '<communityMemberProfile>'"   # -> <ProfileId>
# Idempotency check — skip the create if this returns any record
sf data query --target-org <org> --json \
  --query "SELECT Id FROM NetworkMemberGroup WHERE NetworkId = '<NetworkId>' AND ParentId = '<ProfileId>'"
# Create only if absent
sf data create record --target-org <org> --sobject NetworkMemberGroup \
  --values "NetworkId='<NetworkId>' ParentId='<ProfileId>'" --json
```

### 4. (Optional) Assign `communityUserPermset` to community users (`assignPermsetToCommunityUsers`, 929-991)

Only when `communityUserPermset` is configured. Grants `ApiEnabled` so
`getCurrentUser()` (`/chatter/users/me` via `/sf/api/`) works for SSO-created
users. Find active community users who are members of this site's Network, are on
`communityMemberProfile`, and lack the permset; **show the user count and usernames
and get confirmation before assigning** (idempotent; no users yet → skip, not fatal).
`<NetworkId>` is the Network Id resolved from the site name in sub-step 3
(`SELECT Id FROM Network WHERE Name = '<siteName>'`); resolve it first if sub-step 3
was skipped. Without the `NetworkMember` filter the query would also hit same-profile
users of other sites.

```bash
# Resolve the permset Id
sf data query --target-org <org> --json \
  --query "SELECT Id FROM PermissionSet WHERE Name = '<communityUserPermset>'"   # -> <PermSetId>
# Find users on the profile who do NOT already have it
sf data query --target-org <org> --json \
  --query "SELECT Id, Username FROM User WHERE Profile.Name = '<communityMemberProfile>' AND IsActive = true AND UserType IN ('CspLitePortal','CustomerSuccess','PowerCustomerSuccess') AND Id IN (SELECT MemberId FROM NetworkMember WHERE NetworkId = '<NetworkId>') AND Id NOT IN (SELECT AssigneeId FROM PermissionSetAssignment WHERE PermissionSetId = '<PermSetId>')"
# STOP: show the returned count + usernames; assign only after the user confirms.
# For each confirmed user Id, assign (treat DUPLICATE_VALUE as an already-assigned skip)
sf data create record --target-org <org> --sobject PermissionSetAssignment \
  --values "PermissionSetId='<PermSetId>' AssigneeId='<UserId>'" --json
```

## Gotchas

| Symptom | Cause | Fix |
|---------|-------|-----|
| No social-login buttons on the login page | `socialLogin` block absent or step skipped | Add the block and run step 6b; it links providers to the site `AuthConfig` |
| "some configured auth providers were not found: X" | A DeveloperName in `authProviderNames` has no `AuthProvider`/`SamlSsoConfig` record | Create it in Setup first, or fix the DeveloperName. Nothing is linked until all resolve |
| `ERROR_AMBIGUOUS_AUTHCONFIG:<url1>,<url2>` | Two or more `AuthConfig` Urls match the site path | Nothing linked. Identify the correct AuthConfig / remove the stale one, then re-run |
| `no AuthConfig found for site "<name>"` | Site not published/active, or prefix mis-derived | Publish the site; confirm the `--prefix` value matches `SELECT UrlPathPrefix FROM Network` for the site |
| SSO user: `NO_ACCESS: User was not authorized for the community` | `communityMemberProfile` not in `NetworkMemberGroup` | Ensure sub-step 3 ran (profile added to member groups) |
| SSO user insert fails with `FIELD_INTEGRITY_EXCEPTION` | "Allow standard external profiles" org setting off | Ensure sub-step 1 ran (`enableExternalProfiles`) |
| `getCurrentUser()` / `/chatter/users/me` fails for SSO users | Community profile lacks `ApiEnabled` | Set `communityUserPermset` so sub-step 4 assigns API access |
| No social-login buttons in local dev preview (`npm run dev:preview`) even when providers are correctly linked | Local preview runs outside the Experience site guest context, so `/auth/social-login-config` returns no providers (`Site.getBaseUrl()` is blank) | Expected — not a misconfig. Verify on the **published** site login page, not `localhost`. |
