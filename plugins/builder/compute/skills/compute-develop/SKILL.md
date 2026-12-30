---
name: compute-develop
description: "Decomposes a developer's described capability, workload, or feature that needs custom pro-code logic (OCR, image analysis, scoring, data aggregation, external API calls) into one or more discrete Compute services, scaffolds each with sf template generate compute, authors the business logic using the AppLink SDK, and authors the OpenAPI spec (api-spec.yaml) that Salesforce Core publishes as an External Service. TRIGGER when: a developer describes a new capability or workload needing custom pro-code logic rather than declarative automation, or asks to scaffold/generate a new compute app. DO NOT TRIGGER when: deploying (compute-deploy), observing status/logs (compute-observe), scaling (compute-scale), or retrieving an existing app's source from an org (compute-retrieve)."
allowed-tools: Bash Read Write Edit
metadata:
  version: "1.0.0"
  internal: true
  relatedSkills:
    - "compute-setup"
    - "compute-deploy"
    - "compute-observe"
    - "compute-scale"
    - "compute-retrieve"
  cliTools:
    - tool: ["sf"]
      semver: ">=2.0.0"
    - tool: ["curl"]
      semver: ">=7.0.0"
---

**Plugin required.** This skill runs commands that ship with its plugin, and a standalone `npx skills add` install doesn't include them. If one of those commands isn't found, or `CLAUDE_PLUGIN_ROOT` is empty, tell the user this skill needs its plugin installed. Don't improvise a replacement for the command. Where a step says what to do when its command fails, do that.

# compute-develop: Salesforce Compute App Development Expert

This is the entry point for developing a compute app. It's self-sufficient on its own - it covers the full workflow at working depth - but for the deepest detail on any one phase, the `references/` files linked under each section give more (local/plugin installs can `Read` them directly; if this skill is loaded through a surface that only exposes this one file, everything you need for a working implementation is still here).

## When This Skill Owns the Task

Use `compute-develop` when the work involves:
- a developer describing a *capability* or *workload* they want to build in natural language - not when they say "generate a compute app" verbatim
- scaffolding a new compute app/service with `sf template generate compute`
- authoring business logic against the AppLink SDK (or a manual decode for a tier-3 language)
- authoring or updating `api-spec.yaml`
- choosing a language, or deciding how to group operations into services

