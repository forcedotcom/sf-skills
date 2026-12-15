# Node.js: AppLink SDK, plus jsforce for gaps

Referenced from [../../SKILL.md](../../SKILL.md) - "Choosing a language."

## Always scaffold and start from the AppLink SDK

`sf template generate compute --name <ServiceName> --compute-language node` wires up a Fastify plugin (`src/plugins/heroku-applink.js` in the reference app) that runs a `preHandler` on every route: it reads the `x-client-context` request header, base64-decodes and JSON-parses it, and constructs a `Context` (with a nested `Org` carrying `dataApi`, `id`, `domainUrl`, `apiVersion`, `user`). It attaches the result as `request.sdk = { event, context, logger }`. **Every route handler's first stop for org access is `request.sdk.context.org.dataApi`** - this is the primary and default integration path, not one option among several.

This only populates if the inbound request actually carries `x-client-context` - i.e. only requests that came in through the published External Service have a usable data API. A request with no such header (health checks, direct local testing without the simulation steps in [../testing-and-local-invocation.md](../testing-and-local-invocation.md)) has no data-api context; don't assume it always exists.

## What the SDK covers directly

- **SOQL query:** `dataApi.query(soqlString)` - build the SOQL string yourself, the SDK doesn't build it for you. Use `queryMore` to page through `nextRecordsUrl` when `done` is `false`.
- **Single-record CRUD:** `create(record)`, `update(record)`, `delete(type, id)` - a record is `{ type: "Account", fields: { Name: "..." } }` (update requires `fields.Id`). Use these only for a single record with no cross-record dependency.
- **Multi-record, related, or all-or-nothing writes: `UnitOfWork`, not a loop of individual calls.** Get one via `dataApi.newUnitOfWork()`, register operations with `registerCreate(record)` / `registerUpdate(record)` / `registerDelete(type, id)` - each returns a `ReferenceId`. To link a not-yet-committed record into a later operation (e.g. a Contact's `AccountId` pointing at an Account created in the same call), pass that `ReferenceId` as the field value - **Node needs `.toApiString()` explicitly** (Python auto-converts; see [python.md](python.md)). Commit with `dataApi.commitUnitOfWork(unitOfWork)`, returning a map of `ReferenceId -> result`.

`UnitOfWork` wraps Salesforce's Composite Graph API (`POST /services/data/v{version}/composite/graph`) - it threads the `@{referenceId.field}` cross-reference syntax and matches sub-responses back to the operations that produced them. **Each graph is atomic, confirmed**: per Salesforce's Composite Graph docs, "each graph is guaranteed to either complete all its subrequests successfully or to be rolled back completely" - `allOrNone` is implicitly `true` for every graph. Known limits: max 500 sub-requests per graph (also 500 total across all graphs in one payload), max 75 graphs per payload. Salesforce favors many small graphs over one large one - split a `UnitOfWork` with hundreds of registered operations into multiple smaller commits.

**Neither SDK wraps Describe** (`DataApi` only has `query`/`create`/`update`/`delete`/`UnitOfWork`). Before writing SOQL/CRUD code that references a specific custom object/field, verify the exact API name against the target org at development time - `sf sobject describe --sobject <ObjectApiName> --target-org <alias> --json` or Salesforce's MCP server if connected. Don't ship a guessed field name (e.g. assuming `Warranty_Status__c` exists) unverified.

## Where the SDK has gaps: jsforce

The AppLink SDK has no Bulk API, no Composite (non-graph) API, no Tooling/Metadata/Chatter API, and no sObject Describe wrapper. Where a workload genuinely needs one of these - bulk load/export over ~2,000 records, a Composite Batch of independent (not linked) sub-requests, a Tooling API call, a runtime Describe for a generic/config-driven integration - reach for **jsforce** (`github.com/jsforce/jsforce`) rather than hand-rolling raw REST calls or reimplementing what jsforce already does correctly.

**Maintenance/safety verdict: safe to recommend.** MIT license, steady monthly release cadence, ~1.3M weekly npm downloads, no known security advisories, actively maintained (not archived, regular commits).

**Never let jsforce perform its own OAuth/login.** Construct its `Connection` directly from the access token AppLink's request context already gave you - this is a second consumer of the *same* request-scoped credential, not a second, independent auth path:

```js
const jsforce = require('jsforce');

// Inside a route handler, using the same request.sdk context the DataApi uses:
const conn = new jsforce.Connection({
  accessToken: request.sdk.context.org.dataApi.accessToken, // exact accessor depends on SDK version - confirm against the installed package if this doesn't resolve
  instanceUrl: request.sdk.context.org.domainUrl,
  version: request.sdk.context.org.apiVersion,
});

// Now jsforce can do what DataApi can't, e.g. Bulk API:
const results = await conn.bulk.query('SELECT Id FROM Account WHERE ...');
```

**Build a fresh `Connection` per request, from that request's own context - never cache or reuse one across requests.** AppLink tokens are request-scoped, not ambient; a cached `Connection` built from one request's token would either go stale or, worse, leak one user's authorization into a later request handled under a different user's context.

**Never let the access token reach anywhere other than the invoking org's own Salesforce API.** Building `conn` from `request.sdk.context.org` is fine because jsforce only ever uses it to call `{instanceUrl}/services/data/...` on Salesforce's own servers. Don't pass that same token (or the `Connection` object it's embedded in) to a third-party HTTP call, a webhook or callback URL on any other host than the invoking org's own, or any log/response payload - see [../security-review.md](../security-review.md) for the full check.

