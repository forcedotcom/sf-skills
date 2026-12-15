# Authoring ExternalClientApp + PermissionSet (ECA/PermSet)

Referenced from [../SKILL.md](../SKILL.md) - "Naming `externalClientApp`/`permissionSet` with the developer." That step in the main workflow tells the developer *what decision* to make (author locally vs. use an existing org object) and to ask before inventing a name; this reference is where the actual `ExternalClientApplication` and `PermissionSet` metadata gets authored once that decision is made, plus where a publish-time failure tied to either gets diagnosed.

## When this applies

Pull this in when:

- "This operation needs `user-plus` - what do I actually have to set up for that?"
- "Deploy/publish failed complaining about the external client app name."
- "I added `permissionSet` to my `api-spec.yaml` but the elevated access isn't taking effect."
- "Does an External Client App already exist for this, or do I need to create one?"
- The compute app's business logic calls back into the invoking org (any operation doing more than a trivial read) - offer to walk through this reference, don't require it up front for every service.

Not for deploying (`sf project deploy start`) - that's [../../compute-deploy/SKILL.md](../../compute-deploy/SKILL.md)'s job, and it's what actually publishes this metadata plus the External Service to the org. Not for the post-deploy step of assigning a permission set to end users in Setup - that's a manual admin action, not something this reference or any CLI command performs.

## What to do

### 1. Confirm the authorization mode actually needs this

