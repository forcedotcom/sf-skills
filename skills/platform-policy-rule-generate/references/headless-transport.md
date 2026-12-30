# Headless Transport — `/headless/metadata` MD-CRUD

The transport for H360 policy-rule **create / read / update** is the headless-360 MCP server's `/headless/metadata` MD-CRUD endpoint, called through `dispatch` (for CREATE/UPDATE) and `dispatch_readonly` (for the GET read-back). **DELETE is a different surface**: metadata delete is not available on `/headless/metadata` (a DELETE there returns `403 INSUFFICIENT_ACCESS "DELETE functionality is not yet available for Beta customers"` — confirmed live), so a policy is deleted through the Data 360 MCP tool `d360_data_governance_access_policy_delete` (see the DELETE section below). There is no `sf`/MDAPI fallback — when the headless path is unavailable or a type/op is not onboarded, surface the gap to the operator.

Always `discover` and `describe` the operation before calling it; the shapes below are the confirmed request/response contract, not a substitute for checking `describe` against the connected server version.

**Exception for `PolicyRuleDefinition`/`PolicyRuleDefinitionSet`:** these two types have no dedicated MD-CRUD operation to describe — `discover` only surfaces the `platform-policy-rule-generate` SOR itself, whose `describe` shows `"steps": []` and `"referenced_operation_ids": []`. There is nothing to describe for this specific pair. Treat that empty result as expected, not as a blocker or an error: fall through to the request/response contract documented in this file, which is authoritative for these two types. Still run `discover`/`describe` first for any other metadata type this skill might touch.

## Request Shapes

All four requests target a **bare** `/headless/metadata` URL, with no version segment:

```text
url: /headless/metadata
```

The server resolves the API version automatically — `ORG_API_VERSION` is NOT required for this MCP path (confirmed: a bare-URL dispatch response echoed `v67.0` without the caller ever supplying it). A versioned URL (`/services/data/v{ORG_API_VERSION}/headless/metadata`) also works if `ORG_API_VERSION` is already known, but is not required on the MCP path — prefer the bare URL and let the server resolve it. Do not attempt an unversioned `dispatch_readonly GET /services/data` to discover the version over MCP — that route is not MCP-reachable (`ROUTE_NOT_FOUND`).

### CREATE — `dispatch`, `method: POST`

```json
{
  "method": "POST",
  "url": "/headless/metadata",
  "body": {
    "type": "PolicyRuleDefinitionSet",
    "fullName": "<name>",
    "xmlRep": "<single-line XML>"
  }
}
```

Response: `{"results":[{"success":true,"id":"...","fullName":"...","errors":[],...}]}`.

### UPDATE — `dispatch`, `method: PUT`

Identical body shape to CREATE, with `"method": "PUT"`.

### READ / verify — `dispatch_readonly`, `method: GET`

```json
{
  "method": "GET",
  "url": "/headless/metadata",
  "queryParams": { "type": "<Type>", "fullName": "<name>" }
}
```

The response body contains `xmlRep` with the persisted XML. Use this as the verification step after every CREATE/UPDATE. The initial empty-set POST can read back `builderCompatible=false` until the rule exists; evaluate compatibility only after the final completed-set PUT/read-back. In normal builder-compatible author mode, a non-renderable completed policy must make that final PUT return a validation error. Accept a successful completed policy only when its read-back retains `<builderCompatible>true</builderCompatible>`; a successful final PUT followed by `false` or omission is a backend contract violation, so report the persisted state as a failed create and do not automatically retry or delete it. In confirmed API-only mode, accept the explicit `false` read-back with the required `# API-only:` marker. `builderValidated` is server-managed and is not proof that Policy Builder can open/save this shape or that runtime enforcement works. Never author `builderValidated`.

### DELETE — Data 360 MCP `d360_data_governance_access_policy_delete` (NOT `/headless/metadata`)

Delete is **not** a `/headless/metadata` verb. Metadata delete is not available there — a `/headless/metadata` DELETE returns `403 INSUFFICIENT_ACCESS "DELETE functionality is not yet available for Beta customers"` (confirmed live), and does not remove anything. Delete through the Data 360 MCP tool `d360_data_governance_access_policy_delete`, passing `name` = the set's developer name. Resolve the tool through `search`/`payload_examples` before calling `execute`, as with the other Data 360 tools.

A `PolicyRuleDefinitionSet` created via this skill surfaces as an **Access Policy** keyed by its developer name, and this is a **whole-policy delete** — one call removes the policy **and every embedded rule** (its `PolicyRuleDefinition` members). Consequences:

- There is **no leaf-before-parent ordering** and **no discrete single-rule delete**.
- Enumerate and confirm with the MD-CRUD policy read, not a Connect call: `dispatch_readonly` GET `/headless/metadata` with `queryParams: {"type":"PolicyRuleDefinitionSet","fullName":"<name>"}`. A `404` (`INVALID_CROSS_REFERENCE_KEY "Metadata not found: PolicyRuleDefinitionSet/<name>"`) is the success signal (confirmed live). The delete itself is the only write that leaves MD-CRUD; its verification read does not.

Only when no Data 360 MCP session is connected, fall back to the Access Policy Connect REST resource on the same headless-360 session, `DELETE /services/data/ssot/data-governance/access-policies/<setDeveloperName>` (versionless, so the dispatcher injects the API version). Do not use a Connect `GET` or `d360_data_governance_access_policy_get` to confirm removal — verify with the MD-CRUD policy read above. There is no `sf` CLI fallback. This delete reaches the off-core Data Cloud service and can fail on DC connectivity — surface that as a provisioning gap to the operator.

