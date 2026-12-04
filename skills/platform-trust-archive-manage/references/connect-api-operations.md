# Salesforce Archive Connect API — Operations Reference

Read the operation you need before constructing the call — several contracts are non-obvious.

## How to call these operations

Every operation is a REST call defined by three things:

- **method** — `GET` or `POST` for archived-record operations; policy management also uses `PUT` and `DELETE` (see the relevant table below)
- **path** — the resource path, e.g. `/platform/data-resilience/archive/search`
- **body** — a JSON object (POST or PUT); GET operations carry their inputs as query-string params and send no body

```text
{method} /platform/data-resilience/archive/{operation-path}
```

The `/platform/...` path *is* the complete resource path — there is **no `/connect` segment** and you do not append the operation name (details below). Archived-record operations below use API version `67.0`; policy management and Data Cloud connection provisioning require `68.0` as described in their sections.

**Send it with whatever Connect/REST API tool your environment provides** — an MCP server that invokes Connect/REST APIs, the `sf` CLI, or any REST client. Map the three primitives above to that tool's parameters.

**Whether the path needs the `/services/data/v67.0` prefix depends on the tool, not on MCP-vs-CLI** — some tools want the full versioned URL, others take the bare `/platform/...` path and add the version/host themselves. Check the tool's own docs; if a bare path returns `NOT_FOUND`, try the full versioned form (and vice-versa).

**If using the `sf` CLI** — supply the **full versioned URL** and pass the body inline. The `--body` flag takes the JSON itself, **not** a filename (a bare filename is sent verbatim → `JSON_PARSER_ERROR`):

```bash
sf api request rest "/services/data/v67.0/platform/data-resilience/archive/search" \
  --method POST \
  --body '{"sobjectName":"Account","filters":[{"field":"Name","value":"salesforce.com"}],"fields":["Id","Name","Phone"]}' \
  --target-org <org-alias>
```

**If using an MCP server / other REST client** — map method, path, and body to its parameters (names vary per tool; check its docs). For example, the body for the same search is:

```text
{"sobjectName":"Account","filters":[{"field":"Name","value":"salesforce.com"}],"fields":["Id","Name","Phone"]}
```

For GET operations, send no body. Codey dispatch uses `query_params` for query inputs; other REST clients may accept a query string.

> Two path rules that otherwise surface as a misleading error, **regardless of how you send the call**:
> - **Use the literal path from the `Method + Path` column below — never build one from the operation name.** The operation identifiers in this doc (`search-archived-records`, `unarchive-records`, …) are *names*, not URL segments. The real path is short and rarely matches the name: `searchArchivedRecords` → `POST /search` (NOT `/search-archived-records`), `unarchiveRecords` → `POST /unarchive`, `getArchiveStorageUsed` → `GET /storage/archive-used`. Synthesizing the path from the operation name (e.g. kebab-casing it and appending it) produces a route that returns **404** even though the operation exists. Always copy the path string verbatim from the table.
> - **The path stops at `/platform/data-resilience/archive/...`** — there is no `/connect` segment, even though this is a Connect API. Inserting one returns `NOT_FOUND` for the whole namespace, which can read as "Archive is disabled" — it isn't; it's the path.

## Operations Summary

The first column is the **operation name** used to refer to each op in this skill — it is **not** part of the path. The method and path to send are in the **Method + Path** column; each path shown (e.g. `POST /search`) is shorthand for `POST /platform/data-resilience/archive/search`.

| Operation (name only — NOT a path segment) | Purpose | Method + Path (send THIS) | Verify with |
|-----------|---------|---------------|-------------|
| `search-archived-records` | read | `POST /search` | — |
| `search-archived-records-with-sharing-rules` | read | `POST /search/with-sharing-rules` | — |
| `get-search-archived-records-next-page` | read | `GET /search/next/{scrollId}` | — |
| `run-analyzer` | write | `POST /analyzer/run` | `get-analyzer-report` |
| `get-analyzer-report` | read | `GET /analyzer/report` | — |
| `unarchive-records` | write | `POST /unarchive` | re-run `search-archived-records` |
| `forget-archived-records` (RTBF) | write | `POST /rtbf` | `get-rtbf-status` |
| `get-rtbf-status` | read | `GET /rtbf/{requestId}` | — |
| `mask-archived-records` | write | `POST /mask` | `get-masking-status` |
| `get-masking-status` | read | `GET /mask/{requestId}` | — |
| `get-execution-details-stream-url` | read | `GET /log/execution-details-stream-url` | — |
| `get-failed-records-stream-url` | read | `GET /log/failed-records-stream-url` | — |
| `get-archive-storage-used` | read | `GET /storage/archive-used` | — |
| `provision-archive-data-cloud-connections` | write | `POST /data-cloud/connections` | returned `status` and `nextCursor` |

### Verify-after-write dependencies

```mermaid
graph TD
  run_analyzer["run-analyzer"] -.verify.-> get_analyzer_report["get-analyzer-report"]
  forget_archived_records["forget-archived-records"] -.verify.-> get_rtbf_status["get-rtbf-status"]
  mask_archived_records["mask-archived-records"] -.verify.-> get_masking_status["get-masking-status"]
  unarchive_records["unarchive-records"] -.verify.-> search_archived_records["search-archived-records"]
```

---

## provision-archive-data-cloud-connections (`POST /data-cloud/connections`)

Use API v68.0: `POST /services/data/v68.0/platform/data-resilience/archive/data-cloud/connections`.

