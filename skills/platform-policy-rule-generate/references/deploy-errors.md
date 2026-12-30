# Deploy Error Reference

Create/update run over headless-360 `dispatch`/`/headless/metadata`; delete runs through the Data 360 MCP tool `d360_data_governance_access_policy_delete` (metadata delete is not available on `/headless/metadata` — it returns `403 INSUFFICIENT_ACCESS "DELETE functionality is not yet available for Beta customers"`). The versionless path uses dispatcher API-version injection. There is no CLI fallback on either path. This file documents the server-side error taxonomy; the create/update/read errors below surface directly on the `dispatch` path.

---

## Headless Dispatch Errors

| Error fragment | Likely cause | Fix |
|---|---|---|
| `400 FIELD_INTEGRITY_EXCEPTION "Not available for deploy for this organization"` | Type/op is on the MD-CRUD allowlist, but the org lacks the feature/perm provisioning to deploy this metadata type | Org setup gap — surface it to the operator; do not fall back to CLI on this error alone, since the CLI path hits the same org gate. |
| `400 UNSUPPORTED_OPERATION` | The type/op is genuinely not on the MD-CRUD allowlist | Onboarding gap — surface it to the operator; there is no CLI fallback. |
| `'body' must be a JSON object, got an unexpected type` | A client/transport let a raw unescaped newline reach the JSON body, or a transient tool-arg serialization glitch (NOT the server rejecting multi-line XML — a properly-escaped multi-line `xmlRep` persists fine) | Flatten `xmlRep` to one line as a defensive default; if it still fails, retry once before concluding the shape is unsupported. |
| `404` (on GET) | Type/op is allowlisted; the named member does not exist | Expected for a not-yet-created component, not an error. |
| `403 INSUFFICIENT_ACCESS "DELETE functionality is not yet available for Beta customers"` (on a `/headless/metadata` DELETE) | Metadata delete is not available on the MD-CRUD endpoint for this org tier; nothing is removed (confirmed live) | Do not delete via `/headless/metadata`. Delete the whole policy with `d360_data_governance_access_policy_delete` (removes the Access Policy and its embedded rules by developer name); require explicit confirmation. |
| DC-connectivity error (on the Access Policy delete) | The off-core Data Cloud delete path failed on DC connectivity | Provisioning gap — surface it to the operator; there is no `sf` CLI fallback. Read back with the MD-CRUD policy read (`dispatch_readonly` GET `/headless/metadata`, `type=PolicyRuleDefinitionSet`) before concluding whether removal succeeded. |

See `references/headless-transport.md` for the full request/response contract.

---

## Server-Side Validation Errors

These deploy-time validation errors are raised by the same metadata deploy engine behind `/headless/metadata`, so they surface directly in the `dispatch` response for `PolicyRuleDefinition` / `PolicyRuleDefinitionSet`. They are shape or org-provisioning problems, not transport problems — fix the authored XML or surface the org gap to the operator; there is no CLI to fall back to.

| Error fragment | Likely cause | Fix |
|---|---|---|
| `Not available for deploy for this organization` | Policy-rule metadata deployment is not enabled for the org | Surface the missing org capability to the operator; do not attempt to bypass the server gate. |
| `Cannot find … PolicyRuleDefinition` (older orgs) | Policy-rule metadata is unavailable, or the API version is too low | Confirm the org supports policy-rule metadata and ensure the resolved org API version meets the skill's `minApiVersion`. |
| `INVALIDFORCATEGORY` / `Resource scope … not valid for category …` | Scope × category mismatch (e.g., GOVERNANCE + RECORD scope, or TRANSFORM + ANY scope) | Match a persistence-validated combination in `policy-shapes.md`; do not infer a new category/scope pairing. |
| `Identified record category should use record field …` | Attempted to author an `IDENTIFIED_RECORD` policy with a non-`RECORDFIELD` resource path | Do not author `IDENTIFIED_RECORD` via MDAPI — use a runtime `RuleProvider` instead. |
| `Invalid resource domain - <name>` | `<resourceDomain>` references an entity that doesn't exist in the target org | Pre-deploy the DMO/entity, or remove the rule until the target is available. Namespaced DMOs (e.g. `ssot__Account__dlm`) need the namespace prefix in the XML. |
| Unexpected server error on RLS deploy | RLS rule may reference a `<valueDomain>` DMO field that exists in metadata but is not mapped in the target org's data streams | Verify each `<valueDomain>` field is mapped with a read-only `dispatch_readonly` GET of `/ssot/data-model-objects/<name>`, then re-issue the create. |
| `Metadata API received improper input. … Load of metadata from db failed for metadata of type:PolicyRuleDefinition and file name:<name>` (on **GET read-back**) | UI-saved RLS rules can fail to round-trip back through the MD-CRUD read in some org states | No clean fix. Use the UI as source of truth for that rule, or hand-author from a known-deployable RLS template. |
| `Use the principal … with external record category.` | `EXTERNAL_RECORD` rule used a non-`IS_AUTHENTICATED`/`IS_INTERNAL` `principalPath` | Switch principal path or change category |
| `Unsupported … contextPath` | Used a context path outside `RuleContextPathType.SESSION_DATASPACE` | Not authorable via MDAPI XML — use a runtime `RuleProvider` |
| `DATACLOUD_UNRENDERABLE_ACTION_SET … pairs action Read with effect 'Permit'; the builder produces TupleRead for a Permit rule` | An `ANY`-scope GOVERNANCE `Permit` uses `<action>Read</action>` | Use `TupleRead` for the `ANY`-scope object allow. A `FIELD`-scope GOVERNANCE field allow instead uses `Read`; see `policy-shapes.md`. |
| `DATACLOUD_UNRENDERABLE_ACTION_SET … must declare exactly one action … but found 2` | The rule's persisted action list has two entries; observed behavior after an action change through `/headless/metadata` PUT (a Connect single-rule PUT appends the same way) | No single-rule update replaces the action. Delete the whole policy and recreate it with one intended action, then verify the rule and policy read-back; follow the delete-and-recreate procedure in `references/headless-transport.md`. |
| `INVALID_OR_NULL_FOR_RESTRICTED_PICKLIST: bad value for restricted picklist field: <name or 0vh… id>` (on a data-space condition) | The condition carried `<valueReferenceType>DATASPACE</valueReferenceType>` with a data space name or `/ssot/data-spaces` id | Omit `valueReferenceType` and use the `DataSpaceScope` Id — see `policy-shapes.md` "Data space gate". |
| `UNKNOWN_EXCEPTION` / `An unexpected error occurred … ErrorId …` (on a data-space condition) | `<valueReferenceType>DATASPACE</valueReferenceType>` paired with a `DataSpaceScope` Id | Same fix: drop `valueReferenceType`. |

---

## Validate Before You Persist

There is no dry-run on the MD-CRUD path — a `POST create` persists. Front-load correctness instead: resolve every reference in the target org (Data 360 MCP by default, with read-only Connect REST over `dispatch_readonly` only as the fallback when no Data 360 MCP session is connected — see `references/reference-resolution.md`), match a persistence-validated scope × category combination from `policy-shapes.md`, and GET the component back after the write to confirm it persisted as authored. The same deploy-time server validation (including the `IDENTIFIED_RECORD` constraint) runs inline on the create and returns in the `dispatch` response.