Only `user` and `user-plus` modes are supported in Compute today (`authorized-user` isn't available - see [../SKILL.md](../SKILL.md)). Every mode needs an `externalClientApp` - even plain `user` mode requires one, since without it no token is minted for the app's data-API calls at all. Only `user-plus` additionally needs a `permissionSet`. Confirm which mode the operation in question is using before deciding whether a `PermissionSet` needs authoring at all.

### 2. Determine whether the External Client App (and, for user-plus, the Permission Set) already exists

Ask the developer, don't assume:

1. **Does an `ExternalClientApplication` already exist in the target org for this app?** If yes, get its exact API name - it must match `externalClientApp` in `api-spec.yaml` character-for-character (case-sensitive). If the developer isn't sure, this is an org-metadata lookup (Setup > External Client Apps, or a Metadata API/Tooling query against `ExternalClientApplication` in the target org) - don't guess or invent a name.
2. **For `user-plus`, same question for the `PermissionSet`.** Ask what elevated access it needs to grant (which fields/objects/actions the base `user`-mode profile doesn't already cover) rather than guessing scope.
3. If either doesn't exist yet, ask whether the developer wants it **authored as local metadata** in this project (deployed later by [../../compute-deploy/SKILL.md](../../compute-deploy/SKILL.md) alongside the app) or **created directly in Setup** by an admin, with the name handed back for `api-spec.yaml`. Either path works; don't default to one without asking.

### 3. Author the local metadata (if that's the chosen path)

This is local-file authoring only - it never calls the Metadata/Tooling API against a live org itself; deploying these files to the org is [../../compute-deploy/SKILL.md](../../compute-deploy/SKILL.md)'s job, same as any other metadata component in the app's source tree.

**An AppLink-capable ECA requires four metadata files.** The scaffold step (`generate.py --contact-email <email>`) writes all four automatically. If authoring by hand, create each file below in the matching directory under `force-app/main/default/`.

**File 1: `externalClientApps/<Name>.eca-meta.xml`**
```xml
<?xml version="1.0" encoding="UTF-8"?>
<ExternalClientApplication xmlns="http://soap.sforce.com/2006/04/metadata">
    <contactEmail>owner@example.com</contactEmail>
    <distributionState>Local</distributionState>
    <isProtected>false</isProtected>
    <label>MyAppLinkExternalClientApp</label>
</ExternalClientApplication>
```

**File 2: `extlClntAppGlobalOauthSets/<Name>.ecaGlblOauth-meta.xml`**
```xml
<?xml version="1.0" encoding="UTF-8"?>
<ExtlClntAppGlobalOauthSettings xmlns="http://soap.sforce.com/2006/04/metadata">
    <callbackUrl>https://localhost</callbackUrl>
    <externalClientApplication>MyAppLinkExternalClientApp</externalClientApplication>
    <isConsumerSecretOptional>false</isConsumerSecretOptional>
    <isPkceRequired>true</isPkceRequired>
    <isSecretRequiredForRefreshToken>true</isSecretRequiredForRefreshToken>
    <label>MyAppLinkExternalClientApp Global OAuth</label>
</ExtlClntAppGlobalOauthSettings>
```

**File 3: `extlClntAppOauthSettings/<Name>_oauth.ecaOauth-meta.xml`**
```xml
<?xml version="1.0" encoding="UTF-8"?>
<ExtlClntAppOauthSettings xmlns="http://soap.sforce.com/2006/04/metadata">
    <commaSeparatedOauthScopes>Basic, Api, RefreshToken</commaSeparatedOauthScopes>
    <externalClientApplication>MyAppLinkExternalClientApp</externalClientApplication>
    <isFirstPartyAppEnabled>false</isFirstPartyAppEnabled>
    <label>MyAppLinkExternalClientApp_oauth</label>
</ExtlClntAppOauthSettings>
```

**File 4: `extlClntAppOauthPolicies/<Name>_oauthPlcy.ecaOauthPlcy-meta.xml`**
```xml
<?xml version="1.0" encoding="UTF-8"?>
<ExtlClntAppOauthConfigurablePolicies xmlns="http://soap.sforce.com/2006/04/metadata">
    <commaSeparatedProfile>Standard User,System Administrator</commaSeparatedProfile>
    <externalClientApplication>MyAppLinkExternalClientApp</externalClientApplication>
    <ipRelaxationPolicyType>Enforce</ipRelaxationPolicyType>
    <isClientCredentialsFlowEnabled>false</isClientCredentialsFlowEnabled>
    <isGuestCodeCredFlowEnabled>false</isGuestCodeCredFlowEnabled>
    <isTokenExchangeFlowEnabled>false</isTokenExchangeFlowEnabled>
    <label>MyAppLinkExternalClientApp_oauthPlcy</label>
    <permittedUsersPolicyType>AdminApprovedPreAuthorized</permittedUsersPolicyType>
    <refreshTokenPolicyType>SpecificLifetime</refreshTokenPolicyType>
    <refreshTokenValidityPeriod>365</refreshTokenValidityPeriod>
    <refreshTokenValidityUnit>Days</refreshTokenValidityUnit>
    <requiredSessionLevel>STANDARD</requiredSessionLevel>
</ExtlClntAppOauthConfigurablePolicies>
```

The ECA's API name (`<Name>` in each filename) is what must match `externalClientApp` in `api-spec.yaml` exactly. File 4 deliberately lists no `commaSeparatedPermissionSet`: the platform permission sets it used to name are internal or OrgFarm-only and don't exist in most orgs, so naming them fails the deploy. File 2 (`extlClntAppGlobalOauthSets`) is also required — without it the ECA deploys but the OAuth consumer key is never minted and token exchange fails. Do not add `isNamedUserJwtEnabled` to File 4; it is not valid at API v67+ and causes a deploy error.

**`PermissionSet`** for `user-plus` (session-based - this is what makes it a *session*-based permission set, distinct from an ordinary always-on one):
```xml
<?xml version="1.0" encoding="UTF-8"?>
<PermissionSet xmlns="http://soap.sforce.com/2006/04/metadata">
    <label>MyAppLinkPermSet</label>
    <description>Session-based elevated access for <ServiceName>'s user-plus operations.</description>
    <hasActivationRequired>true</hasActivationRequired>
    <!-- fieldPermissions / objectPermissions / userPermissions entries for the
         specific elevated access this operation needs go here - ask the developer
         what's actually required rather than inventing a grant list. -->
</PermissionSet>
```
`hasActivationRequired = true` is the field that makes this a session-based permission set - omitting it (or leaving it `false`) produces an always-on permission set instead, which is a materially different (and broader) grant than `user-plus` is meant to provide. **Never write the specific field/object/user permissions into this file from a guess** - ask the developer exactly what the operation needs elevated access to, the same way [../SKILL.md](../SKILL.md)'s own workflow asks rather than assumes.

### 4. Keep the name wired correctly into `api-spec.yaml`

Whichever names were resolved in step 2 (existing or newly authored), confirm they're exactly what's in the operation's `x-sfdc.heroku.authorization` block:
```yaml
x-sfdc:
  heroku:
    authorization:
      externalClientApp: 'MyAppLinkExternalClientApp'
      permissionSet: 'MyAppLinkPermSet'   # user-plus only
```
A mismatch here (a typo, or a rename on one side without updating the other) is the most common cause of a publish-time authorization failure - check this first when troubleshooting.

### 5. Diagnose a publish-time or elevation failure

| Symptom | Likely cause | What to check |
|---|---|---|
| Deploy/publish fails referencing the external client app name | `externalClientApp` in `api-spec.yaml` doesn't exactly match the `ExternalClientApplication`'s real API name in the target org (case-sensitive) | Compare the spec value against the org's actual metadata; fix whichever side is wrong |
| `user-plus` operation behaves as if it's plain `user` mode (elevated access not applying) | The permission set hasn't been assigned to the invoking user post-deploy, or a local test isn't activating the session-based permission set | For a real org invocation: confirm an admin completed the manual "assign permission set to users" step ([../SKILL.md](../SKILL.md) covers this). For local testing: confirm the invocation script activated the session-based permission set (see [testing-and-local-invocation.md](testing-and-local-invocation.md) for the activation step) |
| `permissionSet` set without `externalClientApp` | Not a valid combination - `externalClientApp` is required whenever `permissionSet` is set | Add `externalClientApp` to the same authorization block |
| Elevated access is broader than the operation needs | Permission set was authored with a guessed grant list instead of the operation's actual requirement | Re-confirm the exact fields/objects/actions needed with the developer and narrow the permission set accordingly |

## Guardrails

- **Local-only, non-mutating.** This authors local metadata files; it never calls the Metadata/Tooling API against a live org itself. Deploying what it authors is [../../compute-deploy/SKILL.md](../../compute-deploy/SKILL.md)'s job.
- **Never invent an `ExternalClientApplication` or `PermissionSet` name, or a permission set's grant list.** Always ask the developer - see steps 2 and 3.
- **`hasActivationRequired` must be explicit and true for any permission set meant to back `user-plus`** - don't author a permission set for this purpose without it.
- **Never mention or suggest `authorized-user` mode** - not available in Compute yet.
- **The post-deploy "assign permission set to users" step is a manual admin action this reference does not perform** - tell the developer this directly rather than attempting it.
- **Never surface "Heroku" in user-facing prose.**

## References

- External Client Apps for AppLink: https://devcenter.heroku.com/articles/heroku-applink-eca
- AppLink user modes (`user`/`user-plus`/`authorized-user`): https://devcenter.heroku.com/articles/heroku-applink-user-modes
- OpenAPI spec configuration for AppLink (`x-sfdc.heroku.authorization`): https://devcenter.heroku.com/articles/openapi-spec-heroku-applink
- `ExternalClientApplication` metadata type: https://developer.salesforce.com/docs/atlas.en-us.api_meta.meta/api_meta/meta_externalclientapplication.htm
- `PermissionSet` metadata type (`hasActivationRequired`): https://developer.salesforce.com/docs/atlas.en-us.api_meta.meta/api_meta/meta_permissionset.htm
