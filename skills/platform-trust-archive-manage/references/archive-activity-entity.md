# ArchiveActivity — Data Model Reference

`ArchiveActivity` is the platform entity that records **job metadata for Salesforce Archive jobs**, including policy runs, policy estimates, Analyzer, unarchive and export. Every archive job produces one `ArchiveActivity` record; you read it to learn a job's status, progress, and outcome, and you use its `Id` + `Type` to check whether the job's logs exist.

## Entity facts

| Property | Value |
|----------|-------|
| API name | `ArchiveActivity` |
| Key prefix | `8qv` (record Ids start `8qv…`) |
| Owning product | Salesforce Archive (Trusted Services Archive) |
| Kind | **Standard platform entity** (not a custom object) |
| License gate | Requires the Trusted Services Archive add-on — absent on orgs without the add-on |
| Name field | Auto-number, mask `ARCV-{0000000000}` |
| Flow-enabled? | **No** — `isProcessEnabled=false`. A Flow "Get Records" element on it fails: "You can't get ArchiveActivity records in a flow." Query via SOQL / Connect / Reports. |

## Fields

| Field | Type | Meaning |
|-------|------|---------|
| `Name` | Auto-number | `ARCV-…` job identifier |
| `Status` | enum `ArchiveActivityStatus` | Lifecycle: scheduled, running / **In Progress**, completed, **Failed**, canceled, **Ended With Errors** |
| `Type` | enum `ArchiveActivityType` | The job mode. Policy actions use `Archive`, `Purge`, `Estimate`, `Purge-estimation` and `Import-data-archive`; org-wide Analyzer uses `Analyzer`. Other modes include unarchive and export. **Pass the activity's actual value as `reportType` for log-availability checks.** |
| `StartTime` | DateTime | When execution began |
| `EndTime` | DateTime | When execution finished/terminated (blank while running) |
| `ArchivePolicyDefinition` | Lookup (FK) | Parent `ArchivePolicyDefinition`; child relationship `ArchiveActivities` |
| `RootEntityName` | Text | API name of the target sObject being archived |
| `TotalRecordCount` | Long | Records initially selected (succeeded + failed + skipped) |
| `AttemptedRootRecordsCount` | Long (formula) | `SkippedRootRecordsCount + FailedCount + SucceededCount` — top-level records actually attempted |
| `SkippedRootRecordsCount` | Long | Top-level records skipped (validation, exclusion filters, data-protection thresholds) |
| `SucceededCount` | Long | Records processed without error |
| `FailedCount` | Long | Records that failed (validation, missing refs, exceptions) |
| `ProgressPercentage` | Double | Percent complete |
| `FailureReason` | Long text | Why the job failed/partially completed (system error messages or policy-level failures) |
| `RecordsSizeInMb` | Text | Estimated total size of processed records (MB) |

> The entity also defines a `ProgressIcon` display formula for list views; it is not useful for programmatic monitoring — read `Status`, `ProgressPercentage`, and the count fields directly.

## How ArchiveActivity links to the Connect API

The log-availability endpoints (`get-execution-details-stream-url`, `get-failed-records-stream-url`) take:

- `requestId` = an `ArchiveActivity` **`Id`** (`8qv…`) of a completed, log-producing job, and
- `reportType` = that same activity's **`Type`** value.

So the monitoring pattern is: **query `ArchiveActivity` → pick the job(s) of interest → pass each job's `Id` and `Type` to the stream-url operation → check `url != null`.** See `../examples/monitor-failed-jobs.md`.

## Correlate a policy action with its activity

Policy run-now and estimate actions return HTTP **202 Accepted**, with `policyId`, `status` and `message`. This acknowledges asynchronous submission, not a completed run or estimate. The response contains **no activity/job ID, request ID, record count or completed estimate result**. A policy ID starts `8qu`; an activity ID starts `8qv`. Never substitute the policy ID for an activity/log `requestId` or invent a job identifier.

| Policy action | Activity `Type` |
|---|---|
| Archive run-now | `Archive` |
| Archive estimate | `Estimate` |
| Purge run-now | `Purge` |
| Purge estimate | `Purge-estimation` |
| Import run-now | `Import-data-archive` |

Use the actual org's available fields and returned type values. A policy estimate is not the org-wide `Analyzer`, and Import activities must not be queried using an invented `Type = 'Import'` value.

Before an authorized action submission, record the submission time and, when activity access is available, the IDs of recent matching activities. After acceptance, obtain a bounded set of candidates for the same `ArchivePolicyDefinitionId` and action type. For example, replace the policy-ID placeholder before querying an Archive estimate:

```sql
SELECT Id, Name, Status, Type, StartTime, EndTime, ProgressPercentage,
       TotalRecordCount, SucceededCount, FailedCount, RecordsSizeInMb,
       FailureReason, ArchivePolicyDefinitionId
FROM ArchiveActivity
WHERE ArchivePolicyDefinitionId = '<resolved Core policy ID>'
  AND Type = 'Estimate'
ORDER BY StartTime DESC
LIMIT 10
```

These are candidate activities, not proof that the newest row belongs to this POST. Compare against the pre-submission IDs and the submission window; use `StartTime` when present. If a same-policy repeat is associated with an existing in-progress execution, monitor that run rather than insisting on a fresh activity ID. A queued activity may not have a start time, and a new activity may not yet be visible. Do not filter those possibilities into a false failure or automatically repeat the action. If concurrent, scheduled or UI-triggered work makes attribution ambiguous, report that ambiguity. The 202 response alone cannot uniquely correlate simultaneous requests for the same policy.

Use bounded read-only checks of the correlated activity's actual `Status`, `EndTime`, progress, counts, size and failure reason before reporting an outcome. Missing or running work remains pending; failed work is not a completed successful estimate. Report only counts and breakdowns actually returned. If the caller cannot read activities or the target schema differs, report acceptance and the monitoring limitation separately without guessing fields, changing permissions or switching orgs. An uncertain or timed-out submission requires reconciliation before any retry.

For a completed log-producing activity, pass that activity's actual `Id` and `Type` to log availability. Some actions may have no corresponding log; `url: null` does not turn submission acceptance into proof of completion or success.

## Example SOQL

```sql
-- Failed or in-progress jobs in the last 7 days, newest first
SELECT Id, Name, Status, Type, StartTime, EndTime, ProgressPercentage,
       TotalRecordCount, SucceededCount, FailedCount, SkippedRootRecordsCount,
       RootEntityName, FailureReason, ArchivePolicyDefinitionId
FROM ArchiveActivity
WHERE (Status = 'Failed' OR Status = 'In Progress' OR Status = 'Ended With Errors')
  AND StartTime >= LAST_N_DAYS:7
ORDER BY StartTime DESC
```
