# Salesforce API usage standards

Referenced from [../SKILL.md](../SKILL.md) - pull this in while a service's data-access pattern is being designed, whenever a workload's shape (data volume, request rate, record-linking) makes one of these decisions live. Not something to run end-to-end on its own.

## When this applies

- A compute app operation will process more than a few hundred records in one call (bulk load/export, nightly sync, backfill).
- The app makes Salesforce API calls in a loop, on a schedule, or in response to high-frequency events - anywhere retry/backoff and rate-limit awareness matter.
- A workload needs multiple related record writes and it's unclear whether `UnitOfWork`/Composite Graph, Bulk, or plain Composite Batch is the right fit.
- Someone's asking "will this hit a Salesforce limit" for a design already in progress.

For secret handling, injection, or auth-mode-misuse review, see [security-review.md](security-review.md) instead.

## Rate limits and retries

**The real rate-limit signal is HTTP 403 with an error code of `REQUEST_LIMIT_EXCEEDED` - not 420 or 429.** Salesforce's REST API does not use the HTTP status codes commonly associated with rate limiting elsewhere; code that only checks for 429/420 will silently miss the actual limit-exceeded condition and either loop forever or fail without a clear signal. Check the response body's error code, not just the status family.

Known ceilings to design around:
- **API call volume, per 24-hour rolling window:** roughly 100,000+ for Enterprise/Unlimited-tier orgs (exact figure is edition/license/add-on dependent - confirm against the specific target org's actual limit rather than assuming a number), 15,000/day for Developer Edition.
- **Concurrent long-running requests** (any single request running >20 seconds): 25 for production/sandbox orgs, 5 for Developer Edition/Trial orgs. A compute app doing several slow SOQL queries or Bulk jobs concurrently against the same org can hit this well before the daily call cap.

On a `REQUEST_LIMIT_EXCEEDED` response: MUST back off (exponential, with jitter) and retry — do not fail the request outright, unless the operation is user-interactive and a fast failure is the better UX (surface that as a design choice to the developer rather than picking silently). NEVER retry in a tight loop with no backoff; that's how a single throttled request turns into a sustained overage.

## REST vs. Bulk vs. Composite: choosing the right one

| Need | Use | Why |
|---|---|---|
| Single record read/write, no cross-record dependency | Plain `DataApi`/`data_api` `query`/`create`/`update`/`delete` (see [languages/nodejs.md](languages/nodejs.md), [languages/python.md](languages/python.md)) | Simplest path, already wired by the AppLink SDK |
| Multiple related records that must succeed or fail together | `UnitOfWork` (wraps Composite Graph) | Atomic - "each graph is guaranteed to either complete all its subrequests successfully or to be rolled back completely." Max 500 sub-requests/graph, max 75 graphs/payload |
| Multiple independent operations, no atomicity needed, moderate count | Composite Batch (via jsforce/simple-salesforce - the AppLink SDK doesn't wrap this) | Fewer round-trips than individual calls, no all-or-nothing constraint to design around |
| Large data volume (rough guideline: high hundreds to thousands+ of records) - load, export, or nightly/backfill jobs | Bulk API (via jsforce/simple-salesforce) | Built for volume - asynchronous, chunked, avoids burning the synchronous concurrent-long-running-request budget above |

**Don't default to looping single-record calls just because it's the simplest code to write.** A loop of 2,000 individual `create` calls both burns 2,000 API calls against the daily cap and is far slower than one Bulk job - the choice isn't just style, it has real limit and latency consequences.

## Query efficiency

- **Query only the fields actually used**, not `SELECT *`-equivalent field sprawl - SOQL doesn't support `SELECT *`, but a habit of listing every field on the object regardless of use has the same waste.
- **Filter as early and as selectively as possible** - an unfiltered or weakly-filtered query against a high-volume object can be slow enough to itself become a long-running request, spending part of the concurrent-long-running-request budget above.
- **Page with `queryMore`/`query_more`, don't try to force everything into one response** - `dataApi.query()` returns `done: false` plus a `nextRecordsUrl` when more records remain; iterate rather than assuming a single call returns everything.
- **Note:** this reference doesn't have confirmed, sourced guidance on SOQL selectivity/index-usage internals (when the query optimizer will or won't use a custom index) - flag that as an open gap rather than guessing if a workload's performance hinges on it, and point the developer to Salesforce's query optimization documentation or an org-specific query plan check.

## API versioning

Use the `apiVersion` the AppLink SDK's request context already supplies (`context.org.apiVersion` in Node, `ctx.api_version` in Python - see [languages/nodejs.md](languages/nodejs.md), [languages/python.md](languages/python.md)) when constructing a gap-filling library's connection, rather than hardcoding a version string. This keeps the compute app's API calls aligned with whatever version the invoking org's request context is actually using, and avoids a hardcoded version silently drifting out of date as Salesforce ships new releases.

## Open research gaps

Flagged explicitly rather than papered over:
- **Access-mode-specific limit guidance** (does `user-plus`'s elevated permission set change any of the above ceilings) was not confirmed during this reference's research - treat the limits above as applying regardless of auth mode unless proven otherwise for a specific org.
- **SOQL selectivity/indexing depth** - see "Query efficiency" above.

## References

- Composite Graph API atomicity/limits: https://developer.salesforce.com/docs/platform/api-rest/guide/resources-composite-graph-introduction.html and https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/resources_composite_graph_limits.htm
- Salesforce API request limits (edition-dependent): https://developer.salesforce.com/docs/atlas.en-us.salesforce_app_limits_cheatsheet.meta/salesforce_app_limits_cheatsheet/salesforce_app_limits_platform_api.htm
- Bulk API 2.0 overview: https://developer.salesforce.com/docs/atlas.en-us.api_asynch.meta/api_asynch/
