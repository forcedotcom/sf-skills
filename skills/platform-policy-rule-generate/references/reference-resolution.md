# Reference Resolution

Resolve exact values in the target org before generating XML. User requests may identify a reference by developer name, fully qualified name, display label, or a natural-language description. Treat those forms as lookup inputs, not as deployable values. Required references include:

- Standard tag developer names
- Standard classification names
- Custom permission developer names
- DMO / DLO / calculated-insight-object (CIO) API names
- DMO / DLO / CIO field (and measure/dimension) API names
- Principal fields selected by `principalExpression`
- ID-valued principal comparisons, including profiles
- Schemas and fields used by resource projections

Use a read-only metadata or Data 360 lookup to map every requested label or description to one exact target-org reference. This applies equally to standard and custom tags, standard and custom classifications, custom permissions, DMO/DLOs, fields, resource domains, join fields, and principal fields. If the lookup returns multiple matches, stop and ask for clarification; do not choose heuristically. If no match exists, stop and report the unresolved reference. Never shorten a dotted tag/classification name, infer a developer name from a label, reuse an ID from an evidence package, or guess a DMO/DLO field. Preserve resolved spelling exactly in `<valueReference>`, `<valueDomain>`, `<select>`, and projection elements.

## Connect REST lookups over headless-360 `dispatch_readonly` (fallback when no Data 360 session is connected)

Use these read-only Connect REST calls on the headless-360 session only when no Data 360 MCP session is connected. They are the fallback, not the default. The default is the Data 360 MCP lookup table below. Use `dispatch_readonly` GET with the versionless `/services/data/` path shown below; the authenticated dispatcher injects the org's API version. Pass query parameters separately as `queryParams` (including `searchString` and SOQL `q`), never as part of the URL. Do not request `/services/data` by itself to discover the version; that path is not MCP-reachable.

| Reference type | Request | Notes |
|---|---|---|
| Standard tag | `/services/data/ssot/data-governance/tags` with `queryParams: {"searchString":"<text>"}` | Each record carries `fullyQualifiedName`, `name` and `taxonomy`; build `<valueReference>` per the construction rule below. A tag record also lists the classifications attached to it. |
| Standard classification | `/services/data/ssot/data-governance/classifications` with `queryParams: {"searchString":"<text>"}` | Same record pattern as tags. |
| Which fields/objects carry a tag or classification | `/services/data/ssot/data-governance/tag-assignments`, `/services/data/ssot/data-governance/classification-assignments`, `/services/data/ssot/data-governance/classifications/<fullyQualifiedName>/assignments` | Use to show the operator what a tag/classification gate will actually match before deploying. Classifications attach to tags, not directly to fields: a field inherits a classification through its tag. |
| DMO and fields (custom, derived and standard `__dlm`) | `/services/data/ssot/data-model-objects` (paged, 50 per page) / `/ssot/data-model-objects/<name>` | The single-object GET returns every field's API name, type and `dataSpaceName`. Namespaced standard DMOs keep their prefix (`ssot__Account__dlm`). |
| Raw ingested DLO and fields (`__dll`) | `/services/data/ssot/data-lake-objects` / `/ssot/data-lake-objects/<name>` | Use when a rule targets the pre-mapping `__dll` object. |
| Calculated Insight Object (CIO) and its measures/dimensions | `/services/data/ssot/calculated-insights` / `/ssot/calculated-insights/<apiName>` | Resolve the CIO name and its measure/dimension field API names. |
| Data space (for listing / labels) | `/services/data/ssot/data-spaces` | Returns the data space `name` and an `0vh…` id. **Neither is the value a data-space condition persists** — see the next row. |
| Data space reference value for a data-space condition | Tooling: `/services/data/tooling/query` with `queryParams: {"q":"SELECT Id, DeveloperName, MasterLabel FROM DataSpaceScope"}` | The data-space conditions persist the `DataSpaceScope` record **`Id`** (`9gT…` prefix), matched by `DeveloperName`. The standard `/query` endpoint rejects `DataSpaceScope` (`INVALID_TYPE`); use the Tooling endpoint. See `policy-shapes.md` "Data space gate". |
| Custom permission | `/services/data/query` with `queryParams.q` set to `SELECT DeveloperName FROM CustomPermission WHERE …` | |
| ID-valued principal comparisons (e.g. `ProfileId`) | `/services/data/query` against the owning standard object (e.g. `Profile`) | |

