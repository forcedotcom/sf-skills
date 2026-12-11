# Known gaps — full detail

Reference for the "Known gaps" summary in SKILL.md. Each short bullet there
links here. These are informational — the skill does not branch on them —
but worth reading before a first-time run.

## Sandbox login host for redirect URL 1 isn't confirmed

OrgFarm/test1 uses `login.test1.pc-rnd.salesforce.com`; production uses
`login.salesforce.com`. Sandboxes are likely `test.salesforce.com`, but this
hasn't been verified against a real sandbox run. Ask the runner.

## `checkUserAuthStatusAction` requires the Employee Service license

On a pure Coexist org without Employee Service the auth check can fail even
though ftests pass. If the smoke test's auth action errors with an access
problem, this is the likely cause.

## Template API versions

`assets/templates/notifications/` and `assets/templates/teams/` are on API
v69.0 (`enableTeamsNotifications` is not valid below v69.0).
`assets/templates/authprovider/`, `assets/templates/credentials/`,
`assets/templates/chatter/` are still on v65.0 because the fields they set
existed then — but if a future AuthProvider/EC/NC field addition is needed,
bump the template to v69.0 first.

## No programmatic allowlist for Step 12 catalog templates

The modal's allowlist isn't exposed through a public API, so this skill can't
read it. The `^itsmserviceprocess_` id prefix is the current fallback; if
ServiceNow adds a catalog item under a different prefix, this filter will miss it.

## Portal site hostname before Step 6

Redirect URL 3 needs the site host
(`<orgfarm-prefix>.test1.my.pc-rnd.site.com`), which is only confirmed *after*
the portal is created in Step 6. For test1 the pattern is deterministic
(`.my.pc-rnd.salesforce.com` → `.my.pc-rnd.site.com`), so you can safely
pre-register redirect URL 3 before Step 6; for other instance families verify
first by retrieving the community after creation and compare `siteUrl`.

## ExternalConnectivity API: `developerName` on list, `connectorDeveloperName` on create

The connectors/connections GET shapes don't have a top-level
`connectorDeveloperName` field — filter on
`.connections[].externalConnectorMetadata.developerName` for connections, and
`.connectors[].developerName` for connectors. The POST input rep for creating
a connection does accept `connectorDeveloperName`. Easy trap.

## Step 14 kit DataSource formulas don't follow the connection name

The catalog kit's DataSource formula is `'servicenow_Service_Now_conn'` while
the KA kit's is `'servicenow_ServiceNowConn'`. The kit hard-codes that
formula, so it doesn't follow the connection name. The prefilter only checks
the `servicenow` prefix, so search still works. Records just carry a source
label that differs from the connection.

## Step 13 channel deploys not yet exercised

The `assets/templates/notifications/` and `assets/templates/teams/` metadata
is on API v69.0 and compiles, but hasn't been deployed to a real org (sdb600
already had the Slack-only state the runner chose, so neither deploy ran).
Treat the first production run as the one that validates these templates.

## Step 14 sdb600 end-state (2026-11-26/27)

Beta connectors, connection and both kits were deployed in parallel; both
kit jobs ended `Error` with the DEPLOY_V2 sweeper timeout. Both streams
later finished on their own: KA 53 rows, catalog 196 rows, both in their
DMOs. Index-only redeploys followed. The **catalog index**
(`ExternalServiceCatalog`) built 377 chunks and answers `vector_search`. The
**KA index** (`ExternalKnowledgeArticle`) is created but its rebuild is
still refused (`validateSearchIndexCanBeRebuilt`, not synced off-core), so
it has 0 chunks. That's open with Data Cloud.

## Step 14e not yet passed end-to-end

KA is blocked on the index refusal above; catalog is blocked by the
native-search 500 loop (see
[`data-cloud-kits.md#step-14e-live-agent-query`](data-cloud-kits.md#step-14e-live-agent-query)).
Neither agent path has returned a ServiceNow record end to end on a recorded
run — the setup is proven up to the index, not through the agent.