Use only when the user requests provisioning Archive connections in Data Cloud. This creates read-only connections; it is not an archived-record search or a policy action. The caller needs permission to manage Data Cloud integrations; the server resolves the source configuration and handles Data Cloud One companion requests.

Send `{}` for the initial request. When the response supplies `nextCursor`, continue with `{"cursor":"<nextCursor>"}` until no cursor remains. Read the returned `status`, `sourceOrgId` and `transferredFileCount` to report the outcome; an accepted file count does not prove asynchronous transfer completion. Do not collect or construct credentials, connection endpoints, file-transfer manifests or upload capabilities; the server manages them.

---

## search-archived-records (`POST /search`)

Search archived records by object, filters, date ranges, and sort.

**Required**: `sobjectName` + at least 1 filter. Missing them returns a clean envelope validation error (`statusCode 400`).

**Inputs**:
- `sobjectName` *(string)* — API name of the sObject to search.
- `filters` *(array)* — Filter conditions, each `{field, value}` where **both are required strings**. `value` is a single string — **not** an array, **not** nullable (null/omitted → `400 "This field may not be null"`). There is **no `operator` field**. **At least 1, up to 6 filters, combined with AND only** (OR is not supported). Example: `[{"field":"Subject","value":"Foo"}]`.
- `dateRanges` *(array)* — Primary date filter: array of `{field, from, to}`. `from`/`to` must be full ISO-8601 datetime (`"2020-01-01T00:00:00Z"`); date-only → `400 JSON_PARSER_ERROR` (xsd:dateTime). Use the special field `archive_date` to filter by archive date instead of `CreatedDate`/`ModifiedDate`.
- `dateRange` *(object)* — Optional **singular** convenience range `{field, from, to}`; treated as a one-element `dateRanges`. Same singular shape that `unarchive-records` uses.
- `fields` *(array)* — Field API names to return.
- `pageSize` *(integer)* — Records per page; default 25, max 1000.
- `sortDirection` *(string)* — `asc`/`desc`, case-insensitive, default `asc`; an invalid value → 400.

**Output**: HTTP **201**, `body = { records[], total_result_count, scroll_id }`, `body.statusCode = 200`, `errorMessage` null on success. **Branch on `body.statusCode`, not the HTTP code** — once past request validation the response is always 200/201 even on logical failure, with the error in `errorMessage` + `statusCode`.

**Excluded objects**: `Feed`, `History`, `Relation`, `Share` are not searchable; Files/Attachments are not retrievable.

### Pagination

Read records inline from each response. If `body.scroll_id != "-1"`, call `get-search-archived-records-next-page` with that `scroll_id`. **STOP when `scroll_id == "-1"`** — calling next-page with `"-1"` (the terminal sentinel) → 500. There is no separate fetch-by-requestId step.

## get-search-archived-records-next-page (`GET /search/next/{scrollId}`)

**Input**: `scrollId` *(string, path param)* — the `body.scroll_id` from a prior search. Stop when it is `"-1"`; never call with `"-1"`.
**Output**: `body` (next page), `errorMessage`, `statusCode` — same envelope as search.

---

## search-archived-records-with-sharing-rules (`POST /search/with-sharing-rules`)

Archive search that enforces the user's sharing rules. (There is no `/search/related` endpoint — this is the operation that takes the JSON filter map.) Gated by the **`ViewArchivedRecords`** user permission (unlike plain `search-archived-records`, which uses `ViewSearchPage`).

**Required**: `objectName`, `filtersJson`.

**Inputs**:
- `objectName` *(string)* — API name of the sObject.
- `filtersJson` *(string)* — JSON-encoded **OBJECT MAP** of `fieldName → value`, e.g. `"{\"Subject\":\"Foo\",\"Status\":\"New\"}"`. **NOT** an array of `{field,value}` objects — the array form is rejected with `isSuccess:false "No valid filters provided. Please provide filtersJson"`.
- `dateField` *(string)* — API name of the date field for temporal filtering.
- `startDate` / `endDate` *(string)* — search window bounds (ISO-8601).
- `maxResults` *(integer)* — max records to return; default 100.

**Output**: `isSuccess` *(boolean — **branch on THIS, not the HTTP status**)*, `totalResultCount`, `records` (rich-text summary of ~5 key fields per record), `recordsJson` (HTML-entity-encoded JSON string), `errorMessage`, `message`, `warnings` (schema-validation/auto-fix advisories). **Validation failures surface as HTTP 201 + `isSuccess:false` + `errorMessage`, never a 4xx.** Pattern: `isSuccess:false` + `errorMessage` → caller bug; `isSuccess:true` + `recordsJson` → success.

---

## run-analyzer (`POST /analyzer/run`) + get-analyzer-report (`GET /analyzer/report`)

`run-analyzer` triggers the analyzer; HTTP 201, output `message` *(string, human-readable status)*. **`isRunning` is ALWAYS `null`** — only `message` is populated; never branch on `isRunning`. Poll `get-analyzer-report` to confirm completion. Non-destructive / idempotent.

`get-analyzer-report` returns `body` with: `topRecords[]` (`{objectName, objectLabel, objectIcon, size, count, usagePercent}` per archivable sObject), `topFiles[]` (parallel shape for files), `fileGeneralStorage`/`dataGeneralStorage` (`{storageUsed, storageRemaining, usagePercent}`), and `createdDateReport` (`"DD/MM/YYYY HH:MM:SS"`).

---

## unarchive-records (`POST /unarchive`)

Restore archived records back into live storage by criteria.

