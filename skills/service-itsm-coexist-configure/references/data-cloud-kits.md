# Step 14: Data Cloud — ServiceNow connection, data kits, live agent query

Reference for the full Step 14 block in SKILL.md. Sub-steps 14a–14e.

The agent's knowledge and catalog answers come from two Data Cloud search indexes fed from
ServiceNow. They ship as two data kits that come with the ITSM Intelligence package, both
gated by the IT Services Coexist license; in the org their names carry an `sfm_` prefix:

| Kit (org name) | Bundle → ServiceNow table | Search index | Used by action |
|---|---|---|---|
| `sfm_ServiceNow_Knowledge_Article_Data_Kit` | `sfm_ServiceNow_Knowledge_Article_Bundle` → `kb_knowledge` (incremental on `sys_updated_on`) | `sfm_ExternalKnowledgeArticle` | `GetEligibleExtKnowledgeArticles` |
| `sfm_ServiceNow_Service_Catalog_Data_Kit` | `sfm_ServiceNow_Catalog_Items` → `sc_cat_item` (full refresh) | `sfm_ExternalServiceCatalog` | `GetEligibleExternalSvcCtlgItems` |

The actions prefilter on `DataSourceId__c LIKE '<sourceName>%'`, lower-cased. With
`sourceName` "ServiceNow", any `servicenow_…` source matches, whatever the connection is called.

Ask only once in this step: before you create the Data Cloud connection (Rule 2).
After that, installing the two kits is part of the same approved action — fire both
deploys in parallel without a second ask. Phrase the question as "Create the Data Cloud
ServiceNow connection against `<SNOW_URL>` as `ServiceNowConn` using Basic auth?", not
"I'm at Step 14b…".

## Step 14a: ServiceNow connector visible (Beta Connectors)

The Data Cloud ServiceNow connector is a Beta connector. In a new org it
often doesn't show until **Data Cloud Setup → Feature Manager → Beta Connectors** is on. Check:

```bash
GET /services/data/v68.0/ssot/connectors | jq '[.connectorInfoList[] | select(.name=="servicenow")] | length'
```

0 → enable it with `assets/templates/betaconnectors/` (`AnalyticsSettings.enableCdpBetaConnectors`,
org pref `CdpBetaConnectorsEnabled`). Hand `assets/templates/betaconnectors` to the
`platform-metadata-deploy` skill with `--api-version 69.0 --wait 10`.

The field only exists at **API 69.0**. Both the package version and the api-version
passed to `platform-metadata-deploy` must be 69.0. At 65.0 or 66.0 the deploy fails with
"Property 'enableCdpBetaConnectors' not valid". Check the connector count again afterwards.

## Step 14b: Data Cloud ServiceNow connection

