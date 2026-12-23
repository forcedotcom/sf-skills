# Handling async requests

Referenced from [../SKILL.md](../SKILL.md) - step 5 (business logic) and step 6 (spec). Read this whenever an operation's `api-spec.yaml` entry uses `callbacks`, or when a workload can plausibly run longer than a web request should stay open.

## The AppLink SDKs do not do this for you

Neither the Node.js nor the Python AppLink SDK provides async request handling. The application has to implement it, in whatever web framework the app uses. The Node.js reference app ships a Fastify plugin that does it (see "Fastify example" below), but that plugin is an example, not part of the SDK, and a compute app is not required to use Fastify. Tell the developer this up front, and write the pattern into the app's own code using its framework's idiom.

The mechanism itself is small: **reply to the request right away, keep processing, then (only if the caller needs the result) POST it to the `callbackUrl` in the request.** There are two variants, and the developer picks one:

- **Acknowledge and continue (no callback).** The handler replies `201`/`202` and keeps working. The spec is an ordinary operation: no `callbackUrl`, no `callbacks`. Any caller can use it, including Flow. The caller never learns the outcome through this call.
- **Acknowledge, continue, and call back.** The spec declares `callbackUrl` and `callbacks`. Salesforce Core turns the `callbacks` block into an Apex callback interface (see [openapi-spec-authoring.md](openapi-spec-authoring.md)), so the org-side consumer must be Apex, not Flow.

## When an operation should be async

**Two timeouts apply, and they differ.** Salesforce External Services times out a synchronous operation after **120 seconds**. The Compute router disconnects the incoming request after **30 seconds** and logs an `H12` in the app logs. So the practical ceiling for a synchronous operation is 30 seconds, not 120. Tell the developer both numbers.

**Ask the developer; don't decide for them.** For each operation, ask:

1. What is the realistic worst-case duration (not the typical one)? Anything that can exceed 30 seconds should be async.
2. **Does the caller need the result?** This decides the variant, so ask it explicitly and don't add a callback by default.
   - No result needed (the job just does its work in the org): acknowledge and continue, no `callbackUrl` in the spec. Any caller works, including Flow.
   - Result needed and the caller is Apex: acknowledge, continue, and call back.
   - Result needed and the caller is Flow: callbacks are Apex-only, so either keep the operation synchronous (split or reduce the work to fit in 30 seconds), or use acknowledge-and-continue plus a way to find the outcome (a status operation the Flow polls, or the job writes its result to a record).
3. What should happen if the work is lost (a restart mid-job)? If it must never be lost, see "Reliability limits" below before agreeing to in-process async.
4. Does the work need to finish before the caller can continue? If so, async adds a second leg (or a polling loop) the caller has to wait on. Confirm that's acceptable.

If all answers point to a short job (comfortably under 30 seconds), keep it synchronous. Async adds a second leg or silent failure modes the caller can't see.

**What happens after the router gives up.** The router drops the client at 30 seconds and logs an `H12` in the app logs, but the app has no way of knowing it happened and keeps processing until the work completes or the dyno restarts. There is no default run limit on a process other than the roughly 24-hour maximum dyno lifetime. Two cautions:

- This is why a synchronous handler that overruns 30 seconds is a bug, not just a slow call. It keeps working for a client that is already gone. Where a synchronous handler might overrun, give it an app-internal timeout shorter than 30 seconds so it fails cleanly.
- Streaming bytes can keep a response open past 30 seconds (a rolling 55-second window), but that doesn't lift Salesforce's 120-second limit, and it ties up the connection. Don't use it as a substitute for async.

## The pattern

Steps 1 to 5 apply to both variants, including step 3 (capture context) and the work itself in step 4. In the acknowledge-and-continue variant, skip only the callback-specific parts (the `callbackUrl`, the callback POST, and the error callback) and read "Acknowledge and continue (no callback)" below for what replaces them.

