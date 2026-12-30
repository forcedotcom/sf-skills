# Generated Apex Invocation Naming

Referenced from [../SKILL.md](../SKILL.md). Documents the generated Apex class, method, and type naming so developers know what to write against after deploying.

This reference covers naming only. For the full post-deploy Apex invocation workflow (authoring the class, running it, watching the log), see [compute-deploy/references/apex-invocation.md](../../compute-deploy/references/apex-invocation.md).

## Generated names

Salesforce Core generates one Apex class per deployed compute app from the published External Service. The naming follows a fixed pattern:

| Element | Pattern | Example |
|---|---|---|
| Namespace + class | `elasticcompute.<AppName>` | `elasticcompute.DealSummary` |
| Method | `<operationId>(req)` | `api.GetDealSummary(req)` |
| Request wrapper type | `elasticcompute.<AppName>.<OperationId>_Request` | `elasticcompute.DealSummary.GetDealSummary_Request` |
| Request fields | Named after the operation's parameters | `req.accountId = '001...'` |

`<AppName>` is the compute app's name exactly as deployed (case-sensitive, no namespace stripping). `<operationId>` matches the `operationId` field in `api-spec.yaml` exactly.

## Example

For an app named `DealSummary` with operation `GetDealSummary` and parameter `accountId`:

```apex
elasticcompute.DealSummary api = new elasticcompute.DealSummary();
elasticcompute.DealSummary.GetDealSummary_Request req =
    new elasticcompute.DealSummary.GetDealSummary_Request();
req.accountId = '001...';
System.debug(JSON.serialize(api.GetDealSummary(req)));
```

Parameterless GET (no request body):
```apex
elasticcompute.DealSummary api = new elasticcompute.DealSummary();
System.debug(JSON.serialize(api.GetAccounts()));
```

Not every operation needs a `_Request` wrapper — match the shape to the operation's spec.

## Confirming actual generated names

Never guess or hard-code names against a deployed app you haven't verified. The reliable discovery method:

1. Write a minimal anonymous Apex snippet and run it:
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/run_apex.py" --file probe.apex --target-org <org> --json
   ```
2. Read the compile errors in `result.error` — they show the actual generated type/method names.
3. Alternatively: **Setup → Integrations → External Services → [AppName] → View Classes** shows the generated Apex interface.

## PermissionSet requirement

The platform creates a PermissionSet named after the app on first deploy. Apex callouts fail with `CalloutException` about inaccessible credentials until it's assigned. `post_deploy.py` assigns it for you (see [compute-deploy SKILL.md](../../compute-deploy/SKILL.md) step 7a); don't run `sf org assign permset` yourself.

This is required even in user auth mode. See [compute-deploy SKILL.md](../../compute-deploy/SKILL.md) step 7a.
