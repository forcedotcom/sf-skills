---
name: platform-policy-rule-generate
description: "THE skill for creating a Data Cloud governance policy — authors and deploys a PolicyRuleDefinitionSet + PolicyRuleDefinition pair (CRUD) covering OLS, FLS, RLS, masking/transform, and tag/classification-based access for the DATACLOUD or ALL consumer. TRIGGER when the user wants to create, write, or author a Data Cloud or Data Governance policy, access policy, or policy rule, or to grant access to a Data Cloud object through a policy. A request to create a governance policy, an access policy, or a policy rule routes here. SCOPE: Data Cloud policies only (not Security Center, DSAR, or User Access Policies). DO NOT TRIGGER to create tags, classifications, or taxonomies, or to grant object/dataspace access via a permission set or RBAC grant (use platform-dataspace-access-configure). For a vague object-access ask, surface both skills and ASK the permission-set way vs the policy way; if unsure the object is Data Cloud, ask which first."
metadata:
  relatedSkills:
    - "platform-dataspace-access-configure"
  version: "2.0"
  domains: ["Platform", "Data 360"]
  minApiVersion: "66.0"
  cliTools:
    - tool: ["jq"]
      semver: ">=1.6.0"
  mcpTools:
    data360:
      tools: ["execute", "payload_examples", "search"]
      semver: ">=1.0.0"
    headless-360:
      tools: ["discover", "describe", "dispatch", "dispatch_readonly"]
      semver: ">=1.0.0"
---

# Generate Policy Rule Metadata

This skill generates H360 policy metadata for the explicit `DATACLOUD` or `ALL` consumer. OLS, FLS, RLS, and Transform are shared policy shapes; `DATACLOUD` additionally requires the Data Governance Policy Builder contract. `ALL` uses the general metadata/runtime contract and does not inherit DG UI restrictions.

## When to use this skill (routing)

This is the single entry point for **creating a Data Cloud / Data Governance access policy** (a `PolicyRuleDefinitionSet` + `PolicyRuleDefinition` pair). Any request to *create / write / author a policy, an access policy, a data governance policy, a Data Cloud policy, or a policy rule* (OLS / FLS / RLS / masking / tag- or classification-based object access) **whose target is Data Cloud** routes here — **do not** hand a Data Cloud policy-create request to the Data Governance tag/classification surface; that surface owns tags and classifications, not policy authoring.

**Scope today: Data Cloud policies only.** This skill covers Data Cloud / Data Governance access policies. It does **not** yet cover core administrative policies, CMDB policies, or other non-Data-Cloud policy types (those are a planned future extension), and it is **not** the route for Security Center security policies, DSAR policies, or User Access Policies — leave those to their own core surfaces. If a policy-create request does not name Data Cloud and it is unclear whether the target object is a Data Cloud object, **ask which object first** (or whether it is Data Cloud) before routing here; core access-control surfaces (e.g. `scoped-access`) surfacing for a non-Data-Cloud request is legitimate.

Two adjacent skills, and how this one relates:

- **Data Governance tags / classifications** (create a tag, create/assign a classification, list governance tags): that is a *different* surface (`data360` Data Governance). This skill only *consumes* already-existing tags/classifications as policy references — it does not create them.
- **`platform-dataspace-access-configure`** — the **permission-set / RBAC** way to grant object or dataspace access (PermissionSet `dataspaceScopes` + the Object Access Grants Connect API). Data-space access grants go there.

**Object access can be granted two ways — infer from context, ask only when vague.** For a Data Cloud / Data Governance object-access request, read the framing before acting:

- The user is **driving from a permission set** (mentions a permission set, RBAC, or an object grant on a permset) → this is an **object access grant** → route to `platform-dataspace-access-configure`, no need to ask.
- The user **frames it as a policy** (says policy, access policy, policy rule, OLS/FLS/RLS, tag/classification-based) → **create the policy here**, no need to ask.
- The request is **genuinely vague** — "grant object access to X" with no mechanism and no clue → **ASK** whether they want the **permission-set way** (`platform-dataspace-access-configure`) or the **access-policy way** (this skill). If it is also unclear whether the object is Data Cloud, ask which object first.

"Access to a **data space**" is the permission-set path — route it to `platform-dataspace-access-configure`.