Look for one first: `GET /services/data/v68.0/ssot/connections?connectorType=servicenow`
(lower-case; `ServiceNow` is "not supported", and leaving it out gives "ConnectorType must
be provided"). If there's one, ask whether to reuse it. If there's none, ask the runner for:
- Auth: **Basic** (user and password supplied via the `SNOW_INTEGRATION_CREDS`
  prerequisite file; default to `SNOW_ADMIN_CREDS` if no dedicated integration user;
  never ask for either value in chat) or `namedCredentialAuthentication`.
- Name: default **`ServiceNowConn`**. That matches the KA kit's DataSource formula
  `servicenow_ServiceNowConn`.

Body (write it to a `umask 077` file, and delete it afterwards; it holds the password):

```json
{"name":"ServiceNowConn","label":"ServiceNowConn","connectorType":"servicenow","method":"Ingress",
 "parameters":[{"paramName":"connection_url","value":"${SNOW_URL}"},
               {"paramName":"credentialType","value":"Basic"},
               {"paramName":"IncludeDatabaseViews","value":"false"}],
 "credentials":[{"paramName":"User","value":"<user>"},{"paramName":"Password","value":"<password>"}]}
```

1. Test: `POST /services/data/v68.0/ssot/connections/actions/test` with the same body minus
   `name`/`label` → success.
2. Create: `POST /services/data/v68.0/ssot/connections` → `id`.
3. Check: `GET .../ssot/connections/<id>` → status Active, and
   `POST .../ssot/connections/<id>/objects` with `{}` lists `kb_knowledge` and `sc_cat_item`.

## Step 14c: Deploy the two kits

The bodies are in `assets/templates/datakits/` (`knowledge.json`, `catalog.json`). Fill
`${DC_CONNECTION}` with `envsubst`. **Fire both deploys in parallel** — the kit lock
(`rejectIfDeploymentInFlight`) is per-kit, so different kits don't collide. Don't ask the
runner before each one; approval for Step 14 is approval to install both.

```bash
DC_CONNECTION=ServiceNowConn envsubst < assets/templates/datakits/knowledge.json > /tmp/dk-ka.json
DC_CONNECTION=ServiceNowConn envsubst < assets/templates/datakits/catalog.json  > /tmp/dk-cat.json

sf api request rest "/services/data/v68.0/ssot/data-kits/sfm_ServiceNow_Knowledge_Article_Data_Kit?asyncMode=true&dataspace=default" \
  --method POST --body @/tmp/dk-ka.json -o $ORG  | jq -r '.jobId' > /tmp/ka-jobid
sf api request rest "/services/data/v68.0/ssot/data-kits/sfm_ServiceNow_Service_Catalog_Data_Kit?asyncMode=true&dataspace=default" \
  --method POST --body @/tmp/dk-cat.json -o $ORG | jq -r '.jobId' > /tmp/cat-jobid

for j in $(cat /tmp/ka-jobid) $(cat /tmp/cat-jobid); do
  sf api request rest "/services/data/v68.0/ssot/datakit-deployment-job/$j" -o $ORG \
    | jq -c '{jobStatus, c:[.componentDeploymentDetails[] | {componentName,status}], errors}'
done
```

- `jobStatus` goes Scheduled → Running → a final status. Treat `Scheduled` and `Running`
  (components `NOT_STARTED` / `IN_PROGRESS`) as pending. Poll both jobs in parallel inside
  background loops; don't wait for the KA job before starting the catalog job.
- It's slow. The jobs run on the LOW_VOLUME background-operation queue. Expect `Scheduled`
  to sit for up to ~20 minutes before it starts. Then it runs child jobs
  `PRE_VALIDATE` → `DEPLOY_V2` → `DEPLOY_V2_POLLING`; see
  `SELECT Name, Status, ParentKey, StartedAt, FinishedAt FROM BackgroundOperation WHERE Type='CdpMetadataDeploy'`.
- The data stream shows up during DEPLOY_V2:
  `GET .../ssot/data-streams/ServiceNow_Knowledge_Article` → `status` PROCESSING → ACTIVE.
- `GET .../ssot/data-kits/<kit>/manifest` errors for these `sfm_` kits ("DataKitSpidering is not
  allowed … namespace"). Ignore it; use `GET .../ssot/data-kits/<kit>` for the components.
- **Progress reporting (per [Rule 6](../SKILL.md#rules)).** Don't wait silently.
  - At kickoff: post "KA kit job `<kaJobId>`, Catalog kit job `<catJobId>` started
    (async, `dataspace=default`). Expect 20+ min in `Scheduled` on the LOW_VOLUME
    queue before `Running`; full deploy can take 30–60 min. Polling every 60 s."
  - Post on **every status transition** per job: `Scheduled` → `Running` →
    component `IN_PROGRESS` → each child job (`PRE_VALIDATE`, `DEPLOY_V2`,
    `DEPLOY_V2_POLLING`) → component `COMPLETED` → `jobStatus` terminal.
    Include elapsed time and the diff since last update.
  - **Heartbeat every 5 min** if state is unchanged, e.g. "KA still `Scheduled`
    after 12 min (components `NOT_STARTED`); Catalog `Running`
    (`DEPLOY_V2`, bundle `IN_PROGRESS`, 00:08 elapsed). Next check in 5 min."
    Append the already-usable line: "Agent `ServiceNow IT Assistance` is active
    and usable through `<siteUrl>` — only Knowledge / Catalog retrieval from
    Data Cloud is still being set up; everything else (incidents, approvals,
    catalogue flows, notifications) answers now."
  - On terminal: outcome, total elapsed, stream row count once it's available,
    error text if any. Then move straight to Step 14d without being asked.

**Timeout recovery.** DEPLOY_V2 has an **80-minute** timeout (`TimeoutMs 4800000`).
Past that, the sweeper kills the parent and the job ends `Error` with
`"SWEEPER_TIMEOUT … Processing timeout"` — or, on a fresh connection whose first
fetch of `kb_knowledge` / `sc_cat_item` just runs long, with "Bundle deployment
timed out. The following data streams are not in ACTIVE state: [Data Stream:
`<name>` (status=PROCESSING), DLO: `<name>` (status=PROCESSING), DMO: `<dmo>`
(status=PROCESSING)]". Both signatures are real-world outcomes, not terminal
failures of Coexist. **Don't delete the stream** — the orphaned
`DEPLOY_V2_POLLING` child can still run to completion ~1.5 h after the parent
errored, flipping the stream and DLO to ACTIVE and loading the first batch on
its own (sdb600: 53 KA rows arrived after the parent had ended Error). The
search-index component never runs in that case because the parent is already
Error, so once the DMO has rows you finish the job yourself with an **index-only
redeploy** (see step 2 below). Fix only what is actually missing — don't
redeploy the whole kit if the per-component API can finish the job.

1. **Inventory what landed.** The DEPLOY_V2 timeout gives up mid-flight, so some
   components may already exist:
   - Stream: `GET /ssot/data-streams/<stream>` — often advances to `ACTIVE`
     after the kit times out (the stream init is wall-clock slower than the
     kit's wait). If still `PROCESSING`, wait a few more minutes.
   - Semantic-search index: `GET /ssot/search-index/<indexName>` —
     `ITEM_NOT_FOUND` means the `DataSemanticSearch` component was skipped
     (`NOT_STARTED` in the job report); 200 means it was built already.
2. **Refresh only the pieces that exist, don't redo the ones that do.**
   - **Stream, needs data.** `POST /ssot/data-streams/<stream>/actions/run`
     with no body (add `?processAllRecords=true` for a full refresh; omit for
     incremental). `{"errors":[],"success":true}` is the healthy response. The
     write returns success regardless, so trust the stream's configured mode
     (KA: Incremental, Catalog: Full refresh — the kit controls that, not this
     call) rather than the response. Wait for `totalRecords` > 0 and
     `lastRefreshDate` set.
   - **Index exists, just needs rows re-indexed.** Refresh the index directly;
     don't redeploy the kit. The index refresh action rebuilds chunks from the
     current DMO content and is minutes, not a 45-min kit cycle.
   - **Index missing.** Direct `POST /ssot/search-index` works but demands
     ~8 required fields (`developerName`, `label`, source/chunk/vector DMO
     developerNames, `chunkingConfiguration`, `vectorEmbeddingConfiguration
     .embeddingModel.id`) that come from the kit XML and aren't in the install
     body. For this one case, do an **index-only kit redeploy**: same `POST
     /ssot/data-kits/<kit>?asyncMode=true` URL (keep the `sfm_` prefix — without
     it you get "Data Kit does not exist"), same body, but with `components`
     filtered to `[{"type":"DataSemanticSearch", ...}]` only. Now that the stream
     is ACTIVE with rows, DEPLOY_V2 has just the one component to build and
     finishes in ~1 min instead of hitting the first-fetch timer. The index is
     created under its **unprefixed** name (`ExternalKnowledgeArticle` /
     `ExternalServiceCatalog`) — use those for subsequent `GET /ssot/search-index/<name>`,
     `/actions/rebuild`, and the `<name>_chunk__dlm` / `<name>_index__dlm` tables.
3. **Heartbeat the runner through each wait** per [Rule 6](../SKILL.md#rules).

## Step 14d: Check the data: stream → DMO → search index

Check in this order. Each layer only fills once the one before it has data. Don't
jump ahead — a "ready" index on top of an empty DMO still returns nothing, and
chasing the index first wastes time.

1. **Data stream ran.** `GET .../ssot/data-streams/<name>` →
   `lastRunStatus=Success`, `totalRecords` > 0, `lastRefreshDate` set.
   History: `GET .../ssot/data-streams/<name>/refresh-history`.
2. **Data landed in the DMO.** The kits map into the standard DMOs
   `ssot__KnowledgeArticleVersion__dlm` (KA) and `ssot__Product__dlm` (catalog).
   Other sources share them, so count **by source**, not total:
   ```http
   POST /services/data/v68.0/ssot/query-sql
   {"sql":"SELECT ssot__DataSourceId__c AS src, COUNT(*) AS n FROM \"ssot__KnowledgeArticleVersion__dlm\" GROUP BY ssot__DataSourceId__c"}
   ```
   You need a `servicenow_…` row with `n` > 0. Do the same with
   `ssot__Product__dlm`. `"table … does not exist"` means the mapping isn't
   deployed yet (the kit is still in DEPLOY_V2 or died before the mapping landed).
3. **Search index has data**, but only once the DMO does.
   `GET /services/data/v68.0/ssot/search-index` →
   `.semanticSearchDefinitionDetails[] | select(.developerName|test("ExternalKnowledgeArticle|ExternalServiceCatalog"))`.
   Read `chunkDmoDeveloperName`, then count chunks:
   `{"sql":"SELECT COUNT(*) AS n FROM \"<chunkDmo>\""}` → `.data[0][0]` > 0.
   **Don't gate on `runtimeStatus` / `indexRefreshedOn`** — on sdb600 they stayed
   `null` even with 377 chunks built; the chunk count is the real signal.
   Before the index is first built, the chunk table doesn't exist
   (`"table … does not exist"`).
4. **The index answers a query.** This proves the index end-to-end **without**
   the agent:
   ```http
   POST /services/data/v68.0/ssot/query-sql
   {"sql":"SELECT v.score__c AS score, c.Chunk__c AS chunk FROM vector_search(TABLE(\"ExternalServiceCatalog_index__dlm\"), 'cubicle modifications', '', 3) v JOIN \"ExternalServiceCatalog_chunk__dlm\" c ON v.RecordId__c = c.RecordId__c"}
   ```
   Use a phrase that matches a real record title; the matching record should
   come back with the highest score (sdb600: "Cubicle Modifications" → score 1.0).
   The search actions themselves aren't callable through
   `/actions/standard/…` (returns "Invalid Action Type") — only the agent can
   run them, so `vector_search` is the right ground-truth check for the index.

If a layer is empty, refresh **that layer**, then re-check from step 1:

- **Stream empty / DMO empty:** run the stream.
  `POST /services/data/v68.0/ssot/data-streams/<name>/actions/run?processAllRecords=true`
  with no body (`processAllRecords=true` forces a full refresh; omit it for
  incremental). Then poll step 1 until `totalRecords` > 0, then re-check step 2.
- **DMO has rows but the index doesn't:** rebuild the index.
  `POST /services/data/v68.0/ssot/search-index/<searchIndexApiNameOrId>/actions/rebuild`
  with body `{}` → 202, no body. After an index-only redeploy the chunks
  typically show up ~5 min after rebuild (sdb600 catalog: 377 chunks). The
  Search Index page's **Refresh** action calls the same rebuild endpoint. Poll
  the chunk count from step 3, or
  `GET .../ssot/search-index/<name>/process-history`.
- **Rebuild refused with `INVALID_INPUT` "We couldn't rebuild your search index.
  Try again later."** — this comes from `validateSearchIndexCanBeRebuilt` and
  means the index definition **isn't synced off-core yet**. It happens after a
  failed or late index-only deploy. It is not a request error; **retry every
  few minutes**. On sdb600 the KA index (whose index-only redeploy ended
  FAILED) was still refused ~11 h later. If it's still refused after an hour,
  report the index id, org id and job ids to the Data Cloud team — this isn't
  something the runner can unstick.

If ServiceNow has no active KAs or catalog items, the stream comes back with 0
records. Say so, and skip that half of the query — don't wait on an empty
upstream.

## Step 14e: Live agent query

Use the Step 11 smoke-test setup (authoring bundle `ServiceNow_IT_Assistance_1`,
`--use-live-actions`). Send one KA question and one catalog question, worded after a real
record title in the index, e.g. "How do I reset my VPN password?" and "I need a new laptop".

Pass criteria, read from the traces:
1. `GetEligibleExtKnowledgeArticles` (KA) or `GetEligibleExternalSvcCtlgItems` (catalog) runs
   with `sourceName` "ServiceNow" and returns at least one record from the index (ServiceNow
   `sys_id` / number, title).
2. The reply names that article or item.
Empty output while the index has data means the prefilter or the score threshold
(`externalKnowledgeConfig.yaml` 0.86, `externalServiceCatalogConfig.yaml` 0.8) cut it. Try
wording closer to the record title before you call it a failure.

**Native-catalog fallthrough.** Catalog questions go through the Salesforce-native
`GetEligibleServiceCatalogItems` **first**; the script only falls through to
`GetEligibleExternalSvcCtlgItems` when the native list is **empty**. On an org
with no native catalog index that native action can 500 every call
(`UNKNOWN_EXCEPTION "We couldn't complete the search"`). On sdb600 the agent
retried it ~49 times, **never called the ServiceNow search**, and replied
"Something went wrong" / "request may be complex" after ~2 min. Asking for
"the ServiceNow catalog" by name didn't change that — the native action still
fires first. If the trace shows this loop, the ServiceNow index is fine
(verify with [Step 14d step 4](#step-14d-check-the-data-stream--dmo--search-index)) —
**report it as an agent / native-catalog issue and don't count it against the
Coexist setup**. Long turns may save no local trace; then rely on the reply
text and the 14d vector_search result.