**Inputs**:
- `sobjectName` *(string)* — sObject whose records to unarchive.
- `filters` *(array)* — criteria identifying which archived records to restore.
- `dateRange` *(object)* — optional **SINGULAR** range `{field, from, to}` (unlike `/search`, which uses the plural `dateRanges`); full ISO-8601 datetimes. Omit to unarchive by filters alone.

**Caps**: ≤1000 matched records (else not processed); ≤50 unarchive requests/hour/org. Restores the **whole archived hierarchy** of each match. Requires the **`UnarchiveSdk`** user permission (on top of org-level Archive enablement).

**Output**: `body` (unarchive job details incl. job id), `errorMessage`, `statusCode`. **Verify** by re-running `search-archived-records`. **Rollback**: re-archive via a new archive job with the same criteria.

---

## forget-archived-records / RTBF (`POST /rtbf`) + get-rtbf-status (`GET /rtbf/{requestId}`)

Submits a Right-To-Be-Forgotten erasure request.

**Input**: `criteria` *(array of `{sobject, field, value}`)* — ≤10 items, **one per object type**; ≤10,000 root records erased per org/day; field/object names case-insensitive. Deletes the **entire archived hierarchy** of each match (no partial deletion). Note: the criterion must match a record archived **as a root** — filtering a parent (e.g. Account by Id) when only its children were archived matches nothing.

**Output**: HTTP 201, `body.request_id` *(UUID)*. Poll `get-rtbf-status` (path param `requestId` = that UUID) → `body.status` (e.g. `"Request is open. Scan is still in progress"`). **Rollback**: none — RTBF erasure is permanent.

---

## mask-archived-records (`POST /mask`) + get-masking-status (`GET /mask/{requestId}`)

Submits a PII-masking (anonymization) request — irreversibly replaces detected PII values with placeholders (e.g. `redacted@example.com`) while keeping the record + non-PII fields searchable.

**Input**: `criteria` *(array of `{sobject, field, value}`)* — same shape as RTBF.

**Behavior**: permanent; one-time per record (re-requests on an already-masked record are ignored); shares the 10,000/day RTBF rate limit; **PII fields are auto-detected** (you cannot choose them); records under legal hold / retention lock are excluded; cascades to child records. Available **only via this API** (not in the Archive UI).

**Permission**: gated by the **`Rtbf`** user permission — the SAME permission as RTBF, not a separate masking entitlement.

**Output**: HTTP 201, `body.request_id` *(UUID)*. Poll `get-masking-status` (path param `requestId`); status reaches **HANDLED** when complete. **Rollback**: none — anonymization is permanent.

---

## Log Availability — get-execution-details-stream-url / get-failed-records-stream-url

Both are `GET /log/...` and mint a one-time presigned download URL. `get-execution-details-stream-url` → the execution-detail log; `get-failed-records-stream-url` → the failed-records log (records that did not process). Identical contract.

**Output**: `{ url }`. **`url != null` is success; `url: null` means no log was resolved** (missing/incorrect `requestId`/`reportType`, or the activity produced no such log) — always check `url != null`; never treat `url:null` or the 201 status alone as success.

**Required inputs**:
- `requestId` *(string)* — the **`ArchiveActivity` Id** (`8qv…` key) of a completed, log-producing job present in the archiver backend — **not** a search requestId. A missing/non-matching id → `url:null`.
- `reportType` *(string)* — that activity's `Type`: `Archive | Unarchive | Analyzer | Purge | Export-to-external-bucket | Export-and-download`. Omitting it → `url:null`.
- `sobjectName` *(string, optional)* — the backend self-resolves it.

This is the bridge between `ArchiveActivity` (see `archive-activity-entity.md`) and job logs.

**Security**: Presigned URLs contain embedded credentials. Do not surface them in agent responses, summaries, or transcripts. Report only whether each log is available; if the user needs the log contents, direct them to the Archive Activities page in Setup (the `ViewActivitiesPage` access this skill already lists), and never echo the `url` value.

---

## get-archive-storage-used (`GET /storage/archive-used`)

Returns `body.usedStorage[4]` (doubles — per-tier bytes consumed) and `body.availableStorage[4]` (per-tier capacity) — two **parallel positional arrays** (NOT a flat metric, NOT key/value maps). The 4 slots are the same in both:

| Index | Meaning |
|-------|---------|
| 0 | Salesforce org **DATA** storage |
| 1 | Salesforce org **FILE** storage |
| 2 | Archive-tier **RECORDS** storage |
| 3 | Archive-tier **FILE** storage |

**`availableStorage[2]` and `[3]` (the archive tier) are ALWAYS 0**: archive storage is unmetered, so a `0` there means "not tracked", NOT "no space left". Only `availableStorage[0]`/`[1]` (live org data/file remaining) are real. All values rounded to 2 decimals.

---

# Policy management through the Archive Connect API

Use these native REST APIs to manage Archive, Import and Purge policy configuration, estimate Archive/Purge policies, and explicitly run existing policies now. Creating or updating configuration does not mean an archive, import or purge job ran. Never run a job as an implicit verification step.

## Paths and MCP calls

Use API v68.0 on an org that has the policy APIs deployed and enabled. Org Archive access and caller permissions still apply. If a route is unavailable, check the literal path and API version, then verified deployment and access. An older deployment or version is one possibility; a 404 alone does not establish its cause or show that Archive is disabled. Do not silently fall back to direct record writes.

