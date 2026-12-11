---
name: service-itsm-coexist-configure
description: "Set up ITSM Coexist (ServiceNow) on a provisioned org (OrgFarm, sandbox or production) by walking the SF Go \"ITSM Coexist\" card through the sf CLI and REST APIs: IT Service enablement, the Coexist card, per-user OAuth (BYOC) to ServiceNow, the Agentforce Employee Portal, the ServiceNow connection, deploy-coexist-flows, the ServiceNow IT Assistance agent, Salesforce catalog items and notifications, then the Data Cloud ServiceNow connection and the ServiceNow knowledge / catalog data kits, checked with a live agent query. Use when the user wants to set up co-exist on an org, finish the Coexist SF Go card, connect an org to ServiceNow with per-user OAuth (BYOC), or hand a fresh org to ITSM Coexist."
metadata:
  version: "1.0"
  domains: ["Service"]
  relatedSkills:
    - "platform-metadata-deploy"
  cliTools:
    - tool: ["sf"]
      semver: ">=2.0.0"
    - tool: ["jq"]
      semver: ">=1.6.0"
    - tool: ["python3"]
      semver: ">=3.10.0"
allowed-tools: Read AskUserQuestion Bash
---

# ITSM Coexist setup through the SF Go card

This skill runs every step of the SF Go **ITSM Coexist** card
(`service-cloud-itsm-coexist`) without the Setup UI wherever an API exists. Only
two steps need a human: adding the license in BT License Editor, and the OAuth
consent ("Allow Access") in a browser.

All calls go through `sf api request rest` against API **v68.0**
(`.../steps/progress` is stable v67–v69). In examples, `$ORG` is the admin
username (not an alias — `~/.sfdx/alias.json` can be rewritten), and
`$D=/services/data/v68.0/connect/setup/discovery/feature`. `sf api request`
prints a beta warning on stderr — use `2>/dev/null` (not `2>&1`) before
piping to `jq`. For payloads >few KB (e.g. the ~170 KB agent script), pass
via `--body @/path/to/file.json` to avoid shell quoting / `argv` limits.

Metadata API work (deploys, retrieves) delegates to the
`platform-metadata-deploy` skill — it owns dry-run, validate→quick-deploy,
wait/resume, and `DeployRequest` polling. Long deploys (e.g. Teams
`IncidentMgmt` ~18 min) can hit `ClientTimeoutError` before the server
finishes; don't retry blindly — poll `DeployRequest` via tooling SOQL and
resume with the same `deployId` rather than kicking a new deploy. Run long
calls one at a time, wrapped in `timeout`; chaining retrieve + REST calls
has been killed (exit 137).

[`scripts/card.sh`](scripts/card.sh) wraps the card calls (status, progress,
tick, recalculate). `assets/templates/` holds AuthProvider, EC/NC/PermSet,
Chatter, notification-channel, Teams and Data Cloud beta-connector metadata
(each folder is a `--metadata-dir` deploy); `assets/templates/datakits/`
holds the data kit JSON bodies. Fill `${SNOW_URL}`, `${SNOW_CLIENT_ID}`,
`${SNOW_CLIENT_SECRET}` with `envsubst` (the notification template uses
`__SLACK__` / `__TEAMS__` instead) before deploy. Rename files/members if
the runner chose other names.

## References

Detailed walkthroughs for the long sub-steps live alongside this skill under `references/`:

- [`references/servicenow-connection.md`](references/servicenow-connection.md) — Steps 5a–9 detail (OAuth app, AuthProvider, EC/NC/PermSet, portal, Allow Access, BYOC connection, deploy-coexist-flows).
- [`references/agent-build-activate.md`](references/agent-build-activate.md) — Step 10 build + publish and Step 11 activate + smoke test for the ServiceNow IT Assistance agent.
- [`references/catalog-notifications.md`](references/catalog-notifications.md) — Step 12 Salesforce catalog items and Step 13 notifications.
- [`references/data-cloud-kits.md`](references/data-cloud-kits.md) — Step 14 Data Cloud ServiceNow connection, the two data kits, DMO/index checks, and the live agent query.

## Rules

Full rule bodies: [`references/orchestration-rules.md`](references/orchestration-rules.md).

