<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Act 9 — Store Check & Visit Decoupling configuration

**Purpose.** Turn on Store Check, decouple the Visit object so each Visit record type (In-Person, Remote, Store Check) routes to its own experience, build the Store Check assessment definition graph (3 tasks / 22 indicators) against the Act 7 catalog, and wire the Visit lifecycle (LifeSciStage path graph) so Begin/End Visit drive Planned → In Progress → Completed. **Estimated duration:** about 70 agent minutes + 20–35 human minutes (inputs step; the 9.9d and 9.23–9.25 web checks; legacy-override approval, only if 9.1 finds one; the 9.20a sharing-change approval on a `customer` org). **Depends on:** Act 2 (package: `LSStoreCheck`/`CoreCPQ`, `LifeSciencesCommercialAdmin`/`LifeSciencesFieldSalesRepresentative`), Act 3 (`enableLifeSciRecTypeRoutgPref` `true`), Act 4 (`<FIELD_REP_USER>`, `<FIELD_REP_PROFILE>`, `<FIELD_REP_PS>`), Act 5 (`<TERRITORY>` active, `<STORE_n>` Accounts + Places), Act 7 (`<PRODUCT_n>`, `<CATEGORY_n>`, `<PRIORITY_PRODUCTS>` in `<CATALOG>`).

### Story

Two things are irreversible: (1) removing an existing Visit New/Edit override pointing at `lsc4ce__LogAVisitAction` changes every existing HCP visit, so 9.2 stops and asks; (2) `IndustriesSettings.enableStoreCheck` and `enableLifeSciRecTypeRoutgPref` cannot be turned off once the package is active (`LSC4CEPackage=true`): disclosed, not gated.

**Known outcomes (record `PASSED_WITH_NOTES` + `KNOWN_LIMITATION`, continue, do not stop):** (a) 9.9: no Quoted Order element in the layout editor; (b) Store Check sub-tabs (SC8) render only on an In-Progress iPad Visit, checked in 12.7; (c) the rep can edit indicator definitions and values via the packaged Modify All (9.21, K15); (d) web Begin Visit; (e) 9.5 read-back is semantically equal, not byte-identical; (f) the web Log a Visit cache message (9.23, 10.7a; K26).

### User Thread

| User Thread | Needed (features, settings, services) | Known Gaps |
| :---- | :---- | :---- |
| 🧑‍💼 Admin: "Turn on Store Check and set up Visit routing without disturbing the HCP flow." 🤖 Agent: confirms scope, runs the override precheck first and **stops** rather than deleting a legacy `lsc4ce__LogAVisitAction` override *(P1, P4)*. | `IndustriesSettings.enableStoreCheck`, `ObjectRecordTypeRoutingConfiguration`, `RecordType:Visit.*`; app/profile action-override read | Legacy override unknown until checked; detection covers common cases only. |
| 🧑‍💼 Admin: "I don't have real picklist values yet." 🤖 Agent: loads the defaults (`STORE_CHECK_COLUMNS` = `default`), changeable later *(P2)*; a re-run skips existing rows, a failure reports which exist *(P3, P5)*. | `AssessmentIndDefinedValue`; query-before-insert; reconciliation query | A row with the wrong `DataType` cannot be edited (FP-9.6). |

### Build steps