Policy creation and editing require the discovery endpoints in the same target org as policy CRUD. Successful list/read calls do not establish that `/options` or `/relationships` is available. Verify the required discovery reads before planning a mutation; an API catalog entry or release label is not deployment evidence. If discovery is unavailable, keep the affected request blocked and report the missing capability.

All paths below are relative to `/services/data/v68.0/platform/data-resilience/archive/policies`. There is no `/connect` segment.

| Intent | Method | Path | Successful response |
|---|---|---|---|
| List | GET | `/{kind}` | 200 collection |
| Create | POST | `/{kind}` | 201 saved policy |
| Read | GET | `/{kind}/{policyId}` | 200 saved policy |
| Update | PUT | `/{kind}/{policyId}` | 200 saved policy |
| Delete | DELETE | `/{kind}/{policyId}` | 204, empty body |

`kind` is exactly `archive`, `import`, or `purge`. Use the policy ID returned by the API, encoded as one path segment. Without a response, use a returned-ID placeholder only; never invent an ID example or its prefix. Never substitute a developer name or a query fragment for the ID.

With Codey, discover policy management, describe this skill/operation, then call `dispatch_readonly` for GET or `dispatch` for POST/PUT/DELETE. Supply the version-qualified `path`, HTTP `method`, JSON `body` where applicable, and query parameters through `query_params`. Do not append `?query` to a Codey dispatch path. Reuse the configured org and its existing authentication; never put access tokens in prompts, saved examples, or tool results.

Example read tool arguments:

```json
{
  "method": "GET",
  "path": "/services/data/v68.0/platform/data-resilience/archive/policies/archive",
  "query_params": {"pageSize": "50", "htmlEncode": "false"}
}
```

Lists accept `q` (case-insensitive developer-name prefix), `pageSize` (1–200, default 50), opaque `pageToken`, `sort` (`DeveloperName`, `LastModifiedDate`, `CreatedDate`), `order` (`asc`, `desc`), and comma-separated public `fields`. Consume `records` and continue with `nextPageToken` until it is absent/null/empty. Preserve the filters/sort between pages. Do not claim a policy is absent after checking only the first page.

Permissions: Archive policy operations require `DefineArchivePolicy`, Import requires `ImportData`, and Purge requires `DefinePurgePolicy`. A permission failure is not permission to switch to a more privileged user.

## Policy API limits

The owner-agreed planning budgets are two independent allowances per organization per UTC calendar day, with a planned reset at **00:00 UTC**. These figures do not establish which counters are deployed in the connected org; preserve actual responses and do not infer remaining capacity from the table:

| Budget | Daily allowance | Operations |
|---|---|---|
| Configuration changes | **100** | Create, update, delete and copy; a copy counts as a create in the destination org |
| Other policy requests | **200** | Reads/listing, metadata lists, query validation/previews, recent-active and org-policy lists, run-now and estimate |

Classify by operation, not HTTP method: run-now and estimate belong to the 200-request allowance even though they are actions. A limit in one budget must not consume or exhaust the other. This does not waive required reads: an unavailable discovery or inventory read still blocks the change that depends on it, independently of its remaining configuration allowance. Request budgets do not grant permissions or authorize an unrequested action.

Avoid duplicate reads, automatic polling and trial-and-error writes. Reuse an identical discovery result within the same request only while its org, caller and inputs remain applicable; retain required fresh policy reads, complete pagination and verification. One Connect discovery call can make several downstream requests, so counting only tool calls cannot establish remaining allowances. Treat submitted requests, including rejected ones, as potentially counted rather than assuming only successful changes consume a budget. Do not omit discovery, switch identities/orgs or seek a quota exemption to make a blocked write succeed.

When quota is exhausted, stop the affected workflow and show the actual response. Honor `Retry-After` or reset headers when received; otherwise explain the daily reset without inventing a header or remaining count. The quota contract uses HTTP 429 with retry/reset headers, but a serving API layer may expose a different status or omit those headers. Do not relabel the received response or treat an exhausted quota as a policy-input error to retry. A generic 400 without quota evidence still follows the normal validation guidance. Describe implementation and enforcement as observed in the target org; documenting the agreed contract does not establish that separated counters or response forwarding are deployed.

### Active boosted policies

The skill must enforce a planning cap of **eight active boosted Archive policies**; backend enforcement is unverified. Before changing `isBoostEnabled` to `true`, obtain the current Archive policy inventory, following all pages, and count policies with both `isActive: true` and `isBoostEnabled: true`. Include the target if it is already active and boosted; do not count an unchanged target twice. If enabling boost would exceed the active cap, or the required state cannot be verified, leave boost unchanged and report the blocker. Do not disable another policy to make room.

On creation, default `isBoostEnabled` to `false` unless boost was requested. On updates, preserve the saved value unless a boost change was requested. An inactive policy with boost requested still requires the inventory check and explicit business intent; activation in the UI must also respect the active cap. A read-only count is not a reservation or proof of backend enforcement, so do not guarantee that concurrent changes cannot alter the count.

## Policy activation

Activation of an inactive Archive/Purge policy requires the Archive admin UI. Do not send an activation PUT or use a different write path as a workaround. Preserve an already-active policy during unrelated edits; an explicitly requested deactivation may set `isActive: false`. Import has no active flag.

After a create-only request, report verified inactive state and finish without asking whether to activate or offering activation as an automatic next step. If activation was requested, provide the UI handoff directly. Creating or editing configuration does not authorize a policy run or estimate.

## Policy estimates and run-now

