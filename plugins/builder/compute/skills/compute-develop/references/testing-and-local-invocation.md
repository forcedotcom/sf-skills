# Testing and running locally

Referenced from [../SKILL.md](../SKILL.md) - "Testing and running locally."

## Testing the compute app

**Every compute app MUST be fully unit tested** — the same bar as any other pro-code service, and more important here than usual because there's no Apex test-coverage gate or platform-enforced review forcing it. The scaffold configures the language's standard test framework automatically: **tap 21** for Node, **`pytest`** for Python. Use whichever is in place and cover:
- The business logic itself, independent of AppLink - pure functions/handlers should be testable without a live org or running server.
- Route/handler-level tests that mock or stub the `DataApi`/`UnitOfWork` object rather than hitting a real org.
- Error paths - a failed SOQL query, a rolled-back `UnitOfWork` graph, a missing/malformed `x-client-context` header - not just the happy path.

**ALWAYS verify the build and full test suite after every code change — not just once at the end.** Use `build_and_test.py` — it is the authoritative pre-deploy quality gate, handles language auto-detection, installs a Node app's dependencies when `node_modules/` is missing, enforces the 90% coverage threshold (lines, statements, functions and branches for Node), and emits consistent JSON output the deploy workflow depends on:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/build_and_test.py" \
  --source-dir <path-to-compute-app> --json
```

Do NOT run `npm test` or `pytest` directly in place of this script — doing so bypasses coverage enforcement and the structured result.

- **Compiled/statically-checked languages** (Java, Go, .NET, TypeScript-with-`tsc`, etc.): also run the build/compile step (`go build ./...`, `dotnet build`, `mvn compile`/`gradle build`) and confirm it exits clean.

Treat a failed compile or failing test the same way you'd treat a failed CLI command — fix it before moving to the next change, never accumulate edits on top of a broken build.

Org-connected verification (does this actually work against a real org, with real data and real permissions) is a separate concern from unit testing and belongs to local invocation below.

## Running the app locally

Start the app the same way its language/framework normally would (`npm run dev`/`npm start` for Node, `uvicorn app.main:app --reload` for Python) - local runs don't go through the AppLink Service Mesh Proxy or its Procfile wiring; the proxy only matters once deployed. Locally, the app's own HTTP server receives the simulated request directly.

## Simulating an org invocation

A locally-running compute app has no real inbound `x-client-context` header - nothing is invoking it through AppLink. Simulate that against a real, already-authenticated org (`sf org login web --alias <alias>` if not already logged in) with the script this plugin ships at `assets/invoke.sh` (beside this skill's `SKILL.md`). Compute-develop installs it into the app as `bin/invoke.sh` after scaffolding. If an app has no `bin/invoke.sh` (a hand-scaffolded language, a recovered service, an app pulled by compute-retrieve, or one scaffolded before the script shipped), run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/install_invoke.py" --app-dir <app-dir> --json` first. It copies the script in and removes the legacy `bin/invoke.py`; it leaves an existing `bin/invoke.sh` alone.
```
./bin/invoke.sh <salesforce-org-alias> <api-url> <payload-json>
```
**Always use the script; never fetch the access token yourself.** Don't run `sf org auth show-access-token` or build the header by hand: that prints the live token into the session's output, where it lands in the agent's context and in logs. The script reads the token internally and never prints it.

**This bypasses the Service Mesh Proxy entirely** - it validates that the app's own header-decode and business logic behave correctly given a well-formed payload, not whatever the proxy itself enforces in production. Tell the developer this local loop is a stand-in for the app's own logic, not a full production-equivalent test.

The script takes the access token from `sf org auth show-access-token` (`sf org display` prints it as `[REDACTED]` on current `sf` versions, which fails with `INVALID_AUTH_HEADER`), takes `apiVersion`/`orgId`/`instanceUrl` from `sf org display --json`, builds and base64-encodes the `x-client-context` header (schema in [languages/other-languages.md](languages/other-languages.md)), and POSTs the JSON payload. The token is passed to `curl` as a header on stdin, never as an argument, so it doesn't show up in process listings, and `curl` ignores any configured HTTP proxy so the token can't be routed off the machine. It refuses any `<api-url>` that isn't `http://localhost`, `http://127.0.0.1` or `http://[::1]`, so a live token can't be sent to a remote host by mistake. A payload that starts with `@` is sent as text, not read from a file. It doesn't activate session-based permission sets, so for `user-plus` follow the manual step below. It only talks HTTP, so it works for any language.

> **Warning: do not use `bin/invoke.py` for local testing.** The scaffolded app also ships a `bin/invoke.py` — a legacy script from the Salesforce Functions era — that sends `Salesforce-Functions-*` headers instead of `x-client-context`. The SDK (`heroku-applink` 1.1.4) only reads `x-client-context` (base64 JSON), so requests from `invoke.py` will be rejected or silently ignored. Additionally, `invoke.py` passes the access token as a CLI argument, which exposes it in process listings — a security issue `invoke.sh` avoids by reading it internally. `install_invoke.py` deletes it; use `invoke.sh`.

**Testing `user-plus` locally** needs one more step: the elevated session-based permission set only applies once activated for the current session. `invoke.sh` doesn't do this for you, so activate it by hand around the call: query the current `AuthSession`, look up the `PermissionSet` Id, insert a `SessionPermSetActivation` record to activate it for the call, then delete that activation record afterward. Without this activation step, a local invocation testing `user-plus`-gated logic will behave as if it's running in plain `user` mode.

## References

- AppLink development flow (local run + `invoke.sh` simulation pattern): https://www.heroku.com/blog/applink-fundamentals-development-flow-language-choices/
- Confirmed `invoke.sh` example script: https://github.com/heroku-examples/heroku-applink-pattern-org-job-nodejs/blob/main/bin/invoke.sh