Use jsforce specifically for: Bulk API (large data volume - see [../api-standards.md](../api-standards.md) for when Bulk beats REST), Composite Batch (independent, non-graph-linked sub-requests), Tooling/Metadata API calls, and runtime sObject Describe for genuinely dynamic/config-driven integrations (not as the default way to look up a field name you could just ask about - see "verify the exact API name" above). Don't reach for jsforce for anything `DataApi`/`UnitOfWork` already covers - that duplicates a code path the SDK already gives you for free and scoped correctly.

## Async operations

The SDK has no async request handling. For operations that use `callbacks`, implement reply-then-continue in the app's own framework; the reference app's Fastify `config.salesforce.async` plugin is one example. For the callback POST, the callback endpoint requires the org access token. Use plain `fetch` with `redirect: 'manual'` (or `'error'`) and an `Authorization: Bearer <accessToken>` header, after the `callbackUrl` passes the check in [../async-requests.md](../async-requests.md) (compare against `context.org.domainUrl`); `fetch` follows redirects by default, so the option is required. Treat any `3xx` as a failure. `org.request(callbackUrl, ...)` also attaches the Bearer token, but its redirect behavior is unverified, so use it only after the check passes and after confirming it does not follow redirects. If the check fails, return `400` before acknowledging and send nothing, with no fallback to another HTTP client. Full pattern: [../async-requests.md](../async-requests.md).

## Testing

The scaffold configures **tap 21** and sets `allow-incomplete-coverage`, so `npm test` itself doesn't fail on low coverage. `build_and_test.py` enforces the 90% bar: it runs the tests with tap's `json-summary` report and fails when lines, statements, functions or branches are below 90%, naming each one. It also runs `npm install --ignore-scripts` first when `node_modules/` is missing, so dependency install scripts never run during the gate. Run tests via:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/build_and_test.py" --source-dir <service-dir> --json
```

Do NOT run `npm test` directly — it skips the coverage gate; `build_and_test.py` enforces it and emits the structured JSON the deploy workflow depends on.

**Do not add `@tapjs/coverage` or `lines`/`branches` keys to the `tap` config.** tap 21 has no separate coverage package and no per-metric thresholds (it can only demand 100% or none); `allow-incomplete-coverage` is what lets `build_and_test.py` apply the 90% bar instead. See the [tap 21 docs](https://tapjs.github.io/tapjs/) for the coverage options.

**A fresh scaffold fails the gate until you add tests.** The unmodified Node scaffold is below the 90% bar; the uncovered code is in `src/plugins/heroku-applink.js`. Write tests for your routes and for that plugin's request-context handling before expecting `build_and_test.py` to pass.

Write tests with tap's built-in assertion API:
```js
import t from 'tap'
t.test('description', async t => {
  t.equal(actual, expected)
  t.ok(value)
  t.match(actual, { field: 'value' })
})
```

## References

- Composite Graph API atomicity/limits: https://developer.salesforce.com/docs/platform/api-rest/guide/resources-composite-graph-introduction.html
- SObject Describe / Global Describe: https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/resources_sobject_describe.html
- jsforce: https://github.com/jsforce/jsforce
- tap 21 docs: https://tapjs.github.io/tapjs/
