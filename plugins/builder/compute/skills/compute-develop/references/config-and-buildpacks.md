# Config vars and buildpacks

Referenced from [../SKILL.md](../SKILL.md) - "Config vars and buildpacks."

## Using config vars

Runtime configuration (API keys, third-party base URLs, feature flags, anything environment-specific) is stored as **config vars** - environment variables set on the app's runtime, not committed to source. Reach for a config var whenever the business logic needs a credential/secret or a value that legitimately differs between sandbox and production - never hardcode it.

- **Read at runtime** the same way any environment variable is read for the target language - `process.env.STRIPE_KEY` (Node), `os.environ["STRIPE_KEY"]` (Python). Unrelated to the AppLink SDK's request-scoped context; config vars are static per-deployment values, not per-request data.
- **Set/view via `config.py`**, never by editing scaffolded code with the value inlined, and never by running `sf compute ... config` yourself:
  ```
  python3 "${CLAUDE_PLUGIN_ROOT}/scripts/config.py" list --name <ServiceName> --target-org <alias> --json
  python3 "${CLAUDE_PLUGIN_ROOT}/scripts/config.py" get <KEY> --name <ServiceName> --target-org <alias> --json
  python3 "${CLAUDE_PLUGIN_ROOT}/scripts/config.py" set <KEY>=<VALUE> --name <ServiceName> --target-org <alias> --confirm --json
  python3 "${CLAUDE_PLUGIN_ROOT}/scripts/config.py" unset <KEY> --name <ServiceName> --target-org <alias> --confirm --json
  ```
  `list` returns variable names only. `get` returns values, but never one for a credential-looking key (it comes back as `********`), nor after `set`, so secrets stay out of the session. **Secrets always go through `set --from-env <KEY>=COMPUTE_<NAME>`** (`config.py` refuses a credential-looking key given as a literal value, and only reads environment variables whose name starts with `COMPUTE_`). Never ask the developer to paste a secret into the chat and never accept one there: have them export it as `COMPUTE_<NAME>` (for example `COMPUTE_STRIPE_KEY`) in the shell that starts the session (restart the session if they exported it afterwards), or set it themselves outside the session with `sf compute set config`. `set` and `unset` refuse to run without `--confirm`.

  **These only work against an app that's already deployed successfully at least once.** If asked to set a config var on a not-yet-deployed service, tell the developer to deploy first (see [compute-deploy](../../compute-deploy/SKILL.md)), then come back.

  **`set config`/`unset config` are mutations, not local edits** - they change a live app's runtime and restart it. Treat them with the same confirm-before-mutate posture as [compute-deploy](../../compute-deploy/SKILL.md)/[compute-scale](../../compute-scale/SKILL.md): state what's about to change and get explicit confirmation. `list` and `get` are read-only, no confirmation needed.
- **Never write a secret literal into scaffolded source or the OpenAPI spec.** Reference it via the environment-variable read and tell the developer which key name to set, rather than inventing a hardcoded placeholder that looks real.
- **Config vars are not a data store** - capped at 64KB total per app across all vars combined.
- **Don't reference a config var's value in code paths that write to stdout/stderr.** The platform expands referenced config var values into logs for audit purposes - logging a variable holding a secret can leak it into the log stream.

## `project.toml` - declaring buildpacks

Compute apps build on Fir using **Cloud Native Buildpacks (CNB)**, declared in `project.toml` at the app root - not classic buildpacks. Only touch it when the workload needs something the scaffold doesn't already provide.

Buildpacks are listed under `[[io.buildpacks.group]]` and run in the order listed. Every compute app needs, in this order:

1. **`heroku/heroku-applink-service-mesh`** - installs the AppLink Service Mesh Proxy binary. Required on every compute app; never remove.
2. **The language buildpack** - `heroku/nodejs` or `heroku/python`.
3. **`heroku/procfile`, listed last** - CNB doesn't auto-detect a `Procfile`; it must be declared explicitly.

```toml
[_]
schema-version = "0.2"

[[io.buildpacks.group]]
id = "heroku/heroku-applink-service-mesh"

[[io.buildpacks.group]]
id = "heroku/nodejs"

[[io.buildpacks.group]]
id = "heroku/procfile"
```

If a workload needs an extra buildpack, add its entry - keep the service-mesh entry first and `heroku/procfile` last; place a new entry before the language buildpack only if it must run before language-level install steps, otherwise directly after the language buildpack.

**Build-time env vars are separate from config vars.** CNB builds don't have access to runtime config vars unless build-time config vars are enabled - the portable way is `[[io.buildpacks.build.env]]` in `project.toml`. Because that file is committed to source, **never put a secret there** - only non-sensitive build flags.

## The AppLink Service Mesh Proxy in the Procfile

**Every compute app's `Procfile` `web` process must start the AppLink Service Mesh Proxy, which in turn starts the app - never the app directly.** The proxy fronts every inbound request before it reaches the app; the `x-client-context` decode/hydrate happens in-app, not in the proxy. An app started without the proxy in front of it won't have a working AppLink integration, even if it runs fine standalone in local testing.

Mechanically: the proxy binds the platform's own `$PORT`. The app process must listen on a *different* port, conventionally `APP_PORT`:

```
web: APP_PORT=<app port> heroku-applink-service-mesh <app startup command>
```

Confirmed exact `Procfile` lines:
- **Node.js:** `web: APP_PORT=3000 heroku-applink-service-mesh npm start`
- **Python:** `web: heroku-applink-service-mesh --port $PORT -- uvicorn app.main:app --host 0.0.0.0 --port 3000`

To pin a specific proxy release instead of always installing latest at build time, set `HEROKU_APPLINK_SERVICE_MESH_RELEASE_VERSION` (e.g. `v1.0.0`) as a config var.

## Authoring `<Name>.computeApp-meta.xml` by hand

Every compute app - regardless of language or how it was scaffolded - needs a metadata file at its root named `<Name>.computeApp-meta.xml`, matching the directory/app name exactly. The deploy derives the app's name from this file and fails without it. `sf template generate compute` writes this automatically for Node/Python; a tier-3 language needs it authored directly:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<ComputeApp xmlns="http://soap.sforce.com/2006/04/metadata">
    <masterLabel>ServiceName</masterLabel>
    <description>Compute app generated by sf template generate compute.</description>
</ComputeApp>
```

Replace `ServiceName` with the app's real name and write a description reflecting what it actually does.

## References

- Config vars: https://devcenter.heroku.com/articles/config-vars