Never use the `sf` CLI for any of these.

## Data 360 MCP lookup operations (default path)

Resolve tags, classifications, dataspaces and resource objects through these read-only Data 360 MCP lookups. Use the Connect REST table above only when no Data 360 session is connected. These lookups do not authorize policy mutation. The skill separately permits the Data 360 MCP delete tool only for the confirmed whole-policy deletion workflow in `headless-transport.md`. The MCP client exposes three facade tools: `search(query)` to discover the operation, `payload_examples(toolName)` to see that operation's expected input shape, and `execute(toolName, paramsJson)` to invoke it. Resolve the concrete tool name for each operation below through `search`/`payload_examples` before calling `execute`, since the exact binding (a single generic `execute` versus a per-operation tool name) varies by client.

| Reference type | Lookup operation | Notes |
|---|---|---|
| Standard tag | `d360_data_governance_tag_list` | Filter by `searchString`/`taxonomyName`/`parentTagFullyQualifiedName` (no `limit`/`offset` beyond the schema's own paging fields — see call notes below). The record's `id` is the D360 policy-JSON reference value, not the MDAPI one — see the `<valueReference>` construction rule below. |
| Standard classification | `d360_data_governance_classification_list` | Same pattern as tags, via `parentClassificationFullyQualifiedName`. |
| **Custom / mapped / derived DMO and fields** (most `resourceDomains` targets, `__dlm` suffix) | `d360_dmo_list` / `d360_dmo_get` | **PRIMARY resource path — family `DataModelObject`** (distinct from the standard-only `DataModelObjectCatalog` below). `d360_dmo_list` lists customer-created **and derived** DMOs (custom, SQL/transform, segment-membership, calculated-insight); pass `includeFields:"true"` to return each DMO's field definitions, and optionally filter with `dataSpaceName` / `dataObjectCategory` / `isEnabled` (`limit` defaults to 50). `d360_dmo_get` takes `dataModelObjectName` and returns one DMO **with all field definitions**. Note: `isEnabled=false` does NOT mean the DMO is unusable — it can still back a policy/mapping. Confirmed live: a custom `__dlm` DMO that is absent from the sObject-describe surface resolves cleanly here. This is the correct Data 360 MCP path for the `__dlm` targets that most `resourceDomains`/`valueDomain` entries reference. |
| Standard (out-of-box / canonical) DMO and fields | `d360_data_model_objects_list` / `d360_data_model_object_get` | Family `DataModelObjectCatalog` — Salesforce-provided **standard/canonical** models only, NOT org-specific custom/derived DMOs (use `d360_dmo_list`/`d360_dmo_get` above for those). Depends on the org having the Schema Interface Connect API enabled; if it errors (`Schema Interface API is not enabled for this organization`), that is an org capability gap, not a lookup-input mistake. |
| Raw ingested DLO and fields (`__dll`) | `d360_dlo_list` / `d360_dlo_get` | Family `DataLakeObject`. `d360_dlo_list` enumerates the raw ingested source objects; `d360_dlo_get` takes `recordIdOrDeveloperName` and returns one DLO with all field API names. Use when a rule targets the **pre-mapping** `__dll` object rather than the mapped `__dlm` DMO. |
| Calculated Insight Object (CIO) and its measures/dimensions | `d360_ci_list` / `d360_ci_get` | Family `CalculatedInsight`. `d360_ci_list` enumerates calculated insights (optional `definitionType` filter: CalculatedMetric / StreamingMetric / ExternalMetric / GraphMetric / HistoryMetric); `d360_ci_get` takes `apiName` and returns the full definition including dimensions, measures, and SQL. Use to resolve a CIO name and its measure/dimension field API names before authoring a rule that targets it. |
| Dataspace | `d360_dataspace_list` / `d360_dataspace_get` | For labels only; the value a data-space condition persists is the `DataSpaceScope` Id from the Tooling query in the Connect REST table above. |

Custom permissions and ID-valued principal comparisons have no Data 360 MCP lookup; resolve them with the SOQL rows in the Connect REST table. Do not fall back to a `/sobjects/<name>/describe` for `__dlm` DMOs: some custom DMOs are absent from the sObjects surface, while `/ssot/data-model-objects/<name>` resolves them.

The D360 policy-JSON authoring path (a separate, MCP-mutating skill) persists a tag/classification lookup's `id` as its `reference` value. This skill's MDAPI XML persists the resolved **developer/API name**, not the `id` — take the `id` only when the target field is itself ID-typed (`ProfileId` and similar), and otherwise construct the MDAPI `<valueReference>` from the lookup record as follows.

### Constructing `<valueReference>` for STANDARD_TAG / STANDARD_CLASSIFICATION

The lookup record's `fullyQualifiedName` is a Connect API path (`<taxonomy>.<tag/classification path>`) and is **not** a direct copy for the MDAPI value — it is missing the MDAPI root namespace, and (for a tag/classification with no parent) missing a category segment that MDAPI still requires. Build the value as:

1. Root literal: `DataGovernanceTags` for a tag, `DataGovernanceClassifications` for a classification. `<valueReferenceType>` is `STANDARD_TAG` or `STANDARD_CLASSIFICATION` respectively.
2. If the record has a `parentTag` (tags) or `parentClassification` (classifications) — i.e. it is nested under a category — its `fullyQualifiedName` is already `<taxonomy>.<category>.<leaf>`; the value is `<Root>.<fullyQualifiedName>`.
3. If the record has **no** parent (it sits directly under its taxonomy, `fullyQualifiedName` is only `<taxonomy>.<leaf>`) — MDAPI still requires a 3-segment path after the root, so **repeat the leaf `name` as the missing category segment**: `<Root>.<fullyQualifiedName>.<name>`.

Both shapes are confirmed against live org lookups and persisted evidence: a top-level tag (`FinancialData.AccountInfo`, no `parentTag`) persists as `DataGovernanceTags.FinancialData.AccountInfo.AccountInfo`; a top-level classification (`DataCategorization.DataSensitivity`, no `parentClassification`) persists as `DataGovernanceClassifications.DataCategorization.DataSensitivity.DataSensitivity`; a nested tag (`EthicalAiStandards.EthicalAI.Caste`, has `parentTag`) persists as-is with only the root prepended: `DataGovernanceTags.EthicalAiStandards.EthicalAI.Caste`. The Connect REST tag/classification records do not always carry a `parentTag`/`parentClassification` field; the equivalent test is the segment count of `fullyQualifiedName` — three segments means nested (prepend the root), two means top-level (prepend the root and repeat the leaf). Example: the REST record `ExternalData.Visibility.Public` persists as `DataGovernanceTags.ExternalData.Visibility.Public`.

On the Data 360 MCP, `search` only accepts a `query` argument — do not pass a `limit` field to it (the live server rejects unrecognized fields); pass `limit`/`offset` to the resolved lookup tool itself (e.g. `d360_data_governance_tag_list`) if needed for paging.

Every reference above resolves read-only through the Data 360 MCP by default, or through headless-360 `dispatch_readonly` Connect REST when no Data 360 session is connected. There is no `sf` CLI resolution path. If a reference cannot be resolved, stop and report the unresolved reference to the operator rather than routing around it.

Serialize XML structurally. XML-escape text values and validate developer names, API names, fields, operators, aliases, and reference types against their expected grammar or enum before interpolation.

The semantic evidence packages demonstrate exact resolved source-org values. In normal author mode, resolve every value again in the target org. In explicit evidence-recreation mode, exact fidelity to the named API 69.0 evidence package takes precedence: preserve its evidence values rather than substituting current target-org values, and do not deploy that fixture as though it were newly resolved authored output.