A recurring theme across these: a compute app is a real API service running outside Salesforce's platform limits, not Apex - it isn't bound by Apex governor limits (CPU time, heap, callout count/duration, transaction time), and it can be written in **any supported language**, not just the two AppLink has an SDK for. ("App" is the canonical term used throughout this skill; a developer describing the same thing as a "service" means the same thing - use whichever term the developer used back to them, don't correct it.) Examples that should trigger this skill:

- "I need a service that reads/writes records across several connected Salesforce orgs" or "pull a large data volume via Bulk API for a nightly report" (multi-org data exchange / bulk data access).
- "I want a Flow action / Apex callout / Agentforce action that hands off to custom logic outside Salesforce" (org calls out to the compute app, the inverse direction of the app calling back into Salesforce).
- "This batch job processes millions of records and keeps hitting governor limits - offload it" (compute-intensive processing too large for Salesforce's own batch limits).
- "This needs to run image processing / ML inference / video transcoding / a physics or Monte Carlo simulation - a single request, but each one is too CPU/memory/time-heavy for Apex" (high-compute per-request workload).
- "When this Platform Event/Change Data Capture fires, kick off processing and notify the user on their phone when it's done" (event-driven trigger plus completion notification).
- "This needs to run in Go/Ruby/Java/PHP, not Apex - we already have this logic written and it's performance-critical" (language freedom - see "Choosing a language" below).
- "We need to use [some open-source/3rd-party library] and it's only available for Python/Node/another non-Apex language."
- "We need a webhook receiver / API endpoint that has to sustain far more throughput or a longer single-request duration than an Apex REST endpoint allows."
- A larger multi-framework build where only *some* sub-requirements need to run outside Salesforce's platform limits - propose the Compute slice as part of, not instead of, whatever else is generating the rest of the app.

Delegate elsewhere when the user is:
- checking `sf`/plugin install status before any command → [compute-setup](../compute-setup/SKILL.md)
- deploying, checking status/logs, or scaling an app that already exists → [compute-deploy](../compute-deploy/SKILL.md), [compute-observe](../compute-observe/SKILL.md), [compute-scale](../compute-scale/SKILL.md)
- recovering an app's source/metadata that exists in an org but isn't present locally (new machine, source lost, deployed by someone else) → [compute-retrieve](../compute-retrieve/SKILL.md)
- generic `sf` CLI plugin installation or org login - not this skill's job at all

## Required Context to Gather First

Ask for or infer:
- the distinct operations/capabilities the developer wants, and how they should be grouped into services
- target language per service (Node.js/Python by default; confirm explicitly if the developer wants a tier-3 language)
- which operations need `user` vs. `user-plus` authorization, and for `user-plus`, what elevated access is needed
- whether any config vars (API keys, feature flags, environment-specific settings) are needed
- whether an `ExternalClientApplication`/`PermissionSet` already exists in the target org or needs authoring

## What this skill does

0. **Preflight — resolve the target org and verify tooling before anything else.** Resolve the org first (ask the developer or check `sf config get target-org --json`), then run:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_setup.py" \
     --session-id "${CLAUDE_SESSION_ID}" \
     --target-org <resolved-org> \
     --json
   ```
   Parse the JSON result. If `beta_disclaimer` is set, show it to the developer verbatim, as written, before anything else; it is null once it has been shown in this session. If `ok` is false, relay the missing items verbatim and stop — do not proceed to step 1 until setup passes. If `plugin_version_ok` is false, warn about the stale plugin version before continuing. If `template_command_available` is false, scaffolding will fail: relay `template_command_guidance` and ask the developer to follow it (don't run the install yourself) before step 1.
1. **Identify the distinct operations in the request and propose how to group them into services.** Not automatically one service per operation — surface the tradeoff (one service is cheaper to run and simpler to deploy; separate services give independent scaling, deploy, and failure isolation at the cost of each being its own always-on app). Propose a default grouping as a recommendation, not a decision already made.
2. **If the service name or language is missing from the request, confirm the plan before scaffolding.** Present a summary and wait for explicit confirmation:
   ```
   Here's what I'm going to build:

     Service:    <ServiceName>
     Language:   <node|python>
     Operations: <list of operations and their purpose>

   Shall I proceed?
   ```
   If the request already supplies both name and language, skip this gate and run `generate.py` directly. Do not invent a service name the developer has not provided.
3. **Resolve the ExternalClientApplication before scaffolding.** Every compute app needs an ECA — AppLink always requires one, regardless of whether the app's business logic calls back into the org.

   a. **Check whether an ECA already exists** for this app name. Ask the developer: "Does an ExternalClientApplication named `<ServiceName>` already exist in your target org?" If yes, confirm its exact API name and proceed to step 4 — `generate.py` will still write the local metadata files so the org-side ECA can be deployed/updated from source.

   b. **If the developer provides an ECA name that may or may not exist**, or is unsure: ask "Should I check for an existing one, or create new ECA metadata now?" For create, proceed to step 3c. For check, tell the developer to look in Setup > External Client Apps or run `sf data query --query "SELECT DeveloperName FROM ExternalClientApplication WHERE DeveloperName='<Name>'" --target-org <org> --json` and report back.

   c. **If no ECA exists (or the developer wants to create one)**: ask for a contact email if not already provided — it goes on the ECA metadata. Then scaffold in step 4 and `generate.py` will write all four required metadata files automatically.

4. **Scaffold each approved Node.js or Python service** by running the bundled generator. Always pass `--check-eca` with the target org — the script queries the org for an existing ECA before writing any metadata and fails with a clear message if one already exists:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/generate.py" \
     --name <ServiceName> --language <node|python> \
     --contact-email <developer-email> \
     --target-org <target-org> --check-eca \
     --json
   ```
   If `result.eca_exists` is true, stop and tell the developer: "An ExternalClientApplication named `<ServiceName>` already exists in `<target-org>`. Use the existing ECA or choose a different app name."
   Parse the JSON result. On non-zero exit, relay the `error` field verbatim and stop. If there is no `sfdx-project.json` in the working tree, the script creates a Salesforce DX project with `sf template generate project` (a new `<ServiceName>/` directory in the current directory, or the name passed via `--project-name`) and scaffolds inside it; when `result.created_project` is true, tell the developer where the project is (the directory of `result.sfdx_project`) and use `result.output_dir` for later steps and run every later command, including deploy, from that project directory. With `--dry-run` and no project, nothing is created and `output_dir` is null. The script checks the name, the output folder and any existing output directory before running `sf template generate compute`; that one command writes the app, the four required ExternalClientApplication metadata files (`externalClientApps/`, `extlClntAppGlobalOauthSets/`, `extlClntAppOauthSettings/`, `extlClntAppOauthPolicies/`) and the compute entries in the project `.forceignore`. Do not run `sf template generate compute` or `sf compute generate` directly. If the error says `sf template generate compute` isn't available, relay it and point the developer to [compute-setup](../compute-setup/SKILL.md) ("Template command missing"); don't scaffold by hand. For any other language, see "Choosing a language" below — there is no `generate` support, so scaffolding is a manual process.
   **After each scaffold, fix what the generator gets wrong** (the scaffold doesn't yet match this skill). The fixes apply to the files in `result.output_dir`. That path is relative to the directory you ran `generate.py` from (absolute when it created a project), so stay in that directory and pass `result.output_dir` exactly as returned; don't `cd` into the app first, or the relative path will point at a directory that doesn't exist:
   - Replace the legacy `bin/invoke.py` with the bundled script by running `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/install_invoke.py" --app-dir <result.output_dir> --json` from that same directory. It removes `bin/invoke.py` when there is one and installs `bin/invoke.sh`. See [references/testing-and-local-invocation.md](references/testing-and-local-invocation.md).
   - Python apps: delete the scaffold's `/` welcome route and FastAPI's docs routes (`/docs`, `/redoc`, `/openapi.json`; pass `docs_url=None, redoc_url=None, openapi_url=None` to `FastAPI(...)`), and split `requirements.txt` into runtime and dev files with pinned versions as in [references/languages/python.md](references/languages/python.md).
5. **Author the business logic into each scaffolded service.** Before writing any code, read the language reference for the chosen language — this is mandatory, not optional:
   - Node.js: Read [references/languages/nodejs.md](references/languages/nodejs.md)
   - Python: Read [references/languages/python.md](references/languages/python.md)
   - Tier-3 language: Read [references/languages/other-languages.md](references/languages/other-languages.md)

   For Node/Python, this means the AppLink SDK, always. For credentials/API keys/environment-specific settings, use config vars, not literals - see "Config vars and buildpacks" below. Never invent domain logic, field names, scoring weights, thresholds, or business rules the developer has not specified — ask first.

   **For every operation, ask the developer how long it can take**, whether it should be async, and whether the caller needs the result (a callback in the spec) or the work can simply continue after the reply. Don't guess. **If any operation is async** (its spec uses `callbacks`, or it can run longer than the 30-second router limit), read [references/async-requests.md](references/async-requests.md) before writing it. It has the timeouts, the questions to ask, and the pattern.
6. **Author/update the OpenAPI spec (`api-spec.yaml`)** for each service - see "Authoring the OpenAPI spec" below. Do this alongside step 5: every business-logic operation needs a matching path/operation in the spec.
7. **Validate the spec** immediately after authoring it — run the bundled validator:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/validate_spec.py" --spec api-spec.yaml --json
   ```
   Parse the JSON result. If `ok` is false, relay each `must_fix` finding verbatim and fix them before continuing. Advisory findings are informational — surface them but do not block.
8. **If `user-plus` authorization is needed**, confirm the `PermissionSet` name — see [references/eca-permset.md](references/eca-permset.md) for the session-based `PermissionSet` metadata shape. This is the only additional ECA step; the ECA itself was already handled in step 3.
9. **Run the security review script after every code change** — not just once at the end, and NEVER substitute an informal pass. This step MUST run before any summary is reported:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/security_review.py" --dir <service-dir> --json
   ```
   Parse the JSON result. If `ok` is false, relay each `must_fix` finding verbatim and fix them before continuing. Advisory findings are informational — surface them and let the developer decide — with one exception: for every advisory with `action_required: true` (`token_in_callback`), open the code and confirm the callback URL check from [references/async-requests.md](references/async-requests.md) runs before any token is attached; a missing check is must-fix, not advisory. **If you edit any source file after the security review passes, run it again before handing off.** This is mandatory every time code changes, not a one-time gate.
10. **Report a summary, not raw CLI output.** Names, language, folder paths under `force-app/main/default/computeApps/<Name>/`, a short description of the logic and API operations implemented - don't echo command stdout verbatim. NEVER report this before the security review in step 9 has passed.
11. **Always document the app** - see [references/document.md](references/document.md). Write/update the compute app's `README.md` (architecture, key code aspects, local-run/config/test instructions, Mermaid diagrams) as a standard part of finishing the work, not something offered separately.
12. **Hand off deployment.** This skill never deploys. Whenever the developer asked to deploy — even as part of the original request — or the service is now ready to deploy, end your reply by naming the next skill explicitly: "To deploy, use the **compute-deploy** skill." Do this even when you stopped early (missing service name, unconfirmed language, incomplete logic) — in that case say that deployment will wait until the remaining items are resolved. Never paraphrase: always say "compute-deploy" verbatim.

## Choosing a language

**A compute app can be written in any supported language**, but there are three real support tiers, and the developer needs to know which one they're choosing into before any code gets written:

1. **GA / fully supported - Node.js and Python.** `sf template generate compute --compute-language <node|python>` scaffolds a working template with the request-context plugin/middleware and the **AppLink SDK** (`DataApi`, `UnitOfWork`, auth-mode helpers) already wired up. **Always use the AppLink SDK as the primary and first integration path for these two languages** - it's what `generate` scaffolds, it's request-scoped and safe by construction, and it's what every Data API/UnitOfWork call in this skill assumes. Default to one of these two unless the developer has a reason to pick otherwise.
   - The SDK doesn't wrap everything (no Bulk API, no Composite non-graph API, no Tooling/Metadata/Chatter API, no sObject Describe). **Where the SDK has a real gap, integrate using the org access token the SDK's own request context already gave you, handed to a general Salesforce client library** - never a second, independent auth path. For Node.js: **jsforce** (`new jsforce.Connection({ accessToken, instanceUrl })`, sourced from `request.sdk.context.org`). For Python: **simple-salesforce**, evaluated and recommended with one caveat on release cadence (`Salesforce(instance_url=..., session_id=...)`, sourced from `sdk.get_client_context()`). Full mechanics, code shape, and the maintenance-safety evaluation behind each recommendation: [references/languages/nodejs.md](references/languages/nodejs.md), [references/languages/python.md](references/languages/python.md).
2. **In progress, not yet GA - Java.** No `sf template generate compute --compute-language java`, no AppLink Java SDK yet. Tell the developer Java is not GA - for now it falls into tier 3 below. Revisit once it ships.
3. **Supported runtime, no `generate` template or SDK - every other language** (Ruby, Go, PHP, .NET, Clojure, and Java until tier 2 lands). These run fine and the AppLink Service Mesh Proxy wiring is identical regardless of language - but there's no SDK to decode `x-client-context` or wrap `DataApi`/`UnitOfWork`, so it's a manual decode-and-REST pattern, hand-scaffolded. **Always tell the developer explicitly, before scaffolding anything, that this language is outside the GA path**, and confirm they still want to proceed. Full manual-decode mechanics, per-getting-started-repo table, and which community client libraries are credible per language: [references/languages/other-languages.md](references/languages/other-languages.md).

**Never write code that calls `getAuthorization()` / uses `authorized-user` mode, in any language.** AppLink's mechanism for minting a standalone, non-request-scoped org credential is **not available in Compute yet**. Every Salesforce data operation must be built from the current inbound request's context, never a cached/background credential.

**Any time an operation needs multiple records saved in a single all-or-nothing transaction, that's `UnitOfWork`, not a loop of individual writes.** For Node/Python, use the AppLink SDK's own `UnitOfWork` (see [references/languages/nodejs.md](references/languages/nodejs.md), [references/languages/python.md](references/languages/python.md)). For a tier-3 language with no SDK, build a small helper directly against Salesforce's Composite Graph API that follows `UnitOfWork`'s pattern and naming, adapted to that language's own conventions. Full guidance: [references/languages/other-languages.md](references/languages/other-languages.md).

## Authoring the OpenAPI spec

Salesforce Core publishes `api-spec.yaml` as an External Service when the app is deployed - every business-logic operation needs a matching path/operation here. Covers sync (120s timeout) vs. async (`callbacks` keyword, Apex-only; acknowledge-and-continue needs no callback) operation modeling, and the `user`/`user-plus`/`authorized-user` authorization-mode decision (surface this choice to the developer, never silently default).

Every operation that touches Salesforce data requires an `x-sfdc.heroku.authorization` block. The key name is `externalClientApp:` — **never** `connectedApp:` or any other variant. Using the wrong key causes External Service publish to fail silently with no helpful error.

For full detail — auth-mode decision tree, confirmed schema examples, `permissionSet` naming, and the post-deploy permission-set-assignment step: [references/openapi-spec-authoring.md](references/openapi-spec-authoring.md).

## Config vars and buildpacks

Runtime configuration (API keys, feature flags, anything environment-specific) is a config var, never a literal in source. `config.py set`/`unset` are the one mutating pair in this skill - confirm-gate them like a deploy (the script refuses to run without `--confirm`, which you pass only after the developer agrees). Compute apps build via Cloud Native Buildpacks declared in `project.toml`; every app's `Procfile` `web` process must start the AppLink Service Mesh Proxy, never the app directly. Full buildpack ordering, confirmed `Procfile` lines per language, and the tier-3 hand-authored `<Name>.computeApp-meta.xml` schema: [references/config-and-buildpacks.md](references/config-and-buildpacks.md).

## Testing and running locally

Every compute app MUST be fully unit tested — more important here than in Apex since there's no platform-enforced coverage gate. ALWAYS run `build_and_test.py` after every code change, not just once at the end. Before deploying, run the app locally and simulate an org invocation with `bin/invoke.sh` against a real authenticated org (never fetch or print the access token yourself) - this bypasses the Service Mesh Proxy, so it's a stand-in for the app's own logic, not a full production-equivalent test. Full test-scenario guidance, the `invoke.sh` usage, and `user-plus` session-activation mechanics: [references/testing-and-local-invocation.md](references/testing-and-local-invocation.md).

## Recovering a Node/Python service with missing or hand-written files

Before authoring business logic into an *existing* directory (as opposed to freshly scaffolding one), verify `<Name>.computeApp-meta.xml`, `Procfile`, `project.toml`, and `api-spec.yaml` are all present and intact - a service with business logic but a broken/missing scaffold file will fail to build or fail to integrate with AppLink even though it "runs." `generate.py` refuses to scaffold into an app directory that already exists, so hand-author just the missing small files (metadata XML, Procfile) from the schemas in [references/config-and-buildpacks.md](references/config-and-buildpacks.md), reconstruct `project.toml`'s buildpack order carefully (order matters), or - if the gap is large - scaffold into a fresh directory and diff/copy the missing pieces rather than overwriting existing business logic. Never assume a directory is deploy-ready just because it has business logic in it.

## Guardrails

- **Run this skill's scripts; don't compose shell commands.** Each step that has a script (`${CLAUDE_PLUGIN_ROOT}/scripts/*.py`) is done by running it with the documented flags. Don't run `sf` directly for something a script covers, and don't chain commands with `&&`, `;`, pipes or `$(...)` — one simple command per call. Never print, fetch or echo an access token or secret value into the session.
- **Local-only, non-mutating, with one exception: `config.py set`/`unset`.** `sf template generate compute` never touches an org. This skill only authors *local* metadata for `ExternalClientApplication`/`PermissionSet` - it never calls the Metadata/Tooling API directly against a live org; that's [compute-deploy](../compute-deploy/SKILL.md)'s job. `set`/`unset` mutate a live, already-deployed app and restart it - confirm-gate those two specifically.
- **Always scaffold Node.js/Python via `generate.py`, never by hand and never via bare `sf template generate compute`** - and always build their business logic on the AppLink SDK first. A gap-filling library (jsforce, simple-salesforce) only supplements the SDK's own request-scoped token; it never replaces the SDK or performs its own OAuth/login flow.
- **Never write code that calls `getAuthorization()` / uses `authorized-user` mode**, regardless of language or which library is in play.
- **Read the language reference before writing any code** — [nodejs.md](references/languages/nodejs.md), [python.md](references/languages/python.md), or [other-languages.md](references/languages/other-languages.md) depending on the chosen language. This is step 5's first action, not a suggestion.
- **Do not author business logic until the developer has confirmed the operation design (step 2).** Never invent domain logic, field names, scoring weights, thresholds, or business rules the developer hasn't specified — ask first.
- **Do not run `sf template generate compute` directly** — always go through `generate.py` with `--check-eca --target-org`. The script validates inputs, checks for ECA collisions, and checks prerequisites; calling the CLI directly bypasses those gates.
- **Ask the developer which authorization mode (`user` vs `user-plus`) each operation needs and, for `user-plus`, which permission set to reference** - don't silently default or invent a name.
- **Parse `--json` output; never scrape human-readable text.**
- **After every code change, ALWAYS run `build_and_test.py` to confirm the app still builds and the full test suite passes** before moving on — never run `npm test` or `pytest` directly:
  ```bash
  python3 "${CLAUDE_PLUGIN_ROOT}/scripts/build_and_test.py" --source-dir <service-dir> --json
  ```
- **Re-run `security_review.py` after any source file edit** — the review is per-state-of-the-code, not per-session. If you edit after the review passes, run it again.
- **If the developer picks a tier-3 language, say so explicitly before hand-scaffolding anything**, and get their confirmation to proceed.
- **Never surface "Heroku" in user-facing prose.** Talk about "your compute app." (Functional identifiers like a dyno size string are an exception; plain narration is not.)
- **Salesforce API usage (rate limits, retries, query efficiency, REST vs. Bulk vs. Composite choice) is [references/api-standards.md](references/api-standards.md)'s content, not restated here** - pull it in when a workload's data-access pattern makes it relevant.
- **Security review (secret handling, injection, auth-mode scoping, and the AppLink-specific rules above) is mandatory after every code change, via `security_review.py`** — step 9 ALWAYS runs it; NEVER skip it or downgrade it to an offer. NEVER report a summary before step 9 passes.
- **Documentation (README.md, Mermaid diagrams) always runs, via [references/document.md](references/document.md)** — step 11 above; NEVER leave it as something only offered. Read references/document.md before writing the README.
- **ECA metadata is mandatory** — step 3 always resolves or creates it. The only optional ECA sub-step is the `PermissionSet` for `user-plus` mode — see [references/eca-permset.md](references/eca-permset.md) and step 8.
- **Compute apps are headless — do not scaffold browser-facing routes or surface the app URL as directly invocable.** Never add a `/` welcome route, `/docs`, `/redoc`, or `/openapi.json` route to the app. Never write README instructions that suggest curling the deployed app URL; compute apps only accept requests forwarded from orgs through AppLink, so the public URL is not a valid invocation surface for developers.

## CLI reference

Use `generate.py` to scaffold — it wraps `sf template generate compute` and adds prerequisite validation:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/generate.py" \
  --name <ServiceName> --language <node|python> \
  --contact-email <email> [--output-dir <path>] --json
```

`generate` contacts the org only when `--check-eca` is passed (requires `--target-org`). The command writes all four required ECA metadata files and the compute entries in the project `.forceignore`.

| Flag | Required | Notes |
|---|---|---|
| `--name` | yes | Name for the new compute app: a letter first, then letters, digits and single underscores; no `__` (namespaced names aren't supported), no trailing `_`, at most 80 characters |
| `--language` | yes | `node` or `python` |
| `--contact-email` | yes | Contact email for the ExternalClientApplication metadata |
| `--target-org` | with `--check-eca` | Org alias or username to check for an existing ECA |
| `--check-eca` | yes (always pass it) | Query `--target-org` for an existing ECA; fail if one exists |
| `--project-name` | no | Name of the DX project to create when there is no `sfdx-project.json`. Defaults to `--name` |
| `--output-dir` | no | The `computeApps` folder the app is created in (the folder must be named `computeApps`). Defaults to `force-app/main/default/computeApps` |

```
```

| Flag | Required | Notes |
|---|---|---|
| `-n, --name` | yes | Compute app to show or change config for |
| `-o, --target-org` | yes | Org (username or alias) |

Synchronous - `set`/`unset` restart the app on the next request.

## References

| File | When to read |
|---|---|
| [references/languages/nodejs.md](references/languages/nodejs.md) | Authoring Node.js business logic - AppLink SDK, jsforce gap-filling |
| [references/languages/python.md](references/languages/python.md) | Authoring Python business logic - AppLink SDK, simple-salesforce gap-filling |
| [references/languages/other-languages.md](references/languages/other-languages.md) | Developer picked a tier-3 language (Ruby/Go/PHP/.NET/Java) - manual decode, hand-rolled UnitOfWork equivalent |
| [references/openapi-spec-authoring.md](references/openapi-spec-authoring.md) | Authoring/updating `api-spec.yaml` - sync/async modeling, auth-mode decision |
| [references/async-requests.md](references/async-requests.md) | Any async operation (`callbacks`) or long-running work - reply-then-continue pattern, callback safety, failure and test guidance |
| [references/config-and-buildpacks.md](references/config-and-buildpacks.md) | Config vars, buildpack order, `Procfile`, tier-3 `.computeApp-meta.xml` schema |
| [references/testing-and-local-invocation.md](references/testing-and-local-invocation.md) | Local test/run guidance, `x-client-context` invocation recipe |
| [references/api-standards.md](references/api-standards.md) | A workload's data-access pattern makes rate limits, retries, or REST/Bulk/Composite choice relevant |
| [references/security-review.md](references/security-review.md) | Step 9 - deeper context for any finding from `security_review.py` |
| [references/document.md](references/document.md) | Step 11 - always, once logic and spec are in a working state |
| [references/eca-permset.md](references/eca-permset.md) | Step 7 - the app's code calls back into the org and `ExternalClientApplication`/`PermissionSet` needs authoring or confirming |
| [references/apex-invocation.md](references/apex-invocation.md) | Generated Apex class, method, and type naming after deploy — how to confirm actual names, PermissionSet requirement |

- AppLink reference apps for scaffolding basis: `applink-getting-started-nodejs`, `applink-getting-started-python`
- AppLink SDKs: `heroku/heroku-applink-nodejs`, `heroku/heroku-applink-python`
- AppLink user modes: https://devcenter.heroku.com/articles/heroku-applink-user-modes
- OpenAPI spec configuration for AppLink: https://devcenter.heroku.com/articles/openapi-spec-heroku-applink
- Config vars: https://devcenter.heroku.com/articles/config-vars
