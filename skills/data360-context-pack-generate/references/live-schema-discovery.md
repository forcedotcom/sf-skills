# Read-only org discovery and field lessons

Learned authoring a pack against a live Salesforce org (API v68.0). All operations below are reads, run through the **Data 360 MCP server** (`search` / `payload_examples` / `execute`). Nothing here creates, validates, activates or associates anything. Discover the exact `d360_*` operation names at run time with `search`; the facade signs requests with session-bound credentials, so you never handle a token, alias, or instance URL.

## Which org you read

- The Data 360 MCP server is bound to one org per session. **When this skill runs inside an org runtime (coworker/Hive/Agentforce), that binding is the execution org — read it directly. Do not ask the customer to name or confirm the org, and do not prompt for an org id.**
- Verify identity explicitly **only** when the user named a specific org that could differ from the binding (e.g. a developer running locally against a chosen sandbox) or when which org is genuinely ambiguous. In that case run a read-only identity/tenant op and compare the returned org id's first 15 characters with what the user gave — two orgs can differ by only a few trailing characters. If they differ, stop and ask the user to point the MCP server at the right org rather than reading the wrong one.
- Either way, do not trust an alias or a cluster/demo label as evidence of *which* org you are on; the identity op through the MCP server is the authority when you need to check.

## Operations that worked (discover exact names via `search`)

| Purpose | MCP operation (family) | Returns |
|---|---|---|
| Dataspaces | dataspace **list** | the dataspaces; match the target by name |
| Existing packs | context-pack-definition **list** | name, dataspace, status, description, associatedAgents |
| DMOs and fields | data-model-object **list** / **get** | objects with `name`, `fields[].name`, `isEnabled`, `dataSpaceName` |
| Profile DMOs (for the pack's required Profile DMO) | profile-data-model-object **list** (discover via `search`, e.g. "profile data model objects") scoped to the dataspace | the selectable **Individual / User / Unified Individual** profile objects in the dataspace; present by label and let the user pick exactly one |
| Search indexes | search-index **list** | `runtimeStatus` (look for `READY`), `dataspace`, `sourceDmoDeveloperName`, `searchType` |
| Semantic models | semantic-model **list** | `count`, `items`, `total` — how the org maps business concepts to objects |

Notes:

- The DMO list is large because it includes standard `ssot__` objects, and it is paged. Page to the end (follow the tool's paging params/cursor) before concluding anything is missing.
- Every dataspace returns the same full list for custom objects, tagged with each object's real `dataSpaceName`. Use `dataSpaceName`, not the query dataspace, to decide where an object lives.
- Custom business objects are the non-`ssot__` names. In the tested org they carried an `ACEIso_` prefix and lowercase fields such as `personid__c`, `status__c`, `sourceupdatedat__c`.
- A search index appears as several DMOs: `<Name>_index__dlm` (the vector DMO), `<Name>_chunk__dlm` and `<Name>_PR__dlm`. Use the `*_index__dlm` object as the search index in a search need, and record it as a search index (not a structured object) in your grounding notes.
- Existing packs show the house style the org already compiles. Read one (via the context-pack-definition list/get op) before writing a new one.
 - **A pack needs one Profile DMO (required to create).** List the dataspace's profile DMOs (the Individual / User / Unified Individual family) through the profile-data-model-object list op, present them by label, and have the user pick exactly one — do not invent a DMO name. (The base `ssot__Individual__dlm` object is an internal identity-resolution object, not a *selectable* value at **agent registration** — `sf-d360-ace-agent-manage` never sets it as an agent's `profileDmos` — but it **is** a valid Profile DMO to ground a *pack* to; see below.) The pick must exist and be enabled in the same dataspace as the pack. This single Profile DMO is what later filters which agents can be offered the pack (at attach time an agent only sees packs whose Profile DMO matches the agent's *effective* Profile DMO, derived from its type by `sf-d360-ace-agent-manage`), so match it to the audience of the agents you expect to use the pack — a **User** profile DMO for User Agents, the base **Individual** profile DMO for Enterprise Agents with no unified profile DMO selected, and the selected **Unified Individual** profile DMO for Enterprise Agents that have one.

## Page the whole DMO list before concluding anything is missing

A single page returned only 200 of 1,349 DMOs in the tested org. A first pass that stopped there wrongly concluded the org had no insurance data. Page to the end before searching the full set. In the tested org the full list contained custom objects with no `ACEIso_` prefix, for example `Policy__dlm`, `PersonPolicyEnrollment__dlm`, `HealthClaim__dlm`, `HealthDependent__dlm`, `HealthPlanRate__dlm`, `HealthInsuranceLifeEvent__dlm`, and a health-document search index (`si_..._index__dlm` with its `_chunk` and `_PR` companions). Standard `ssot__` objects (Claim, InsurancePolicy, CoverageBenefit and many more) were listed too but flagged `isEnabled: false`, so treat them as unavailable unless the object is enabled.

Check `isEnabled` and `dataSpaceName` on every candidate. Read the fields of each object you plan to cite before writing a need.

## Semantic models

The semantic-model list op returns `count`, `items`, `total`. Use it to learn how the org maps business concepts to objects before choosing sources.

## Do not invent data the org lacks

Match the use case to what exists, after paging the full object list. If the first domain you try is synthetic demo data (subscriptions and playback, retail purchases, food orders, onboarding journeys), keep looking before settling for an analog. When the requested domain is truly absent:

1. Say so plainly and list what does exist.
2. Offer two outputs: a pack on the closest real analog (label it as an analog), and an unverified template in the requested domain's wording with no object names.
3. Do not map a requested concept onto an unrelated object just to make the pack look grounded.

## Authoring lessons to apply by hand

- Write structured needs in business language, not pseudo-SQL. A `Retrieve records from <object>__dlm whose <field>__c equals :<param>. Return <field>__c, …` sentence is fine for the narrowest one-object lookup, but for anything a reader would describe in business terms (multiple sources, a relationship, a time window, a status rule) use business labels, natural conditions, and described relationships — see [authoring.md](authoring.md). Do not ship raw `__dlm`/`__c` names and `equals`/`joined to … where` as the need prose.
- For "latest" or "recent" needs, state the ordering in business phrasing ("most recent first"); do not leave it implicit.
- Give every need a sensible integer `Limit:`. Keep the numbers realistic for the business question; a cap is not a verified platform limit.
- Reviewing a pack by hand against the grammar in [authoring.md](authoring.md) is an authoring check only. It does not establish native compilation or runtime behavior — state those two stages as not done unless you actually ran them.

## Where brace macros fit

The brace macros (`{preferences}`, `{facts}`, `{summary}`, `{messages}`, `{memory}`) are what the core platform's default starter Context Pack uses. They are not a construct of the markdown grammar (the parser stores an unrecognized body line as query request text and resolves it downstream — see [authoring.md](authoring.md)). This skill authors evidence-grounded packs: structured and search needs name verified objects/fields from the selected dataspace, read through the Data 360 MCP server, while built-ins and starter-pack brace macros are written directly. The grammar does not validate that a macro yields memory, so verify resolution on the target org.

If the user only wants an ungrounded template (a sentence plus `:name` parameters, naming no objects), say so and deliver that, but do not present it as matching real org data. State whether the pack you delivered is schema-grounded or an unverified template.

## Hygiene

- Read org schema only through the Data 360 MCP server; do not shell out to the CLI or build Connect paths by hand.
- Keep any scratch notes outside the pack itself. Never put a consumer secret, password or token in a pack or in your grounding notes. The MCP server handles credentials; you should never see one.
