---
name: platform-trust-archive-manage
description: "ALWAYS USE THIS SKILL for Salesforce Archive (Trusted Services Archive): configure Archive, Import and Purge policies; estimate Archive/Purge policies; run existing policies now; search, view, unarchive, analyze, mask and erase archived records; check storage and ArchiveActivity job status/logs through the Archive Connect API. TRIGGER for archive policies, policy estimates, policy run-now, archive jobs, ArchiveActivity, archived-record search, related records, storage, failures, RTBF or masking, including explanations and runbooks. SKIP generic export/backup unrelated to Salesforce Archive and building policy UI metadata."
metadata:
  version: "1.2"
  domains: ["Platform"]
  cliTools:
    - tool: ["sf"]
      semver: ">=2.0.0"
---

# Salesforce Archive

Use the Archive Connect API for Salesforce Archive (Trusted Services Archive) policies and archived records, and `ArchiveActivity` for job status and logs.

## Scope

Manage Archive/Import/Purge configuration, explicit deactivation and run-now; estimate Archive/Purge policies; search/view, unarchive, analyze, mask or erase archived records; inspect storage and job logs. Activate inactive Archive/Purge policies in the Archive admin UI.

Do not deploy `ArchivePolicyDefinition` metadata directly, build UI, or substitute generic backup/export tools. `ArchiveActivity` is not Flow-queryable.

---

## Required Inputs

Gather or infer before acting:

- **Operation intent**: search (this is also how you view archived records), unarchive, analyze, mask, RTBF, storage check, job-status/log lookup, policy configuration, policy estimate, or policy run-now.
- **Target sObject** (`sobjectName`): required for search and unarchive.
- **Filters**: search and unarchive require `sobjectName` + at least one filter.
- **For log-availability checks**: the `requestId` (an `ArchiveActivity` Id, `8qv…` prefix) of a completed, log-producing job, and `reportType` = that activity's `Type`.

Preconditions (confirm or surface to the user if a call returns a not-permitted error):
- The **org** must have Salesforce Archive enabled. Every operation is gated on this first.
- Each operation requires a **specific user permission** on top of the org gate — see the Permissions table below. There is no single "archive admin" role; access is per-capability.

---

## Permissions

Every operation first requires the org to have Salesforce Archive enabled. On top of that org gate, each capability is gated by a distinct **user permission**. Identify a missing permission from the table only when the server response explicitly names it; a generic authorization error does not identify its cause.

| Operation | User permission required |
|-----------|--------------------------|
| Archive / Import / Purge policy CRUD and actions | `DefineArchivePolicy` / `ImportData` / `DefinePurgePolicy`, respectively; also requires policy API gate |
| `search-archived-records`, `get-search-archived-records-next-page` | `ViewSearchPage` (Archive Search) — **not** `ViewArchivedRecords` |
| `search-archived-records-with-sharing-rules` | `ViewArchivedRecords` |
| `unarchive-records` | `UnarchiveSdk` |
| `forget-archived-records` (RTBF) + `get-rtbf-status` | `Rtbf` |
| `mask-archived-records` + `get-masking-status` | `Rtbf` (masking shares the same `Rtbf` permission — **not** a separate entitlement) |
| `run-analyzer`, `get-analyzer-report`, `get-archive-storage-used` | `ArchiveAnalyzer` |
| `get-execution-details-stream-url`, `get-failed-records-stream-url` | `ViewActivitiesPage` (Archive Activities) |

---

## Policy workflow

