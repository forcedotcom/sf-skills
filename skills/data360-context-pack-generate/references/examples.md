# Worked example packs

Two complete, synthetic Context Packs to adapt. Both follow the house style and the grammar in [authoring.md](authoring.md). The object/field names here are synthetic — replace them with names you verified through the Data 360 MCP server before you cite them against a live org. Do not paste these names into an unrelated org.

## Selected-order lookup (single object, two selectors)

The simplest case: one structured need, scoped by a record id and a trusted member selector. It enforces both selectors on the one record need, caps at a single row, and states what "no match" means.

```markdown
# Demo_Order

## Purpose
Explain the recorded status and total of the selected order for the signed-in member.

## Data Needs

### order
Return the selected order for :record_id belonging to :member_id, including the order's status and total amount. Return no records when the supplied selectors do not match.
Limit: 1

## Parameters
- record_id: the order the member selected
- member_id: trusted member selector supplied by the platform
```

Notes:
- The business-language body ("Return the selected order … including the order's status and total amount") is preferred over a terse `Retrieve records from Demo_Order__dlm whose id__c equals :record_id …`. The terse `__dlm`/`__c` + `equals` form is tolerated by the parser and acceptable for the narrowest one-object lookup, but the business phrasing is the house style — see [authoring.md](authoring.md).
- Both selectors are declared under `## Parameters` and both are referenced in the need. A member id plus record id expresses a lookup constraint; it does **not** prove the caller is authorized for that member. Identity and authorized selectors are bound independently at runtime.
- This narrow pack has no `## Business Definitions` section because there is no business vocabulary worth defining — the section is optional, so omit it rather than pad it. The insurance-help pack below shows `## Business Definitions` in use.

## Insurance-help profile pack (built-ins, brace macros, joins, search, `{profile}`)

A larger pack for a benefits help agent: conversation memory via brace macros, several structured needs joined/scoped by the session owner, and a search need over a handbook index. It uses exactly one `{profile}` owner parameter.

```markdown
# InsuranceHelp

## Purpose
Give the Insurance Help agent the conversation so far, remembered coverage preferences, spouse enrollment facts, the employee's identity, current health-plan enrollment, coverage-tier costs, spouse and life-event context, and matching policy-handbook guidance needed to explain and initiate adding a spouse after marriage.

## Data Needs

### conversationSummary
{summary}
Limit: 3

### conversationMessages
{messages}
Limit: 2

### statedPlanPreferences
{preferences} Stated plan preferences, how the employee prefers information to be explained.
Limit: 2

### spouseEnrollmentFacts
{facts} Spouse enrollment intent, and coverage questions they already confirmed.
Limit: 5

### HealthInsuranceEmployeeProfile
Return the employee record for :person_id, including user id, username, first name, last name, full name, email, title, department, company name, and active flag. Include only this employee.
Limit: 1

### HealthInsuranceEnrollmentCurrent
Return the current active health-plan enrollments for :person_id. Include enrollment identifier, plan identifier, coverage tier, enrollment status, effective date, end date, plan type, plan name, and plan status.
Limit: 20

### HealthInsuranceDependents
Return family members on the active plans of :person_id, including dependent id, first name, last name, relationship, dependent status, and related life-event type, event date, reported flag, reported date, and documentation status. Do not hide pending dependents; return their status.
Limit: 5

### HealthInsurancePlanRates
Return monthly employee contribution amounts by coverage tier for the active plans of :person_id. Include the enrolled coverage tier and which rate tier the person is currently enrolled in.
Limit: 20

### HealthInsurancePolicyInformation
Search the published health insurance handbook for passages that match :query, covering enrollment proofs, deadlines, coverage rules, and waiting periods. Return the matching passages with their text, source record id, and relevance score. Search the catalog search index <VERIFIED_SEARCH_INDEX>_index__dlm (replace with the verified index name for the target org). Return no results when no passage matches.
Limit: 10

## Business Definitions
- Active enrollment means a health-plan enrollment that is currently effective and not cancelled or ended.
- Coverage tier is who a plan covers — for example employee only, employee plus spouse, or family — and it drives the monthly contribution amount.
- A dependent is a family member covered under the employee's plan, such as a spouse or child.
- A life event is a qualifying change, such as marriage or birth, that opens a window to change coverage outside open enrollment.

## Parameters
- person_id {profile}: trusted current-customer User employee id supplied by the platform
- query: current customer utterance used only for handbook semantic search
```

Notes:
- `{summary}`, `{messages}`, `{preferences}`, `{facts}` are brace macros used by the platform's starter pack. They are **not** a construct of the markdown grammar — each parses as a query need whose request text is that literal string, resolved downstream. Verify they resolve to memory on the target org and API version; the grammar does not guarantee it. See [authoring.md](authoring.md).
- `:person_id` is marked `{profile}` (the session owner) and is the single owner marker in the pack. `:query` is a plain selector used only by the search need.
- The search need cites a placeholder index (`<VERIFIED_SEARCH_INDEX>_index__dlm`). Replace it with a real `search_index` object you confirmed exists; a guide DMO or a source document is not an index. See [live-schema-discovery.md](live-schema-discovery.md).
- `## Business Definitions` comes **after** `## Data Needs` and **before** `## Parameters`, and is a plain markdown bullet list — one free-text business sentence per item. Define what your business words mean (what "active enrollment" or "coverage tier" means), **not** which objects/fields back them: no `__dlm`/`__c` names, no `term: definition` or `Object: Field` grammar. It is optional — omit the section when there is nothing worth defining. The backend parser does not currently extract this section (it survives in the stored raw markdown and the Context Pack UI round-trips it), so treat any behavioral effect as unverified on the target org. See [authoring.md](authoring.md).
- This pack mixes built-ins, brace macros, and structured needs. For native testing, compile it and read back per-need results — a successful compile does not prove any messages, memory, or handbook passages actually exist. See [native-validation.md](native-validation.md).