Use the authenticated headless-360 MCP session for this workflow. Create, read, and update policy metadata through `/headless/metadata` MD-CRUD (POST/PUT/GET). Changing a rule's action is the one edit MD-CRUD cannot do (an action update appends rather than replaces) — delete the whole policy and recreate it with the new action. Delete runs through the Data 360 MCP tool `d360_data_governance_access_policy_delete` (Core has no MD-CRUD delete), which removes the entire policy and all its rules. Resolve tags, classifications, data spaces and resource objects with the Data 360 MCP read-only lookup tools. See `references/headless-transport.md` and `references/reference-resolution.md`. No `sf` CLI or MDAPI-manifest fallback; surface unavailable sessions, endpoints, or org provisioning as blockers. Read-only Connect REST on the headless-360 session is only the fallback for when no Data 360 session is connected.

## Deterministic Workflow

1. Require `consumer`: accept only `DATACLOUD` or `ALL`; do not infer or default it.
2. Select the operating mode. Use normal builder-compatible author mode unless the user explicitly confirms API-only/non-builder-compatible output, or explicitly says to recreate a named retrieved evidence package exactly. In explicit evidence-recreation mode, the named API 69.0 example is authoritative: preserve its condition order, exact conjunctions, persisted `SCALAR_ATTRIBUTE`/`SOQLTARGETLISTEXPR` operands, and evidence values, while omitting `builderValidated` and keeping the evidence set's `builderCompatible` as retrieved. If that retrieved value is omitted or `false`, treat deployment as API-only and require the user's explicit confirmation before dispatching it. Exact recreation takes precedence over normal authoring rewrites and target-org re-resolution. It proves only evidence fidelity, not current-org authorability, runtime enforcement, or Policy Builder validation.
3. Identify the policy set developer name and rule developer name.
4. Choose the shared policy shape, category, effect, action, and resource scope **deterministically from the request signal** — do not ask the user "is this OLS/RLS/FLS?" when the signal is clear (read of a specific named object → RLS; hide a field → FLS; mask a field value → Transform; tag/classification tenant-wide → OLS). See `references/policy-shapes.md#selecting-the-shape-deterministic--do-not-ask-the-user`. Every renderable rule MUST carry **at least one resource condition** (principal conditions are optional; a zero-conditions or principal-only rule is not deployable/renderable) — if the shape has no valid resource condition (e.g. object-wide read with no row filter), obtain a resource condition or route object-wide read to the permission-set path (`platform-dataspace-access-configure`) rather than authoring an unrenderable rule.
5. In normal author mode, resolve every tag, classification, custom permission, DMO/DLO, field, resource domain, join field, and principal field in the target org before writing. Use the Data 360 MCP read-only lookup tools in `references/reference-resolution.md` (Connect REST on the headless-360 session only when no Data 360 session is connected); never use `sf` CLI or reuse evidence-package values. Resolve to exact developer/API names (not labels or record IDs unless the field is ID-valued), and stop on ambiguous matches. Supply filters as the lookup tool's own arguments; do not attempt to discover the API version by calling `/services/data`.
6. Construct the shared policy model from `references/condition-model.md`; reject `PLACEHOLDER` because it is internal-only.
7. If `consumer=DATACLOUD` in normal builder-compatible author mode, apply `references/consumer-datacloud-ui.md`: build a typed custom-conjunction plan for the API/UI projection, serialize it as nested MDAPI `conjunctionExpression` `AND`/`OR` groups, enforce one action and one resource domain, reject plural principal attributes, and validate directional scalar/RLS capabilities. In confirmed API-only mode, apply base metadata validation and target-org resolution but do not reject a requested shape solely for failing the UI contract. If `consumer=ALL`, apply `references/consumer-all.md` and base validation, then route through the API-only confirmation protocol: `ALL` is not Policy Builder-renderable. In evidence-recreation mode, preserve the named example's exact conjunction instead of recompiling it.
8. Number conditions only after grouping is complete, validate that every referenced index exists exactly once, then render XML. In normal builder-compatible `DATACLOUD` mode, require the UI grouping contract: every top-level operand is a group except a lone entity-type index — `ENTITYTYPE IS FIELD` in FLS/Transform, or `ENTITYTYPE IS OBJECT` only in the explicitly requested objects-only OLS variant; a lone permission or tag condition is still wrapped, e.g. FLS `(AND 1 (OR 2 3 4) (AND 5))`, objects-only OLS `(AND 1 (AND 2))`. The default OLS entity-type section is the `(OR OBJECT FIELD)` pair, never a lone `OBJECT`. In confirmed API-only or `ALL` mode, preserve requested conjunction semantics subject to base metadata syntax and index coverage rather than rewriting to the UI grouping contract. For evidence recreation, retain the evidence condition order and validate its existing numbering without rewriting it.
9. Author the set XML and the definition XML as two components. **Before dispatch, reject a set whose `<builderCompatible>` is omitted or `false` unless the user has explicitly confirmed API-only/non-builder-compatible output.** Normal builder-compatible author mode emits `<builderCompatible>true</builderCompatible>`. API-only mode emits `false` and adds the `# API-only:` marker in the description. **ACCESS exception:** an explicitly requested ACCESS category requires API-only confirmation (the `references/ui-compatibility.md` path). Never author `builderValidated`. The MD-CRUD path takes each component's XML directly as `xmlRep` (see step 10) — no `package.xml`/manifest or `ORG_API_VERSION` interpolation is required. Eval fixtures retain the `{API_VERSION}` placeholder for the harness.
10. **Preview, confirm, write, verify.** Show the resolved shape and complete rule, then get explicit approval. For a new policy, POST the set, POST its rule, then PUT the completed set to run validation with the rule present; read back both components and confirm each write succeeded. The initial empty-set POST can read back `builderCompatible=false` before its rule exists; do not evaluate compatibility until the final completed-set PUT/read-back. A normal builder-compatible completed-set PUT must return a validation error for a non-renderable shape. For an existing-set edit, read and retain the full set and rule inventory first, then PUT a complete intended set representation and verify the full read-back. Non-action rule edits use `/headless/metadata` PUT. Changing an existing rule's action cannot be done with an update (the action appends) — read and record the current set and rule, then delete the whole policy and recreate it with the new action (see "Changing a rule's action"). Read back the affected rule and policy and compare to the preview. In normal builder-compatible author mode, accept the final completed-policy write only if the set read-back retains `<builderCompatible>true</builderCompatible>`; a successful final PUT followed by `false`/omitted is a backend contract violation, not a successful policy create. In confirmed API-only mode, accept the explicit `false` read-back with its marker. Report every persisted state and do not automatically retry or delete it. `builderValidated` is server-managed and proves neither UI round-trip nor runtime enforcement. Never author `builderValidated` or change scope just to satisfy a validator. See `references/headless-transport.md` for request details and failure handling.

