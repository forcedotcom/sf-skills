# Discover policy choices and related records

Before creating or updating an Archive, Import or Purge policy, discover the choices supported by the authenticated org. Use the customer's requested business outcome and these responses to fill the complete writable body in `connect-api-operations.md`. Reuse the same org for discovery, policy reads, writes and verification.

This reference follows the beta policy workflow: Archive relationship mode and selections are fixed after creation, and manual relationship selection uses root children. Response fields describe the underlying API but do not expand this beta scope. Review [Policy API limits](connect-api-operations.md#policy-api-limits) before calls and [Active boosted policies](connect-api-operations.md#active-boosted-policies) before enabling boost.

These configuration-discovery requirements apply to creation and updates. Existing-policy estimates and explicitly requested run-now use the [action workflow](connect-api-operations.md#policy-estimates-and-run-now), without requiring configuration options/relationships discovery. Activation remains [UI-only](connect-api-operations.md#policy-activation).

Discovery is read-only. With Codey, call `dispatch_readonly` with `method: "GET"` and the paths below. Put query inputs in `query_params`, not after `?` in the path. Send policy mutations through `dispatch`. A successful discovery response does not authorize activation, execution, erasure or a change the customer did not request.

**Required discovery, beta support and confirmed business choices must permit a configuration change before constructing its create/update body.** If a required options or relationships read fails, the requested change is unsupported, or a required business choice is unresolved, keep that change blocked and provide diagnostics and read-only planning only. Do not suggest a root-only Import or another policy scope as a workaround. Do not construct or offer its policy POST/PUT body, including a standalone body labeled conditional, illustrative or non-executable. Successful discovery does not remove a beta restriction.

## Policy options

`GET /services/data/v68.0/platform/data-resilience/archive/policies/options`

| Query input | Meaning |
|---|---|
| `policyType` | Required: `archive`, `import` or `purge` |
| `rootEntityName` | Optional eligible root object API name; supply it to obtain root-dependent choices |
| `fieldName` | Optional offered direct root field API name for Archive, or offered filter-field API value for Purge, including virtual `archive_date` only when offered; requires `rootEntityName` |

Start without a root when the target is unresolved. If the customer supplied the root, validate it with a root-scoped request. Resolve the root before dependent fields, and reload dependent options if the intended root changes during creation. An existing policy's root cannot be changed by PUT.

Example tool arguments for listing eligible Archive roots:

```json
{
  "method": "GET",
  "path": "/services/data/v68.0/platform/data-resilience/archive/policies/options",
  "query_params": {"policyType": "archive"}
}
```

For a root-specific request, add `rootEntityName` with an offered API value. For Archive field-dependent choices, add an offered direct root `fieldName`. For Purge, use a value returned in `filterConditions.rows.resourceValue`, including virtual `archive_date` only if discovery offers it; do not reject an offered virtual field solely because it is absent from ordinary object describe, or invent it when discovery omits it. Import does not offer query/filter fields, so do not send `fieldName` for Import.

The direct JSON response has:

- `policyType` and `rootEntityName`, with a null root on an unscoped request.
- `groups`: an array of option groups. Each group has `fieldName`, `valueType`, `options` and optional inclusive `minimum`/`maximum` bounds.
- Each `options` entry has the canonical `value`, display `label`, optional field `type`, and optional `valueMinimum`/`valueMaximum` numeric-content bounds.
- `isContentDocumentObjectAvailable` and `isArchiveRelatedFilesAvailable`: whether those choices are available for the root in this org.

Use an option's `value` in requests; a localized `label` is only for display. Keep a returned null as JSON null, not `"null"`. Match a group by `fieldName` rather than its array position. Do not copy group metadata into the policy body.

| Returned group | How to use it |
|---|---|
| `rootEntityName` | Eligible roots filtered for the caller; global object describe alone does not establish policy eligibility |
| `archivePolicyRelObjSelection` | Supported modes for Archive/Import; retain the selected type's values rather than copying modes across types |
| `retentionYears`, `retentionMonths`, `dataProtectionThreshold` | Integer bounds; an empty `options` array is normal for a numeric range |
| `runFrequency`, `queryLimit`, `schedule.time_to_schedule`, `schedule.day_of_week`, `schedule.day_of_month` | Canonical dropdown values, including UTC hours and the last-day token where returned |
| `previewFields` | `csv-string`: join chosen direct field API names with commas; honor selection-count bounds and never send a JSON array |
| `retentionSource`, `contentDocumentObject` | Root-dependent choices; offer a new ContentDocument owner filter only when available |
| Archive `query` | Available fields for constructing the existing SOQL query string, not a replacement query payload |
| Archive `queryFieldValues` | Values for the selected direct root field |
| Archive `queryReferenceFields` | Offered dotted SOQL paths through a readable reference; these are not `fieldName` selectors or `previewFields` |
| Purge `filterConditions.rows.resourceValue` | Available filter field API values and types |
| Purge `filterConditions.rows.value`, `filterConditions.rows.operatorValue`, `filterConditions.rows.dateRange` | Field-dependent filter values, operators and relative-date units |

Use the types and bounds returned for this org. A numeric Purge relative-date value is still a decimal **JSON string** in `filterConditions.rows.value`; honor the selected unit's `valueMinimum`/`valueMaximum` as well as the complete filter contract. A business-supplied free-text value is different from a metadata/dropdown value: do not invent a picklist member, field, operator or path when none was returned.

Bounds are not defaults: a minimum of zero does not mean the org default is zero. For `dataProtectionThreshold`, explicit null requests the org default; `0` is an explicitly chosen threshold. Preserve an existing value on update and do not label a chosen numeric value as the org default.

Availability flags concern the named file choices. They do not permit changing the beta Archive relationship configuration. A false flag or missing current choice does not authorize clearing an existing value during an unrelated update. Preserve the saved setting, and report a validation conflict instead of silently substituting another setting.

## Relationship discovery

`GET /services/data/v68.0/platform/data-resilience/archive/policies/relationships`

| Query input | Meaning |
|---|---|
| `policyType` | Required: `archive` or `import`; Purge has no related-record selection |
| `rootEntityName` | Required eligible root object API name |
| `relationshipPath` | Underlying API input: a JSON **string** serialized from a returned row's structured path array. Omit it for this beta workflow's root-child discovery |

The direct response contains `policyType`, `rootEntityName`, `parentObject`, `depth`, `maximumDepth` and `relationships`. Depth, expansion and relationship-selection fields come only from a successful `/relationships` response, never `/options`. Root `depth` is zero. A `maximumDepth` of **1** permits direct children; do not confuse it with the root's `depth: 0` or describe direct-only discovery as a maximum depth of zero. Rows are filtered for caller-accessible child objects and relationship fields; an absent relationship is not permission to add it from a label or a remembered schema.

For Import, never send a non-empty `relationshipPath`, including as a diagnostic capability probe; report deeper requested manual branches as unsupported.

Each row includes:

| Field | Meaning |
|---|---|
| `parentObject`, `childName`, `fieldName` | The exact API-name triple identifying an edge |
| `childLabel`, `fieldLabel` | Display text, never substitutes for the API names |
| `isCascadeDelete`, `isRestrictedDelete` | Relationship behavior reported by Salesforce metadata |
| `isSelectedAutomatically` | Included automatically; never submit it as an explicit selection |
| `isSelectable` | Whether this edge may be placed explicitly in `relatedObjects.relationships` |
| `canExpand` | Whether the underlying API can expand the path within its depth and cycle limits; it does not authorize deep manual selection in this beta workflow |
| `relationshipPath` | A structured array identifying the verified path from the root to this child |

### Use the beta relationship choices

For an otherwise supported manual request with a separate deeper-branch question, answer briefly:

> That deeper manual selection is unavailable in this beta. I’ll keep the approved direct-child selection.

Keep manual selection distinct from actual archive inclusion; claim descendant inclusion or exclusion only when supported by evidence.

End that explanation without listing other modes or asking to switch, and continue only the approved supported selection. If the unsupported branch is required by the policy itself, this pattern does not apply: stop the policy change under the rule above.

1. Fetch root children with `policyType` and `rootEntityName`, omitting `relationshipPath`.
2. Resolve the customer's requested direct children from those rows. Ask only about unresolved business choices, such as which eligible children to include.
3. Select only eligible manual rows and leave automatic relationships implicit. Keep each exact parent/child/field triple; matching child names alone do not establish the same relationship.
4. Do not send a non-empty `relationshipPath` to offer or diagnose deep manual selection in this beta workflow. Report a requested deeper manual branch as unsupported rather than expanding it or substituting `all`.
5. Preserve the saved Archive mode and complete selection on updates, even if the current discovery response differs. Discovery is not permission to rewrite an existing policy.

For example, root-child discovery for an Archive policy can use:

```json
{
  "method": "GET",
  "path": "/services/data/v68.0/platform/data-resilience/archive/policies/relationships",
  "query_params": {
    "policyType": "archive",
    "rootEntityName": "Account"
  }
}
```

The response's `relationshipPath` is an array, while the underlying query input is its JSON serialization. Keep the returned path as response information; this beta workflow does not submit it for deeper manual traversal. Do not turn it into a dotted string, a child label or a manually assembled path.

`maximumDepth` describes the responding API's path limit. A larger value or `canExpand: true` does not change beta Archive relationship immutability or establish support for deep manual selection. Import's manual selections remain direct children. Do not infer additional product availability from a newer release or response field.

### Build explicit manual selections

The policy body's `relatedObjects` is a JSON **string containing an object**, not the discovery array:

```json
{
  "relatedObjects": "{\"relationships\":[{\"parentObject\":\"Account\",\"childName\":\"Contact\",\"fieldName\":\"AccountId\"}]}"
}
```

This is a fragment to merge into the complete policy body, and is valid only if that exact root-child edge was returned as selectable for the chosen root and type. Copy just `parentObject`, `childName` and `fieldName` into each explicit edge. Do not copy labels, response flags or `relationshipPath` into it. Set Archive selections at creation; preserve them unchanged on updates.

- Include only requested edges with `isSelectable: true` and `isSelectedAutomatically: false`.
- Automatic master-detail/restricted relationships remain included by the service; do not attempt to deselect them, submit them explicitly, or describe an empty manual list as excluding all automatic children.
- A manual selection in this beta workflow has the selected root as `parentObject`. Do not synthesize ancestor chains to add a deeper descendant. Keep existing selections unchanged during an unrelated update, including saved paths not offered for new manual selection.
- Preserve existing valid selections on an unrelated update. Do not replace a saved list with the latest discovery response or rebuild it from only the branch just explored.
- Use the mode offered for the selected policy type. Archive root-only manual creation uses `multi_level` with an empty explicit relationships array; Import no-children uses null mode with an empty array. Automatic inclusions still apply. An `all` choice is a separate business choice with its policy type's UI semantics; it is not a fallback for an unsupported manual branch.

When a requested manual branch is unsupported, report that limit and keep the plan within the requested mode. Do not offer an All-mode alternative, provide its procedure, or claim it would include a particular unobserved descendant. Manual root discovery does not establish All-mode coverage; consider All only when the user explicitly requests it.

### Encode an explicitly requested all mode

If policy options offers `all` and the customer wants All related records, use the public API representation:

```json
{
  "archivePolicyRelObjSelection": "all",
  "relatedObjects": "{\"relationships\":[]}"
}
```

Both Archive and Import accept this empty explicit-selection wrapper with mode `"all"`. The UI/service stores a root `all`/`all` marker internally; public API readback deliberately returns `"all"` with `"{\"relationships\":[]}"`. Preserve the mode on a GET → PUT round trip: an empty explicit list with mode `"all"` is not None or a manual root-only selection. Do not enumerate discovered rows or insert manual edges into All. Do not use All to work around an unavailable requested branch or an unsupported relationship edit.

For Import, All follows the eligible imported-data hierarchy recursively, as the UI does; the direct-child limit applies to manual selection/discovery, not All. This does not guarantee a particular descendant is present or eligible, or establish a fixed numeric depth. Keep All as the explicitly requested business choice rather than substituting it for an unavailable manual branch. Verify configuration without running an import as a test.

## Updates and verification

Read the latest policy with `htmlEncode=false` so existing serialized JSON can round-trip correctly. Resolve its exact ID, retain its root, and preserve every unrequested writable value, including nulls, schedule, query/filter, retention, file options and active state.

Inactive-by-default applies to creation, not every edit. An existing active Archive/Purge policy can be updated while preserving `isActive: true`; do not first deactivate it or invent a reactivation step. Set `isActive: false` only when deactivation is explicitly requested. An inactive-to-active change is rejected by the API and requires the [Salesforce UI workflow](connect-api-operations.md#policy-activation).

- **Archive:** relationship mode and `relatedObjects` are fixed after creation in beta. Preserve both on every update. Report a requested relationship change as unsupported; do not reset the saved configuration or infer permission from discovery depth/expansion fields. UI activation and the supported run-now/estimate actions do not establish support for relationship reconfiguration. Do not propose a replacement policy or activation/deactivation cutover for a blocked edit unless the user separately requests that workflow.
- **Import:** requested changes among None (`null`), manual (`single_level`) and All (`all`) are supported, including changes to selected direct children. For a requested switch to None or All, send the selected mode with the empty relationships wrapper; for manual selection, send the complete requested direct-child list. Preserve valid saved selections on unrelated edits; do not copy Archive's `multi_level` mode or a deeper manual path into Import, and do not use All as a workaround. Empty manual selections read back as None, matching the UI's inference from the saved list.
- **Purge:** update structured `filterConditions` using field-dependent options, preserving unrequested filter/UI state. Do not add relationship fields.

Create Archive/Purge policies with `isActive: false`, even when discovery succeeds; Import has no active flag. Activation is performed in the UI. Estimates and explicitly requested run-now use the documented [action APIs](connect-api-operations.md#policy-estimates-and-run-now); creation or editing alone never authorizes them. Follow the [quota guidance](connect-api-operations.md#policy-api-limits) and [boost-capacity checks](connect-api-operations.md#active-boosted-policies) where applicable.

After a successful POST/PUT, GET the policy and compare the requested values and the settings meant to remain unchanged. When UI verification is available, reopen the policy in the same org and inspect the selected relationship paths and automatic rows. API readback alone does not establish that a UI reopen was tested. Do not run an archive/import/purge job to verify configuration.

If discovery returns a permission/gate error, validation error, unavailable route, timeout or incomplete result, show the actual outcome and stop the affected mutation. Do not switch identities, orgs, API versions, UI controllers or hard-coded metadata as a workaround. Report an unavailable requested relationship or option clearly. Reconcile policy state before retrying a timed-out mutation; an error after discovery must not cause a destructive reset.

Report the observed HTTP status and server body separately from any explanation. Both discovery endpoints share the documented org/API availability and policy-type permission requirements. Successful options followed by failed relationships does not establish separate gates, broader relationship permissions or a different authorization design. A generic 403 does not distinguish a caller permission, an API or organization gate, or another authorization restriction. A 404 does not prove that a feature is disabled or a deployment is absent. A 200 for another policy type does not establish a looser permission model. When the response does not name the cause, state that it is unknown without ranking guesses. Check the literal path and API version and obtain a verified build or deployment record as further evidence. A failed read supplies no policy choices, relationship depth or capability values; do not invent them.

Keep blocker reports brief: use a concise outcome, unknowns and next-check table rather than repeating the analysis and blocked status in separate sections. Verify the cause before recommending a permission grant, feature change or other corrective action; a requirement to check is not evidence that changing it will resolve the failure.

In validation reports, distinguish observed requests/results from proposed calls or example responses. Record method, path, safe query inputs, request body, HTTP status and server body without authentication material. State separately whether read-only discovery, inactive creation, readback and UI reopen were actually completed.
