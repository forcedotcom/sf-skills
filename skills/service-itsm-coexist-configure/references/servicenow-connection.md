# Steps 5–9: ServiceNow connection detail

Reference for the "Card step 2 `manageServiceNowConnection`" block in SKILL.md.
Full sub-step walkthroughs for OAuth app, AuthProvider, credentials, portal, consent,
connection and flow deploy.

## Step 5a: ServiceNow OAuth app

If the runner handles ServiceNow themselves, give them these steps and have them
supply the client ID and secret via the `SNOW_OAUTH_CREDS` prerequisite file
([Prerequisites](../SKILL.md#prerequisites)) — never ask for the values in chat:
System OAuth → Application Registry → New → **New Inbound Integration Experience** →
**OAuth - Authorization code grant**; name "Salesforce AI Agent"; untick **Allow
access only to APIs in selected scope**; Redirect URLs = the three URLs below.

If the skill does it (basic auth; **least-privileged ServiceNow user**):

- **Minimum role.** The ServiceNow `oauth_entity` table is gated by the elevated role
  **`security_admin`** (the role that guards OAuth, SAML and certificate tables);
  on modern instances `oauth_admin` is NOT an out-of-box role, so don't ask for it.
  `admin` also works but is overprivileged — ask for `security_admin` first and only
  fall back to `admin` if the runner can't elevate. Before requesting the
  `SNOW_ADMIN_CREDS` prerequisite task, tell the runner exactly what the skill will
  do with those values (one create/update in `oauth_entity`; read-only on
  `sys_dictionary` / `sys_choice` only if the instance's field names differ from
  the defaults). The values come through the prerequisite task, never in chat.
- **Verify the role before you trust it.** Immediately after the runner gives you a
  user, confirm the role is actually granted (and, for `security_admin`, elevated)
  with a single read:
  `GET $SNOW/api/now/table/sys_user_has_role?sysparm_query=user.user_name=<user>^role.nameINsecurity_admin,admin&sysparm_fields=role.name,inherited,state`.
  If no row comes back, stop and tell the runner — don't continue with a user whose
  role is wrong, because the `oauth_entity` POST will fail with a generic 403 that
  looks like a URL/body problem. For `security_admin`, the runner also has to
  **elevate** the role in the ServiceNow UI (user menu → Elevate role) for the
  duration of the session; the API call itself doesn't elevate. If the create in
  sub-case 1 below returns 403 with a `security_admin`-bearing user, that's almost
  always an un-elevated session, not a wrong role.
- **Credential handling.** Keep the password in a `umask 077` file under `/tmp` (one
  `KEY=VALUE` per line, mode 600), `source` it per API call so the password stays in
  the subshell env and never appears in a tool argument, and delete the file at the
  end of Step 5a. Never log the password or echo it back in the chat.
- Check the API works and no Salesforce app exists yet:
  `GET $SNOW/api/now/table/oauth_entity?sysparm_query=nameLIKESalesforce&sysparm_fields=sys_id,name,client_id,redirect_url,active`.
- Field names, if the instance differs: `GET $SNOW/api/now/table/sys_dictionary?sysparm_query=name=oauth_entity`
  and `GET $SNOW/api/now/table/sys_choice?sysparm_query=name=oauth_entity^element=<field>`.
- **Three sub-cases** for the query result:
  1. No existing app → create:
     ```http
     POST $SNOW/api/now/table/oauth_entity
     {"name":"Salesforce AI Agent","type":"client","inbound_grant_type":"authz_code",
      "client_type":"integration_as_a_user","scope_restriction_status":"unrestricted",
      "client_secret":"<openssl rand, 40 alphanumeric>","redirect_url":"<URL 1>","active":"true"}
     ```
     → HTTP 201. Read `client_id` (32 chars, generated) and `sys_id` from the response.
     `client_secret` is a password2 field and can't be read back, so keep the value you
     generated (umask 077 file). `active` must be the STRING `"true"`, not the boolean.
  2. Existing app whose `redirect_url` already includes this org's 18-char ID → reuse
     as-is. Require the existing secret via the `SNOW_OAUTH_CREDS` prerequisite
     ([Prerequisites](../SKILL.md#prerequisites)); ServiceNow won't return it, and asking for
     it in chat is disallowed.
  3. Existing app whose `redirect_url` points to a DIFFERENT org (common on shared
     ServiceNow dev instances like `dev494146`) → one branch choice for the runner
     (this IS allowed — it's the action choice, not the secret): reset secret +
     rewrite redirects for this org, reuse with the existing secret (supplied via
     `SNOW_OAUTH_CREDS`), or create a second OAuth entity. Default recommendation
     is reset (the old org can re-run this skill later to re-reset for itself).
     To reset + rewrite:
     ```http
     PATCH $SNOW/api/now/table/oauth_entity/<sys_id>
     {"client_secret":"<new>", "redirect_url":"<URL1>,<URL2>,<URL3>", "active":"true"}
     ```

**Redirect URLs.** Register all three, comma-separated, in `oauth_entity.redirect_url`
(`PATCH $SNOW/api/now/table/oauth_entity/<sys_id>`). Add the third after Step 6.

1. `https://<login host>/services/authcallback/<18-char org id>/ServiceNow_OAuth`.
   This is the one that matters, and the one used when an agent link starts on the org
   domain. It **must use the 18-char org ID** (`AuthCallbackServlet.getDomainUrl` uses
   `idTo18`); a 15-char ID fails with "redirect uri is invalid".
2. `https://<My Domain>/services/authcallback/ServiceNow_OAuth` (no org ID). Used by
   flows started from My Domain.
3. `<site URL>/services/authcallback/ServiceNow_OAuth`, e.g.
   `https://<site host>/employeeportal/services/authcallback/ServiceNow_OAuth`. Used by
   portal-started flows.

## Step 5b: AuthProvider `ServiceNow_OAuth`

Fill [assets/templates/authprovider/package.xml](../assets/templates/authprovider/package.xml) and the matching [`ServiceNow_OAuth.authprovider`](../assets/templates/authprovider/authproviders/ServiceNow_OAuth.authprovider) (OpenIdConnect, consumer
key/secret from 5a, authorize `$SNOW/oauth_auth.do`, token `$SNOW/oauth_token.do`),
copy it to a temp dir, hand the tmpdir to the `platform-metadata-deploy` skill with
`--wait 10` against the ORG alias, then **delete the temp copy**.

## Step 5c: ExternalCredential, NamedCredential, PermissionSet

Fill [assets/templates/credentials/package.xml](../assets/templates/credentials/package.xml) (with the external/named-credential and permissionset files under it) with the ServiceNow URL and
deploy it in one `--metadata-dir` deploy. It holds:
- ExternalCredential `ServiceNow_OAuth_Per_User`: protocol `Oauth`, AuthProvider
  `ServiceNow_OAuth`, PerUserPrincipal `ServiceNow_User` (sequence 1), AuthParameter `Scope=useraccount`.
- NamedCredential `ServiceNow_OAuth_Per_User` (same name as the EC): SecuredEndpoint,
  URL = ServiceNow base URL, authentication = the EC, generate authorization header, callouts enabled.
- PermissionSet `ServiceNow_OAuth_Per_User_Access` with principal access
  `ServiceNow_OAuth_Per_User-ServiceNow_User`.

Then:
```bash
sf org assign permset -n ServiceNow_OAuth_Per_User_Access -o $ORG
sf api request rest "/services/data/v68.0/named-credentials/external-credentials/ServiceNow_OAuth_Per_User" -o $ORG
```
Expect principal `ServiceNow_User`, PerUserPrincipal, `authenticationStatus: NotConfigured`
(until Allow Access), relatedNamedCredentials `[ServiceNow_OAuth_Per_User]`.

**Ask about extra users now, not at the end.** Right after the admin assignment
succeeds, ask the runner: "Admin has been added to `ServiceNow_OAuth_Per_User_Access`.
Do you want to add any other users? If yes, give me their email addresses." Reasking at
the very end of the card setup (the old Step 14 position) led runners to forget — it's
cleaner to surface the extra-user flow where the permission set is actually being
managed. Follow the recipe in [Step 15](../SKILL.md#step-15-more-users-optional). If the runner
says no, skip it and continue to Step 6. Either way, this is not blocking the card; the
runner can always come back to Step 15 later.

## Step 6: Agentforce Employee Portal (before Allow Access)

Employee (UEL) users can't log in to the org, only to the portal, so the OAuth
return to Salesforce goes through portal credentials. Skip creation if a live
Agentforce Employee Portal already exists (`SELECT Id, Name, UrlPathPrefix, Status FROM Network`).

1. Templates: `GET /services/data/v68.0/connect/communities/templates`. Use
   "Agentforce Employee Center".
2. Create:
   ```http
   POST /services/data/v68.0/connect/communities
   {"name":"Agentforce Employee Portal","urlPathPrefix":"employeeportal",
    "templateName":"Agentforce Employee Center","description":"Employee portal for ServiceNow per-user OAuth"}
   ```
   → `{jobId}`. Poll `SELECT Status, Error FROM BackgroundOperation WHERE Id='<jobId>'`
   until Complete (~1 min). Read the Network ID and `siteUrl`. The Network's
   `UrlPathPrefix` becomes `employeeportalvforcesite`; the site URL keeps `/employeeportal`.
   The admin profile is a member by default.
3. Publish: `POST /connect/communities/<networkId>/publish` with `{}` → jobId. Poll
   BackgroundOperation until Complete (~2 min).
4. Activate: retrieve the Network metadata (hand
   `-m "Network:Agentforce Employee Portal"` to `platform-metadata-deploy`'s retrieve
   path), set `<status>Live</status>`, then deploy the tmpdir back through
   `platform-metadata-deploy`. **Wait for the publish job to finish first**, or the
   deploy fails with "unable to obtain exclusive access to this record". Check: the
   site URL answers 301 → `/employeeportal/`.
5. Add redirect URL 3 (portal) to the ServiceNow app. On test1 orgs the site host
   follows a deterministic pattern — `<myDomain>.my.pc-rnd.salesforce.com` →
   `<myDomain>.my.pc-rnd.site.com`, keeping the `urlPathPrefix` you passed (not the
   `vforcesite` suffix that Network.UrlPathPrefix carries). You can therefore pre-register
   all three redirect URLs in Step 5a and skip a second PATCH here; just verify after
   portal creation by comparing to `siteUrl` from the community GET.
6. Tell the runner to check their inbox. On test orgs, a Salesforce QA-support mailer sends
   "Your organization has requested to change the sender email address for Agentforce
   Employee Portal emails". It verifies the Network `emailSenderAddress` (defaults to
   the admin's email), and the link expires after 72 hours. It doesn't block OAuth,
   the connection or the flows; it's only needed for portal emails (welcome, password reset).

## Step 7: Admin Allow Access (human step)

This is OAuth consent by design and can't be scripted. Don't build an authorization
URL by hand; give the runner these UI steps and wait for them to confirm:

1. Log in to the org as the admin → **Settings → External Credentials**
   (`/lightning/settings/personal/ExternalCredentials/home`).
2. **Allow Access** on `ServiceNow_OAuth_Per_User`.
3. Log in to ServiceNow in the pop-up and click **Allow**.
4. Back in Salesforce, log in with portal credentials (for the admin, the same as the org login).

Verify:
- `GET /services/data/v68.0/named-credentials/external-credentials/ServiceNow_OAuth_Per_User`
  → principal `ServiceNow_User` `authenticationStatus: Configured`.
- Live callout as the admin (`sf apex run -o $ORG`):
  ```apex
  HttpRequest r = new HttpRequest();
  r.setMethod('GET');
  r.setEndpoint('callout:ServiceNow_OAuth_Per_User/api/now/table/sys_user?sysparm_query=sys_id=javascript:gs.getUserID()&sysparm_fields=user_name');
  HttpResponse s = new Http().send(r);
  System.debug(s.getStatusCode() + ' ' + s.getBody());
  ```
  Expect HTTP 200 with the runner's ServiceNow `user_name`.

## Step 8: ServiceNow connection (BYOC on the per-user NamedCredential)

The ServiceNow connector (`GET /services/data/v68.0/external-connectivity/connectors/Servicenow`)
offers only `Basic` and `OAuth2ClientCredentials` as standard auth types. Neither
is per-user, so use **BYOC** (bring-your-own-credential) on the existing
NamedCredential — the External Connectivity API registers the connection against
that NC without allocating a new one.

- Optional pre-check: `GET /services/data/v68.0/external-connectivity/connections/named-credentials/ServiceNow_OAuth_Per_User`
  → protocol "OAuth 2.0", principal ServiceNow_User, ncType SecuredEndpoint.
- Create:
  ```http
  POST /services/data/v68.0/external-connectivity/connections
  {"name":"ServiceNowCoexist","description":"ServiceNow per-user OAuth (BYOC) for ITSM Coexist",
   "connectorDeveloperName":"Servicenow","connectionType":"BYOC",
   "connectionParameters":{"namedCredentialName":"ServiceNow_OAuth_Per_User"}}
  ```
  → `{"developerName":"ServicenowServiceNowCoexist"}` (connector name + `makeValidDeveloperName(name)`).
- Test: `POST /services/data/v68.0/external-connectivity/connections/ServicenowServiceNowCoexist/test`
  with `{}` → `established:true`. It runs as the caller, so Step 7 must be done.
- The ESR's `Status` shows `Incomplete`. That's normal for connector ESRs and says
  nothing about connection health.

## Step 9: deploy-coexist-flows

```http
POST /services/data/v68.0/connect/service-itsm/deploy-coexist-flows
{"connectionReference":"ServicenowServiceNowCoexist"}
→ {"success":true,"results":[],"errorMessage":null}     (async)
```

- Poll `GET $D/service-cloud-itsm-coexist/configuration` and find the object with
  `coexstFlowDeployStatus` until it's `COMPLETED` and
  `coexstDeployedConnectorApiName` is the connection (~2 min). The value comes from
  the org value `CoexstSnowFlowDeployStatus`.
- Verify: `sf data query --use-tooling-api -q "SELECT DeveloperName, ActiveVersion.VersionNumber FROM FlowDefinition WHERE LastModifiedDate = TODAY"`.
  Expect all flows from the Coexist flow template to be active. The org deploys the
  template from its own release, so a newer source tree can list flows the org
  doesn't have yet. The current template lists ~19 flows including
  `CheckExternalCredentialAuthorization` and the three `Snow*EventIngestion` flows.
  Spot check: `CreateServiceNowIncident`'s
  `Servicenow.CreateIncident` action references the connection.
- If the deploy stalls on one flow (seen once with `SnowIncidentIngestion`), report
  which flows are missing; don't redeploy blindly.
- Recalculate `manageServiceNowConnection` (see [Card ticks](../SKILL.md#card-ticks)) → 2/6.

Continue straight to Step 10 — the upfront approval in Rule 2 covers building
the agent. The runner can still redirect you before the create call if they
want a custom agent script, but don't prompt them to; mention in the final
report what script was used (template default vs. custom).