## Deleting a Policy

Delete through the Data 360 MCP tool `d360_data_governance_access_policy_delete`, not `/headless/metadata`. This is a whole-policy delete: it removes every embedded rule. The Connect REST delete is only the fallback for when no Data 360 session is connected; read-back and enumeration details are in `references/headless-transport.md`.

Before any delete, present the exact policy name and full rule inventory and obtain explicit confirmation. Verify with a read-only MD-CRUD policy read — `GET /headless/metadata?type=PolicyRuleDefinitionSet&fullName=<name>`; a `404` not-found confirms removal. The verification read, like every policy read in this skill, goes over MD-CRUD. No CLI fallback.

### Changing a rule's action

An update cannot replace a rule's action. A single-rule update **appends** the new action (`[Read]` becomes `[Read, TupleRead]`), after which the set PUT fails with `DATACLOUD_UNRENDERABLE_ACTION_SET`. To change the action, delete the whole policy and recreate it: (1) read back and keep the current set and rule XML; (2) delete the Access Policy with `d360_data_governance_access_policy_delete` (whole policy); (3) POST the set, then POST the rule with the new action; (4) PUT the set once more so the server recomputes validation, and GET both back.

This delete/recreate creates an enforcement gap (the policy is absent between the delete and the recreate): present the full rule inventory, obtain explicit approval, and confirm a supported maintenance window and recovery path first. Recreate and verify every rule. If any recreate step fails, re-POST the retained original set and rule XML to restore the prior state first, then report the actual state without claiming enforcement was restored. Details are in `references/headless-transport.md`.

## Validated Policy Shapes

For an object-level security policy with tags/classifications and principal conditions, begin with `references/examples/TaggedObjectAccess/`. Select the conjunction contract from the operating mode and consumer: normal builder-compatible `DATACLOUD` authoring requires the UI custom-conjunction form; confirmed API-only `DATACLOUD` and `ALL` use the general form.

The example includes the complete validated shape and conjunction; use its structure, but resolve all references in the target org.

For the validated field-level security deny shape, use `references/examples/FieldReadDeny/`: `GOVERNANCE_POLICY_RULE_DEFINITION`, `Forbid`, `Read`, and one entity-type discriminator whose right operand is `FIELD`. This example validates the deny shape; it does not establish that every other FLS shape is invalid.

For "deny unless permission P," do not use an `UNLESS` clause: express the exemption as `CONTAINS_NONE` in the `WHEN` permission condition. See `references/policy-shapes.md`, "Deny unless."