Requests such as "estimate this policy", "how many records would this policy archive?", "estimate the purge" and "run this policy now" use the following actions. They are separate from configuration CRUD and from the org-wide Archive Analyzer.

Paths are relative to `/services/data/v68.0/platform/data-resilience/archive/policies`:

| Intent | Operation ID | Method | Path |
|---|---|---|---|
| Estimate an Archive policy | `estimateArchivePolicy` | POST | `/archive/{policyId}/estimate` |
| Estimate a Purge policy | `estimatePurgePolicy` | POST | `/purge/{policyId}/estimate` |
| Run an Archive policy now | `runArchivePolicy` | POST | `/archive/{policyId}/run-now` |
| Run an Import policy now | `runImportPolicy` | POST | `/import/{policyId}/run-now` |
| Run a Purge policy now | `runPurgePolicy` | POST | `/purge/{policyId}/run-now` |

There is no Import policy-estimate action. These operations use the same policy API gates and per-type permissions as configuration management; Archive/Purge estimation does not use the Analyzer's `ArchiveAnalyzer` permission.

### Resolve and submit the requested action

1. Resolve the existing policy by list/GET, following pagination, and confirm its type and exact Core policy ID. Read its saved criteria and related-record selections. Ask only if the target or intended action is ambiguous. Do not substitute a developer name or an internal backend numeric ID in the action path.
2. Check the named action in API discovery/description. These operation IDs and literal paths are the contracts; a failed keyword search or an older skill reference alone does not prove the Core endpoint is absent. If the connected catalog does not expose it, report that discovery limitation separately from the server's verified capabilities. Do not substitute Analyzer, a root-only SOQL count, a UI action or a generic object write.
3. For run-now, make the effect clear and execute only the identified policy the user authorized: Archive archives matching records, Import archives imported data, and Purge deletes archived data. Import policy execution is separate from unarchive, which restores archived records. An explicit request to run a clearly identified policy now authorizes that action; ask for clarification when the target, policy type or destructive scope is unresolved. An estimate request authorizes estimation only. Never run a policy as a demonstration, verification step or fallback for an estimate.
4. Submit one POST through `dispatch`, with **no request body**. This queues work, so estimates also use `dispatch`, not the GET-only `dispatch_readonly`. No options discovery, complete policy payload or configuration update is required. Do not change activation, criteria, relationships or schedule to make the action succeed. If the server rejects an inactive or already-running policy, show that response; activation is performed in Salesforce UI.

Archive/Purge estimates do **not** require activation. Archive run-now rejects an inactive policy; Purge run-now can be accepted and then skipped if inactive. Verify active state before either run; activation itself remains UI-only. Import has no public active flag. Do not change configuration or require options/relationships discovery for an existing-policy action.

If a same-policy in-progress execution is already known, report and monitor it instead of submitting a duplicate. Current services can reject duplicates with an error (including HTTP 400); do not promise that the API returns the existing run as an acceptance acknowledgment. Preserve the actual error and reconcile before any retry. A new execution after the current one finishes requires a separate request.

For example, after resolving the policy ID, send these tool arguments for an Archive estimate (replace the placeholder with that ID):

```json
{
  "method": "POST",
  "path": "/services/data/v68.0/platform/data-resilience/archive/policies/archive/{policyId}/estimate"
}
```

The Core action contract returns HTTP **202 Accepted**. Some indexed descriptions list 200; report the actual received status and body rather than rewriting them. The following is an illustrative acceptance shape, not an observation or completed result:

```json
{
  "policyId": "<resolved policy ID>",
  "status": "Accepted",
  "message": "Request accepted for processing. Completion is asynchronous."
}
```

This confirms submission, not completion. The response contains **no activity/job ID, request ID, record count or completed estimate**. Tell the user the estimate or run has been requested, then verify the outcome below. Do not fabricate an identifier or reuse the policy ID as an activity ID.

### Follow completion and report actual results

- Before submission, note the current time and the most recent matching `ArchiveActivity` IDs when activity access is available. After acceptance, query activities for the same `ArchivePolicyDefinitionId`, the relevant operation type and the submission time window. Read `references/archive-activity-entity.md` for the fields and log correlation. Archive policy estimates use `Type = 'Estimate'`; Purge policy estimates use `Type = 'Purge-estimation'`. `Type = 'Analyzer'` is the separate org-wide Analyzer; Import run-now uses `Type = 'Import-data-archive'`.
- Read the matching activity's `Id`, `Status`, `StartTime`, `EndTime`, `ProgressPercentage`, `TotalRecordCount`, `SucceededCount`, `FailedCount`, `RecordsSizeInMb` and `FailureReason` as available. Report the actual returned counts, size and errors with their labels. Do not promise a root/child breakdown unless the result actually provides one.
- The 202 response cannot uniquely correlate simultaneous requests for the same policy. If several activities could match, report the ambiguity instead of attributing the latest activity to this request. If no new activity is visible, it can still be queued; report it as pending. If the caller cannot read activities, report acceptance and the monitoring limitation separately.
- Use bounded status checks. A running or missing activity is not a completed estimate, and a failed activity is not success. For a completed log-producing activity, use its activity `Id` and actual `Type` for log retrieval, not the policy ID.
- A timeout, connection loss or unexpected response can leave submission uncertain. Check matching activities and server state before retrying; do not automatically repeat the POST or run a different action. Keep the policy configuration unchanged.

Example monitoring query for an Archive estimate; replace the policy ID, and narrow to the recorded submission window before attributing a result:

```sql
SELECT Id, Status, Type, StartTime, EndTime, ProgressPercentage,
       TotalRecordCount, RecordsSizeInMb, FailureReason
FROM ArchiveActivity
WHERE ArchivePolicyDefinitionId = '<resolved policy ID>'
  AND Type = 'Estimate'
ORDER BY StartTime DESC
LIMIT 10
```

### Policy run limits

Submit one explicitly authorized action at a time and wait for its actual acceptance or rejection. Do not bulk-submit, burst, chain repeated runs or retry POSTs automatically. Acceptance is separate from completion; independent policies need not all finish before another separately authorized submission.

Use only execution limits established by current org metadata, actual response headers or verified service behavior. Do not assert a minute/hour run-now allowance, a fixed Purge/Import concurrency cap, or an Archive capacity floor merely from an execution count or a planning requirement. A run-now limit does not automatically apply to estimates.

When a same-policy in-progress execution is already known, monitor it instead of requesting another. If a service rejects a duplicate, preserve its actual error; do not invent an existing-run success acknowledgment. Reconcile an ambiguous submission before any retry and do not assume a duplicate is quota-free.

Scheduled and UI-started jobs can contribute to the observed running workload. That does not establish how their HTTP requests are charged. Do not label them quota-free or assign them to a request budget without evidence. The eight-active-boosted-policy configuration rule is separate from execution concurrency.

Honor actual `Retry-After` or reset headers when supplied. An HTTP 429 without identifying details does not establish which counter was exhausted. If no wait/reset value is returned, report that limitation rather than inventing one. Do not promise silent queuing, spare capacity, a completed estimate or successful execution from submission alone.

## Create, update and verify

1. Identify the policy type and requested behavior. For an existing policy, list/read and resolve its exact ID before writing; preserve its root and unrequested settings. Ask only for an ambiguous target or unresolved business choice.
2. Follow `policy-discovery.md` before constructing a create/update: GET `/policies/options` for current org choices and constraints, then use root/field-scoped options as needed. For Archive/Import manual related records in beta, GET `/policies/relationships` for supported direct children. Use returned API values and selectable edges; leave automatic relationships implicit. Stop the affected mutation if discovery fails or the requested choice is unavailable. Do not promise deep manual traversal during beta.
3. Load the complete creation examples below for the requested type. Replace the developer name, description, root object, query/filter and business choices with validated choices. All supported input fields must be present, including fields whose explicit value is `null`.
4. Create Archive and Purge with **`isActive: false`**. Read the returned ID and confirm inactive state. Do not activate because the user merely asked to create a policy. Import has no `isActive` field; do not invent one or promise an inactive Import policy.
5. An update is **PUT with the complete writable input**, not PATCH. GET the latest policy using `htmlEncode=false`, copy only the writable fields below, preserve explicit nulls and unrequested settings, and change the requested fields. Do not echo `policyId` or collection/output fields into the body. The HTML-encoding option prevents serialized JSON fields from being double-encoded during a GET → PUT round trip. Keep the root immutable. Preserve Archive relationship mode and selections in beta; apply the Import-specific selection rules below.
6. Activation of an inactive Archive/Purge policy requires the Archive admin UI, even when the user explicitly requests it. Do not propose a PUT that changes `isActive: false` to `true`. Preserve an existing active state for unrelated edits; only an explicit deactivation request authorizes changing it to `false`. Follow the boost check above before enabling boost.
7. After any update, verify the requested changes **and** preserved root object, relationship mode/selection, schedule and active state. If a write times out, reconcile by list/GET before retrying POST; a timeout can occur after a successful save.
8. Delete only the exact policies authorized by the user. GET afterwards and expect 404. Removing a Purge policy removes configuration; it does not purge archived data.
9. For a create-only request, finish after the requested creation/readback result or proposed verification, preserving inactive Archive/Purge state. Do not append optional or conditional activation, estimate or run procedures, a future-actions section, or a policy description implying future activation. Provide the activation UI handoff only when activation was explicitly requested.

### Complete writable fields

| Type | Required fields, including nullable fields |
|---|---|
| Archive | `developerName`, `description`, `rootEntityName`, `isActive`, `query`, `queryLimit`, `runFrequency`, `schedule`, `retentionYears`, `retentionMonths`, `retentionSource`, `archivePolicyRelObjSelection`, `relatedObjects`, `isArchiveRelatedFiles`, `contentDocumentObject`, `isAnalyzed`, `isBoostEnabled`, `isLogFailuresAndContinue`, `dataProtectionThreshold`, `previewFields` |
| Import | `developerName`, `description`, `rootEntityName`, `archivePolicyRelObjSelection`, `relatedObjects`, `retentionYears`, `retentionMonths`, `retentionSource`, `isArchiveRelatedFiles`, `contentDocumentObject` |
| Purge | `developerName`, `description`, `rootEntityName`, `isActive`, `filterConditions` |

Use JSON booleans for flags and integers for retention/protection. `queryLimit` is an **integer string**. `schedule` and `relatedObjects` are **serialized JSON strings**, whereas Purge `filterConditions` is a **JSON object**. Wrong JSON types can be rejected by the framework as `JSON_PARSER_ERROR` before policy validation runs; do not promise a field-specific domain error for those parser failures.