Load the required reference content explicitly before writing a policy plan or call; activating this skill alone does not load its references. For Archive, Import or Purge configuration requests, read `references/policy-discovery.md`, then the **Policy management through the Archive Connect API** section and complete examples in `references/connect-api-operations.md` before constructing create/update calls. For "estimate this policy", "how many records would this policy archive?" or "run this policy now", use **Policy actions: estimate and run now** below and the [action contracts](references/connect-api-operations.md#policy-estimates-and-run-now). Existing-policy actions use the saved policy; they do not require configuration options or relationships discovery.

Review [Policy API limits](references/connect-api-operations.md#policy-api-limits) before calls and [Active boosted policies](references/connect-api-operations.md#active-boosted-policies) before enabling Archive boost. The eight-active-boosted rule applies to Archive configuration; an inventory count does not prove backend enforcement. Policy activation remains [UI-only](references/connect-api-operations.md#policy-activation); supported estimates and run-now use the action APIs, with actual target-org gates and responses authoritative.

After creating an Archive/Purge policy, report the verified inactive state without asking whether to activate it or offering activation as the next step. If the user explicitly requests activation, explain that it must be done in the Archive admin UI and provide that handoff directly; do not ask for confirmation to send an activation API request.

For an activation-only request, finish with the UI handoff and necessary policy readback checks. Explain requested operating conditions briefly, without appending future run/estimate call recipes or job-monitoring queries. Archive/Purge estimates remain available while inactive. For a run-now request, a known same-policy in-progress execution permits monitoring only; urgency does not authorize a duplicate.

On Archive creation, use `dataProtectionThreshold: null` for the org default unless a specific threshold was requested. Do not silently choose `0` from an example or numeric minimum. On updates, preserve the saved threshold unless the user requests a change.

**Required discovery, beta support and confirmed business choices must permit a configuration change before constructing its create/update body.** If a required options or relationships read fails, the requested change is unsupported, or a required business choice is unresolved, stop that change and provide diagnostics and read-only planning only. Do not construct or offer its policy POST/PUT body, including a standalone body labeled conditional, illustrative or non-executable, a root-only fallback or an alternate-policy workaround. Successful discovery does not remove a beta restriction.

For an otherwise supported manual request with a separate deeper-branch question, answer briefly:

> That deeper manual selection is unavailable in this beta. I’ll keep the approved direct-child selection.

Keep manual selection distinct from actual archive inclusion; claim descendant inclusion or exclusion only when supported by evidence.

End that explanation without listing other modes or asking to switch, and continue only the approved supported selection. If the unsupported branch is required by the policy itself, this pattern does not apply: stop the policy change under the rule above.

1. Resolve the requested policy type and business outcome. Keep the complete requested relationship branch distinct from matched API rows: an automatic ancestor does not establish the requested descendant's inclusion. For an existing policy, list all relevant pages, resolve the exact ID, and GET its current writable settings with `htmlEncode=false`. Keep the saved root object. Ask only for unresolved business choices or ambiguous targets.
2. Use API v68.0 native REST paths under `/services/data/v68.0/platform/data-resilience/archive/policies`. Configuration collections are `/{kind}` and individual policies are `/{kind}/{policyId}`, where `kind` is `archive`, `import` or `purge`; creation POSTs include that type segment. Use only the returned policy ID; without a response, use a returned-ID placeholder. Never invent an ID or its prefix. With Codey, use `dispatch_readonly` for GET and `dispatch` for mutations; provide query inputs through `query_params`. Reuse the authenticated org. Surface gate/permission failures without changing identities.
3. Before creating or updating, GET `/options` with `policyType` and use `rootEntityName` for dependent choices. For field-dependent options, Archive uses an offered direct root `fieldName`; Purge uses an offered filter-field API value, including virtual `archive_date` only when discovery offers it. Use returned option `value` tokens, types and bounds. Labels are for display. Never substitute a remembered dropdown or assume an object is eligible because it exists.
4. For Archive/Import related records, GET `/relationships` with query parameters `policyType` and `rootEntityName`. Root discovery does not take response-row `parentObject` or `depth` as query inputs. Use returned root-child choices for this beta workflow's manual selections, submit only `isSelectable` relationships, and keep automatic relationships implicit. Do not offer deep manual traversal because a response exposes a larger `maximumDepth` or `canExpand: true`. Consider `all` mode only when the user explicitly requests it, using the public encoding in the discovery reference. Do not offer All or predict its unobserved descendant coverage as an alternative in an answer about an unsupported manual branch. Purge has no related-record selection.
5. Start from the selected type's [complete writable fields](references/connect-api-operations.md#complete-writable-fields) and creation example, retaining every field and explicit null. Use public `developerName` and `description`; policy type belongs in the route. Archive `runFrequency` is required separately from `schedule`, even when the serialized schedule contains its matching `frequency`. A non-null `schedule` is a JSON string containing matching `frequency` and `time_to_schedule`; `relatedObjects` is a JSON string containing a `relationships` wrapper, including for manual selection. For example, one selectable edge is encoded as `"{\"relationships\":[{\"parentObject\":\"Case\",\"childName\":\"Case_Note__c\",\"fieldName\":\"Case__c\"}]}"` only when discovery offers that edge. Check these shapes against the reference before presenting any call. Before any Archive create/update, validate that `query` contains an explicit root SOQL `LIMIT` with a positive integer and that it equals the integer string `queryLimit`: `"queryLimit": "100"` requires `LIMIT 100` in the query itself. A quoted or subquery LIMIT does not satisfy this rule. Create Archive and Purge policies inactive; Import has no active flag. Creation does not authorize activation or running a job.
6. Updates are complete PUT requests: copy only the latest writable fields and preserve unrequested settings and valid selections. An already-active Archive/Purge policy can be edited while preserving `isActive: true`; set it to false only for an explicitly requested deactivation. Inactive-to-active changes require Salesforce UI. Archive relationship mode and selections are fixed after creation in beta, so preserve both on every update. Import supports requested changes among None, manual direct-child selection and All, matching its UI choices. Explain an unavailable requested change instead of silently dropping it or resetting other settings.
7. If discovery fails or the requested choice is unavailable, report the actual response and stop the affected mutation. Do not guess metadata, widen permissions, change orgs, or bypass discovery through a different API. A returned empty list or disabled capability is not permission to clear saved values.
8. GET after creation/update to verify requested values, inactive Archive/Purge state on creation, and preserved settings/relationships. Reconcile state before retrying a timed-out mutation. Delete only the exact configuration requested and verify GET returns 404. Do not run a job as verification. Claim a UI reopen check only when it was actually performed in the same org.
9. Show actual server outcomes, using public API field names when explaining validation errors. For request/response demos, show method, path, body, HTTP status and server body without authentication secrets. Separate planned calls, supplied examples and checks actually executed. For a create-only request, stop after its creation/readback result or proposed checks, preserving inactive Archive/Purge state. Do not append optional or conditional activation, estimate or run procedures, future-action sections, or a policy description implying future activation.

Archive create/PUT preflight: compare the body against all 20 writable keys before presenting or sending it: `developerName`, `description`, `rootEntityName`, `isActive`, `query`, `queryLimit`, `runFrequency`, `schedule`, `retentionYears`, `retentionMonths`, `retentionSource`, `archivePolicyRelObjSelection`, `relatedObjects`, `isArchiveRelatedFiles`, `contentDocumentObject`, `isAnalyzed`, `isBoostEnabled`, `isLogFailuresAndContinue`, `dataProtectionThreshold`, `previewFields`. Retain nullable keys explicitly.

### Policy actions: estimate and run now

1. List/read to resolve the exact existing policy, its type and Core policy ID; GET it with `htmlEncode=false`. Use its saved criteria and related-record selections. Ask only when the target or intended action is ambiguous.
2. Use the exact bodyless POST paths through `dispatch`: `/archive/{policyId}/estimate` or `/purge/{policyId}/estimate` for estimates, and `/archive/{policyId}/run-now`, `/import/{policyId}/run-now` or `/purge/{policyId}/run-now` for runs, relative to `/services/data/v68.0/platform/data-resilience/archive/policies`. The corresponding operation IDs are `estimateArchivePolicy`, `estimatePurgePolicy`, `runArchivePolicy`, `runImportPolicy` and `runPurgePolicy`. Read the [action contracts](references/connect-api-operations.md#policy-estimates-and-run-now). There is no Import estimate. Analyzer is org-wide; a root-only SOQL count is not a policy estimate. Do not silently substitute either.
3. Archive/Purge estimates can target an inactive policy. Archive/Purge run-now requires active configuration: if inactive, explain that activation must be performed in the UI and verify the updated state before running. Do not send an activation PUT, alter configuration to make a run succeed, or invent an Import active flag.
4. Execute only the action and policy the user requested. An explicit request to run an identified policy authorizes that run; creating, editing, estimating or demonstrating a policy does not. Explain the effect: Archive archives matching records, Import archives imported data, and Purge deletes archived data. Import is separate from unarchive/restoration. If a same-policy in-progress execution is already known, monitor that run instead of submitting a duplicate; any later new execution needs a separate request.
5. These actions share the policy API gates and per-type permissions used by CRUD. Check the connected catalog and exact route; report target-org availability or permission errors without changing identities or invoking an alternate controller. Do not require unrelated configuration discovery to run or estimate an existing policy.
6. The Core action contract returns `202 Accepted` with `policyId`, `status` and `message`. Preserve the actual HTTP status and body received; acceptance is not completion and returns no activity/job ID or completed estimate. Follow the [activity correlation guidance](references/archive-activity-entity.md#correlate-a-policy-action-with-its-activity), report missing or ambiguous results honestly, and reconcile an uncertain submission before retrying. Use bounded monitoring, never automatic POST retries or job-submission loops. Running counts do not establish execution caps, spare slots or request-budget charging. Keep unknown limits unknown; do not suggest trial submissions to discover them.

---

## Archived-record and job workflow

1. Read `references/connect-api-operations.md` before constructing a call; use its exact inputs and success signals. For status, progress or logs, also read `references/archive-activity-entity.md`; see `examples/monitor-failed-jobs.md` for the complete monitoring flow. Query activities through SOQL/Connect, never Flow.
2. Send literal routes below relative to `/platform/data-resilience/archive`. Operation labels are not URL segments; there is no `/connect` segment. With `sf`, prefix record-operation paths with `/services/data/v67.0`; follow the REST tool's version contract. On 404, check path, version, deployment and access; the status alone does not identify the cause.

| Operation | Method + path |
|---|---|
| Search | `POST /search` |
| Next page | `GET /search/next/{scrollId}` |
| Search with sharing | `POST /search/with-sharing-rules` |
| Unarchive | `POST /unarchive` |
| Analyzer / report | `POST /analyzer/run` · `GET /analyzer/report` |
| RTBF / status | `POST /rtbf` · `GET /rtbf/{requestId}` |
| Mask / status | `POST /mask` · `GET /mask/{requestId}` |
| Storage | `GET /storage/archive-used` |
| Execution / failure log | `GET /log/execution-details-stream-url` · `GET /log/failed-records-stream-url`; query `requestId`, `reportType` |

3. Follow dependent steps in order, interpret the operation's body-level outcome, and verify writes below. Policy runs and estimates use the separate v68 action workflow above; submission acceptance is distinct from completion.

---

## Verify-After-Write

| After this write | Confirm by |
|------------------|-----------|
| `run-analyzer` | Poll `get-analyzer-report` until the report is populated |
| `unarchive-records` | Re-run `search-archived-records` — confirm records left the archive |
| `forget-archived-records` (RTBF) | Poll `get-rtbf-status` with the returned `request_id` |
| `mask-archived-records` | Poll `get-masking-status` with the returned `request_id` |

---

## Record and job contracts

The operations reference contains the full request/response shapes and error handling. Retain these checks:

- Search/unarchive require `sobjectName` and at least one filter. Search uses a `dateRanges` array of `{field, from, to}`; unarchive uses a `dateRange` object. Supply full ISO datetimes, such as `2020-01-01T00:00:00Z`, rather than date-only values. Sharing-rule search uses `filtersJson` as a JSON-encoded object map.
- Stop pagination at `scroll_id == "-1"`. Feed, History, Relation and Share objects are not searchable; Files/Attachments are not retrievable through this API.
- HTTP 201 alone does not prove success: inspect `body.statusCode` for search and `body.isSuccess` for sharing-rule search. Analyzer `isRunning` is always null; poll the report.
- Log lookup needs a real completed, log-producing `ArchiveActivity` Id as `requestId` and its actual `Type` as `reportType`. A returned `url: null` means no log was resolved.
- Storage arrays are positional: 0=org data, 1=org files, 2=archive records, 3=archive files. `availableStorage[2]`/`[3]` are always 0 (unmetered/not tracked), not a full archive.
- Unarchive handles at most 1,000 matched records per request and 50 requests/hour/org; it restores each match's whole archived hierarchy.
- RTBF/masking allow at most 10 criteria entries (one per object) and share 10,000 root records/day. Masking is irreversible. Both use the `Rtbf` permission.

---

## Output Expectations

Return the requested API calls and interpreted outcomes, with verification. Distinguish planned/supplied examples from executed checks. Policy jobs require explicit intent; never execute them as verification. This skill produces no deployable metadata.

---

## Reference File Index

| File | When to read |
|------|-------------|
| `references/policy-discovery.md` | Before creating or updating a policy — org-specific options, beta relationship-selection rules and update preservation |
| `references/connect-api-operations.md` | Before constructing any Archive Connect API call — full per-operation contracts, success signals, and limits |
| `references/archive-activity-entity.md` | For any job-status / failure / progress / log task — `ArchiveActivity` field reference and its link to the log-availability endpoints |
| `examples/monitor-failed-jobs.md` | To follow an end-to-end monitoring flow: find failed/in-progress jobs, then check whether their logs exist |