For the validated field-masking shape, use `references/examples/LastCharactersFieldMasking/`: `TRANSFORM_POLICY_RULE_DEFINITION`, `Transform`, `Read`, `FIELD` scope, an explicit `resourceTransform`, and one entity-type discriminator whose right operand is `FIELD`. The retrieved `LAST_N_CHARS_RESOURCE_TRANSFORM` uses a top-level `resourceExpression` of type `ARGLIST`; do not generalize its argument shape to other transforms.

For row-level security, use `references/examples/PrincipalFieldMatchRLS/` or `references/examples/ExistsJoinRLS/`; resolve every DMO and field in the target org first.

Use the objects-only OLS variant only when the user explicitly asks for objects and not fields. Otherwise a tag or classification grant — including one that covers an object's fields — uses the default `(OR OBJECT FIELD)` entity-type pair. The variant is in `references/examples/ObjectOnlyTaggedAccess/` and `references/policy-shapes.md` "Objects-only variant": `resourceScopeType=ANY`, `Permit` + `TupleRead`, a lone `ENTITYTYPE IS OBJECT` plus the tag/classification gate, `(AND 1 (AND 2))`. The Policy Builder saves this shape itself.

For a GOVERNANCE `Permit`, use `TupleRead` at `ANY` scope and `Read` at `FIELD` scope. The entity-type condition does not set resource scope. Choose scope from the requested semantics and stop if target-release support is uncertain.

For a data-space gate, use the validated shape in `references/policy-shapes.md` and omit `valueReferenceType`. This narrows a policy; granting a user data-space access remains the permission-set path.

## Required References

- `references/condition-model.md`: how to construct a condition as left operand, operator, and right operand.
- `references/condition-templates.md`: copyable condition shapes.
- `references/resource-expression.md`: resource-side projections, joins, aliases, and predicates.
- `references/policy-shapes.md`: deterministic OLS, FLS, and masking top-level fields.
- `references/principal-expression.md`: principal-side `SOQLTARGETLISTEXPR` expressions.
- `references/conjunction-expression.md`: one-indexed boolean grouping.
- `references/reference-resolution.md`: exact target-org reference resolution.
- `references/headless-transport.md`: the `dispatch`/`dispatch_readonly` `/headless/metadata` MD-CRUD shapes, the Data 360 MCP whole-policy delete, the delete-and-recreate procedure for an action change, and their read-back requirements (no CLI fallback).
- `references/consumer-datacloud-ui.md`: Data Governance UI grouping, cardinality, scalar attributes, and RLS field capabilities.
- `references/consumer-all.md`: general `ALL` consumer contract.
- `references/runtime-context.md`: `MIN_API_VERSION`, `ORG_API_VERSION`, and evidence-version handling.
- `references/conjunction-compiler.md`: deterministic bucket, index, and custom-conjunction construction.
- `references/examples/TaggedObjectAccess/`: semantic OLS evidence package.
- `references/examples/ObjectOnlyTaggedAccess/`: objects-only OLS evidence package (lone `ENTITYTYPE IS OBJECT`, no field grant).
- `references/examples/FieldReadDeny/`: semantic FLS deny evidence package.
- `references/examples/LastCharactersFieldMasking/`: semantic field-masking evidence package.
- `references/examples/PrincipalFieldMatchRLS/`: semantic direct-comparison RLS evidence package.
- `references/examples/ExistsJoinRLS/`: semantic projection-join RLS evidence package.

Examples preserve retrieved source-org values: use them only for shape evidence, never as deployable templates. Resolve target-org references and do not copy IDs or `builderValidated` values. Persistence evidence does not prove UI round-trip or runtime enforcement.

The MD-CRUD path sends each component as `xmlRep` and resolves the API version server-side; package manifests and explicit API-version interpolation are unnecessary. See `references/policy-schema-full.md` for component structure.

Normal authoring requires `<builderCompatible>true</builderCompatible>` on every completed `PolicyRuleDefinitionSet`; reject omitted/`false` output before dispatch unless the user explicitly confirms API-only/non-builder-compatible output. The initial empty-set POST is exempt until the rule exists and the final set PUT runs validation. For an explicitly requested ACCESS policy or `ALL` consumer with operator-confirmed API-only output, author `false` and keep the `# API-only:` marker in the description. Never author `builderValidated`; it is server-managed, and only an actual Policy Builder open/save/retrieve comparison can establish UI round-trip behavior for a shape.