### Changing a rule's action — delete and recreate

An update cannot replace a rule's `<action>`. A single-rule update that sends a new action **appends** it to the persisted list (for example `[Read]` becomes `[Read, TupleRead]`). On a builder-compatible set, the next set PUT then fails with `DATACLOUD_UNRENDERABLE_ACTION_SET` ("must declare exactly one action … but found 2"). There is no single-rule update path that replaces the action; to change it, delete the whole policy and recreate it:

1. Read back and keep the current set and rule XML (`dispatch_readonly` GET `/headless/metadata`; retain the complete set/rule inventory).
2. `d360_data_governance_access_policy_delete` with the set's developer name (whole policy — see the DELETE section above; this removes the policy and every embedded rule), then confirm removal with the MD-CRUD policy read (`404` = gone).
3. POST the set, then POST the rule with the new action.
4. PUT the set once more, so the server recomputes `builderValidated` now that the rule exists, and GET both back.

Confirmed live (FLS `Forbid`/`Read` → OLS `Permit`/`TupleRead`): a naive MD-CRUD `PUT` of the rule appended the action (`[Read]` → `[Read, TupleRead]`) and the next set PUT failed `DATACLOUD_UNRENDERABLE_ACTION_SET` ("found 2 [Read, TupleRead]"); the delete-and-recreate above persisted the single new action (`[TupleRead]`) cleanly.

Whole-policy delete/recreate creates an enforcement gap between steps 2 and 4: the policy and all its rules are absent until recreated. Before using it, present the complete policy/rule inventory, obtain explicit approval for the delete/recreate and the enforcement gap, and confirm a supported maintenance/quiescence window and recovery path. Do not proceed for an actively enforced policy without those safeguards. Recreate every rule and verify the complete read-back. If any recreate step fails, re-POST the retained original set and rule XML to restore the prior state, then report the actual state without claiming enforcement was restored.

For a non-action rule edit, use `/headless/metadata` PUT as usual, preserve the existing action, and read back the rule immediately to confirm the action list is unchanged. Always read back the rule after any update and compare its `<action>` list with what was authored.

For an existing set metadata update, GET and retain the complete set/member inventory first. PUT the full intended representation, check the write result, then GET the set and compare its full state. MD-CRUD PUT merges by fullName and does not remove omitted child members. For a new policy, POST the set, POST its rule, then PUT the completed set again to run validation with the rule present; verify both persisted components afterward.

## `xmlRep` Newlines — Flatten Defensively

The skill's generated `.policyRuleDefinition`/`.policyRuleDefinitionSet` XML is pretty-printed with newlines. Whether a multi-line `xmlRep` survives depends on the caller's transport: when the `dispatch` tool takes `body` as a structured JSON object and the client serializes the newlines as proper `\n` string escapes, a multi-line `xmlRep` is accepted and persists cleanly (confirmed live: a pretty-printed set POSTed through the headless-360 MCP `dispatch` tool returned `success:true` and read back intact — the server normalizes formatting on storage regardless). The `'body' must be a JSON object, got an unexpected type` 400 comes from a client/transport that lets a raw, unescaped newline reach the JSON body, not from the server rejecting multi-line XML per se.

Because that failure mode is transport-dependent and invisible from inside the skill, flatten `xmlRep` to a single line as the last step before dispatch anyway — it is always accepted and sidesteps any client that mangles newlines. Flatten (e.g. strip newlines and collapse redundant whitespace between tags) without otherwise altering the XML content.

## Transient Retry

The `'body' must be a JSON object` error can also appear spuriously on an otherwise-valid body. Treat a single occurrence as a flaky tool-arg serialization glitch: retry the identical clean body once before concluding the shape is unsupported.

## HTTP Error Taxonomy

| Status / error | Meaning | Action |
|---|---|---|
| `400 FIELD_INTEGRITY_EXCEPTION "Not available for deploy for this organization"` | Type/op is on the MD-CRUD allowlist, but the org lacks the feature/perm provisioning to deploy this metadata type | Org setup gap, not a skill or transport problem — surface it to the operator; do not fall back to CLI on this error alone (CLI will hit the same org gate). |
| `400 UNSUPPORTED_OPERATION` | The type/op is genuinely not on the MD-CRUD allowlist | Onboarding gap — surface it to the operator; there is no CLI fallback for this workflow. |
| `404` (on GET) | Type/op is allowlisted; the named member does not exist | Expected result for a not-yet-created component — not an error. |
| `403 INSUFFICIENT_ACCESS "DELETE functionality is not yet available for Beta customers"` (on a `/headless/metadata` DELETE) | Metadata delete is not available on the MD-CRUD endpoint for this org tier; nothing is removed (confirmed live) | Do not delete via `/headless/metadata`. Use `d360_data_governance_access_policy_delete` (see the DELETE section above). |
| `DATACLOUD_UNRENDERABLE_ACTION_SET` (on a set PUT) | The rule carries more than one action, or an action/effect/resource-scope pairing the builder does not produce | See `references/deploy-errors.md`. A second action usually comes from an update that appended instead of replacing — no single-rule update replaces the action, so delete and recreate the whole policy (see "Changing a rule's action — delete and recreate"). |
| DC-connectivity error (on the Access Policy delete) | The off-core Data Cloud delete path failed on DC connectivity | Provisioning gap — surface it to the operator; there is no `sf` CLI fallback. |

See `references/deploy-errors.md` for the full server-side error taxonomy (all errors surface on the `dispatch` path).
