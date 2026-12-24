# Other supported languages: manual context decode, raw REST

Referenced from [../../SKILL.md](../../SKILL.md) - "Choosing a language." Applies to Ruby, Go, PHP, .NET, Clojure, and Java until its AppLink SDK ships.

## Decoding `x-client-context` yourself

There's no AppLink SDK to do the decode-and-hydrate step automatically, but the wire format is simple and language-agnostic - replicate it by hand rather than treating the language choice as a dead end. The `x-client-context` header value is base64 of a JSON payload with this shape (Salesforce Core's canonical client-context schema - the same payload Node/Python decode under the hood):

```json
{
  "requestId": "string",
  "accessToken": "string",
  "apiVersion": "string",
  "namespace": "string",
  "orgId": "string",
  "orgDomainUrl": "string",
  "userContext": {
    "userId": "string",
    "username": "string"
  },
  "version": "1.0"
}
```

- `accessToken` - a live session token scoped to the invoking user (or elevated per `user-plus`) for this request only. Treat it as a bearer credential: never log it, persist it, echo it back in a response, or send it to any endpoint other than the invoking org's own `{orgDomainUrl}/services/data/...` - not a third-party API, not a third-party webhook, and for an async callback URL only the invoking org's own host after the check in [../async-requests.md](../async-requests.md). See [../security-review.md](../security-review.md) for the full check.
- `orgDomainUrl` + `apiVersion` - together give the base URL for calling Salesforce's REST APIs directly: `{orgDomainUrl}/services/data/v{apiVersion}/...`.
- `orgId` - the invoking org's 18-character ID.
- `userContext.userId` / `userContext.username` - the invoking user's identity (their actual permissions are enforced by the access token itself when used - this field is identity, not an authorization check).
- `requestId` / `namespace` / `version` - request-correlation and payload-versioning metadata; rarely needed in business logic.

To reproduce what the SDK gives Node/Python developers:
1. Read the `x-client-context` header on every inbound request.
2. Base64-decode, then JSON-parse it into a struct/class matching the shape above - this is the language's equivalent of AppLink's `Context`/`ClientContext`.
3. Wrap it in a small helper (playing the role of `request.sdk.context.org.dataApi` in Node / `sdk.get_client_context()` in Python) that issues plain HTTP calls: `Authorization: Bearer {accessToken}` header, base URL `{orgDomainUrl}/services/data/v{apiVersion}/`. SOQL maps to `GET .../query?q=<SOQL>`, single-record CRUD maps to `GET/POST/PATCH/DELETE .../sobjects/{type}/{id}`. For multi-record transactional writes, see "Transactional writes" below - don't hand-roll this one ad hoc.
4. Treat a missing header the same way Node/Python do - no header means no data-api context; don't assume one always exists.
5. No `getAuthorization()`/`authorized-user` equivalent exists here either, and the `user`/`user-plus` auth-mode declaration in the OpenAPI spec (see [../openapi-spec-authoring.md](../openapi-spec-authoring.md)) governs what the decoded `accessToken` is actually allowed to do, regardless of language.

## Transactional writes: no SDK, follow the UnitOfWork pattern anyway

**Any time a workload needs multiple records saved in a single all-or-nothing transaction, that's a job for Salesforce's Composite Graph API - the same API `UnitOfWork` wraps for Node/Python.** There's no SDK here to call it for you, but that doesn't mean inventing a different shape: build a small helper that mirrors `UnitOfWork`'s pattern and naming, adapted to the language's own idioms, rather than a one-off ad hoc payload-builder that happens to hit the same endpoint.

Mirror these four pieces, using whatever the language's conventions are for each:

- **A `UnitOfWork`-equivalent type** that accumulates operations before anything is sent - name it `UnitOfWork` (or the idiomatic equivalent, e.g. `unit_of_work` in a snake_case language) rather than something unrelated, so a developer who already knows the Node/Python SDK recognizes the shape immediately.
- **`registerCreate`/`registerUpdate`/`registerDelete`-equivalent methods** (`RegisterCreate` in Go/C#, `register_create` in Ruby, etc.) - each appends one operation to the pending graph and returns a reference handle standing in for `ReferenceId`.
- **A reference-handle concept standing in for `ReferenceId`**, so a not-yet-committed record created earlier in the same unit of work can be linked into a later operation's field - exactly the cross-reference mechanic `UnitOfWork` gives Node/Python for free. Whichever a hand-rolled version does, document it clearly at the call site so it isn't a silent gotcha.
- **A `commitUnitOfWork`-equivalent method** that assembles the accumulated operations into one `POST {orgDomainUrl}/services/data/v{apiVersion}/composite/graph` request and returns a map/dict of reference-handle to result - matching `commitUnitOfWork`'s return shape (a lookup keyed by reference, not a bare array), so error-handling code looks the same regardless of language.

**The atomicity contract is non-negotiable and easy to get wrong by hand: every graph object in the payload must set `allOrNone: true` explicitly.** `UnitOfWork` sets this implicitly and correctly for Node/Python; a hand-assembled payload has no such guarantee unless the helper's `commit`-equivalent method sets it itself, every time, with no code path that can omit it. A forgotten `allOrNone` silently turns an intended all-or-nothing save into a partial-commit that the caller has no reason to suspect. The same limits apply regardless of language: max 500 sub-requests per graph (also 500 total across all graphs in one payload), max 75 graphs per payload - split large batches into multiple smaller commits rather than one oversized graph.

**Test this path's error/rollback behavior explicitly, not as an afterthought** - a malformed cross-reference or a missing `allOrNone` won't necessarily fail loudly; verify a deliberately-broken reference actually rolls back the whole graph before trusting the helper in production.

## Hand-scaffolding

Don't invent a project layout from scratch - start from the official getting-started repo for the language, all following the same pattern (minimal, idiomatic, deployable-as-is, standard build tooling and test setup already configured). For the routing/request-validation layer specifically, once `api-spec.yaml` is authored, prefer generating it from the spec rather than hand-writing it - see [../openapi-spec-authoring.md](../openapi-spec-authoring.md) "Spec-first codegen for tier-3 languages."

| Language | Getting-started repo |
|---|---|
| Java | `heroku/java-getting-started` |
| Ruby | `heroku/ruby-getting-started` |
| PHP | `heroku/php-getting-started` |
| Go | `heroku/go-getting-started` |
| .NET | `heroku/dotnet-getting-started` |
| Clojure | `heroku/clojure-getting-started` |

From that starting point: follow the language's own conventions (Go's standard layout and `go.mod`, Maven/Gradle for Java, Bundler/`Gemfile` for Ruby, Composer for PHP, `.csproj`/NuGet for .NET, Leiningen/`deps.edn` for Clojure) - don't force a Node/Python-shaped structure onto a language where that isn't idiomatic. Layer in the three things that are Compute-specific, not language-specific: `<Name>.computeApp-meta.xml` (schema in [../config-and-buildpacks.md](../config-and-buildpacks.md)), the AppLink Service Mesh Proxy wiring in `project.toml`/Procfile (identical regardless of language, same file), and the manual `x-client-context` decode above. Bring the language's standard test framework along from the start, not as an afterthought.

## Community client libraries: named only where credible

Since there's no SDK, a general Salesforce REST client library can still reduce boilerplate for the same reason jsforce/simple-salesforce help Node/Python - but only reach for one where it's genuinely healthy. Confirmed research verdicts, not guesses:

| Language | Recommendation | Confidence |
|---|---|---|
| Java | **WSC** (`forcedotcom/wsc`) - active, regularly pushed | Solid |
| Ruby | **restforce** (`restforce/restforce`) - active, regularly pushed | Solid |
| Go | No confidently-recommended library - the most visible option (`simpleforce`) hasn't been pushed in 2+ years | Low - use plain `net/http` against the documented REST endpoints instead of naming a stale library |
| PHP | No confidently-recommended library found - searches surfaced only small/inactive personal repos | Low - use a generic HTTP client (e.g. Guzzle) directly |
| .NET | No confidently-recommended library found | Low - use `HttpClient` directly |
| Clojure | Not researched - no strong signal either way | Unknown - use the language's standard HTTP client |

Whichever path (library or raw REST), the same never-cache-a-token, never-log-a-token, decode-fresh-per-request rules from the section above still apply. If in doubt or the library landscape has moved since this was written, default to the raw-REST pattern - it's guaranteed to work and has no dependency-health risk.

## References

- Composite Graph API: https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/resources_composite_graph.htm
- Getting-started repos: `heroku/nodejs-getting-started` (reference pattern), `heroku/java-getting-started`, `heroku/ruby-getting-started`, `heroku/php-getting-started`, `heroku/go-getting-started`, `heroku/dotnet-getting-started`, `heroku/clojure-getting-started`
- WSC: https://github.com/forcedotcom/wsc
- restforce: https://github.com/restforce/restforce