| # | Step | API / metadata name | Mechanism | Postcondition (query/check) | Idempotency (detect → reuse, else create) | Playbook |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 9.in | Ask this Act's inputs: `STORE_CHECK_COLUMNS`, `TARGETS`, `VISIT_CHANNEL_VALUES`, `REP_VISIT_RECORD_TYPES` / `REP_VISIT_DEFAULT_RT`, `ADMIN_VISIT_ACCESS`, `SECONDARY_DISPLAY_TASK_TYPE`, `RESTOCK_DATE_TARGET`, `KPI_TYPE_MAP` | n/a | 👤 HUMAN — list each key still missing or `PENDING` in the frozen copy with its recommended answer from the [Runtime input schema](runtime-input-schema.md); the customer accepts, edits or answers. Recommendations: `VISIT_CHANNEL_VALUES` = `In-Person, Remote, Phone, Email, WhatsApp, WeChat, SMS` (the picklist is empty on a fresh org); `ADMIN_VISIT_ACCESS` = `yes` when `ORG_KIND = test`, else `no`; `TARGETS`, when empty = Stock Count 10 and Facing 20 for every assortment product (Stock Count is needed by the anomaly test). `STORE_CHECK_COLUMNS` accepts `default` (the 22-indicator set with the Step details 9.17 values) or a customer-supplied set given as indicator rows with picklist values *(unverified — fallback: default)*; any other label (for example a screenshot-set name) is rejected at 9.in and re-asked. Fallback: use `default` and record `accepted recommendation`. **Non-blocking:** an unanswered key takes its recommendation. Validate, then write to the frozen copy and the manifest (`answered` or `accepted recommendation`) | Every key listed is filled; none `PENDING` | Keys already filled are not asked again; if none are missing, the step passes with no stop | — |
| 9.1 | Precheck: scan for a legacy Visit action override pointing at `lsc4ce__LogAVisitAction` outside the routing framework | `CustomObject:Visit` `actionOverrides`; `CustomApplication:lsc4ce__lifeSciencesCommercial` and `Profile:<FIELD_REP_PROFILE>` `profileActionOverrides` | `GET /headless/metadata` of `CustomObject:Visit`, the Life Sciences Commercial app and `<FIELD_REP_PROFILE>`, one call each; inspect the bodies (Step details 9.1). Not a Tooling query: `ActionOverride` is not a Tooling sObject | New and Edit on Visit are `Default` on every form factor and no app or profile override references `lsc4ce__LogAVisitAction` for Visit; or the override is found and reported. Must be clear before 9.5 | Read-only; safe to re-run | FP-9.8 |
| 9.2 | ⏸ STOP — legacy override found pointing at `lsc4ce__LogAVisitAction` on Visit New/Edit outside the routing framework | `ActionOverride` on Visit New/Edit | Only if 9.1 found an override other than `Default` (normally none on a new org: skip). Report the finding and consequence. On approval: `GET` `CustomObject` / `Visit` (save it as `.pre`), set New and Edit to `Default` in its `actionOverrides`, `PUT` the full body built from the `GET`, `GET` it again and confirm nothing else changed. If the `PUT` is rejected, or 9.1 still finds it after an approved write: 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`) Setup → Object Manager → Visit → Buttons, Links & Actions → New/Edit → No override (default behavior) → Save; still present → stop `BLOCKED` and show the finding. **If the customer declines:** change nothing, do not use the UI path, record `declined` and stop `BLOCKED` (9.1 must be clear before 9.5). Run 9.7 in the same sitting | Re-run 9.1: no override on New or Edit | Skip if 9.1 found nothing | FP-9.8 |
| 9.3 | Confirm Store Check is on (enabled in step 3.1) | `IndustriesSettings.enableStoreCheck` | Read-only: `GET` `IndustriesSettings` / `Industries` | `enableStoreCheck=true`; `AssortmentProduct`, `RetailStoreKpi`, `StoreAssortment` describe successfully | `true` → `reused`; `false` → return to step 3.1 (enable it by the 3.1 route; this step does not write it) | — |
| 9.4 | Check whether the In-Person and Remote Visit record types exist | `RecordType:Visit.In_Person`, `RecordType:Visit.Remote` | **Data API** query `SELECT DeveloperName, IsActive FROM RecordType WHERE SobjectType='Visit'` (Tooling `RecordType` has no `DeveloperName`) | Both present and active → reuse. Absent → 9.4a and 9.4b (not a stop; the package installs no Visit record types, so a fresh org always needs 9.4b) | Query-only | — |
| 9.4a | Give `Visit.Channel` its picklist values (a fresh org has none, so Channel renders disabled) | `StandardValueSet:VisitChannel` | Describe `Visit.Channel`. No active values → use `VISIT_CHANNEL_VALUES` (9.in). `GET` `StandardValueSet` / `VisitChannel` (`.pre`), add one `<standardValue>` per value to the full body, `PUT` it, describe again. A `CustomField:Visit.Channel` with a `valueSet` is rejected. If the `PUT` is rejected or describe still lists no values, 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`): Setup → Object Manager → Visit → Fields & Relationships → Channel → Values → New. If still none, `PASSED_WITH_NOTES` + `KNOWN_LIMITATION` (Channel stays disabled; 9.23 reports the Channel check as not met) and continue | Describe lists every requested value as active | Describe first; add only missing values | — |
| 9.4b | Create the `In_Person` and `Remote` Visit record types when 9.4 found them absent | `RecordType:Visit.In_Person` (label `In-Person`), `RecordType:Visit.Remote` (label `Remote`) | `/headless/metadata` `POST`, one call per record type, bodies in Step details 9.4a–9.4b ([Speed rule 2](how-the-agent-runs-this-thread.md), *Object-child components*). Default: no per-record-type Channel subset. If the customer asks for one, after 9.4a add `picklistValues` for `Channel` only (In-Person: In-Person default, Phone, Email, WhatsApp; Remote: Remote default, Phone, WeChat, SMS) and read back; if rejected, `PUT` it again without them and record `PASSED_WITH_NOTES`. Without `picklistValues` a type offers every `Channel` value *(unverified for these two types — fallback: if 9.23 lists fewer than 7 for a type, add `picklistValues` with all 7 values and `PUT` that type)*. Then re-run 9.4 | Data API query returns both, `IsActive=true` | Skip any that exists | — |
| 9.5 | Write Visit Store Check record type + layout + FlexiPage + app page overrides + profile entries + routing category + `Store_Check_New` routing record (7 components, one call each) | `RecordType:Visit.Store_Check`, `Layout:Visit-Store Check Visit Record Page`, `FlexiPage:Store_Visit`, `CustomApplication:lsc4ce__lifeSciencesCommercial`, `Profile:<FIELD_REP_PROFILE>`, `LifeSciConfigCategory:ObjectRecordTypeRoutingConfiguration`, `LifeSciConfigRecord:Store_Check_New` | Seven writes, bodies in Step details 9.5 ([Speed rule 2](how-the-agent-runs-this-thread.md)): the record type, layout and FlexiPage by `POST` (absent) or `PUT` (present), then the app and the profile by `PUT`. `LifeSciConfigCategory` and `LifeSciConfigRecord` cannot be written on `/headless/metadata`: write the category and `Store_Check_New` through the Tooling API ([Speed rule 2](how-the-agent-runs-this-thread.md), *Config records through the Tooling API*) after the record type, since the routing record's `RecordType` row is rejected until `Store_Check` exists. Tooling rejected → admin hand-off ([Speed rule 2](how-the-agent-runs-this-thread.md)). The app and profile bodies are the **`GET` full bodies plus the added elements** (Write safety rule). After 9.5 passes, run 8.34a (`QUOTE_FROM_VISIT_SCOPE`) | Five writes 2xx, and the category and `Store_Check_New` read back through Tooling (or the hand-off confirmed); read-back is **semantically equal** (whitespace-insensitive; platform defaults such as the `VisitPriority` picklist, category `type` `List` and `hasBooleanValue=false` allowed) | Query `Store_Check` RT + `LifeSciConfigRecord Store_Check_New`; skip if both present and active | FP-9.1 |
| 9.5a | Rule: QuickAction-category `LifeSciConfigRecord`s (for example `Create_Quote_From_Visit`) carry no assignments | `LifeSciConfigRecord` category `QuickAction` | Applies to 8.34 / 8.34a and later edits: write with `IsOrgLevel` **false** and **no** `LifeSciConfigAssignment` row (no `<assignments>` block on a hand-off body; the category rejects Profile- and User-level assignments; scope by `RecordTypes`, 8.34a). If an earlier write left a Profile-level assignment, removing it is an admin hand-off ([Speed rule 2](how-the-agent-runs-this-thread.md)) or a Setup UI step for the admin; never write the record again to drop it | Tooling read-back of `Create_Quote_From_Visit`: `isOrgLevel = false`, no profile or user assignment | Read first; already clean → `reused` | FP-8.14 |
| 9.6 | Write `Store_Check_Edit` routing record (required: every routed record type needs both New and Edit) | `LifeSciConfigRecord:Store_Check_Edit` | Tooling API, same route and category as `Store_Check_New` ([Speed rule 2](how-the-agent-runs-this-thread.md), *Config records through the Tooling API*; needs the 9.5 record type); rejected → admin hand-off | `LifeSciConfigRecord` active, `Action=Edit`, `RecordType=Store_Check`, `SObjectName=Visit`, `ComponentName=LifeSciencesStandard`. Edit routing needs a saved Visit: checked on the first real Visit in Act 12 (`PASSED_WITH_NOTES`, `KNOWN_LIMITATION` until then) | Query by `DeveloperName`; skip if present | — |
| 9.7 | Write HCP (`In_Person`) and `Remote` New+Edit routing records (required: unmapped record types fall back to standard Salesforce New/Edit, not LogAVisit) | `LifeSciConfigRecord:HCP_Visit_New`, `HCP_Visit_Edit`, `Remote`, `Remote_Edit` | Tooling API ([Speed rule 2](how-the-agent-runs-this-thread.md), *Config records through the Tooling API*), same category as 9.5, one composite call per record, after 9.4b (each routing `RecordType` row is checked against an existing record type) | All 4 active, each `ComponentName=lsc4ce__LogAVisitAction` (create the two Remote rows only when the Remote record type exists, 9.4b); masterLabels `HCP Visit New`, `HCP Visit Edit`, `Remote`, `Remote Edit`; New on an In-Person and a Remote Visit still opens LogAVisit (checked in 9.23); the Edit routing needs a saved Visit and is checked at 12.3, not here | Query by `DeveloperName`; skip existing | FP-9.8 |
| 9.8 | Assign Visit record types to `<FIELD_REP_PROFILE>` and validate no duplicate/overlapping mappings | `Profile:<FIELD_REP_PROFILE>` `recordTypeVisibilities` | `PUT /headless/metadata` `Profile` / `<FIELD_REP_PROFILE>`: the **`GET` full profile plus** `recordTypeVisibilities` for `REP_VISIT_RECORD_TYPES` visible, `REP_VISIT_DEFAULT_RT` as default (Write safety rule; a profile `PUT` merges); then the duplicate-key Tooling query (Step details 9.8) over the active routing rows | Profile `GET` shows all 3 RTs visible; zero duplicate `(RecordType, Action)` routing keys | Query profile RT visibility + routing table before the write; skip unchanged rows | FP-9.2 |
| 9.8b | Make the Visit record types visible on the admin profile, Store Check the default (only if `ADMIN_VISIT_ACCESS = yes`; otherwise record `skipped`) | `Profile` `Admin` (System Administrator; `recordTypeVisibilities`) | `PUT /headless/metadata` `Profile` / `Admin` (the System Administrator profile, Write safety): a **merge-only** body holding just the three `recordTypeVisibilities` entries: `Visit.In_Person` and `Visit.Remote` `visible=true`, `Visit.Store_Check` `visible=true`, `default=true` (a profile `PUT` merges; the full `GET` body is rejected for this profile, with hundreds of its tab entries refused as "not a valid tab"); change no other entry (Write safety rule: compare the profile's counts after; the `GET` is the pre-change copy, `.pre`). Without it the admin has only the Master Visit record type: Visits → New skips the record-type picker, opens the Master form, and Save fails "You don't have permission to create Visit records at this stage of the workflow" because the Visit lifecycle (9.11) does not accept Master (FP-9.10). The rep is not affected. The admin's Store Check Visit uses the same routing and lifecycle as the rep's (9.11a inserts one as the admin with the same record-type access). In-Person and Remote on web read the admin's own metadata cache, which 10.1c sets up in Act 10; until then they show the K26 message ("We couldn't perform this action because the metadata is out of date") for the admin as for the rep | `GET` `Profile` / `Admin` shows the three Visit record types visible and `Store_Check` default; Visit describe as the admin: `Store_Check` `available=true` and `defaultRecordTypeMapping=true`, `In_Person` and `Remote` `available=true`. Optional 👤 HUMAN look, as the admin: Visits → **New** shows the record-type picker with Store Check pre-selected → **Cancel** (save nothing) | `GET` the profile → all three entries present and `Store_Check` default → `reused`; else merge and `PUT` | FP-9.2, FP-9.10 |
| 9.9 | Add the Quoted Order tab to the Store Check Visit (FlexiPage tab; its list comes from the 9.5 layout `Quotes` related list) | `FlexiPage:Store_Visit` (Quoted Order tab); `Layout:Visit-Store Check Visit Record Page` (`Quotes` related list, written in 9.5) | (a) Describe Visit for the Quote child relationship name; (b) `GET` `FlexiPage` / `Store_Visit`, add a Quoted Order tab with a Quote related list, `PUT` the full body; (c) `GET` `Layout` / `Visit-Store Check Visit Record Page` and confirm the 9.5 `Quotes` related list (missing → add the 9.5 `<relatedLists>` block to the full body and `PUT` it). The iPad builds related lists from the layout | FlexiPage `GET` shows the Quoted Order tab using the described relationship name; layout `GET` shows `<relatedList>Quotes</relatedList>`. Rendering is checked in 13.2 (tab lists the visit's quotes with a **New** button on iPad and web) | `GET` FlexiPage and layout; skip each part already present | FP-9.9 |
| 9.10 | Add Visits to web navigation via `subscriberTabs` + permission-set tab visibility | `CustomApplication:lsc4ce__lifeSciencesCommercial` (`subscriberTabs`), `PermissionSet:<FIELD_REP_PS>` (`tabSettings`) | Two sequential `PUT /headless/metadata` calls, `CustomApplication` first, then `PermissionSet` (either alone leaves the tab hidden). **`GET` both first and `PUT` the full bodies** (Write safety rule: both `PUT`s replace the whole component; keep `<label>`): app + `subscriberTabs`; `<FIELD_REP_PS>` + the one `tabSettings` element. **Never send the snippets below as the body.** | App `subscriberTabs` includes `standard-Visit`; `<FIELD_REP_PS>` tab setting `standard-Visit` visible (read-back may show `DefaultOn`). **Integrity (must pass before 9.11):** PS label unchanged; object, field and tab-setting counts equal `.pre` (tab settings +1); rep still has Read on `SalesTransactionType` and the Acts 7–8 Quote field permissions; `PermissionSetAssignment` for `<FIELD_REP_USER>` exists (re-create if not) | `GET` both; skip if already set. If a count dropped, `PUT` `.pre` plus the tab element again and re-check | FP-9.1 |
| 9.11 | Build the Visit lifecycle `LifeSciStage` path graph (12 rows + 3 manual shares = 15 records) | `LifeSciStageObject`, `LifeSciStagePath`, `LifeSciStageValue` ×3, `LifeSciStageOperation` ×3, `LifeSciStageAction` ×2, `LifeSciStageOperationAction` ×2, `LifeSciStageObjectShare` ×1, `LifeSciStageActionShare` ×2 | Five sObject Collections calls, one per dependency level (`allOrNone=true`, 15 records in total), using the bodies in Step details 9.11, guarded by a query of the Store Check path; every stage row carries its `SourceSystemIdentifier` key (Step details 8.18, *Stage record keys*) | 15 rows created (fewer when the stage object is reused); `<FIELD_REP_USER>` `UserRecordAccess`=Read on all 12 graph rows and Edit on none; every row's `SourceSystemIdentifier` equals its key. The endpoint check needs a Visit, so it runs in 9.11a | Path with `SourceSystemIdentifier` = `Visit_Store_Check`, or a path on the `Store_Check` record type named `Store Check Visit Lifecycle` → reuse (backfill empty keys); an existing `Visit` stage object is reused, never duplicated | FP-9.3, FP-9.4, FP-8.36 |
| 9.11a | Prove the graph on one disposable Store Check Visit, then remove it | Temporary `PermissionSet`, one `Visit` | (1) **Only when 9.8b was skipped** (`ADMIN_VISIT_ACCESS = no`; after 9.8b the admin profile already has the Store Check record type, so skip (1) and the unassign in (5)): `POST /headless/metadata` a temporary permission set `<PFX>Tmp_Visit_SC_RT` (label `Tmp Visit Store Check RT`; only `<recordTypeVisibilities><recordType>Visit.Store_Check</recordType><visible>true</visible></recordTypeVisibilities>` and `<hasActivationRequired>false</hasActivationRequired>`; without 9.8b the admin profile cannot use that record type, even from Apex) and assign it to the admin (`POST …/sobjects/PermissionSetAssignment`). (2) Insert one Planned Visit with `OwnerId` = `<ID:FIELD_REP_USER>` (so the rep can open it at 9.9d; an admin-owned Visit is not visible to the rep), record type `Store_Check`, at `<STORE_1>` (Account, `PlaceId` = the store's billing-address Place, `PlannedVisitStartTime` = now + 1 day, `PlannedVisitEndTime` = start + 1 hour, `InstructionDescription` = `TEMP_9.11A`; `PlaceId` and `PlannedVisitStartTime` are the only required fields). (3) `GET /connect/regulated-content/state-governance/path-association?recordId=<VisitId>&objectApiName=Visit`. (4) Set Status to In Progress and try to delete the Visit: the delete must be blocked. (5) Set Status back to Planned (delete works only at Planned), delete the Visit, then (if (1) ran) remove only the assignment with `DELETE …/sobjects/PermissionSetAssignment/<Id>`; the unassigned set stays in the org (reported at Checkpoint 9). (3b) Run 9.9d now, while the Visit still exists; it is a numbered sub-step of this step, not a separate one | Endpoint returns the Active path with 3 nodes, Begin Visit at Planned, End Visit at In Progress; delete blocked while In Progress; afterwards 0 Visits remain and no assignment of the temporary set. The endpoint's `label` is the action `Name` (`BeginVisit`); iPad button text is confirmed in 12.x | Leftover check, run first: `SELECT Id FROM Visit WHERE InstructionDescription='TEMP_9.11A'` and `SELECT Id FROM PermissionSet WHERE Name='<PFX>Tmp_Visit_SC_RT'` (assignments: `SELECT Id FROM PermissionSetAssignment WHERE PermissionSet.Name='<PFX>Tmp_Visit_SC_RT'`); clean up any found (Status back to Planned, delete the Visit, delete the assignment); an unassigned set found is reused at (1) | FP-9.3, FP-9.4 |
| 9.9d | Make the web Visit page use `Store_Visit` for the Store Check record type (runs as sub-step (3b) of 9.11a, after its step (3) and before (4)) | `FlexiPage:Store_Visit` activation (app, record type and profile assignment) | 👤 HUMAN check: the person, as `<FIELD_REP_USER>` (Rep-session rule; Setup → Users → **Login** next to `<FIELD_REP_USER>`), opens the disposable Visit and reports the tab names with a screenshot (if the rep cannot open it, do this on the first real Visit in 12.2 and record that). The rep session can stay open for 9.23. `Store_Visit` (Details, Store Check, Quoted Order) shown → nothing to do. The write paths below are fallbacks: after a clean 9.5 write the page is already `Store_Visit`. Default page (Details, Related) shown → first `GET` `CustomApplication` / `lsc4ce__lifeSciencesCommercial` (the pre-change copy, `.pre`); if the `Store_Visit` `profileActionOverrides` from 9.5 (`View`, `Visit`, `Visit.Store_Check`, `<FIELD_REP_PROFILE>`, Large and Small) are missing, add them to the full body, `PUT` it (Write safety), `GET` it again and reopen the Visit. Overrides already present, `PUT` rejected, or page still default → 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`) Lightning App Builder → `Store_Visit` → Activation → **App, Record Type, and Profile** → Life Sciences Commercial / `Store_Check` / `<FIELD_REP_PROFILE>`, Desktop and Phone → Save, reopen the Visit. Then `GET` the app as the new `.pre` baseline | The rep's web Visit page is `Store_Visit`. Still default after one activation → `PASSED_WITH_NOTES` + `KNOWN_LIMITATION` (web only; the iPad uses the 9.5 overrides) | Read-only check first; activate only if the default page shows | FP-9.9 |
| 9.12 | Create Store Check Assortment(s) + link `<PRODUCT_n>`/`<PRIORITY_PRODUCTS>` via `AssortmentProduct`; create `StoreAssortment` per `<STORE_n>` | `Assortment`, `AssortmentProduct`, `StoreAssortment` | `POST …/sobjects/Assortment`, then one sObject Collections call (`allOrNone=true`) for the `AssortmentProduct` and `StoreAssortment` rows with its Id (Step details 9.12–9.13), `UsageType='StoreCheck'`, `Assortment.StartDate` and `StoreAssortment.StartDate` = today (required), priority products `AssortmentProduct.IsRequired=true` | `Assortment` + `StoreAssortment` queryable for `<ASSORTMENT>`; `IsRequired` matches `<PRIORITY_PRODUCTS>` | Query `Assortment` by `Name`; skip existing; add only missing `AssortmentProduct` rows | — |
| 9.13 | Create `AssessmentTaskDefinition` ×3 (Availability Audit, Primary Display, Secondary Display) | `AssessmentTaskDefinition` | sObject Collections `POST …/composite/sobjects` (`allOrNone=true`), idempotent. Before insert, describe `AssessmentTaskDefinition.TaskType` and record the valid values | 3 rows, `TaskType` set per task from the described values | Query by `Name`; skip existing | — |
| 9.14 | Create `AssessmentIndicatorDefinition` — Availability Audit (8 indicators) | `AssessmentIndicatorDefinition` | sObject Collections `POST …/composite/sobjects` (`allOrNone=true`), idempotent. Describe the `DataType` picklist once (Step details 9.14) before any insert: `DataType` cannot be changed after insert | 8 rows under Availability Audit (see Step details 9.14), each `DataType` from the described list | Query by `Name`; skip existing; if an existing row has the wrong `DataType`, see FP-9.6 | FP-9.6 |
| 9.15 | Create `AssessmentIndicatorDefinition` — Primary Display (7 indicators) | `AssessmentIndicatorDefinition` | As 9.14 | 7 rows under Primary Display (Step details 9.14–9.16), each `DataType` from the described list | As 9.14 | FP-9.6 |
| 9.16 | Create `AssessmentIndicatorDefinition` — Secondary Display (7 indicators) | `AssessmentIndicatorDefinition` | As 9.14 | 7 rows under Secondary Display (Step details 9.14–9.16), each `DataType` from the described list | As 9.14 | FP-9.6 |
| 9.17 | Create `AssessmentIndDefinedValue` picklist values for every picklist-type indicator | `AssessmentIndDefinedValue` | sObject Collections `POST …/composite/sobjects` (`allOrNone=true`), idempotent; `Value` and `SequenceNumber` per row (no default flag exists; Step details 9.17) | Each picklist indicator has ≥2 ordered values, `SequenceNumber` 1..n, no gaps (default set: 12 lists, 46 rows). "Not Applicable" pre-selection is an Act 12 check, not a 9.17 criterion | Query by parent indicator + `Value`; skip existing | — |
| 9.18 | Create `AssessmentTaskIndDefinition` junctions (22 links, display order) | `AssessmentTaskIndDefinition` | sObject Collections `POST …/composite/sobjects` (`allOrNone=true`), idempotent; column order set by `DisplayOrder` | 22 junction rows, `IsExcluded=false`, `DisplayOrder` matches the column order in Step details 9.18; Act 12 confirms the rendered order | Query by (task, indicator) pair; skip existing | — |
| 9.19 | Create `RetailStoreKpi` targets per `<TARGETS>` for numeric/currency indicators × `AssortmentProduct` | `RetailStoreKpi` | sObject Collections `POST …/composite/sobjects` (`allOrNone=true`), idempotent, `CustomContextId=AssortmentProduct.Id`. Targets are **typed fields** by the indicator's `DataType`: Number → `TargetIntegerValue`, Decimal → `TargetDecimalValue`, Currency → `TargetPrice`, Boolean → `TargetBooleanValue`, DateTime → `TargetDateTimeValue`, String → `TargetStringValue` (no generic target field) | KPI rows exist for **Stock Count (`KpiType=Inventory`) and Facing (`KpiType=Facing`)** for every assortment product. `TARGETS` is never empty here (9.in applies the Stock Count 10 / Facing 20 default). Other indicators get a target only through `KPI_TYPE_MAP` (Step details 9.19) | Query by `(AssessmentIndDefinitionId, CustomContextId)`; skip existing | — |
| 9.20 | Create `ActionPlanTemplate` ×3 + version(Final) + items + item values + assignment to the `StoreAssortment` | `ActionPlanTemplate`, `ActionPlanTemplateVersion`, `ActionPlanTemplateItem`, `ActionPlanTemplateItemValue`, `ActionPlanTemplateAssignment` | REST, six calls per template in a fixed order (Step details 9.20); **never** insert a version: the platform auto-creates the Draft; add the item and its two values **to it**, `PATCH` it to `Final`, then insert the assignment | 3 templates, each with exactly 1 `ActionPlanTemplateVersion` row (`Final`), one item and two item values, assigned to the `StoreAssortment` | Query `ActionPlanTemplate` by `UniqueName`: `Final` and assigned → skip; one `Draft` version → resume at the first missing record; more than one version row: do not repair, see FP-9.7 | FP-9.7 |
| 9.20a | ⏸ STOP — consent C13 (if `ORG_KIND = test`, C13 = `yes` at 0.11 and the C13 precondition passes, record `pre-consented (C13)` and act without stopping; otherwise ask live here, which is always the case on a `customer` org; record the answer in the manifest `consents`): set internal org-wide sharing to **Public Read Only** for `AssessmentIndicatorDefinition`, `AssessmentTaskDefinition` and `ProductTerritoryAvailability` | `CustomObject:AssessmentIndicatorDefinition`, `CustomObject:AssessmentTaskDefinition`, `CustomObject:ProductTerritoryAvailability` (`sharingModel`) | ⏸ Live stop unless pre-consented (above). Ask: "Set internal sharing to Public Read Only for these three objects? Every internal user gets Read; external sharing stays Private." Do not start 9.21 until answered. **Approve:** `GET` each of the three `CustomObject`s (kept as `.pre`), then `PUT` each, built from its `GET` body with `<sharingModel>Read</sharingModel>` (Step details 9.20a), one call per object. **Decline:** change nothing, record `declined`; the explicit shares in 9.21 (incl. `AssessmentTaskDefinitionShare`) and 9.22 (incl. the PTA share) are then required. `ActionPlanTemplate` and `ProductTerrDtlAvailability` cannot be written as `CustomObject`, so their shares stay either way | `SELECT QualifiedApiName, InternalSharingModel, ExternalSharingModel FROM EntityDefinition WHERE QualifiedApiName IN ('AssessmentIndicatorDefinition','AssessmentTaskDefinition','ProductTerritoryAvailability')` → `InternalSharingModel = Read` on all three, external unchanged (approve); unchanged (decline) | Query first; already `Read` → `reused` (no stop) | — |
| 9.21 | Create runtime shares for `<FIELD_REP_USER>` (`AssortmentShare`, `ActionPlanTemplateShare`, `AssessmentTaskDefinitionShare`, `RetailStoreKpiShare`) | `*Share` objects | sObject Collections `POST …/composite/sobjects` (`allOrNone=true`), idempotent, `AccessLevel='Read'`, `RowCause='Manual'`. `AssessmentTaskDefinitionShare` is optional only when 9.20a was approved and set that object to Read. Muting hardening (K15) only when `MUTE_INDICATOR_EDIT = yes` (Step details) *(unverified — fallback: skip)* | `<FIELD_REP_USER>` `UserRecordAccess`=Read (not Edit) on every Private parent row created in 9.12–9.20. Expected share rows: **10** after an approved 9.20a, **13** when declined (counts in Step details 9.21). **Known outcome (`KNOWN_LIMITATION` K15):** the rep keeps Edit on `AssessmentIndicatorDefinition` and `AssessmentIndDefinedValue` through the packaged Modify All, whatever the org-wide default; note it in the Checkpoint, not a failure | Query existing share rows by `(ParentId, UserOrGroupId)`; skip existing | — |
| 9.22 | Create `ProductTerritoryAvailability` (+auto-generated `ProductTerrDtlAvailability`) + shares (PTA share optional only after an approved 9.20a; the PTDA share always stays) for **every product in the Store Check assortment** (the 9.12 `AssortmentProduct` set) for `<TERRITORY>` | `ProductTerritoryAvailability`, `ProductTerrDtlAvailability`, `ProductTerritoryAvailabilityShare`, `ProductTerrDtlAvailabilityShare` | sObject Collections `POST …/composite/sobjects` (`allOrNone=true`): insert PTA (`Status='Queued'`, `Purpose='Visit'`, `UsageType='LifeSciences'`); the platform sets `Active` and auto-generates PTDA (one row per product); then query the PTDA Ids with `WHERE ProdtTerritoryAvailabilityId IN (<the new PTA Ids>)` (a query by `TerritoryId` also returns the Act 7 Purpose=Quote rows) and insert the shares per product (2, or 1 PTDA share after an approved 9.20a) | PTA `Status=Active` and PTDA `IsActive=true` for every assortment product; `<FIELD_REP_USER>` `UserRecordAccess`=Read (not Edit) on both. Expected shares for 3 products: 6 (3 after an approved 9.20a). Act 7's Purpose=Quote rows are separate | Query PTA by `(ProductId, TerritoryId, Purpose)`; skip existing | — |
| 9.22a | Give the All list view (`All_Visit`) explicit columns (web list check SC1) | `ListView:Visit.All_Visit` (Setup UI; `ListView` is not writable on `/headless/metadata`) | **C14 check ([Irreversible-action consent list](irreversible-action-consent-list.md))** first (org-wide list view). Save `GET /services/data/v<API_VER>/ui-api/list-info/Visit/All_Visit` under `<run>/artifacts/9.22a/` as the pre-change copy (`.pre`). Then 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`): Visits tab → **All** list view (API name `All_Visit`) → **List View Controls** (button) → **Select Fields to Display** (menu item) → in the dialog, select each field in Available Fields and click **Move selection to Visible Fields**, and order them with **Move selection up**, until Visible Fields includes these **8**; move only the missing ones, and leave any other visible field and the existing order as they are (the default order below applies only to a fresh list view) (labels as shown on screen; the first is `Name`, not `Visit Name`): Name, Account, Record Type, Status, Planned Start Time, Planned End Time, Visit Priority, Visitor → **Save** (fallback: admin hand-off, [Speed rule 2](how-the-agent-runs-this-thread.md), with `columns` `Name`, `Account`, `RecordType`, `Status`, `PlannedVisitStartTime`, `PlannedVisitEndTime`, `VisitPriority`, `Visitor`; `NAME` and `ACCOUNT.NAME` fail validation). Disclose: org-wide list view, every user sees the columns; name the columns being added, and remove none | `GET …/ui-api/list-info/Visit/All_Visit` `displayColumns` includes all 8 (Name, Account, Record Type, Status, Planned Start Time, Planned End Time, Visit Priority, Visitor), in any order, and every column in `.pre` is still there. Headers show on screen once the first Visit exists | Read `list-info` first; skip if the eight columns are present | — |
| 9.23 | 👤 HUMAN (web check, as the rep; the agent compares the report with the Per-screen checklist) — verify Visit RT picker and New Visit form render as designed | n/a | The person, as `<FIELD_REP_USER>` (Rep-session rule; Setup → Users → **Login** next to `<FIELD_REP_USER>`): (1) Visits tab → note the list view columns (SC1); (2) the list view's **New** button (not a direct `/lightning/o/Visit/new` URL, which skips the picker) → note the record types listed and which is pre-selected; ignore the territory selector (SC2); (3) **Store Check** → Next → note the form fields and whether Channel is editable with the 9.4a values (SC3) → **Cancel**; (4) New → **In-Person** → Next → wait up to 30 s, note what loads → **Cancel**; (5) New → **Remote** → Next → same → **Cancel**. **Report back:** SC1 columns; SC2 record types and the pre-selected one; SC3 fields and Channel values; what (4) and (5) load, with the exact text of any message; one screenshot per screen. Agent cross-check for SC3: do **not** use `describe/layouts/<Store_Check RT>` as the admin (it returns the caller's layout): verify from `GET` `Layout` / `Visit-Store Check Visit Record Page` plus the `layoutAssignments` in `GET` `Profile` / `<FIELD_REP_PROFILE>` | Picker shows 3 RTs with Store Check pre-selected (SC2); New Visit form shows Account, *Place, Record Type (read-only), Planned End Time, Parent Organization, *Planned Start Time, Channel, and Channel is enabled with the 9.4a values (SC3); Visits list columns per 9.22a (SC1); New → In-Person and New → Remote route to the Log a Visit component (can take >15 s; the route is the pass criterion: before Act 10 the component shows "Translation Language Settings for the required languages or the initial metadata cache are missing" because the rep has no cache yet → `PASSED_WITH_NOTES` + `KNOWN_LIMITATION` K26; the form itself must load at 10.7a, after 10.1b). **Not checked here:** Store Check sub-tabs (SC8, In-Progress iPad Visit only) and Edit routing (needs a saved Visit) move to 12.7 and Act 12. **Cancel the New Visit form; do not save** (a Visit saved here is planned on another day and is not reused at 12.3). A blank Store Check tab on a Planned web Visit is expected (SC8 renders only on an In-Progress iPad Visit). Screenshots to receive: SC1 list columns, SC2 picker, SC3 form, In-Person → Next, Remote → Next | Re-run is non-destructive, read-only | — |
| 9.24 | Rep field access for the Quote Summary footer and the free-goods column | `FieldPermissions` on `<FIELD_REP_PS>`: `Quote.GrandTotal`, `QuoteLineItem.AdditionalFreeItemQty` | Two REST `POST /sobjects/FieldPermissions` bodies (`ParentId` = the `<FIELD_REP_PS>` Id, `SobjectType` `Quote` / `QuoteLineItem`): `Quote.GrandTotal` Read only (calculated; `PermissionsEdit=false`); `QuoteLineItem.AdditionalFreeItemQty` Read **and Edit** (reps add free items). Without them the footer has no Grand Total and the 8.9 grid lacks the free-quantity column. FLS reaches the iPad only through the generated cache (10.3) | `SELECT Field, PermissionsRead, PermissionsEdit FROM FieldPermissions WHERE ParentId = '<ID:FIELD_REP_PS>' AND Field IN ('Quote.GrandTotal','QuoteLineItem.AdditionalFreeItemQty')` returns 2 rows (Read; Read + Edit). Rep web (👤 HUMAN, in the 9.23 rep session; without a rep session the FLS query is the evidence and the render is checked at 13.x): the person opens `<PFX>Web_Quote_1` and reports whether the footer shows Grand Total and the line grid the free-quantity column (look only; save nothing); after Act 10 the cache marks the field updateable | Query first; same flags → `reused`; else create or update | FP-8.10 |
| 9.25 | Store Account record page (replaces the packaged HCP page for store accounts) | `FlexiPage` `lsc4ce_Store_Account_Record` (new); `CustomApplication` `lsc4ce__lifeSciencesCommercial` (`profileActionOverrides`) | `/headless/metadata`, one call each, in this order: (1) `POST` `FlexiPage` / `lsc4ce_Store_Account_Record` (highlights header; tabs **Details** and **Related**; standard tab titles; template `flexipage:recordHomeSingleColTemplateDesktop`); (2) **`GET` the app, merge** one `profileActionOverrides` entry (Step details 9.25) and `PUT` the full app body (Write safety). The packaged `lsc4ce__AccountHCP` page stays the **app default** for Person Accounts. (The packaged HCP page shows store accounts "No access to the following entities: healthcareprovider" and raw `{!$Label.…}` tab names.) Reaches the iPad via 10.3 | `GET` app carries the override for (`Account.Business_Account`, `<FIELD_REP_PROFILE>`) and no change to the app-level Account override; the person (👤 HUMAN, in the 9.23 rep session) opens a store account on web with a hard reload (Cmd+Shift+R, or Ctrl+Shift+R; an open tab keeps serving the packaged HCP page) and, after Act 10 and a sync, on the iPad, and reports: Details and Related tabs, no error banner, no raw label text; `ui.json` in the Act 10 cache contains the page (10.7) | `GET` app → override present → `reused`; else merge and `PUT` | FP-8.5 |
| 9.26 | Photo save: give the rep access to the `Image` object | `ObjectPermissions` on `<FIELD_REP_PS>` for `Image` | REST `POST /sobjects/ObjectPermissions` (ParentId = the `<FIELD_REP_PS>` Id, `SobjectType=Image`, `PermissionsRead`, `PermissionsCreate`, `PermissionsEdit` = true). `Image` has no FLS fields. The matching sync configuration is written in **10.1a**; without both halves the iPad photo save fails. The photo file reaches the server in the background after the Image record; photos taken earlier have no file | `SELECT PermissionsRead, PermissionsCreate, PermissionsEdit FROM ObjectPermissions WHERE ParentId = '<ID:FIELD_REP_PS>' AND SobjectType = 'Image'` → one row, all three true | Query first; present → `reused`; else create | — |

#### Step details

**9.1 Legacy override precheck**
```text
# /headless/metadata GET, one per component; action overrides are readable only through metadata (the Tooling API has no ActionOverride object)
GET /services/data/v<API_VER>/headless/metadata?type=CustomObject&fullName=Visit
GET /services/data/v<API_VER>/headless/metadata?type=CustomApplication&fullName=lsc4ce__lifeSciencesCommercial
GET /services/data/v<API_VER>/headless/metadata?type=Profile&fullName=<FIELD_REP_PROFILE>
# then inspect: Visit.object actionOverrides (actionName New / Edit, type), and profileActionOverrides / actionOverrides in the app and profile
```
- Clear means: `New` and `Edit` on Visit are `Default` on every form factor and nothing in the `GET` app or profile references `lsc4ce__LogAVisitAction` for Visit (expected on a blank org: skip 9.2). UI fallback: Setup → Object Manager → Visit → Buttons, Links & Actions → New / Edit. On an upgraded org remove the override (9.2) before 9.5–9.7, since it makes Visit New/Edit ignore the routing table; removal waits for approval.

**9.4a–9.4b Channel values and the two base record types**
```xml
<!-- RecordType:Visit.In_Person -->
<CustomObject xmlns="http://soap.sforce.com/2006/04/metadata"><recordTypes><fullName>In_Person</fullName><active>true</active><label>In-Person</label></recordTypes></CustomObject>
<!-- RecordType:Visit.Remote -->
<CustomObject xmlns="http://soap.sforce.com/2006/04/metadata"><recordTypes><fullName>Remote</fullName><active>true</active><label>Remote</label></recordTypes></CustomObject>
```
- 9.4a body: `<StandardValueSet xmlns="http://soap.sforce.com/2006/04/metadata"><sorted>false</sorted><standardValue><fullName>In-Person</fullName><default>false</default><label>In-Person</label></standardValue>…one entry per value…</StandardValueSet>` (the `xmlRep` of the `PUT`, built from the `GET` body).
- The record types can be written before or after 9.4a.

**9.5 Visit Store Check, 7 components** (one call per component, in this order; the last two through the Tooling API)
```text
RecordType:Visit.Store_Check
Layout:Visit-Store Check Visit Record Page
FlexiPage:Store_Visit
CustomApplication:lsc4ce__lifeSciencesCommercial     (GET full app + 2 profileActionOverrides, bodies below)
Profile:<FIELD_REP_PROFILE>                           (GET full profile + 1 layoutAssignments entry, body below)
LifeSciConfigCategory:ObjectRecordTypeRoutingConfiguration
LifeSciConfigRecord:Store_Check_New
```
- `Settings:Industries` (`enableLifeSciRecTypeRoutgPref`) is deliberately **not** written here; that flip is Act 3's.
- `Store_Check_New` payload:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<LifeSciConfigRecord xmlns="http://soap.sforce.com/2006/04/metadata">
    <fieldValues><dataType>PICKLIST</dataType><fieldName>Action</fieldName><picklistValue>New</picklistValue></fieldValues>
    <fieldValues><dataType>PICKLIST</dataType><fieldName>RecordType</fieldName><picklistValue>Store_Check</picklistValue></fieldValues>
    <fieldValues><dataType>PICKLIST</dataType><fieldName>SObjectName</fieldName><picklistValue>Visit</picklistValue></fieldValues>
    <fieldValues><dataType>PICKLIST</dataType><fieldName>ComponentName</fieldName><picklistValue>LifeSciencesStandard</picklistValue></fieldValues>
    <isActive>true</isActive>
    <isOrgLevel>true</isOrgLevel>
    <lifeSciConfigCategory>ObjectRecordTypeRoutingConfiguration</lifeSciConfigCategory>
    <masterLabel>Store Check New</masterLabel>
</LifeSciConfigRecord>
```

The six bodies that are not `Store_Check_New` (copy as written):
```xml
<!-- RecordType:Visit.Store_Check -->
<CustomObject xmlns="http://soap.sforce.com/2006/04/metadata"><recordTypes><fullName>Store_Check</fullName><active>true</active><label>Store Check</label></recordTypes></CustomObject>
```
```xml
<!-- Layout:Visit-Store Check Visit Record Page : the 7 SC3 fields (Per-screen acceptance checklist) + the Quotes related list (feeds the Quoted Order tab, 9.9) -->
<Layout xmlns="http://soap.sforce.com/2006/04/metadata">
    <layoutSections>
        <customLabel>false</customLabel><detailHeading>false</detailHeading><editHeading>true</editHeading><label>Information</label>
        <layoutColumns>
            <layoutItems><behavior>Edit</behavior><field>AccountId</field></layoutItems>
            <layoutItems><behavior>Required</behavior><field>PlaceId</field></layoutItems>
            <layoutItems><behavior>Readonly</behavior><field>RecordTypeId</field></layoutItems>
            <layoutItems><behavior>Edit</behavior><field>PlannedVisitEndTime</field></layoutItems>
        </layoutColumns>
        <layoutColumns>
            <layoutItems><behavior>Edit</behavior><field>ParentOrganizationId</field></layoutItems>
            <layoutItems><behavior>Required</behavior><field>PlannedVisitStartTime</field></layoutItems>
            <layoutItems><behavior>Edit</behavior><field>Channel</field></layoutItems>
        </layoutColumns>
        <style>TwoColumnsTopToBottom</style>
    </layoutSections>
    <relatedLists>
        <fields>QUOTE.NAME</fields>
        <fields>QUOTE.STATUS</fields>
        <fields>QUOTE.TOTALPRICE</fields>
        <relatedList>Quotes</relatedList>
    </relatedLists>
    <showEmailCheckbox>false</showEmailCheckbox><showHighlightsPanel>false</showHighlightsPanel><showInteractionLogPanel>false</showInteractionLogPanel>
    <showRunAssignmentRulesCheckbox>false</showRunAssignmentRulesCheckbox><showSubmitAndAttachButton>false</showSubmitAndAttachButton>
</Layout>
```
```xml
<!-- FlexiPage:Store_Visit : template recordHomeSingleColTemplateDesktop; header = highlights panel + stage path; tabset = Details (active) + Store Check -->
<FlexiPage xmlns="http://soap.sforce.com/2006/04/metadata">
    <flexiPageRegions><itemInstances><componentInstance>
        <componentInstanceProperties><name>collapsed</name><value>false</value></componentInstanceProperties>
        <componentInstanceProperties><name>enableActionsConfiguration</name><value>false</value></componentInstanceProperties>
        <componentInstanceProperties><name>enableActionsInNative</name><value>false</value></componentInstanceProperties>
        <componentInstanceProperties><name>hideChatterActions</name><value>false</value></componentInstanceProperties>
        <componentInstanceProperties><name>numVisibleActions</name><value>3</value></componentInstanceProperties>
        <componentName>force:highlightsPanel</componentName><identifier>force_highlightsPanel</identifier>
    </componentInstance></itemInstances>
    <itemInstances><componentInstance><componentName>lsc4ce:LifeSciStagePathContainer</componentName><identifier>lsc4ce_LifeSciStagePathContainer</identifier></componentInstance></itemInstances>
    <name>header</name><type>Region</type></flexiPageRegions>
    <flexiPageRegions><itemInstances><componentInstance><componentName>force:detailPanel</componentName><identifier>force_detailPanel</identifier></componentInstance></itemInstances><name>details</name><type>Facet</type></flexiPageRegions>
    <!-- The Store Check tab body is the standard Store Check record-page component (listed as "Store Check" under Standard in Lightning App Builder) -->
    <flexiPageRegions><itemInstances><componentInstance><componentName>ls_storecheck:lsStoreCheckVisit</componentName><identifier>ls_storecheck_lsStoreCheckVisit</identifier></componentInstance></itemInstances><name>storeCheck</name><type>Facet</type></flexiPageRegions>
    <flexiPageRegions>
        <itemInstances><componentInstance>
            <componentInstanceProperties><name>active</name><value>true</value></componentInstanceProperties>
            <componentInstanceProperties><name>body</name><value>details</value></componentInstanceProperties>
            <componentInstanceProperties><name>title</name><value>Standard.Tab.detail</value></componentInstanceProperties>
            <componentName>flexipage:tab</componentName><identifier>detailsTab</identifier>
        </componentInstance></itemInstances>
        <itemInstances><componentInstance>
            <componentInstanceProperties><name>body</name><value>storeCheck</value></componentInstanceProperties>
            <componentInstanceProperties><name>title</name><value>Store Check</value></componentInstanceProperties>
            <componentName>flexipage:tab</componentName><identifier>storeCheckTab</identifier>
        </componentInstance></itemInstances>
        <name>tabs</name><type>Facet</type>
    </flexiPageRegions>
    <flexiPageRegions><itemInstances><componentInstance>
        <componentInstanceProperties><name>label</name><value>Tabs</value></componentInstanceProperties>
        <componentInstanceProperties><name>tabs</name><value>tabs</value></componentInstanceProperties>
        <componentName>flexipage:tabset</componentName><identifier>flexipage_tabset</identifier>
    </componentInstance></itemInstances><name>main</name><type>Region</type></flexiPageRegions>
    <masterLabel>Store Visit</masterLabel><sobjectType>Visit</sobjectType>
    <template><name>flexipage:recordHomeSingleColTemplateDesktop</name></template><type>RecordPage</type>
</FlexiPage>
```
```xml
<!-- CustomApplication:lsc4ce__lifeSciencesCommercial : ADD these two elements to the GET full app (keep every existing element). Scope = this profile + this record type only -->
<profileActionOverrides><actionName>View</actionName><content>Store_Visit</content><formFactor>Large</formFactor><pageOrSobjectType>Visit</pageOrSobjectType><recordType>Visit.Store_Check</recordType><type>Flexipage</type><profile><FIELD_REP_PROFILE></profile></profileActionOverrides>
<profileActionOverrides><actionName>View</actionName><content>Store_Visit</content><formFactor>Small</formFactor><pageOrSobjectType>Visit</pageOrSobjectType><recordType>Visit.Store_Check</recordType><type>Flexipage</type><profile><FIELD_REP_PROFILE></profile></profileActionOverrides>
```
```xml
<!-- Profile:<FIELD_REP_PROFILE> : creating Visit.Store_Check already added a layoutAssignments entry for this record type (Visit-Visit Layout) to every profile; in the GET full profile REPLACE that entry's layout with this one, never add a second entry for the same record type -->
<layoutAssignments><layout>Visit-Store Check Visit Record Page</layout><recordType>Visit.Store_Check</recordType></layoutAssignments>
```
```xml
<!-- LifeSciConfigCategory:ObjectRecordTypeRoutingConfiguration (Tooling sObject, Speed rule 2) -->
<LifeSciConfigCategory xmlns="http://soap.sforce.com/2006/04/metadata"><category>ObjectRecordTypeRoutingConfiguration</category><masterLabel>ObjectRecordTypeRoutingConfiguration</masterLabel><type>List</type></LifeSciConfigCategory>
```
- Category Tooling body: `{"DeveloperName":"ObjectRecordTypeRoutingConfiguration","MasterLabel":"ObjectRecordTypeRoutingConfiguration","Category":"ObjectRecordTypeRoutingConfiguration","Type":"List"}`.
- The desktop template is accepted for the Small (phone) override.

**9.6 Store_Check_Edit (required)**
```xml
<?xml version="1.0" encoding="UTF-8"?>
<LifeSciConfigRecord xmlns="http://soap.sforce.com/2006/04/metadata">
    <fieldValues><dataType>PICKLIST</dataType><fieldName>Action</fieldName><picklistValue>Edit</picklistValue></fieldValues>
    <fieldValues><dataType>PICKLIST</dataType><fieldName>RecordType</fieldName><picklistValue>Store_Check</picklistValue></fieldValues>
    <fieldValues><dataType>PICKLIST</dataType><fieldName>SObjectName</fieldName><picklistValue>Visit</picklistValue></fieldValues>
    <fieldValues><dataType>PICKLIST</dataType><fieldName>ComponentName</fieldName><picklistValue>LifeSciencesStandard</picklistValue></fieldValues>
    <isActive>true</isActive>
    <isOrgLevel>true</isOrgLevel>
    <lifeSciConfigCategory>ObjectRecordTypeRoutingConfiguration</lifeSciConfigCategory>
    <masterLabel>Store Check Edit</masterLabel>
</LifeSciConfigRecord>
```
- Without this record, Edit on a Store Check Visit does not open the Store Check experience. Exercised on the first saved Visit (Act 12).

**9.7 HCP (`In_Person`) + `Remote` routing (required)**
```xml
<!-- DeveloperName HCP_Visit_New -->
<LifeSciConfigRecord xmlns="http://soap.sforce.com/2006/04/metadata">
    <fieldValues><dataType>PICKLIST</dataType><fieldName>Action</fieldName><picklistValue>New</picklistValue></fieldValues>
    <fieldValues><dataType>PICKLIST</dataType><fieldName>RecordType</fieldName><picklistValue>In_Person</picklistValue></fieldValues>
    <fieldValues><dataType>PICKLIST</dataType><fieldName>SObjectName</fieldName><picklistValue>Visit</picklistValue></fieldValues>
    <fieldValues><dataType>PICKLIST</dataType><fieldName>ComponentName</fieldName><picklistValue>lsc4ce__LogAVisitAction</picklistValue></fieldValues>
    <isActive>true</isActive><isOrgLevel>true</isOrgLevel>
    <lifeSciConfigCategory>ObjectRecordTypeRoutingConfiguration</lifeSciConfigCategory>
    <masterLabel>HCP Visit New</masterLabel>
</LifeSciConfigRecord>
<!-- HCP_Visit_Edit (masterLabel "HCP Visit Edit"): identical with Action=Edit. Remote (masterLabel "Remote") and Remote_Edit (masterLabel "Remote Edit"): identical with RecordType=Remote and the matching Action. Do not copy the "HCP Visit" labels onto the Remote records. -->
```
- With routing on, an unmapped record type falls back to standard New/Edit and a legacy direct override bypasses routing; every record type needs both New and Edit. → FP-9.8
- Some Visit Decoupling behaviours (Account prefill on New Visit; Record Type editable after choosing the Account) differ by release; no step depends on them (Checkpoint 9 open item).

**9.8 Profile record-type visibility**
```xml
<Profile xmlns="http://soap.sforce.com/2006/04/metadata">
    <recordTypeVisibilities><recordType>Visit.In_Person</recordType><default>false</default><visible>true</visible></recordTypeVisibilities>
    <recordTypeVisibilities><recordType>Visit.Remote</recordType><default>false</default><visible>true</visible></recordTypeVisibilities>
    <recordTypeVisibilities><recordType>Visit.Store_Check</recordType><default>true</default><visible>true</visible></recordTypeVisibilities>
</Profile>
```
- One visible RT auto-routes (no picker); 2+ get the Select Visit Type screen (SC2; expect 3 offered). The set and default come from `REP_VISIT_RECORD_TYPES` / `REP_VISIT_DEFAULT_RT` (XML shows the default: all three, default `Store_Check`); include only the listed types.
- UI equivalent (one or the other, not both): Setup → Profiles → `<FIELD_REP_PROFILE>` → Record Type Settings (Visit).
- Duplicate-key query (Tooling, `GET …/tooling/query?q=`): `SELECT LifeSciConfigRecordId, FieldName, PicklistValue FROM LifeSciConfigFieldValue WHERE LifeSciConfigRecord.LifeSciConfigCategory.DeveloperName='ObjectRecordTypeRoutingConfiguration' AND LifeSciConfigRecord.IsActive=true AND FieldName IN ('SObjectName','RecordType','Action')`. Group the rows by `LifeSciConfigRecordId` (3 rows per record: 6 routing records = 18 rows after 9.7); build the key `SObjectName|RecordType|Action` per record; any key shared by two records is a duplicate, which fails 9.8: deactivate the newer record and re-run.
- Validation: the duplicate-key query above (zero duplicates); Admin Console → Entity Record Type Mapping shows the same table. Do not write a deliberate duplicate to test it.

**9.9 Quoted Order tab on the Store Check Visit (FlexiPage tab + layout `Quotes` related list; verified on iPad and web)**
(a) Find the Quote child relationship on Visit. The link field is `Quote.VisitId` (labelled "Related Store Visit"):
```text
GET /services/data/v<API_VER>/sobjects/Visit/describe
# childRelationships[] where childSObject = "Quote" and field = "VisitId" → relationshipName
```
(b) Web FlexiPage tab. `GET` `FlexiPage` / `Store_Visit` (written in 9.5), then add one facet and one tab to its existing tabset:
```xml
<flexiPageRegions>
    <itemInstances>
        <componentInstance>
            <componentInstanceProperties><name>parentFieldApiName</name><value>Visit.Id</value></componentInstanceProperties>
            <componentInstanceProperties><name>relatedListApiName</name><value><QUOTE_CHILD_RELATIONSHIP></value></componentInstanceProperties>
            <componentInstanceProperties><name>relatedListComponentOverride</name><value>NONE</value></componentInstanceProperties>
            <componentInstanceProperties><name>rowsToDisplay</name><value>10</value></componentInstanceProperties>
            <componentInstanceProperties><name>showActionBar</name><value>true</value></componentInstanceProperties>
            <componentName>force:relatedListSingleContainer</componentName>
            <identifier>quotedOrderRelatedList</identifier>
        </componentInstance>
    </itemInstances>
    <name>quotedOrder</name>
    <type>Facet</type>
</flexiPageRegions>
<!-- in the existing flexipage:tabset: add a flexipage:tab with title "Quoted Order" and body = quotedOrder -->
```
- `<QUOTE_CHILD_RELATIONSHIP>` is the value from (a), expected `Visit` (the API relationship name, used only in this FlexiPage `relatedListApiName`); the layout's related-list token is `Quotes` (used only in the 9.5 layout and (c)). They are different names for one relationship; do not swap them. With the 9.5 `Quotes` related list in place, the tab lists only this Visit's quotes, and **New** opens the quote form with Visit and Account for Quote pre-filled. If (a) returns nothing, use `Visit` and log an `instruction_gap` learning. 13.4 confirms the link.
- Add Quoted Order as the last tab of the tabset in the `GET` body (facets `details`, `storeCheck`, `quotedOrder`); do not rebuild the page. The web page for Store Check comes from the app's `profileActionOverrides` (9.5), else 9.9d.
- `PUT` the full page body (the `GET` body plus the facet and tab); the call touches only the page.

(c) Layout check. `GET` `Layout` / `Visit-Store Check Visit Record Page` and confirm it carries the `Quotes` related list written in 9.5 (`<relatedList>Quotes</relatedList>` with `QUOTE.NAME`, `QUOTE.STATUS`, `QUOTE.TOTALPRICE`). Missing (for example, layout saved from the editor after 9.5) → add the 9.5 `<relatedLists>` block to the full body and `PUT` it, then regenerate the cache (Act 10, or 10.8 if Act 10 ran). → FP-9.9
- The layout editor has no Quoted Order element or **Go to Quoted Order** button; the `Quotes` related list is the whole mechanism (the tab is empty on the iPad without it). `Quote.VisitId` is not a valid token (`Invalid related list:Quote.VisitId`).
- The **Create Quote From Visit** action (8.34) does not appear in the iPad visit ••• menu in this release (K13). The from-visit path is Quoted Order → **New**.

**9.10 subscriberTabs (FP-9.1 root cause)**

Elements to ADD to the `GET` full bodies (Write safety rule): in `CustomApplication:lsc4ce__lifeSciencesCommercial` `<subscriberTabs>standard-Visit</subscriberTabs>` (subscriber-owned, not the packaged `<tabs>` list); in `PermissionSet:<FIELD_REP_PS>` `<tabSettings><tab>standard-Visit</tab><visibility>Visible</visibility></tabSettings>`. Then the 9.10 checks.
- **Never** add `<tabs>standard-Visit</tabs>` to the managed app: `Cannot modify managed object: entity=TabSetMember, component=null, state=MANAGED_INSTALLED - tab`.
- Known lag: right after the write, `userNavItems`/`/tabs` may still omit Visit; not a failure, verify in an authenticated browser session.

**9.11 LifeSciStage lifecycle graph (12 rows + 3 shares)**

Guard, in order: (1) `SELECT Id, Name, SourceSystemIdentifier FROM LifeSciStagePath WHERE SourceSystemIdentifier = 'Visit_Store_Check' OR (Name = 'Store Check Visit Lifecycle' AND StageObjectRecordTypeId = '<ID:Visit.Store_Check>')` returns a row → reuse it: run the key backfill and read-back (Step details 8.18, *Stage record keys*), confirm the 3 shares, skip the rest. Another Active path already on the `Store_Check` record type with a different name → ⏸ STOP and show it (two active paths on one record type). (2) `SELECT Id, SourceSystemIdentifier FROM LifeSciStageObject WHERE ObjectName = 'Visit' ORDER BY CreatedDate LIMIT 1` returns a row → reuse it: drop the `obj` record, use its Id for every `<Id:obj>`, set its key to `Visit` only if empty, and drop `sObj` if the rep already has a share on it. An existing Visit stage object (for example from an admin-built Visit path) is not a reason to skip the Store Check path. (3) Run the collision check. Then send the five levels below in order, each as one sObject Collections call `POST /services/data/v<API_VER>/composite/sobjects` (`allOrNone=true`). `<Id:ref>` is the Id an earlier level's response returned for the record labelled `ref` (each level lists its labels in record order; the response returns the Ids in the same order). Read back each level before the next. When guard (2) reuses the Visit stage object, level 1 is empty and is skipped, so there are four calls. The calls are not one transaction: on a failure, re-run 9.11, which finds the rows created so far by `SourceSystemIdentifier` (guard and collision check), reuses them and sends only the missing ones. `<ID:Visit.Store_Check>` = `SELECT Id FROM RecordType WHERE SobjectType='Visit' AND DeveloperName='Store_Check'` (1 row); `<ID:FIELD_REP_USER>` = the rep's user Id (Act 4). Describe `Visit` first: `Status` must list `Planned`, `InProgress` and `Completed` (these are the `FieldValue`s below); any missing → stop and show the list.
Level 1 — the stage object — record order: `obj`:
```json
{"allOrNone": true, "records": [
 {"attributes":{"type":"LifeSciStageObject"},"Name":"Visit","ObjectName":"Visit","IsControlledByStagePath":true,"SourceSystemIdentifier":"Visit"}
]}
```
Level 2 — the path, both actions and the stage-object share (stage object Id) — record order: `path`, `aBegin`, `aEnd`, `sObj`:
```json
{"allOrNone": true, "records": [
 {"attributes":{"type":"LifeSciStagePath"},"Name":"Store Check Visit Lifecycle","LifeSciStageObjectId":"<Id:obj>","FieldApiName":"Status","StageObjectRecordTypeId":"<ID:Visit.Store_Check>","ScopeType":"Default","Parameters":"{}","Status":"Active","SourceSystemIdentifier":"Visit_Store_Check"},
 {"attributes":{"type":"LifeSciStageAction"},"Name":"BeginVisit","Label":"Begin Visit","Type":"Component","Parameters":"{\"componentConfiguration\":{\"name\":\"ls_storecheck:visitWorkflowAction\",\"parameters\":{\"status\":\"InProgress\",\"startGeoLocation\":\"true\"}}}","LifeSciStageObjectId":"<Id:obj>","SourceSystemIdentifier":"Visit_BeginVisit"},
 {"attributes":{"type":"LifeSciStageAction"},"Name":"EndVisit","Label":"End Visit","Type":"Component","Parameters":"{\"componentConfiguration\":{\"name\":\"ls_storecheck:visitWorkflowAction\",\"parameters\":{\"status\":\"Completed\",\"startGeoLocation\":\"false\"}}}","LifeSciStageObjectId":"<Id:obj>","SourceSystemIdentifier":"Visit_EndVisit"},
 {"attributes":{"type":"LifeSciStageObjectShare"},"ParentId":"<Id:obj>","UserOrGroupId":"<ID:FIELD_REP_USER>","AccessLevel":"Read","RowCause":"Manual"}
]}
```
Level 3 — the three values (path Id) and both action shares (action Ids) — record order: `vPl`, `vIp`, `vCo`, `sBegin`, `sEnd`:
```json
{"allOrNone": true, "records": [
 {"attributes":{"type":"LifeSciStageValue"},"Name":"Planned","FieldValue":"Planned","LifeSciStagePathId":"<Id:path>","SourceSystemIdentifier":"PathNode_Visit_Planned"},
 {"attributes":{"type":"LifeSciStageValue"},"Name":"In Progress","FieldValue":"InProgress","LifeSciStagePathId":"<Id:path>","SourceSystemIdentifier":"PathNode_Visit_InProgress"},
 {"attributes":{"type":"LifeSciStageValue"},"Name":"Completed","FieldValue":"Completed","LifeSciStagePathId":"<Id:path>","SourceSystemIdentifier":"PathNode_Visit_Completed"},
 {"attributes":{"type":"LifeSciStageActionShare"},"ParentId":"<Id:aBegin>","UserOrGroupId":"<ID:FIELD_REP_USER>","AccessLevel":"Read","RowCause":"Manual"},
 {"attributes":{"type":"LifeSciStageActionShare"},"ParentId":"<Id:aEnd>","UserOrGroupId":"<ID:FIELD_REP_USER>","AccessLevel":"Read","RowCause":"Manual"}
]}
```
Level 4 — the three operations (value Ids, stage object Id) — record order: `opPl`, `opIp`, `opCo`:
```json
{"allOrNone": true, "records": [
 {"attributes":{"type":"LifeSciStageOperation"},"Name":"Visit Planned","LifeSciStageValueId":"<Id:vPl>","LifeSciStageObjectId":"<Id:obj>","Type":"WorkflowPath","Priority":1,"CanCreate":true,"CanEdit":true,"CanDelete":true,"SourceSystemIdentifier":"Context_Visit_Planned"},
 {"attributes":{"type":"LifeSciStageOperation"},"Name":"Visit In Progress","LifeSciStageValueId":"<Id:vIp>","LifeSciStageObjectId":"<Id:obj>","Type":"WorkflowPath","Priority":1,"CanCreate":true,"CanEdit":true,"CanDelete":false,"SourceSystemIdentifier":"Context_Visit_InProgress"},
 {"attributes":{"type":"LifeSciStageOperation"},"Name":"Visit Completed","LifeSciStageValueId":"<Id:vCo>","LifeSciStageObjectId":"<Id:obj>","Type":"WorkflowPath","Priority":1,"CanCreate":false,"CanEdit":false,"CanDelete":false,"SourceSystemIdentifier":"Context_Visit_Completed"}
]}
```
Level 5 — the two operation-action links (operation and action Ids) — record order: `lBegin`, `lEnd`:
```json
{"allOrNone": true, "records": [
 {"attributes":{"type":"LifeSciStageOperationAction"},"Name":"Planned - Begin Visit","LifeSciStageOperationId":"<Id:opPl>","LifeSciStageActionId":"<Id:aBegin>","DisplayOrder":1,"SourceSystemIdentifier":"ContextAction_Visit_Planned_BeginVisit"},
 {"attributes":{"type":"LifeSciStageOperationAction"},"Name":"In Progress - End Visit","LifeSciStageOperationId":"<Id:opIp>","LifeSciStageActionId":"<Id:aEnd>","DisplayOrder":1,"SourceSystemIdentifier":"ContextAction_Visit_InProgress_EndVisit"}
]}
```

- Flags: Planned = create/edit/delete true; In Progress = edit only (blocks delete); Completed = all false. If iPad Begin Visit (12.5–12.6) fails to change the status, check the `Parameters` keys (`status`, `startGeoLocation`) first and log an `instruction_gap` learning.
- The path endpoint returns the action `Name` (`BeginVisit`) as `label`. Read the iPad button text in 12.5: if it reads "BeginVisit", set the action's `Name` to `Begin Visit`, batch a regeneration (10.8) and re-check; if it still differs, `PASSED_WITH_NOTES` + `KNOWN_LIMITATION`.
- `LifeSciStageObject` and `LifeSciStageAction` have **Private** internal sharing: the 3 manual shares are mandatory or `<FIELD_REP_USER>` sees "We couldn't load the workflow path for this record" (FP-9.3).
- **Begin Visit is non-functional on web** (FP-9.4): the component never emits the completion event (spinner, no DML, no error). Do not attempt it on web; it works on iPad (Acts 11–12).

**9.12–9.13 Assortment / AssortmentProduct / StoreAssortment / AssessmentTaskDefinition**
```json
// 9.12 call 1: POST /services/data/v<API_VER>/sobjects/Assortment ; <TODAY> = today's date (YYYY-MM-DD)
{"Name":"<ASSORTMENT>","UsageType":"StoreCheck","StartDate":"<TODAY>"}
// 9.12 call 2: POST /services/data/v<API_VER>/composite/sobjects with the Assortment Id; one AssortmentProduct per <PRODUCT_n> (IsRequired true only for <PRIORITY_PRODUCTS>), one StoreAssortment per <STORE_n>; more than 200 records → a second call
{"allOrNone": true, "records": [
 {"attributes":{"type":"AssortmentProduct"},"AssortmentId":"<ID:ASSORTMENT>","ProductId":"<ID:PRODUCT_1>","IsRequired":<true if PRODUCT_1 is in PRIORITY_PRODUCTS, else false>},
 {"attributes":{"type":"StoreAssortment"},"AssortmentId":"<ID:ASSORTMENT>","AccountId":"<ID:STORE_1>","StartDate":"<TODAY>"}
]}
// Idempotent form: query Assortment by Name, AssortmentProduct by (AssortmentId, ProductId) and StoreAssortment by (AssortmentId, AccountId) first and send only the missing rows (existing Assortment: skip call 1 and use its Id)
// 9.13: POST /services/data/v<API_VER>/composite/sobjects
{"allOrNone": true, "records": [
 {"attributes":{"type":"AssessmentTaskDefinition"},"Name":"Availability Audit","TaskType":"InventoryCheck"},
 {"attributes":{"type":"AssessmentTaskDefinition"},"Name":"Primary Display","TaskType":"PlanogramCheck"},
 {"attributes":{"type":"AssessmentTaskDefinition"},"Name":"Secondary Display","TaskType":"PlanogramCheck"}
]}
```
- Reuse the Act 7 `<PRODUCT_n>` records; no parallel Product2 fixture.
- `TaskType`: Availability Audit = `InventoryCheck`, Primary Display = `PlanogramCheck`, Secondary Display = `PlanogramCheck` (`SECONDARY_DISPLAY_TASK_TYPE`). Described values: `InventoryCheck`, `PlanogramCheck`, `ConductInStoreSurveys`, `Other`. Value not in the described list → stop and show the list. Tab columns come from the junctions (9.18), not `TaskType`.

**9.14–9.16 AssessmentIndicatorDefinition — full 22-indicator set**

The `DataType` picklist offers `Number`, `Boolean`, `DateTime`, `String`, `Decimal`, `Picklist`, `Currency`: there is **no `Text`, `Date` or `Photo`/`Image`** (use `String` for text, `DateTime` for dates). **Before the first insert**, send `GET …/sobjects/AssessmentIndicatorDefinition/describe` and record the `DataType` and `AssessmentKpi` values in the manifest; if `NoStock`, `StockQuantity` or `Facing` is not in the `AssessmentKpi` list (or a table `DataType` is not in the `DataType` list), stop and show the described list; `DataType` is required and not updatable (wrong value → delete and recreate, FP-9.6). **Photo and Verified are modeled outside the indicator object** (Photo = task-level image-capture control, sync in 10.1a; Verified = UI checkbox cleared after Save & Close): exactly 22 rows.

| Task | Indicator (`Name`) | `DataType` | Default Comparison Rule | `AssessmentKpi` |
|---|---|---|---|---|
| Availability Audit | No Stock | Boolean | n/a | `NoStock` |
| Availability Audit | Stock Count | Number | GreaterThanOrEqualsTo | `StockQuantity` |
| Availability Audit | Out-of-Stock Reason | Picklist | n/a | none |
| Availability Audit | Days of Cover | Number | n/a | none |
| Availability Audit | Distribution Status | Picklist | n/a | none |
| Availability Audit | Backroom Stock On-Hand | Number | GreaterThanOrEqualsTo | none |
| Availability Audit | Shelf Price | Currency | n/a | none |
| Availability Audit | Last Restock Date | `DateTime` (no `Date` value; see the rule below) | n/a | none |
| Primary Display | Facing | Number | n/a | `Facing` |
| Primary Display | Primary Location Present | Picklist | n/a | none |
| Primary Display | Share of Shelf (%) | Number | GreaterThanOrEqualsTo | none |
| Primary Display | Position | Picklist | n/a | none |
| Primary Display | Planogram Compliance | Picklist | n/a | none |
| Primary Display | Price Tag Display | Picklist | n/a | none |
| Primary Display | Adjacency Compliance | Picklist | n/a | none |
| Secondary Display | Secondary Display | Picklist | n/a | none |
| Secondary Display | Display Location | Picklist | n/a | none |
| Secondary Display | POSM | Picklist | n/a | none |
| Secondary Display | POSM Condition | Picklist | n/a | none |
| Secondary Display | Promotional Price Display | Picklist | n/a | none |
| Secondary Display | Promotional Price Value | Currency | n/a | none |
| Secondary Display | Secondary Display Units | Number | n/a | none |

- Primary Location Present, Planogram Compliance, Adjacency Compliance, Secondary Display and Promotional Price Display are `Picklist`, not `Boolean`, so that "Not Applicable" can be recorded. Do not switch them.
- Last Restock Date: `RetailStoreKpi` has only a date-time target slot and no target is set for this column (9.19). Rule: `RESTOCK_DATE_TARGET = yes` → `DateTime`; otherwise `Date` if the describe offers it, else `DateTime`. The standard `DataType` list is Number, Boolean, DateTime, String, Decimal, Picklist, Currency (no `Date`), so the result is `DateTime` in both cases unless the describe lists `Date`.
- `AssessmentKpi` is set only on No Stock (`NoStock`), Stock Count (`StockQuantity`) and **Facing** (`Facing`, exact match); `DefaultComparisonRule` = `GreaterThanOrEqualsTo` only on Stock Count, Backroom Stock On-Hand and Share of Shelf (%). Spell `Share of Shelf (%)` identically in the 9.18 lookups.
- On the iPad all 22 columns render across the three tabs (8 / 7 / 7); Act 12 checks the Availability Audit tab (8 indicators plus Photo) first for truncated or missing columns, and whether "Not Applicable" shows pre-selected (9.17 stores no default).
- Anomalies filter (SC10): not exercised here. In Act 12 enter a Stock Count below target and open Filters → Anomalies: product listed → `PASSED`; not listed → `PASSED_WITH_NOTES` + `KNOWN_LIMITATION`. Do not change indicator definitions to force it.
- Request shape: one `POST …/composite/sobjects` (`allOrNone=true`) with one record per table row (all 22 fit one call), idempotent by `Name` (send only names not yet present):
```json
{"allOrNone": true, "records": [
 {"attributes":{"type":"AssessmentIndicatorDefinition"},"Name":"Stock Count","DataType":"Number","AssessmentKpi":"StockQuantity","DefaultComparisonRule":"GreaterThanOrEqualsTo"},
 {"attributes":{"type":"AssessmentIndicatorDefinition"},"Name":"Facing","DataType":"Number","AssessmentKpi":"Facing"}
]}
```

**9.17 AssessmentIndDefinedValue — default picklist values (`STORE_CHECK_COLUMNS` = `default`)**

| Indicator | Default ordered values (`STORE_CHECK_COLUMNS` default set) |
|---|---|
| Out-of-Stock Reason | Out of Stock – Supplier; Out of Stock – Backroom Only; Discontinued; Not Applicable |
| Distribution Status | Fully Distributed; Partially Distributed; Not Distributed |
| Primary Location Present | Yes; No; Not Applicable |
| Position | Eye Level; Above Eye Level; Below Eye Level; End Cap; Not Applicable |
| Planogram Compliance | Compliant; Partially Compliant; Non-Compliant; Not Applicable |
| Price Tag Display | Correct; Incorrect; Missing; Not Applicable |
| Adjacency Compliance | Compliant; Non-Compliant; Not Applicable |
| Secondary Display | Yes; No; Not Applicable |
| Display Location | Front of Store; End Cap; Checkout; Aisle; Not Applicable |
| POSM | Shelf Talker; Header Card; Floor Decal; None; Not Applicable |
| POSM Condition | Good; Damaged; Missing; Not Applicable |
| Promotional Price Display | Yes; No; Not Applicable |

- A row carries `Value` and `SequenceNumber` only; **there is no default flag** (no `IsDefault`) on it, the indicator or the junction. Load each list in table order.

**9.18 AssessmentTaskIndDefinition** — one junction per indicator (22 total), `DisplayOrder` as listed per task (Availability Audit: No Stock, Stock Count, Out-of-Stock Reason, Days of Cover, Distribution Status, Backroom Stock On-Hand, Shelf Price, Last Restock Date; Primary Display: Primary Location Present, Facing, Share of Shelf (%), Position, Planogram Compliance, Price Tag Display, Adjacency Compliance; Secondary Display: Secondary Display, Display Location, POSM, POSM Condition, Promotional Price Display, Promotional Price Value, Secondary Display Units), `IsExcluded=false`.
- `DisplayOrder` 1..N on each task's junctions sets the column order. If Act 12 shows a different order, record it in the Gap journal and continue; do not rebuild the junctions.

**9.19 RetailStoreKpi**
```json
// Per assortment product: <ID:AssortmentProduct> = AssortmentProduct.Id of (<ASSORTMENT>, product); <ID:StockCountInd> = SELECT Id FROM AssessmentIndicatorDefinition WHERE Name = 'Stock Count'; <STOCK_TARGET> = the Stock Count integer from TARGETS
// KpiType: Stock Count = Inventory; Facing = Facing (describe KpiType first; a value not listed -> stop and show the list). CustomContextId = the Assortment Product. Target in the typed field by DataType (9.19 row)
// POST /services/data/v<API_VER>/composite/sobjects
{"allOrNone": true, "records": [
 {"attributes":{"type":"RetailStoreKpi"},"KpiType":"Inventory","AssessmentIndDefinitionId":"<ID:StockCountInd>","CustomContextId":"<ID:AssortmentProduct>","ProductId":"<ID:PRODUCT_n>","StartDate":"<TODAY>","TargetIntegerValue":<STOCK_TARGET>}
]}
```
- `KpiType` offers `Facing`, `ShareOfShelf`, `OutOfStock`, `Revenue`, `Price`, `Inventory`; describe it before insert; if `Inventory` or `Facing` is not listed, stop and show the list (9.19 never runs with a guessed value). For Facing add a record with `KpiType='Facing'`, `AssessmentIndDefinitionId` = the Facing indicator and `TargetIntegerValue` = the Facing target from `TARGETS` (recommended 20).
- `TARGETS` is never left empty (Stock Count needs a target for the KPI check and the Act 12 anomaly test): empty in 9.in → apply the default and tell the customer.
- The other 6 numeric/currency indicators (Days of Cover, Backroom Stock On-Hand, Shelf Price, Share of Shelf %, Promotional Price Value, Secondary Display Units) need a `KpiType` value. Rule: Stock Count → `Inventory` and Facing → `Facing` are fixed. For any other indicator in `<TARGETS>`, use its `KPI_TYPE_MAP` value if that value is in the described `KpiType` list. Otherwise skip that target, mark it in the manifest and log an `unexpected_value` learning; never insert a guessed value.
- `RetailStoreKpi` targets are **assortment-level, not store-level**: use separate assortments if `<TARGETS>` must vary per store.

**9.20 ActionPlanTemplate**

Per template, in this order (`…` = `/services/data/v<API_VER>`). `UniqueName` = the task name with spaces replaced by `_`: `Availability_Audit`, `Primary_Display`, `Secondary_Display`; item `UniqueName` = that + `_Item`; template `Name` = the task name.
1. `POST …/sobjects/ActionPlanTemplate` `{"Name":"<task name>","UniqueName":"<UniqueName>","ActionPlanType":"LSStoreCheck","TargetEntityType":"Visit","IsAdHocItemCreationEnabled":false}`. The platform auto-creates a Draft `ActionPlanTemplateVersion`.
2. `GET …/query?q=SELECT Id, Status FROM ActionPlanTemplateVersion WHERE ActionPlanTemplateId = '<template Id>'` → exactly one row, `Draft`. Anything else: stop, FP-9.7. **Never** `POST` a version: a second row is the known defect below.
3. `POST …/sobjects/ActionPlanTemplateItem` `{"Name":"<task name>","UniqueName":"<UniqueName>_Item","ActionPlanTemplateVersionId":"<version Id>","ItemEntityType":"AssessmentTask","DisplayOrder":1,"IsRequired":false}`.
4. `POST …/composite/sobjects` (`allOrNone: true`) with the two item values:
   ```json
   {"allOrNone": true, "records": [
     {"attributes": {"type": "ActionPlanTemplateItemValue"}, "Name": "Name", "ActionPlanTemplateItemId": "<item Id>", "ItemEntityFieldName": "AssessmentTask.Name", "ValueLiteral": "<task name>"},
     {"attributes": {"type": "ActionPlanTemplateItemValue"}, "Name": "AssessmentTaskDefinitionId", "ActionPlanTemplateItemId": "<item Id>", "ItemEntityFieldName": "AssessmentTask.AssessmentTaskDefinitionId", "ValueLiteral": "<AssessmentTaskDefinition Id>"}
   ]}
   ```
5. `PATCH …/sobjects/ActionPlanTemplateVersion/<version Id>` `{"Status":"Final"}`. The item and both values go in **before** this call.
6. `POST …/sobjects/ActionPlanTemplateAssignment` `{"ActionPlanTemplateVersionId":"<version Id>","AssociatedObjectId":"<StoreAssortment Id>"}`.

Read back after 6: one version row, `Final`, one item, two values, one assignment. Save each response under `<run>/artifacts/9.20/`.
- **Partial run.** The six calls are not one transaction. On a re-run, query by `UniqueName` and resume at the first missing record: a template with one `Draft` version gets its missing item or values (matched by `UniqueName` and `Name`), then step 5 and 6; a `Final` version without an assignment gets step 6 only. A template with more than one version row is not reused: leave it unassigned and apply FP-9.7.
- Known defect: a template's `Status` is computed from **all** its version rows, including soft-deleted ones. With more than one, **Begin Store Check** breaks on the iPad; the extra row cannot be deleted (`ENTITY_IS_DELETED`). Workaround: leave the broken template unassigned, create a new one with a new `UniqueName`, assign that. → FP-9.7
- Repeat for Primary Display and Secondary Display (one task per template, each with exactly one version row).
- Assign each version to the `StoreAssortment` (one per store), not the Assortment; set `Name=<task name>` on the template.
- `Final` templates are immutable: to change items, create a new template.

**9.20a Org-wide sharing (Public Read Only, internal)**

For each of the three objects, one at a time: `GET /headless/metadata?type=CustomObject&fullName=<Object>` (saved as `.pre`), set `<sharingModel>Read</sharingModel>` in that body and `PUT` the full body. `<CustomObject xmlns="http://soap.sforce.com/2006/04/metadata"><sharingModel>Read</sharingModel></CustomObject>` shows only the element that changes; it is not the body to send.
- Only `sharingModel` changes; external stays Private. The `GET` copies are the pre-change copies (`.pre`): undo only on the customer's request, by `PUT`ting them back. The `EntityDefinition` query in the row is the pass rule. The explicit shares in 9.21 and 9.22 stay harmlessly.

**9.21 Runtime shares** — `ActionPlanTemplateShare`, `AssortmentShare`, `AssessmentTaskDefinitionShare`, `RetailStoreKpiShare`, all `AccessLevel='Read'`, `RowCause='Manual'`, to `<FIELD_REP_USER>`. Count = 1 per template + 1 per assortment + 1 per task definition (omitted after an approved 9.20a) + 1 per `RetailStoreKpi`. For 3 templates, 1 assortment, 3 task definitions, 3 products with two targets each: **10 after an approved 9.20a (3 + 1 + 6), 13 when declined (3 + 1 + 3 + 6)**.
- **Indicator definitions stay editable by the rep (`KNOWN_LIMITATION` K15).** The packaged `IndustriesVisit` permission set grants ModifyAll on both objects, overriding sharing whatever the 9.20a default. Record a note and continue. Runs only when `MUTE_INDICATOR_EDIT = yes` (default `no`, asked at 9.21: "Should indicator definitions be read-only for reps before go-live?"; recommended: accept K15 for the pilot) and the **C14 check ([Irreversible-action consent list](irreversible-action-consent-list.md))** passes. If yes: a permission set group with that set plus a muting set turning ModifyAll off for both objects; never edit the packaged set *(unverified — fallback: if the muted group does not remove Edit, keep the limitation as accepted and record it)*.

**9.22 Product Territory Availability**
```json
// POST /services/data/v<API_VER>/composite/sobjects: one PTA per assortment product
{"allOrNone": true, "records": [
 {"attributes":{"type":"ProductTerritoryAvailability"},"ProductId":"<ID:PRODUCT_n>","TerritoryId":"<ID:TERRITORY>","AlignmentType":"Territory Inclusion","Purpose":"Visit","UsageType":"LifeSciences","Status":"Queued"}
]}
// The platform synchronously flips Status -> Active and auto-generates the matching ProductTerrDtlAvailability row.
// Then SELECT Id, RelatedProduct2Id FROM ProductTerrDtlAvailability WHERE TerritoryId = '<ID:TERRITORY>' and POST 1 ProductTerritoryAvailabilityShare + 1 ProductTerrDtlAvailabilityShare per product the same way (ParentId, UserOrGroupId = <ID:FIELD_REP_USER>, AccessLevel Read, RowCause Manual)
```
- Territory membership alone does **not** grant PTA/PTDA access; with a Private default both shares are required. After an approved 9.20a the PTA share is optional; keep the PTDA share (that object's default cannot be changed by a metadata write).
- `ProductTerrDtlAvailability` has no status column: active = `IsActive=true`. For 3 products: 3 PTA Active, 3 PTDA `IsActive`, 6 Read shares (3 after an approved 9.20a); rep Read on all, Edit on none.

**9.25 Store Account page and its business-account assignment**
```xml
<!-- FlexiPage lsc4ce_Store_Account_Record (POST as-is) -->
<FlexiPage xmlns="http://soap.sforce.com/2006/04/metadata">
  <flexiPageRegions><itemInstances><componentInstance>
    <componentInstanceProperties><name>collapsed</name><value>false</value></componentInstanceProperties>
    <componentInstanceProperties><name>enableActionsConfiguration</name><value>false</value></componentInstanceProperties>
    <componentInstanceProperties><name>enableActionsInNative</name><value>false</value></componentInstanceProperties>
    <componentInstanceProperties><name>hideChatterActions</name><value>false</value></componentInstanceProperties>
    <componentInstanceProperties><name>numVisibleActions</name><value>3</value></componentInstanceProperties>
    <componentName>force:highlightsPanel</componentName><identifier>force_highlightsPanel</identifier>
  </componentInstance></itemInstances><name>header</name><type>Region</type></flexiPageRegions>
  <flexiPageRegions><itemInstances><componentInstance><componentName>force:detailPanel</componentName><identifier>force_detailPanel</identifier></componentInstance></itemInstances><name>details</name><type>Facet</type></flexiPageRegions>
  <flexiPageRegions><itemInstances><componentInstance><componentName>force:relatedListContainer</componentName><identifier>force_relatedListContainer</identifier></componentInstance></itemInstances><name>related</name><type>Facet</type></flexiPageRegions>
  <flexiPageRegions>
    <itemInstances><componentInstance>
      <componentInstanceProperties><name>active</name><value>true</value></componentInstanceProperties>
      <componentInstanceProperties><name>body</name><value>details</value></componentInstanceProperties>
      <componentInstanceProperties><name>title</name><value>Standard.Tab.detail</value></componentInstanceProperties>
      <componentName>flexipage:tab</componentName><identifier>detailsTab</identifier>
    </componentInstance></itemInstances>
    <itemInstances><componentInstance>
      <componentInstanceProperties><name>body</name><value>related</value></componentInstanceProperties>
      <componentInstanceProperties><name>title</name><value>Standard.Tab.relatedLists</value></componentInstanceProperties>
      <componentName>flexipage:tab</componentName><identifier>relatedTab</identifier>
    </componentInstance></itemInstances>
    <name>tabs</name><type>Facet</type>
  </flexiPageRegions>
  <flexiPageRegions><itemInstances><componentInstance>
    <componentInstanceProperties><name>label</name><value>Tabs</value></componentInstanceProperties>
    <componentInstanceProperties><name>tabs</name><value>tabs</value></componentInstanceProperties>
    <componentName>flexipage:tabset</componentName><identifier>flexipage_tabset</identifier>
  </componentInstance></itemInstances><name>main</name><type>Region</type></flexiPageRegions>
  <masterLabel>Store Account Record</masterLabel><sobjectType>Account</sobjectType>
  <template><name>flexipage:recordHomeSingleColTemplateDesktop</name></template><type>RecordPage</type>
</FlexiPage>

<!-- merge into the GET body of CustomApplication lsc4ce__lifeSciencesCommercial -->
<profileActionOverrides>
  <actionName>View</actionName>
  <content>lsc4ce_Store_Account_Record</content>
  <formFactor>Large</formFactor>
  <pageOrSobjectType>Account</pageOrSobjectType>
  <recordType>Account.Business_Account</recordType>
  <type>Flexipage</type>
  <profile><FIELD_REP_PROFILE></profile>
</profileActionOverrides>
```
- Use the **standard tab titles** (`Standard.Tab.detail`, `Standard.Tab.relatedLists`), never `{!$Label.…}` (custom labels are not shipped to the iPad). After the `POST`, `GET` the page and confirm both are standard tokens; else `PUT` it again with them.
- `GET` the app first and merge (Write safety rule); leave the app-level Account override (`lsc4ce__AccountHCP`) untouched (Person Accounts). Write the page before the app; `GET` the app afterwards as the new baseline.

### End State

| Area | End state | Where to see it | Verified by |
| :---- | :---- | :---- | :---- |
| Store Check enabled | `IndustriesSettings.enableStoreCheck=true` | Setup → Salesforce Go → Store Check | Settings metadata read-back |
| Visit record types | `In_Person`, `Remote` (created in 9.4b when absent), `Store_Check` all active; `Visit.Channel` has the 9.4a values | Object Manager → Visit → Record Types | Data API `RecordType` query + `Channel` describe |
| Routing table | 6 `LifeSciConfigRecord` rows (HCP New/Edit, Remote New/Edit, Store Check New/Edit), no duplicate `(RecordType, Action)` keys, no legacy direct override on Visit New/Edit | Life Sciences Admin Console → Entity Record Type Mapping | Tooling query + Admin Console review |
| Profile routing | `<FIELD_REP_PROFILE>` sees RT picker (multi-RT) or auto-routes (single-RT) | New Visit flow as `<FIELD_REP_USER>` | SC2 check |
| Visit page | Store Check Visit record page with its tabs plus a Quoted Order tab (from the 9.5 `Quotes` related list); Quoted Order → New starts a visit-linked quote (13.2). Web `Store_Visit` per 9.9d; `All_Visit` list view columns per 9.22a | Visit record, Store_Check RT | FlexiPage + layout `GET`; render check in 13.2 |
| Web nav | `standard-Visit` visible to `<FIELD_REP_USER>` in `lsc4ce__lifeSciencesCommercial`; `<FIELD_REP_PS>` keeps its label, permissions and the rep's assignment | Authenticated browser session | `subscriberTabs` + `tabSettings` read-back, pre/post counts, `PermissionSetAssignment` query |
| Lifecycle path | Planned → In Progress → Completed with Begin/End Visit (web Begin Visit non-functional: iPad only); delete blocked while In Progress; disposable Visit gone; temporary permission set unassigned (it stays, reported at Checkpoint 9) | Visit record page | Path-association endpoint on the 9.11a Visit + browser check |
| Store Check tabs | 3 sub-tabs (Availability Audit, Primary Display, Secondary Display), 22 indicator columns, category grouping, Out of Stock/Priority filters live, Anomalies not exercised (Act 12) | Store Check tab on an In-Progress Visit (iPad, Act 12) | Definition-graph query + iPad check |
| Targets | `RetailStoreKpi` targets per `<TARGETS>` for Stock Count (`TargetIntegerValue`) and Facing (`TargetIntegerValue`) on every assortment product; other indicators only via `KPI_TYPE_MAP` | `RetailStoreKpi` records | SOQL query |
| Access | `<FIELD_REP_USER>` has Read (not Edit) on every Private parent row in the definition graph, stage graph, and PTA/PTDA. Known outcome: Edit remains on indicator definitions and defined values | `UserRecordAccess` | SOQL query |
| Rep FLS, Store Account page, photo access | `<FIELD_REP_PS>`: Read on `Quote.GrandTotal`, Read + Edit on `QuoteLineItem.AdditionalFreeItemQty` (9.24), Read/Create/Edit on `Image` (9.26); `lsc4ce_Store_Account_Record` assigned to `Account.Business_Account` for `<FIELD_REP_PROFILE>` (9.25); QuickAction config records: org level false, no assignments (9.5a) | Field Level Security; app `profileActionOverrides` | `FieldPermissions` / `ObjectPermissions` queries; app `GET` |
| Mobile/offline config | Not built here: settings/`DbSchema` categories and the mobile cache belong to Act 10 | — | — |

### Checkpoint 9
Report: status (`PASSED` / `PASSED_WITH_NOTES` / `BLOCKED` / `FAILED` / `AWAITING_CUSTOMER_VALIDATION`), changed / reused / verified, where to see it, open items, actual duration; update the run manifest. Also report: (1) the 9.10 integrity check against `.pre`; (2) every `KNOWN_LIMITATION` taken (9.9 layout editor, SC8 deferral, K15, web Begin Visit, K26) and the 9.20a answer (C13 approved / declined); (3) the 8.34a result (`QUOTE_FROM_VISIT_SCOPE` applied, or `all`); (4) Act 12 carry-overs: Store Check sub-tabs and counts (SC8), column order versus `DisplayOrder` (9.18), whether "Not Applicable" is pre-selected, Begin Visit button text, Edit routing to Log a Visit, the Place type (ContactPointAddress) on the Visit form; (5) the unassigned temporary permission set `<PFX>Tmp_Visit_SC_RT` left by 9.11a. Ask: **"Act 9 is complete. Ready to continue to Act 10: Single mobile metadata generation?"**