1. **Spec first.** For the callback variant, declare `callbackUrl` in the request and a `callbacks` entry per outcome, as in the confirmed example in [openapi-spec-authoring.md](openapi-spec-authoring.md). For acknowledge-and-continue, declare an ordinary operation with a small acknowledgement response and no `callbackUrl` or `callbacks`, and say in the operation description that the response means "accepted", not "done". The response code the handler returns must match a response code declared in the spec (the reference app declares and returns `201`).
2. **Synchronous phase: validate, then acknowledge.** Do everything that should fail fast before replying: schema validation, required fields, a well-formed `callbackUrl`, any cheap authorization or precondition check. Reject with `400` here, not in the async phase. The caller can only react to a bad request while it is still waiting. Only after these pass, reply with the success code. The developer may want some synchronous work done before the acknowledgement. Ask what belongs there rather than assuming none.
3. **Capture what the async phase needs before replying.** Copy the org context, `dataApi`, the request body, and the `callbackUrl` into local variables first. Don't rely on request-scoped state (`request.sdk` in Node, the `sdk.get_client_context()` context var in Python) being populated after the response is sent. It may happen to work in some setups, but it isn't guaranteed.
4. **Asynchronous phase: do the work, then call back.** Run the business logic (`DataApi`, `UnitOfWork`, gap-filling library) using the context captured in step 3. Build the callback payload from the result and POST it to the `callbackUrl`. Use the named callback that matches the outcome.
5. **Always call back, including on failure.** Wrap the whole async phase in a try/catch. On any error, POST to the error callback (for example `applicationError`) with a safe message, and log the detail. An exception thrown after the reply has been sent reaches no one, so the org-side Apex would wait forever. Never include stack traces, tokens, or internal URLs in the callback body.

## Acknowledge and continue (no callback)

Use this when the caller doesn't need the outcome through the call. The handler validates, replies `201` or `202`, and keeps working. Things to settle with the developer:

- **Failures are silent to the caller.** Log every failure with the request ID (never the token). If the org's users need to know a job failed, have the job write a status or error record through `DataApi`, or publish a platform event, and say so in the README.
- **How will anyone learn the outcome?** Options: nothing (fire and forget is genuinely fine), a status operation the caller polls, or a result record written to the org. Ask; don't assume.
- **The org access token can expire mid-job.** The job keeps using the request's org context (`DataApi`) after the reply. This guide doesn't document how long the access token lives, so assume it can expire while the job runs. Ask the developer how long the job can run. A job that outlives the token fails its remaining `DataApi` calls.
- **All the "Reliability limits" below apply**: work lives only in the process, handle `SIGTERM`, make the job idempotent, and don't use this for work that must not be lost.

## The callback URL and the callback POST

