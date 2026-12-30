# Python: AppLink SDK, plus simple-salesforce for gaps

Referenced from [../../SKILL.md](../../SKILL.md) - "Choosing a language."

## Always scaffold and start from the AppLink SDK

`sf template generate compute --name <ServiceName> --compute-language python` mounts the SDK's `IntegrationAsgiMiddleware` on the Salesforce-facing sub-app (FastAPI/ASGI). It reads the same `x-client-context` header and stores the decoded `ClientContext` in a `contextvars.ContextVar` rather than attaching it to the request object. **Every route handler's first stop for org access is `sdk.get_client_context()`**, then read `context.data_api` directly (note: on `ClientContext` itself, not nested under `context.org` the way Node nests it under `context.org.dataApi`) - this is the primary and default integration path, not one option among several.

This only populates if the inbound request actually carries `x-client-context` - only requests that came in through the published External Service have a usable data API. A request with no such header has no data-api context; don't assume it always exists.

### ClientContext fields

| Attribute | Type | Description |
|---|---|---|
| `org` | `OrgContext` | The org context object |
| `data_api` | `DataApi` | Shortcut to `org.data_api` |
| `request_id` | `str` | The inbound request ID |
| `access_token` | `str` | The org access token |
| `api_version` | `str` | API version, e.g. `"68.0"` |
| `namespace` | `str` | App namespace (may be empty) |

**`context.logger` does not exist.** Use Python's standard logging module instead:

```python
import logging
logger = logging.getLogger(__name__)
```

## What the SDK covers directly

- **SOQL query:** `await context.data_api.query(soql)` - build the SOQL string yourself. Use `query_more` to page through `next_records_url` when `done` is `False`.
- **Single-record CRUD:** `create(record)`, `update(record)`, `delete(type, id)` - a record is `{ "type": "Account", "fields": { "Name": "..." } }` (update requires `fields["Id"]`). Use these only for a single record with no cross-record dependency.
- **Multi-record, related, or all-or-nothing writes: `UnitOfWork`, not a loop of individual calls.** Get one via `context.data_api.new_unit_of_work()` (exact method name may vary slightly by SDK version - confirm against the installed package), register operations with `register_create`/`register_update`/`register_delete` - each returns a `ReferenceId`. To link a not-yet-committed record into a later operation (e.g. a Contact's `AccountId` pointing at an Account created in the same call), pass that `ReferenceId` as the field value - **Python auto-converts it**, no explicit stringify call needed (unlike Node's `.toApiString()` - see [nodejs.md](nodejs.md)). Commit with `commit_unit_of_work`, returning a dict of `ReferenceId -> result`.

`UnitOfWork` wraps Salesforce's Composite Graph API - same atomicity guarantee and limits as documented in [nodejs.md](nodejs.md) (each graph is fully atomic, max 500 sub-requests/graph, max 75 graphs/payload) - this is identical regardless of language.

**Neither SDK wraps Describe.** Before writing SOQL/CRUD code that references a specific custom object/field, verify the exact API name against the target org at development time - `sf sobject describe --sobject <ObjectApiName> --target-org <alias> --json` or Salesforce's MCP server if connected. Don't ship a guessed field name unverified.

## Where the SDK has gaps: simple-salesforce (recommended, with a caveat)

The AppLink SDK has no Bulk API, no Composite (non-graph) API, no Tooling/Metadata/Chatter API, and no sObject Describe wrapper. Where a workload genuinely needs one of these, reach for **simple-salesforce** (`github.com/simple-salesforce/simple-salesforce`) rather than hand-rolling raw REST calls.

**Maintenance/safety verdict: recommend, with one footnote.** Apache 2.0 license, no known security advisories, heavy real-world usage. The release cadence is burstier than jsforce's (a multi-year gap between minor releases at one point, though it has since resumed with several releases through mid-2026), and its open-issue count is proportionally higher. Safe to use, but pin the version explicitly and don't assume the same rapid patch turnaround jsforce has - watch for staleness if a needed fix doesn't land promptly.

**Never let simple-salesforce perform its own username/password or OAuth login.** Construct its client directly from the access token AppLink's request context already gave you, using the session-ID constructor path:

```python
from simple_salesforce import Salesforce

ctx = sdk.get_client_context()
sf = Salesforce(
    instance_url=ctx.org_domain_url,  # exact attribute name may vary by SDK version - confirm against the installed package
    session_id=ctx.access_token,
)

# Now simple-salesforce can do what data_api can't, e.g. Bulk API:
records = sf.bulk.Account.query("SELECT Id FROM Account WHERE ...")
```

**Build a fresh client per request, from that request's own context - never cache or reuse one across requests.** AppLink tokens are request-scoped, not ambient; caching a client built from one request's token risks it going stale or leaking one user's authorization into a later request handled under a different user's context.

**Never let the access token reach anywhere other than the invoking org's own Salesforce API.** Building `sf` from `ctx.access_token`/`ctx.org_domain_url` is fine because simple-salesforce only ever uses it to call the org's own `/services/data/...` endpoints. Don't pass that same token (or the `Salesforce` client object it's embedded in) to a third-party HTTP call, a webhook or callback URL on any host other than the invoking org's own (checked per [../async-requests.md](../async-requests.md)), or any log/response payload - see [../security-review.md](../security-review.md) for the full check.

Use simple-salesforce specifically for: Bulk API (large data volume - see [../api-standards.md](../api-standards.md) for when Bulk beats REST), Tooling/Metadata API calls, and runtime sObject Describe for genuinely dynamic/config-driven integrations. Don't reach for it for anything `data_api`/`UnitOfWork` already covers.

## Async operations

The SDK has no async request handling, and the Python reference app's `/unitofwork` route is not truly async (it finishes the work, POSTs the callback, then returns). For operations that use `callbacks`, return the acknowledgement first and run the work as a background task. The callback endpoint requires the org access token, so send `Authorization: Bearer <token>` on the callback POST, only after the `callbackUrl` passes the check in [../async-requests.md](../async-requests.md) (the `ctx.org_domain_url` attribute name may vary by SDK version, see above). Full pattern: [../async-requests.md](../async-requests.md).

## Dependency management

The scaffold doesn't do this split for you: it puts `pytest` in `requirements.txt` without pinned versions. Fix it after scaffolding.

Split dependencies into two files:

- **`requirements.txt`** — runtime dependencies only (e.g. `salesforce-functions`, `simple-salesforce`, `fastapi`)
- **`requirements-dev.txt`** — test/dev tools only (e.g. `pytest`, `pytest-asyncio`, `httpx`)

Pin all versions exactly with `==`, not `>=`, and pin the whole dependency tree, not just the packages you import. An unpinned transitive dependency can change under you on the next build. For example, `fastapi` 0.165.1 with `opentelemetry-api` 1.46.0 fails every request with `TypeError: get_logger() takes 1 positional argument`, and a floor like `fastapi>=0.109.2` picks up that combination on a fresh build.

```
# requirements.txt (runtime only; includes the web framework and the AppLink SDK, `heroku-applink` in the reference app)
fastapi==0.165.2
uvicorn==0.34.0
simple-salesforce==1.12.5
heroku-applink==1.3.0
# ...plus every transitive package from the freeze step below, e.g. opentelemetry-api==1.45.0

# requirements-dev.txt
pytest==8.3.2
pytest-asyncio==0.24.0
httpx==0.27.0
```

Freeze the runtime tree and the dev tree separately, so test tools never reach the deployed image:

1. In a clean virtualenv, `pip install` only your direct runtime dependencies, run the app, then `pip freeze > requirements.txt`.
2. In a second clean virtualenv, `pip install -r requirements.txt -r requirements-dev.txt`, run the tests, then write only the dev packages (the freeze minus `requirements.txt`) to `requirements-dev.txt`.

`uv pip compile` does the same from two input files (`requirements.in` and `requirements-dev.in`). Re-freeze when you upgrade a package on purpose. The versions above are examples; use the ones from your own freeze.

Commit `.python-version` (the scaffold writes it into the app root) so the build uses the Python version you tested. Without it the build falls back to the platform default, which can be newer than the one you tested.

The Heroku Python buildpack installs only `requirements.txt`. Putting test tools there bloats the deployed image — keep them in `requirements-dev.txt`.

## References

- Composite Graph API atomicity/limits: https://developer.salesforce.com/docs/platform/api-rest/guide/resources-composite-graph-introduction.html
- SObject Describe / Global Describe: https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/resources_sobject_describe.html
- simple-salesforce: https://github.com/simple-salesforce/simple-salesforce