Before submitting any Archive create or update, validate the SOQL in `query` as well as `queryLimit`. The query must include a **root `LIMIT` with a positive integer**, equal to the numeric value of `queryLimit`. For example, `"queryLimit": "100"` requires the query itself to end in `LIMIT 100`; the separate field does not supply the missing SOQL clause. A LIMIT inside quoted text or a child subquery does not count. A missing root clause is rejected; a mismatch is rejected with `query LIMIT must match queryLimit.` Preserve the approved selection criteria when adding the matching clause. `ORDER BY ... LIMIT 100` is supported; Apex binds, `OFFSET`, locking, tracking and `ALL ROWS` are not supported in the stored query. These are local prewrite checks, not permission to execute the query or a policy job as validation.

## Values compatible with the policy UI

- `rootEntityName` is an object API value offered by policy options for the selected type, not merely an object present in global describe. The server validates eligibility and caller access. Keep the existing root on update for all three policy types.
- `previewFields` is a comma-separated string of direct field API values from the root-scoped `previewFields` option group, such as `Id,Subject` when offered. Honor its selection-count bounds (currently 1–15). Do not send an array, relationship paths (`Account.Name`), wildcards, duplicate names, or fields from another object.
- `dataProtectionThreshold`: integer 0–365, or explicit null for the org default. On Archive creation, send null unless the user requested a specific threshold. Do not fill this required field with an unrequested `0` or infer a default from option bounds; zero is an explicit threshold that requires the user's choice and compatible discovery bounds. On updates, preserve the saved threshold, including null or an explicitly saved zero, unless a change was requested.
- `retentionYears`: integer 0–99; `retentionMonths`: integer 0–11. Check the returned bounds and root-scoped `retentionSource` choices. `ArchivedDate` is the archived-date source in the examples; use it only when offered. Do not substitute a UI display label for its API value.
- `contentDocumentObject`: API value from the root-scoped owner choices when `isContentDocumentObjectAvailable` is true. Explicit null uses `All sObjects`; readback can return that label. Preserve the saved owner filter on an unrelated update rather than resetting it when discovery no longer offers a new choice.
- `isArchiveRelatedFiles`: boolean. Offer a new inclusion only when `isArchiveRelatedFilesAvailable` permits it for this root. Preserve existing settings unless the user requests a change. Related files may be shared with active records; make that consequence clear when the user requests inclusion.

### Whole-hour UTC schedules

Use the current `runFrequency` and `schedule.*` option groups for offered values. The following describes their wire format; it is not a fallback when discovery is unavailable.

`runFrequency` is exactly `Daily`, `Weekly`, or `Monthly`. `schedule` is a JSON string with matching `frequency` and `time_to_schedule` in `HH:00`, from `00:00` through `23:00`. Half-hour times and nonzero minutes are invalid. Null schedule is permitted only for Daily, defaulting to midnight UTC.

```json
{"frequency":"Daily","time_to_schedule":"09:00"}
```

Weekly also requires `day_of_week`: `Sunday` through `Saturday`. Monthly also requires `day_of_month`: `"1"` through `"31"` or `"last"`. Send canonical numeric strings; readback normalizes `"01"` to `"1"`. Preserve `"last"`.

### Related records

Use the public `archivePolicyRelObjSelection` field with a mode offered by policy options. See `policy-discovery.md` for traversal and complete selection rules.

- **Archive:** use `multi_level` or `all` when offered. For root-only manual creation use `multi_level` and `relatedObjects: "{\"relationships\":[]}"`; automatic inclusions still apply. Do not substitute `single_level` or promise deeper manual selections in beta. After creation, keep the saved mode and selections unchanged. A returned depth/expansion value does not authorize a beta relationship edit or a future capability. Other edits must preserve the complete saved selection, including an existing hierarchy.
- **Import:** creation and requested updates follow the UI's None, manual and All choices below. The direct-child restriction applies to manual selection and discovery. Preserve valid selections on an unrelated update. Do not copy Archive's `multi_level` into Import or turn an unavailable manual branch into an unsolicited All request.
- Copy manual entries' `parentObject`, `childName` and `fieldName` from rows returned as selectable. For example `{"parentObject":"Case","childName":"CaseComment","fieldName":"ParentId"}` is valid only when that exact edge is offered. Never submit automatically included edges explicitly or invent an edge from a display label. Preserve any existing saved ancestors/hierarchy during an unrelated edit.
- **All mode:** set `archivePolicyRelObjSelection: "all"` and `relatedObjects: "{\"relationships\":[]}"`. The service stores the UI's root All marker internally; public API readback retains `"all"` and emits the empty explicit-selection wrapper. Do not turn that empty list into None on an unrelated update, enumerate manual rows instead, or require the internal marker in API readback. See the complete fragment in `policy-discovery.md`.

### Import relationship choices

| UI choice | `archivePolicyRelObjSelection` | `relatedObjects` JSON string |
|---|---|---|
| Don't Archive Related Records | `null` | `"{\"relationships\":[]}"` |
| Manually Select Relationships | `"single_level"` | Wrapper containing the complete requested, selectable direct-child triples |
| Archive All Related Records | `"all"` | `"{\"relationships\":[]}"` |

Existing Import policies support requested changes between these modes and changes to their manual selection, independently of Archive's beta relationship immutability. Keep `developerName`, root and unrequested settings unchanged. A switch to None clears explicit selections; All follows the eligible imported-data hierarchy recursively, matching the UI rather than the direct-child manual limit. This does not guarantee that a particular descendant is available or a fixed numeric depth. A manual selection left empty reads back as None. Automatic inclusions still apply, so None is not a promise to exclude every related record.

For an Import All validation, create a disposable Import policy with All in the UI, GET it with `htmlEncode=false`, and expect public mode `"all"` plus an empty relationships wrapper. Reopen it in the UI to confirm All remains selected; do not compare the UI's internal marker byte-for-byte with public readback. Record this as untested until performed in the target org; source inspection alone does not prove which records a particular job will process. Do not run an import job to verify configuration.