- **Salesforce generates the `callbackUrl`.** Per the External Services async documentation, each callback is owned by its parent async operation, and a unique, read-only callback URL is determined by Salesforce on the first callout. It reaches the compute app in the request. It is the invoking org's own endpoint, not an arbitrary caller's.
- **The callback URL can be one flat string or several.** The Salesforce documentation's mortgage example (Example 12) makes `callbackUrl` an object with one URL per outcome (`outcome.approved`, `outcome.rejected`, `documentation`, `outcomeError`), and each `callbacks` entry points at one of them with a runtime expression such as `'{$request.body#/callbackUrl/outcome/approved}'`. Callbacks can also be shared under `components/callbacks` and referenced with `$ref`. Use the flat form unless the operation has several distinct outcomes, and POST each outcome to its own URL. Validate every URL, not just the first.
- **Acknowledgement code.** The documentation example declares `200` for the acknowledgement, and the reference app declares `201`. Either works. What matters is that the code the handler returns is declared in the spec.
- **Salesforce answers the callback POST** with `200` when the Apex callback handler processed it, and `404`, `408`, or `500` with a generic message when it did not. A `404` means the Apex handler for that named callback is not implemented. Log non-2xx responses. Do not retry blindly: a `408` means the callback arrived after the timeout the Apex developer set (`callbackTimeout`), so a retry will not help.
- **The callback URL check (the one definition; other files link here).** Before any callback POST, and also in the synchronous phase so a bad URL gets `400` before the acknowledgement:
  Steps 1 to 5 run in both phases. Step 6 applies only to the POST: a redirect is not visible until then, so it cannot produce the `400`. Refuse it, log it, and report it through the error callback.

  1. Parse with a real URL parser, never `startsWith` or a regex.
  2. Require scheme `https`.
  3. Reject userinfo (`user:pass@`) and any explicit port.
  4. Compare the lowercased hostname for exact equality with the hostname of the org domain from the request context (`context.org.domainUrl` in Node, `ctx.org_domain_url` in Python). No suffix, `endsWith`, or subdomain matching.
  5. Pin the path: accept only the callback path Salesforce generates. Compare the parsed path exactly. Use a prefix only if the exact path cannot be known: it must end in `/`, and the path must not contain `.`, `..`, `%2e` or `%2f` segments (clients normalize them, so a `/callback/../x` path passes a prefix check but is sent as `/x`). Reject a query string or fragment the generated URL does not have. Without this, a tampered URL can reach any REST endpoint on the org host. The exact path and the host assumption in step 4 are not documented, so confirm both with one real async call and record them in the app. If every callback gets `400`, check these two first.
  6. Do not follow redirects on the callback POST.

  Return `400` on any failure and send nothing. This guards against bugs and tampered requests so the app never POSTs somewhere unexpected.
- **Token on the callback POST: the callback endpoint requires it, so send it.** The callback endpoint is authenticated, and a POST without the org access token is rejected. This comes from the Compute team's own experience, not from a Salesforce documentation page (none states it); if a callback ever behaves differently, check with one POST made without the header. Send it only to the org's own host, only after the check above passed immediately before the POST, and only as an `Authorization: Bearer <token>` header (never in the query string or body, never to another host, never logged). The reference apps send the callback with `org.request`, which per the reference app attaches the token to whatever URL it is given, so use it only behind that check. In Python, use the token captured in step 3.

## Reliability limits (Compute Beta)

Compute Beta does not support add-ons, so there is no Redis or other store for a durable job queue. In-process async is the only option for now, and its limits need to be stated to the developer.

- **Work that continues after the reply lives only in that process.** A deploy, crash, scale-down, or the platform's routine dyno restart (restarts happen at least every 24 hours) can land while it runs. When that happens the work is lost and no callback is sent.
- **Handle `SIGTERM`.** On shutdown the platform sends `SIGTERM` and then forcibly stops the process after a short grace period (about 30 seconds). Register a `SIGTERM` handler that stops accepting new async work, lets in-flight work finish within the grace period, and POSTs the error callback for anything that cannot.
- **Make async operations idempotent.** The org-side Apex needs to be able to re-submit the same request after a lost or failed run without creating duplicate records. Use stable external IDs or a caller-supplied request key.
- **The job can outlive the org access token.** The background job holds the token captured in step 3 and uses it for `DataApi` calls and for the callback POST. The access token's lifetime is not documented in this guide; assume it can expire mid-job. Ask the developer how long the job can run, and if it may be long, split the work into smaller operations that finish quickly. If the job outlives the token, its remaining `DataApi` calls and the callback POST fail with an auth error. This guide documents no way to refresh the token, so don't assume one. Log the failure with the request ID (never the token), and make the job idempotent so the org-side Apex can re-submit it.
- **Do not use in-process async for work that must not be lost.** Say so, and offer the developer alternatives: keep the operation synchronous by splitting it into smaller operations that each finish within the window, or record each job's state somewhere that survives a restart and give Apex a way to re-submit or resume it. A status-polling operation alone isn't enough: polling reports that a job was lost but doesn't recover it, and in Compute Beta there is no add-on store to hold that state.
- **A durable queue is the better design, once it is possible.** A queue with a separate worker process (the Sidekiq model) survives restarts because an unfinished job goes back on the queue. It needs a backing store such as Redis or Postgres (an add-on) and a `worker` process type. Compute Beta supports neither today, so do not design around one. Revisit this section if that changes.
- Long async work competes with new requests for the same process. Bound concurrency and note the dyno size when sizing (see [compute-scale](../../compute-scale/SKILL.md)).

## Fastify example (Node.js reference app)

`applink-getting-started-nodejs` implements this as a Fastify plugin. A route opts in with `config: { salesforce: { async: <responseHandler> } }`. The plugin replaces the route handler with one that replies via `responseHandler`, then runs the real handler in an `onResponse` hook after the reply has gone out:

```js
// Reply handler: sends the acknowledgement only.
const unitOfWorkResponseHandler = async (request, reply) => {
  reply.code(201);
};

fastify.post(
  '/unitofwork',
  {
    config: { salesforce: { async: unitOfWorkResponseHandler } },
    schema: { body: { /* validation happens before the reply, so bad input gets a 400 */ } },
  },
  async (request, reply) => {
    // Runs after the 201 has been sent: do the work, then call back.
  }
);
```

Sources: the AppLink plugin (`src/plugins/`) and `src/routes/index.js` in the AppLink Node.js getting-started reference app. If the app does not use Fastify, do not add it just for this. Implement the same reply-then-continue shape in the app's own framework.

## Python (FastAPI)

The Python reference app does not do async handling. Its `/unitofwork` route does the work first, then POSTs the callback, then returns `201`, so the caller waits for all of it. For a genuinely async operation, return the acknowledgement first and run the work as a FastAPI/Starlette background task that receives the values captured in step 3 as arguments:

```python
from urllib.parse import urlsplit
from fastapi import BackgroundTasks, HTTPException, Request

CALLBACK_PATH = "/..."  # exact path from a real async callbackUrl (confirm; see step 5)

def validate_callback_url(url: str, org_domain_url: str) -> None:
    try:  # urlsplit() and .port raise ValueError on malformed input
        u, org = urlsplit(url), urlsplit(org_domain_url)
        bad = (u.scheme != "https" or u.username or u.password or u.port is not None
               or (u.hostname or "").lower() != (org.hostname or "").lower()
               or u.path != CALLBACK_PATH or u.query or u.fragment)
    except ValueError:
        bad = True
    if bad:
        raise HTTPException(status_code=400, detail="Invalid callbackUrl")

@router.post("/", status_code=201)
async def start(request: Request, body: JobRequest, background: BackgroundTasks):
    ctx = sdk.get_client_context()  # attribute names may vary by SDK version; confirm against the installed package
    validate_callback_url(body.callbackUrl, ctx.org_domain_url)  # 400 before acknowledging; never take the host from the request
    # Capture the token and org domain now, with the other values: the task cannot read the context var later.
    background.add_task(run_job, body, data_api, body.callbackUrl, ctx.access_token, ctx.org_domain_url)
    return {"accepted": True}
```

`run_job` is your own function: do the work, then call `validate_callback_url(callback_url, org_domain_url)` again immediately before the POST, then POST with `Authorization: Bearer <access_token>` (without following redirects), calling the error callback on any exception. The token goes only on that POST and is never logged. Pass the captured values as arguments rather than reading request state inside the task, because a task that outlives the request cannot rely on it. This sketch was checked against a local FastAPI app only, not the real SDK middleware or a deployed compute app, so test it with a local `bin/invoke.sh` call.

## Testing both legs

An async operation needs tests for: the acknowledgement (success code, and `400` for bad input and for a rejected `callbackUrl`, including a wrong host, path (traversal such as `/x/../y` too), port or scheme), the success callback payload, a redirect on the callback POST (refused, logged and reported through the error callback, not a `400`), the error callback when the business logic throws, the `SIGTERM` path (in-flight work gets an error callback), and that the token is attached only after the callback URL check passes (and never to another host). Mock the callback HTTP client in unit tests. See [testing-and-local-invocation.md](testing-and-local-invocation.md). Document both legs in the README's sequence diagram (see [document.md](document.md)).