1. **Tick each card step as soon as it is done** (see [Card ticks](#card-ticks)).
   Don't batch ticks.
2. **One approval up front, then run seamlessly.** Right after inputs are
   collected in Step 0, show the full list of org-wide / hard-to-undo actions
   and ask one question: proceed or stop. Mid-run `AskUserQuestion` is only
   allowed for a true branch choice the runner alone can make. Ask about the
   action, not the step number.
3. **No mid-run status reports.** Transient one-line progress updates only
   (see Rule 6). The final report at the end of the run is the only summary.
4. **Never write secrets to the repo or the chat.** Keep the ServiceNow admin
   password and the OAuth client secret in `umask 077` files under `/tmp`;
   delete the AuthProvider metadata file after deploy (contains the secret).
5. **Never invent names.** Use the defaults in [Inputs to collect](#inputs-to-collect)
   unless the runner gives others; read real values (org ID, My Domain, site
   URL) from the org.
6. **Keep long-running work visible without being noisy.** For any poll loop
   >~2 min (kit deploys, portal publish, flow deploy, agent activation, long
   BackgroundOperations): one line at kickoff, one line per state change, one
   heartbeat per 10 idle min, one line on terminal. Never
   `AskUserQuestion` from a progress line.

## Prerequisites

Secrets never go in chat. The runner places each credential in a `umask 077`
`/tmp` file (mode 600, `KEY=VALUE` per line) and tells the skill the path;
the skill `source`s it per API call, deletes it after the step that used it.

| Prerequisite | Needed when | Shape |
|---|---|---|
| `SNOW_OAUTH_CREDS` | Runner owns the ServiceNow OAuth app (Step 5a sub-case 2/3), or wants to pre-seed a secret in sub-case 1. | `SNOW_CLIENT_ID=<32-char>`, `SNOW_CLIENT_SECRET=<40-alnum>`. |
| `SNOW_ADMIN_CREDS` | Skill creates the ServiceNow OAuth app (Step 5a sub-case 1). ServiceNow user with elevated `security_admin`. | `SNOW_USER`, `SNOW_PASSWORD`. |
| `SNOW_INTEGRATION_CREDS` | Step 14b data kit bulk integration; defaults to `SNOW_ADMIN_CREDS`. | `SNOW_USER`, `SNOW_PASSWORD`. |

Ask for the path, never the values. Confirm `test -s <path> && chmod 600 <path>` before sourcing.

## Inputs to collect

| Input | How to get it |
|---|---|
| Org instance URL, admin username | From runner. Parse `frontdoor.jsp?sid=…` if pasted. |
| Session | See [Step 0](#step-0-authenticate). |
| ServiceNow instance URL | Ask open-endedly: "What's your ServiceNow instance URL?" Don't suggest a default (leaks internal context). Accept `https://<company>.service-now.com`. |
| Who creates the ServiceNow OAuth app | Ask: "Should I create the OAuth app in ServiceNow?" Yes → needs `SNOW_ADMIN_CREDS` (user with elevated `security_admin`, not `admin`). No → runner supplies `SNOW_OAUTH_CREDS`. Never ask for client ID/secret in chat. |
| Who creates the Salesforce credentials | Same question for AuthProvider / EC / NC. Default: the skill does it. |
| Extra principal users | Optional, end-of-run: "Add more users to the principal permission set?" |
| Catalog items | Ask in Step 12: "Enable Salesforce catalog items?" |
| ServiceNow integration user | Step 14 data kits. Needs `SNOW_INTEGRATION_CREDS`; default to `SNOW_ADMIN_CREDS`. |
| Data kits | Ask in Step 14: "Install `ServiceNow_Knowledge_Article_Data_Kit` and `ServiceNow_Service_Catalog_Data_Kit`?" |

Default names:

| Object | Name |
|---|---|
| AuthProvider (URL suffix) | `ServiceNow_OAuth` |
| ExternalCredential = NamedCredential (must be the same name) | `ServiceNow_OAuth_Per_User` |
| Per-user principal | `ServiceNow_User` |
| PermissionSet | `ServiceNow_OAuth_Per_User_Access` |
| Portal | `Agentforce Employee Portal`, path prefix `employeeportal` |
| Connection name → ESR developer name | `ServiceNowCoexist` → `ServicenowServiceNowCoexist` |
| Data-kit connection → ESR developer name | `ServiceNowCoexistData` → `ServicenowServiceNowCoexistData` |
| Data kits | `sfm_ServiceNow_Knowledge_Article_Data_Kit`, `sfm_ServiceNow_Service_Catalog_Data_Kit` (list via `GET /ssot/data-kits`; `sfm_` prefix is real) |
| Agent | `ServiceNow IT Assistance` (template `svc_coex_intel__ServiceNowITAssistance`) |

## Card reference

- Feature: SF Go card **ITSM Coexist** (`service-cloud-itsm-coexist`). Available when
  the org has the IT Services Coexist license; enabled when the `CoexistFeatureEnabled`
  org preference is on.
- The card exposes 6 steps (see table below). Enabling the card runs the `enableCoexistAutomation`
  step, which sets `orgPreference.CoexistFeatureEnabled`.

| # | Step API name | UI | Kind | Skill step |
|---|---|---|---|---|
| 1 | `enableCoexist` | URL → `service-cloud-agentforce-for-itsm` page | user-set | 4 |
| 2 | `manageServiceNowConnection` | `setup_service_itsm:serviceNowConnectionModal` | **system-computed** | 5–9 |
| 3 | `buildServiceNowAgent` | `runtime_service_itsm:coexistInstallAgentsModal` | user-set | 10 |
| 4 | `activateServiceNowAgent` | `runtime_service_itsm:coexistActivateAgentsModal` | user-set | 11 |
| 5 | `enableServiceCatalogItems` | `setup_service_itsm:serviceCatalogTemplatesModal` | user-set | 12 |
| 6 | `configureNotifications` | URL → `service-cloud-itsm-notification` page | user-set | 13 |

## Card ticks

- **Read**: `GET $D/service-cloud-itsm-coexist/configuration` (per-step) /
  `/configuration/progress` (`completedSteps`/`totalSteps`). Per-step detail
  via `POST /configuration/steps/progress` with `{"stepApiNames":[...]}`
  (POST-only).
- **User-set steps**: `PUT /configuration/step/<step>/progress` with
  `{"isComplete":true}` (empty body on success).
- **System-computed `manageServiceNowConnection`**: PUT fails
  (`INSUFFICIENT_ACCESS`). Trigger with
  `POST /configuration/step/manageServiceNowConnection/progress/actions/calculation`
  and body `{}`. Expect `isComplete:true`,
  `systemStatusMessage "Connected to ServiceNow."`.

```bash
scripts/card.sh progress                      # completedSteps / totalSteps + each step
scripts/card.sh tick enableCoexist            # user-set step
scripts/card.sh recalc manageServiceNowConnection
```

## Step 0: Authenticate

- Prefer an existing CLI login (`sf org display -o $ORG`). If you have a session ID
  (frontdoor `sid`), register it:
  `SF_ACCESS_TOKEN=<sid> sf org login access-token --instance-url <instance> --no-prompt`.
- If the runner pastes a full frontdoor URL
  (`https://<instance>/secur/frontdoor.jsp?sid=<sid>`), parse both pieces in one shot:
  `INSTANCE=$(echo "$URL" | sed -nE 's#(https?://[^/]+)/.*#\1#p')` and
  `SID=$(echo "$URL" | sed -n 's/.*sid=\([^&]*\).*/\1/p')`. The sid is URL-encoded safe
  (no `%` escaping needed). Then feed both to `sf org login access-token`.
- SOAP partner `login()` works only on API v64.0 and below (v65+ returns
  `INVALID_OPERATION`): `POST https://<login host>/services/Soap/u/64.0`,
  header `SOAPAction: login`. Take `sessionId` + instance from `serverUrl`.
- Keep the sid in a `umask 077` temp file (no refresh token — re-login on expiry).
- Login host: `login.test1.pc-rnd.salesforce.com` for OrgFarm/test1,
  `login.salesforce.com` for production. Sandbox host unconfirmed — ask the
  runner (likely `test.salesforce.com`).
- Read org ID: `sf data query -q "SELECT Id FROM Organization" -o $ORG`.

## Step 1: License (manual, BT License Editor)

License objects aren't API-createable, so this stays a human step: ask the
runner to add `ITServicesCoexistAddOn` in BT License Editor (it brings the
`ITServicesCoexist` license → `orgPermission.ItServicesCoexist`) and say
when it's saved.

Also confirm these add-ons (setup-doc prerequisites):
- **FlowIntegrationAddOn**: `SELECT MasterLabel, Status, TotalLicenses FROM PermissionSetLicense WHERE DeveloperName = 'FlowIntegrationUserPsl'` Active.
- **AiAsstItSrvcEmployees** (needed in Step 3b).
- **MultichannelNotificationsAddOn** (needed in Step 13).

## Step 2: Check the license landed (read-only)

```http
GET $D/service-cloud-itsm-coexist/status
GET $D/service-cloud-itsm-coexist/automation/status
```

- Card not available → the license isn't there yet.
- `status: NOT_ENABLED` → the IT Services Coexist license is present.
- `enableBlockedReasons: [{type: IT_SERVICE_NOT_ENABLED}]` → do Step 3 first.

## Step 3: Enable IT Service (`service-cloud-itsm-setup`)

`POST $D/service-cloud-itsm-setup/enable` with body `{}` → HTTP 201 `{"success": true}`.
The endpoint is marked `sfdc-ui`, but plain REST accepts it. It's synchronous:
`GET $D/service-cloud-itsm-setup/status` shows `ENABLED` right away. Skip if
already ENABLED. Its own card steps are UI guidance only; leave them.

## Step 3a: Enable the Coexist card (`service-cloud-itsm-coexist`)

`POST $D/service-cloud-itsm-coexist/enable` with body `{}` → HTTP 201. Synchronous:
`/status` = ENABLED and `/automation/status` shows `enableCoexist` = Completed
(sets `CoexistFeatureEnabled`). Progress is now 0/6.

## Step 3b: Enable IT Service Employee Agent (right after 3a)

Run this before any card step: the Coexist agent topics need the
Agentforce-for-Employees capability enabled on the org.

- `GET $D/service-cloud-it-service-employee-agent/status` should be NOT_ENABLED
  with no blockers. A blocker means the `AiAsstItSrvcEmployees` license or IT Service is missing.
- `POST $D/service-cloud-it-service-employee-agent/enable` with body `{}` → HTTP 201.
  This sets both `ITSrvcsEmpSetupEnabled` and `ITSrvcsEmpAgentEnabled`, so
  `service-cloud-requestor-agent` becomes ENABLED too.
- Don't run that card's own steps (create / activate the standard IT Service
  Employee agent). Coexist builds its own ServiceNow agent.

## Step 4: Card step 1 `enableCoexist`

The real work is done by the `CoexistFeatureEnabled` org-preference hook, which
auto-deploys the Coexist Apex bundle when the card is enabled. Verify, then tick:

- All 23 Coexist ApexClasses the hook deploys exist:
  `SELECT Name FROM ApexClass WHERE Name LIKE 'Coexist%' OR Name LIKE '%Coexist%'`
  returns the bundle.
- CspTrustedSite `ServiceNow_Service_Portal` (`https://*.service-now.com`) is active.
- `GET $D/service-cloud-agentforce-for-itsm/status` is ENABLED.
- Tick `enableCoexist` (URL steps never complete by themselves).

## Steps 5–9: Card step 2 `manageServiceNowConnection`

The modal picks a connection and calls deploy-coexist-flows. The skill first
sets up per-user OAuth (BYOC) so the flows run as each user, then creates the
connection on that NamedCredential, then deploys.

Read-only pre-checks:
- `sf data query --use-tooling-api -q "SELECT DeveloperName FROM ExternalServiceRegistration" -o $ORG`
  (plain SOQL returns INVALID_TYPE). Do the same for ExternalCredential, NamedCredential and AuthProvider.
- If a ServiceNow connection on a per-user NamedCredential already exists, confirm with
  the runner and go straight to Step 9.

**Full walkthrough for sub-steps 5a–9** (ServiceNow OAuth app sub-cases, AuthProvider,
EC/NC/PermSet, Employee Portal, Allow Access, BYOC connection, deploy-coexist-flows and
its verification): [`references/servicenow-connection.md`](references/servicenow-connection.md).
When Step 9 finishes, recalculate `manageServiceNowConnection` (see
[Card ticks](#card-ticks)) → 2/6.

## Step 10: Card step 3 `buildServiceNowAgent`

Create and publish (does not activate) the ServiceNow IT Assistance agent from
the Coexist template with three placeholders filled in (external credential,
principal, portal site URL). The payload is ~170 KB — pass with `--body @file`,
not inline.

**Full walkthrough** (template fetch, placeholder substitution, pre-check of
`CheckExternalCredentialAuthorization`, create/publish call, verification):
[`references/agent-build-activate.md`](references/agent-build-activate.md).

Tick `buildServiceNowAgent` → 3/6.

## Step 11: Card step 4 `activateServiceNowAgent`

```http
POST /services/data/v68.0/connect/service-itsm/activate-agents
{"agentTemplateIds":["svc_coex_intel__ServiceNowITAssistance"]}
→ {"activatedAgentIds":["svc_coex_intel__ServiceNowITAssistance"],"errors":[]}
```

BotVersion v1 becomes Active. Tick `activateServiceNowAgent` → 4/6, then run the smoke test.

**Smoke-test setup + pass criteria** (authoring bundle, `--use-live-actions`,
`CheckCredentialAuthorization` / `GetServiceNowUserByEmail` / `ListServiceNowIncidents`
checks): [`references/agent-build-activate.md`](references/agent-build-activate.md#smoke-test-after-every-activation).

## Step 12: Card step 5 `enableServiceCatalogItems`

This is for customers who want some requests fulfilled by **Salesforce** catalog
items. Ask: "Enable Salesforce catalog items?" No → tick the step and move on.

Yes: Chatter must be on; list selectable templates (fall back to the
`^itsmserviceprocess_` id prefix if the modal allowlist isn't available); deploy only
new picks through `bulk-template-deployment`; save the full selection.

**Full walkthrough** (Chatter check, template listing + flowTemplates payload,
BatchJob polling, deploy-failure diagnosis via App Framework
`latestActivityUrl`, verification and saving the full selection):
[`references/catalog-notifications.md`](references/catalog-notifications.md#step-12-card-step-5-enableservicecatalogitems).

Tick `enableServiceCatalogItems` → 5/6. The setup doc also lists the **Unified
Catalog Admin** permission set for catalog admins; offer to assign it.

## Step 13: Card step 6 `configureNotifications`

It's a URL step to `/lightning/setup/page/feature/service-cloud-itsm-notification/home`,
which is a separate SF Go feature, `service-cloud-itsm-notification`. Status, enable,
assign `DesignNotificationsUser`, read current channels, ask Slack / Teams / both,
deploy only what differs, tick.

**Full walkthrough** (feature availability/enable, Design Notifications PermSet
assignment, channel metadata fields, deploy templates):
[`references/catalog-notifications.md`](references/catalog-notifications.md#step-13-card-step-6-configurenotifications).

Tick `allNotifications` on the notifications feature (1/1), then `configureNotifications`
→ 6/6.

## Step 14: Data Cloud: ServiceNow connection, data kits, live agent query

Two Data Cloud search indexes feed the agent, shipped as
`sfm_ServiceNow_Knowledge_Article_Data_Kit` and
`sfm_ServiceNow_Service_Catalog_Data_Kit` (both gated by the Coexist license).

Ask once (before creating the Data Cloud connection — per Rule 2): "Create
the Data Cloud ServiceNow connection against `<SNOW_URL>` as
`ServiceNowConn` using Basic auth?" After that, installing both kits is
part of the same approved action — fire both deploys in parallel.

**Full walkthrough** for sub-steps 14a–14e (Beta Connectors, connection body,
parallel kit deploys + job polling, DEPLOY_V2 timeout recovery, index-only
redeploy, stream → DMO → index checks, `vector_search` ground-truth, live
agent query, native-catalog fallthrough):
[`references/data-cloud-kits.md`](references/data-cloud-kits.md).

## Step 15: More users (optional)

Invoked inline from
[`references/servicenow-connection.md#step-5c-externalcredential-namedcredential-permissionset`](references/servicenow-connection.md#step-5c-externalcredential-namedcredential-permissionset)
right after the admin is assigned, or at end-of-run if the runner wants to add
more users later.

Ask: "Add more users (UEL / employees) to the principal permission set? If yes,
share their email addresses (comma-separated)." No / empty list → skip.

**Full walkthrough** (per-email lookup, skip-if-assigned check, PermSetAssignment
create, UEL profile note about API Enabled, first-time Allow Access messaging,
end-of-loop summary): [`references/more-users.md`](references/more-users.md).

## Final report

Show: card progress `n/6` with each step; names created (AuthProvider,
EC/NC, principal, PermissionSet, portal URL, connection); flow count; agent
+ smoke-test result; catalog items deployed; notification channels on; Data
Cloud connection + both kits (job result, record counts, index status);
live KA/catalog query result; anything skipped or left for the runner.

## Known gaps

Full detail: [`references/known-gaps.md`](references/known-gaps.md). Two gaps
are load-bearing at runtime:

- **Sandbox login host for redirect URL 1 isn't confirmed.** OrgFarm/test1 uses
  `login.test1.pc-rnd.salesforce.com`; production uses `login.salesforce.com`;
  sandbox is likely `test.salesforce.com`. Ask the runner on a sandbox.
- **Step 14e not yet passed end-to-end.** KA index rebuild is refused
  (`validateSearchIndexCanBeRebuilt`); catalog is blocked by a native-search
  500 loop. Setup is proven up to the index, not through the agent.

Other gaps (reference only — no runtime branch): `checkUserAuthStatusAction`
needs Employee Service license; template API versions
(v69.0 notifications/teams, v65.0 authprovider/credentials/chatter); no
programmatic allowlist for Step 12 catalog templates; portal site hostname
determinism; ExternalConnectivity `developerName` vs `connectorDeveloperName`
trap; Step 14 kit DataSource formulas don't follow the connection name;
Step 13 channel deploys not yet exercised; Step 14 sdb600 end-state notes.