### Purge filters

Use the structured `filterConditions` object, not raw SOQL or an interpolated SQL fragment. `rowsAction` is `AND` or `OR`; `rows` contains at least one object with `resourceValue`, `operatorValue` and `value`. Retain UI state such as `fieldType`, `isDate`, `dateRange`, `inputType` and `index` when round-tripping.

Use the root/field-scoped options for compatible fields, operators, values and relative-date units. Supported operator forms include `=`, `!=`, `==`, `!==`, or `< LAST_N_DAYS:` where offered. Relative-date values are positive integer strings; use the selected `dateRange` option's `valueMinimum`/`valueMaximum` and preserve the supported unit. The conversion to days must also fit a signed 32-bit integer. Arbitrary object/field names, operators, numeric overflow and injection values are rejected by the server. A Purge policy can eventually delete archived records when enabled/executed; default creation remains inactive.

For an archive-age condition, use `resourceValue: "archive_date"` **only when policy discovery offers it**, with the returned field type and supported date operator/unit. It is the archive-date choice, not the source record's `ClosedDate`, `CreatedDate` or `LastModifiedDate`. If discovery omits it, keep the requested archive-age mutation blocked and report the unavailable field; never substitute another date or add the virtual field from memory. The example below assumes discovery offered `archive_date` with type `DATETIME` and a days-based relative filter.

## Interpret errors honestly

Policy calls return direct JSON, not `{statusCode, body}` or `isSuccess` wrappers. Standard failures are arrays of objects containing `errorCode` and `message`. Show the **actual** HTTP status and server response, with sensitive values redacted. Do not manufacture a nicer server response in the agent.

| Result | Action |
|---|---|
| 400 `INVALID_INPUT` | Correct the named public API field or unsupported value; preserve the policy's existing state |
| 400 `JSON_PARSER_ERROR` | Fix the JSON type/syntax before retrying; this is a framework parser response |
| 401 / `INVALID_SESSION_ID` | Refresh the existing configured session through the normal auth flow |
| 403 | Surface the access/gate restriction; do not attempt to bypass it |
| 404 | Recheck type, ID and API version; after an authorized delete it is the expected verification |
| Quota exhaustion, including a received 429 | Stop the workflow, preserve the actual status/body and any retry/reset headers, and follow Policy API limits above; do not retry in a loop |
| 5xx / timeout | Report the actual failure; reconcile saved state before retrying a mutation |

For an explicitly requested validation demo, take a complete valid body, change **one** correctly typed value (for example Archive `retentionMonths` to integer `12`), and call PUT on a disposable inactive fixture. Expect 400 with a field-specific message. GET afterwards to prove the invalid update did not change persisted values. These requests can consume both budgets: the attempted update belongs to the configuration allowance and its reads to the other-policy allowance. Do not assume a rejected request is free, or run validation demos/repeated invalid variants as routine verification. Do not deliberately send a wrong JSON type and label the resulting parser error as a policy validator response.

## Complete policy creation examples

These are request-body templates, not org observations or defaults for every customer. Resolve supported API choices through `policy-discovery.md` and replace the sample values with validated business choices. Do not send a template as a fallback when discovery fails. The Archive example uses 180 days; do not silently treat that as six calendar months.

### Archive policy

```json
{
  "developerName": "Headless_Archive_Demo",
  "description": "Inactive Archive configuration for closed Cases older than 180 days",
  "rootEntityName": "Case",
  "isActive": false,
  "query": "SELECT Id FROM Case WHERE IsClosed = true AND ClosedDate < LAST_N_DAYS:180 LIMIT 100",
  "queryLimit": "100",
  "runFrequency": "Daily",
  "schedule": "{\"frequency\": \"Daily\", \"time_to_schedule\": \"09:00\"}",
  "retentionYears": 3,
  "retentionMonths": 0,
  "retentionSource": "ArchivedDate",
  "archivePolicyRelObjSelection": "multi_level",
  "relatedObjects": "{\"relationships\":[]}",
  "isArchiveRelatedFiles": false,
  "contentDocumentObject": null,
  "isAnalyzed": false,
  "isBoostEnabled": false,
  "isLogFailuresAndContinue": false,
  "dataProtectionThreshold": null,
  "previewFields": "Id,Subject"
}
```

### Import policy

```json
{
  "developerName": "Headless_Import_Demo",
  "description": "Import configuration for Cases; execution requires an explicit run request",
  "rootEntityName": "Case",
  "archivePolicyRelObjSelection": null,
  "relatedObjects": "{\"relationships\":[]}",
  "retentionYears": 3,
  "retentionMonths": 0,
  "retentionSource": "ArchivedDate",
  "isArchiveRelatedFiles": false,
  "contentDocumentObject": null
}
```

### Purge policy

```json
{
  "developerName": "Headless_Purge_Demo",
  "description": "Inactive configuration for Cases archived more than 180 days ago; does not run a purge",
  "rootEntityName": "Case",
  "isActive": false,
  "filterConditions": {
    "rowsAction": "AND",
    "rows": [
      {
        "resourceValue": "archive_date",
        "operatorValue": "< LAST_N_DAYS:",
        "value": "180",
        "fieldType": "DATETIME",
        "index": 0,
        "isDate": true,
        "inputType": "date",
        "dateRange": "days"
      }
    ]
  }
}
```
