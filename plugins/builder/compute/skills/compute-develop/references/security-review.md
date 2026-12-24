# Security review for a compute app

Referenced from [../SKILL.md](../SKILL.md) - step 9. This review is **mandatory, every time** a service's logic and OpenAPI spec reach a working state - not gated to a first deploy, and not something offered or skipped on later changes. Also available on request at any other time (e.g. "review my compute app for security"). It checks Compute-specific risks (x-client-context/token handling, `getAuthorization()`/`authorized-user` misuse, missing `allOrNone` on hand-assembled Composite Graph calls, auth-mode scoping correctness, config-var secret handling) that a generic scanner has no way to know about.

## How this relates to `/security-review`

Claude Code ships a built-in Automated Security Review (`/security-review` slash command, plus a GitHub Action that can run on PR-open) that scans for generic vulnerability classes - SQL injection, XSS, authn/authz flaws, insecure dependency versions. **Run that too, or make sure the repo's GitHub Action covers it** - this review does not duplicate that scan. What it adds is knowledge specific to how a compute app integrates with Salesforce via AppLink, which a generic scanner has no way to know about.

## Compute-specific checks

### Secret and token handling
- **No `x-client-context`, decoded access token, or config var holding a secret ever appears in a log statement, error message, or response body.** Grep for logging calls (`console.log`, `logger.*`, `print`, etc.) anywhere near a variable that holds the decoded context, the SDK's context object, or a config-var read - flag any that could plausibly include the token or a secret value.
- **No access token or secret is persisted** - written to a file, a database row, a cache, or any store that outlives the single request. AppLink tokens are request-scoped by design; persisting one defeats that scoping and creates a standing credential that outlives its intended lifetime.
- **Config vars holding secrets are never inlined as literals in source** (see [config-and-buildpacks.md](config-and-buildpacks.md)) - flag any hardcoded-looking string that resembles a key/token/password pattern.
- **The decoded access token is never sent to any endpoint other than a Salesforce-approved one.** "Salesforce-approved" means: the invoking org's own REST API at `{orgDomainUrl}/services/data/...` (directly, or through the AppLink SDK / a gap-filling library like jsforce/simple-salesforce constructed from that same context - see [languages/nodejs.md](languages/nodejs.md), [languages/python.md](languages/python.md)), and nothing else. Grep for the token variable (or the header/context object holding it) flowing into: any outbound HTTP call to a third-party API or webhook, any URL built from user/caller input, or any other destination other than the invoking org's own host. Treat any such flow as a must-fix token-exfiltration finding, not an advisory one.
- **Async `callbackUrl` exception.** Salesforce generates the `callbackUrl` and it points at the invoking org (see [async-requests.md](async-requests.md)), and the callback endpoint requires the token, so the callback POST must carry it, but only if the URL passed the check defined in [async-requests.md](async-requests.md) immediately before the POST. The token must never go to any other destination. A callback that carries the token with no such check ahead of it, or to any other host, is a must-fix finding. The scanner reports each token-with-callback line as advisory with `action_required: true`, and a file that sends credentials with a callback URL as must-fix (`callback_url_unvalidated`) unless the file itself, or a service file it imports, parses a URL. An unrelated file that parses URLs does not count. The scanner can't confirm the imported helper is actually called on the callback URL, so still read the code. For every `action_required` advisory, confirm the check by reading the code.

### `x-client-context` handling
- **Every route that touches Salesforce data reads the context fresh from the current request** (`request.sdk.context`/`sdk.get_client_context()` in Node/Python, or the manual per-request decode in other languages - see the language files above) - never from a module-level variable, a cache, or anything constructed once and reused across requests. A cached client/context is the single highest-risk pattern in a compute app: it can leak one user's authorization into a request handled under a different user's session.
- **A missing or malformed `x-client-context` header is handled explicitly** - the route should reject or degrade gracefully, not proceed as if it had a valid data-api context.

### `getAuthorization()` / `authorized-user` misuse
- **Grep for `getAuthorization` and `authorized-user`/`authorizedUser` across the codebase.** This mode is explicitly not available in Compute yet (see [../SKILL.md](../SKILL.md) guardrails) - any occurrence is a defect, not a style choice. Flag it as a hard finding, not a suggestion.

### Composite Graph / `UnitOfWork` atomicity
- **Any hand-assembled Composite Graph payload (as opposed to going through `UnitOfWork`/`new_unit_of_work`) explicitly sets `allOrNone: true` per graph.** `UnitOfWork` sets this implicitly and correctly; a hand-rolled payload (most likely in a tier-3 language with no SDK - see [languages/other-languages.md](languages/other-languages.md)) can omit it, silently breaking the atomicity guarantee a developer coming from `UnitOfWork` would assume still applies.
- **Reference IDs and cross-record links are validated, not blindly trusted from user/caller input** - a malformed or attacker-influenced reference in a Composite Graph request body should fail cleanly, not partially commit.

### Auth-mode scoping correctness
- **Every operation's declared authorization mode in `api-spec.yaml` (`user` vs `user-plus`) matches what the business logic actually needs** - flag an operation using `user-plus`'s elevated permission set for work that plain `user` scope could do (over-privileged by default), and flag an operation that needs elevated access but is declared plain `user` (will fail at runtime).
- **The permission set referenced for `user-plus` grants only what the operation needs** - ask the developer to confirm scope rather than assume it's minimal.

## Gap-filling library usage (jsforce / simple-salesforce / community libraries)

- **Confirm the library's connection/client is constructed from the current request's AppLink token, never from an independent login/OAuth flow** - this is the primary rule from the language files above; a security review is the right place to catch a violation before it ships.
- **Confirm the connection/client is built fresh per request and not cached at module scope** - same reasoning as the `x-client-context` check above, but specific to the gap-filling library's own connection object, which is easy to accidentally memoize for "performance" and just as risky as caching the SDK context itself.

## Opening line

When running this review, state plainly what it does and doesn't cover, so the developer isn't left assuming it's a substitute for a full security audit: *"This checks Compute/AppLink-specific risks - token handling, auth-mode scoping, Composite Graph atomicity. It's not a general vulnerability scan; run `/security-review` (or your repo's security-review GitHub Action) alongside this for injection, XSS, and dependency-CVE coverage."*

## Guardrails

- **Review-only - never silently patch code.** Report findings with file/line references and a clear explanation of the risk; let the developer decide, then make the edit as a normal `compute-develop` code change.
- **Distinguish must-fix from advisory.** `getAuthorization()` usage, missing `allOrNone`, logged/persisted tokens, and the access token being sent anywhere other than a Salesforce-approved endpoint are must-fix. Auth-mode over-scoping and permission-set-grant confirmation are advisory unless a concrete over-privilege is evident.
- **This is a checklist-depth review** - treat findings as a solid starting checklist, not an exhaustive guarantee, and say so if a developer asks whether a clean pass means the app is fully secure.

## References

- Claude Code Automated Security Review: https://support.claude.com/en/articles/11932705-automated-security-reviews-in-claude-code
- AppLink user modes (`user`/`user-plus`/`authorized-user`): https://devcenter.heroku.com/articles/heroku-applink-user-modes
- Composite Graph API atomicity: https://developer.salesforce.com/docs/platform/api-rest/guide/resources-composite-graph-introduction.html
- Salesforce secure coding guidelines: https://developer.salesforce.com/docs/atlas.en-us.secure_coding_guide.meta/secure_coding_guide/
