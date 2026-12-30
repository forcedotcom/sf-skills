<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Act 10 — Single mobile metadata generation

**Purpose.** Write every configuration record both Store Check and Quotes need for the iPad client — schemas, app/profile settings, and the Quotes tab entry — (Tooling per record; field sets via admin hand-off), then generate and verify the one mobile metadata cache the device will load. **Estimated duration:** about 35 agent minutes (dominated by asynchronous generation) + 5–10 human minutes (the 10.7a web check; 5–20 when 10.0a finds records another profile already uses) **Depends on:** Acts 1–9 (all configuration this cache packages, in particular Act 6 context, Act 7 catalog, price books and pricing, Act 8 Quote web config, Act 9 Store Check & Visit Decoupling)

### Story

Two parts must both succeed: synchronous configuration writes and an asynchronous generation request against a Connect REST endpoint. The admin creates only the **parent** `LifeSciMobileMetadataRecord` (`New`, then `ValidationCompleted`); the job walks it through `Loading`/`Processing` to `Active` and creates the rep-profile **child** itself (`Active`, carrying the cache document), normally in about 2 minutes. The runtime selects the `Active` record with the greatest `Name` (auto-number `LSMMR-…`). **The cache is a snapshot: any pricing, schema, settings, profile-tab, FLS or FlexiPage fix made after this Act (including in Acts 11–15) reaches the device only after a regeneration (a new parent, 10.3–10.7 again, batched — 10.8).**

Two failure modes give no error. A `DbSchema_*` record written without its pair (for example `DbSchema_QuoteLineItem` without `DbSchema_Pricebook2`) silently breaks a device screen (blank "Select Price Book"). And pricing files come back as empty `{}` unless the selectors line up: the org-wide Revenue Settings procedure (7.17), the profile-scoped `OrderProductViewsSettings.PricingProcedure` (8.10), the org-level `OrderProductViewsSettings` where 8.10b created one, and the `QuoteSettings_OrgLevel` binding to `lsc4ce_pricing_mobile_tpt` (8.14). The checks below are therefore positive checks.

### User Thread

| User Thread | Needed (features, settings, services) | Known Gaps |
| :---- | :---- | :---- |
| 🧑‍💼 Admin: "Make Quotes and Store Check show up on the iPad." 🤖 Agent: writes every schema and setting (Tooling per record; field sets via admin hand-off), generates one cache, verifies it and polls on a bound *(P1, P4)*. | Tooling API; `/headless/metadata`; `LifeSciConfigRecord`; Connect REST generate; `LifeSciMobileMetadataRecord` polling | Generation time is not controllable; the platform retries up to 600s×3. |
| 🧑‍💼 Admin: "Pricing isn't showing." 🤖 Agent: checks every pricing selector first *(P5)*, never calls the *download* action, and starts a fresh parent if generation stalls *(P3, P4)*. | `OrderProductViewsSettings` (profile-scoped, org-level), Revenue Settings org value, `QuoteSettings_OrgLevel` TPT binding; `ContentVersion` GET | A missing selector gives empty pricing files with no error. Re-posting generate against an `Active` or stuck parent errors. |

### Build steps

| # | Step | API / metadata name | Mechanism | Postcondition (query/check) | Idempotency (detect → reuse, else create) | Playbook |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 10.0a | Pre-check config-record name collisions | `LifeSciConfigRecord`, `LifeSciConfigAssignment` | Tooling: `SELECT DeveloperName, MasterLabel, IsOrgLevel, IsActive FROM LifeSciConfigRecord` and `SELECT LifeSciConfigRecordId, AssignedToId, AssignmentLevel FROM LifeSciConfigAssignment`; plus `SELECT LifeSciConfigRecordId, FieldName, DataType, HasBooleanValue, TextValue, IntegerValue, NumberValue, LongTextValue, DateValue, DateTimeValue, PicklistValue, UrlValue, PhoneValue, ObjectValue FROM LifeSciConfigFieldValue WHERE LifeSciConfigRecordId IN (<Ids of the names below>)` for the field diff (the value sits in the column that matches `DataType`; booleans are in `HasBooleanValue`); classify every `DeveloperName` that 10.1/10.1a will write, comparing names case-insensitively (`DBSchema_Image` and `DbSchema_Image` are the same schema) | Every target name is ([Speed rule 2](how-the-agent-runs-this-thread.md), *Existing records*): absent → create; written earlier in this run (its step record in the manifest lists the name) → 10.1 rule; present otherwise with a different payload → ⏸ STOP in the P5 format with the name, its current assignees and a field diff. On the customer's yes, first save the record's Tooling rows (`LifeSciConfigFieldValue` and `LifeSciConfigAssignment` for its Id) under `org-changes/backup/`, then change each differing row in place with `PATCH …/tooling/sobjects/LifeSciConfigFieldValue/<row Id>` (value column only) and add the rep assignment with one `POST …/tooling/sobjects/LifeSciConfigAssignment`. Adding the assignment keeps the existing assignees, so the other profile keeps the schema; what changes for that profile is the payload (`WhereSoql`, `Status`, `EnableDataUploadNotification`, `MandatoryFields`). To keep the other profile's payload, change no row and add only the rep assignment (as 10.1b does), and record which choice was made per record. A row the template has and the record lacks, or the reverse (for example a `MandatoryFields` list on the existing record; the 10.1 template has none), is added or removed only through the admin hand-off ([Speed rule 2](how-the-agent-runs-this-thread.md)). Present with the same payload → reuse, adding the rep assignment only | Read-only | — |
| 10.1 | Write the full profile-scoped configuration (Tooling per record; field sets via admin hand-off): every `DbSchema_*` `LifeSciConfigRecord` either feature needs, scoped to `<FIELD_REP_PROFILE>`, plus the org-level `ApplicationSettings_OrgLevel`, `ProfileBasedAppSettings_OrgLevel` and `StoreCheckSetting_OrgLevel` records, the two Store Check field sets (only `Store_Check_Attributes` is referenced; `AssortmentProductFieldSet` stays blank), and standard `Quote` tab visibility | `LifeSciConfigRecord` + `LifeSciConfigCategory` (Tooling API) + `FieldSet` + `Profile.tabVisibilities` (the field sets, and any record Tooling rejects, go in a Metadata-API-format ZIP with `package.xml` at the archive root, never source format — FP-8.14; `Custom-<FIELD_REP_PROFILE>` assignment on the profile-scoped records). Expected count = 53 `DbSchema_*` + 3 org-level = 56 `LifeSciConfigRecord`, + 4 categories + 2 field sets + 1 profile = **63 components** (61 without field sets): the agent writes 61 (56 records, 4 categories, the profile), and the 2 field sets are the admin hand-off part | **The agent builds every record body, and the hand-off `package.xml`, from Step details 10.1; nothing is shipped.** Every `DbSchema_*` body uses the same 12 field values (template in Step details): only `SObject` and `WhereSoql` vary, and the two settings-schema records differ as noted there. Write order: (1) the 4 categories, then the 56 records with their assignments and activation, through the Tooling API ([Speed rule 2](how-the-agent-runs-this-thread.md), *Config records through the Tooling API*), one composite call per record (about 1–2 min in all); (2) the rep profile's `tabVisibilities` by `PUT /headless/metadata` (Write safety rule); (3) the 2 field sets: **admin hand-off** ([Speed rule 2](how-the-agent-runs-this-thread.md)). Field sets have no agent write route (`/headless/metadata` rejects `FieldSet`, and Tooling `FieldSet` is not createable), so this is the only Metadata API deploy the admin runs in Act 10; say so plainly in the hand-off. The agent saves the field-set ZIP, plus any record Tooling rejected, under `<run>/artifacts/10.1/`, tells the admin what it holds and why (the device sync reads them, and the 10.3 generation needs them), waits for the admin to deploy it with their own Metadata API tool and report the deploy status and component count, then runs the read-back | Every Tooling call succeeded, the profile `PUT` returned 2xx, and the admin's hand-off reports `Succeeded` with its component count (2 field sets plus any rejected record); the agent's own check: Tooling `SELECT COUNT() FROM LifeSciConfigRecord WHERE DeveloperName IN (<the 56 names>) AND IsActive = true` = **56** (a lower count is the silent-drop signature → FP-10.7). Field sets can be proven only to exist (Tooling `FieldSet` has no `Metadata` column, and `/headless/metadata` cannot read `FieldSet`): the DeployRequest is `Succeeded` with 2 components, Tooling `SELECT DeveloperName FROM FieldSet WHERE DeveloperName IN ('Store_Check_Attributes','Store_Check_Fields')` returns both, and their columns show on the iPad Store Check grid (Act 12). The rep profile's `standard-Quote` tab is `DefaultOn` (it is `Hidden` on a fresh org because earlier Acts granted the tab through the permission set, and the mobile navigation reads the profile) | Detect: Tooling API query of `LifeSciConfigRecord` by `DeveloperName` for each target record (same read path as 8.10); reuse if MasterLabel + payload already match, else write it (10.0a rules) | → FP-8.14, FP-10.4, FP-10.7 |
| 10.1a | Photo sync configuration: four `DbSchema` records for the Store Check photo save (Image, ContentVersion, ContentDocument, ContentDocumentLink) | `LifeSciConfigRecord` `DbSchema_Image`, `DbSchema_ContentVersion`, `DbSchema_ContentDocument`, `DbSchema_ContentDocumentLink` (profile-scoped to `<FIELD_REP_PROFILE>`) | Tooling API as in 10.1 ([Speed rule 2](how-the-agent-runs-this-thread.md); rejected → a Metadata-API-format ZIP hand-off, package member and file name = the record's `DeveloperName`); bodies copied from the `DbSchema_RetailVisitKpi` template of 10.1 with the values in Step details 10.1a. Prerequisite: rep access to `Image` (9.26). `AttachmentsSupport = BACKGROUND` on all four, delta date field `SystemModstamp`. **Do not write a plain `DbSchema_ContentDocumentLink`** (no `WhereSoql`/`MandatoryFields`): it breaks the whole sync with `MALFORMED_QUERY`. Run this before 10.3 | All four read back through Tooling ([Speed rule 2](how-the-agent-runs-this-thread.md)): active, with the values below and the rep assignment. On the hand-off route: `Succeeded` with 4 of 4, and a record absent after `Succeeded` is the silent-drop signature (FP-10.7): ask the admin to deploy it once more, then stop `BLOCKED` if still absent. After 10.3–10.7 the four cache schemas are `Valid` and `db.json`/`sobjects.json` carry them (58 active `DbSchema_*` with 10.1b − 2 = **56**, see 10.7). First device photo on a Store Check indicator: the sync succeeds and the photo saves, and its JPEG is linked to its Image record on the server (query `ContentDocumentLink` for the Image Id; poll every 60 s, max 5 min, after one sync cycle). Other outcomes: sync fails with `MALFORMED_QUERY` → deactivate `DbSchema_ContentDocumentLink` only, batch a regeneration (10.8), record `PASSED_WITH_NOTES` + `KNOWN_LIMITATION` (photo file not uploaded); photo saves but no file link after 5 min → `PASSED_WITH_NOTES` + `KNOWN_LIMITATION` | Tooling query by `DeveloperName` → reuse if the values match; else create | FP-10.7 |
| 10.1b | Give the rep the `ProviderVisit` schema that web Log a Visit reads | `LifeSciConfigRecord` `DbSchema_ProviderVisit` (profile-scoped to `<FIELD_REP_PROFILE>`) | Tooling: `SELECT Id, DeveloperName, IsActive FROM LifeSciConfigRecord WHERE DeveloperName = 'DbSchema_ProviderVisit'`. **Present** (orgs with an earlier mobile setup often have it, assigned to another profile): save its Tooling rows (`LifeSciConfigFieldValue` and `LifeSciConfigAssignment` for its Id) under `org-changes/backup/`, then add the rep assignment with one `POST /services/data/v<API_VER>/tooling/sobjects/LifeSciConfigAssignment` `{"LifeSciConfigRecordId":"<Id>","AssignedToId":"<ID:FIELD_REP_PROFILE>","AssignmentLevel":"Profile"}` (as 10.1c); nothing else on the record changes. **Absent:** build it from the 10.1 data template with `SObject` = `ProviderVisit` and the `Visit` `WhereSoql` from Step details 10.1 (the value the existing record carries) and write it through the Tooling API as in 10.1 (if the write fails, or 10.7a still shows the "out of date" message after one regeneration, stop `BLOCKED` with the write result). Kept separate from 10.1 so the 63-component count holds. Skip only if the customer does not want reps to use web Log a Visit; then 10.7a records K26 as `PASSED_WITH_NOTES`. Run before 10.3 | Read-back: the record is active, and Tooling `SELECT AssignedToId FROM LifeSciConfigAssignment WHERE LifeSciConfigRecordId = '<Id>'` lists `<ID:FIELD_REP_PROFILE>` next to every assignee it had before. After 10.7, `sobjects.json` has `ProviderVisit` | Detect: rep assignment already present → reuse | FP-10.7 |
| 10.1c | Give the admin the same `DbSchema_*` assignments as the rep, so web In-Person / Remote load for the admin (only if `ADMIN_VISIT_ACCESS = yes`; otherwise record `skipped`) | `LifeSciConfigAssignment` (Tooling API) on each `DbSchema_*` record assigned to `<FIELD_REP_PROFILE>`, assigned to the `System Administrator` profile | Web Log a Visit (`lsc4ce__LAV`) reads the logged-in user's own cache (`Metadata<profile>` static resource), and the 10.4 generation builds one only for a profile assigned to `DbSchema_*` records; the admin profile has none, so without this the admin sees the K26 message. List the rep's rows: Tooling `SELECT LifeSciConfigRecordId, LifeSciConfigRecord.DeveloperName FROM LifeSciConfigAssignment WHERE AssignedToId = '<ID:FIELD_REP_PROFILE>' AND LifeSciConfigRecord.DeveloperName LIKE 'DbSchema_%'` (58 on a fresh org with 10.1b) and save it under `org-changes/backup/`. For each record not yet assigned to the admin: `POST /tooling/sobjects/LifeSciConfigAssignment` body `{"LifeSciConfigRecordId":"<record Id>","AssignedToId":"<ID:System Administrator profile>","AssignmentLevel":"Profile"}`; record each new Id (undo only with the customer: delete those rows, then regenerate). Do **not** add `<assignedTo>Custom-System Administrator</assignedTo>` to the record XML (it fails for a standard profile, as in 8.10a). Run after 10.1–10.1b and before 10.3. If Act 10 is already done, regenerate once through 10.8 | One new row per rep `DbSchema_*` row, none failed; a Tooling count of the admin's `DbSchema_*` rows equals the rep's. After 10.5: the job also creates a child for the admin profile, and the static resource `MetadataSystem_Administrator` exists and lists `sobjects/ProviderVisit/recordTypes/Master.json` and the Visit record types. Optional 👤 HUMAN look, as the admin: Visits → New → **In-Person** → Next opens the Visit Engagement form → **Cancel** | Detect: admin row already present for a record → skip that record | FP-9.10, FP-10.7 |
| 10.1d | Turn on Translation Workbench with an active language (web Log a Visit reads a translation file from the cache) | `LanguageSettings` (`enableTranslationWorkbench`); Translation Language Settings (Setup) | Read first: Tooling `SELECT Metadata FROM LanguageSettings` → `enableTranslationWorkbench`. Neither setting has a write route (`/headless/metadata` cannot read or write `LanguageSettings`; Tooling only reads it), so this is a 👤 HUMAN admin step in Setup: **Translation Language Settings** → **Enable** (if off) → **Add** → Language = English (or the reps' language), **Active** checked → **Save**. Disclose before the hand-off: org-wide setting. Run before 10.3 | Tooling `enableTranslationWorkbench` = `true`; after 10.5 the 10.7 ZIP contains `translations/<lang>.json` and the static resource `MetadataTranslations_<lang>` exists. Without it, web Log a Visit shows "Translation Language Settings for the required languages or the initial metadata cache are missing" after Act 10 even with 10.1b in place (K26) | Detect: workbench on and the language Active → `reused` | FP-10.7 |
| 10.2 | Verify every paired schema landed together, not just individually | `LifeSciConfigRecord` query | Tooling `GET …/tooling/query?q=SELECT DeveloperName, MasterLabel FROM LifeSciConfigRecord WHERE DeveloperName LIKE 'DbSchema_%'`, then Tooling `SELECT LifeSciConfigRecord.DeveloperName FROM LifeSciConfigAssignment WHERE AssignedToId = '<ID:FIELD_REP_PROFILE>'` and confirm every profile-scoped record is listed (the 3 org-level records have no assignment) | Both halves of every pair present: `DbSchema_Quote`+`DbSchema_QuoteLineItem`, `DbSchema_Pricebook2`+`DbSchema_PricebookEntry`, `DbSchema_PriceAdjustmentSchedule`+`DbSchema_PriceAdjustmentTier` | Detect → report missing half; else proceed | → FP-10.4 |
| 10.3 | Create one `LifeSciMobileMetadataRecord` parent and move it to `ValidationCompleted` | `LifeSciMobileMetadataRecord` | **Hard gate — generate once.** Before creating the parent, confirm every server-side prerequisite is written and read back: pricing — the final pricing procedure version is the only Active one, with `ResetToListForOverride` and the `CurrencyIsoCode` input on both tier steps (7.17 org procedure; STT link 7.16/7.17a; schedule and tier effective dates 7.10a); Quote layout `VisitId` (8.2); Quote record page `LifeScience_Quote_Record` with its 4 tabs, line-table `displayFields` and `enableQuickAdd` / `enableSidepanel` (8.9), its app assignment (8.9b) and the Quote compact layout (8.9c); `OrderProductViewsSettings` incl. waterfall statuses (8.10, and the org-level record from 8.10b if created); Quote FLS (8.13); `QuoteSettings_OrgLevel` TPT binding (8.14); Store Check on (9.3), the `Quotes` related list on the Store Check Visit layout and `Store_Visit` FlexiPage (9.5, 9.9), the Visit stage graph (9.11); rep FLS and object access from 9.24 and 9.26; `lsc4ce_Store_Account_Record` (9.25); the photo `DbSchema` records (10.1a); the rep assignment on `DbSchema_ProviderVisit` (10.1b); the admin `DbSchema_*` assignments when `ADMIN_VISIT_ACCESS = yes` (10.1c); Translation Workbench on with an active language (10.1d). Any item missing → finish it first (stop `BLOCKED: pre-generation gate`, list what is missing). Later changes go through 10.8. **Two calls** (creating as `ValidationCompleted` fails with "Metadata Record Can only be Created in New Status"): (1) `POST /services/data/v<API_VER>/sobjects/LifeSciMobileMetadataRecord` with the request body in Step details 10.3 (`Status` `New`); (2) `PATCH` `/services/data/v<API_VER>/sobjects/LifeSciMobileMetadataRecord/<ID:parentRec>` with `{"Status":"ValidationCompleted"}`. **No `Name`** (auto-number), **no `ProfileId`, no child record** (the job creates it). Bodies in Step details 10.3. REST steps 10.3, 10.4 and 10.6 are plain HTTPS calls with the session token (*[Tools and browser automation](how-the-agent-runs-this-thread.md)*) | Exactly one new parent with `Status = "ValidationCompleted"` and a `Name` that sorts after every existing record | Detect: never reuse a parent from a failed or partial attempt — create a fresh one per attempt. First `SELECT Status, COUNT(Id) FROM LifeSciMobileMetadataRecord GROUP BY Status` (Data API): Active records this run did not create → C14 check (C14l) before (1). **Rerun:** when the newest parent is `Active` with an `Active` child for the rep profile, its ZIP passes 10.7, and no 10.8 trigger has a `LastModifiedDate` after that parent's `CreatedDate`, reuse it: skip 10.3–10.5, run 10.6–10.7 read-only, and list the trigger checks in the report. Any changed trigger → generate as above | → FP-10.1, FP-10.2 |
| 10.4 | Request mobile metadata generation for the new parent | Connect REST `metadata/actions/generate` | `POST /services/data/v<API_VER>/connect/life-sciences/commercial/metadata/actions/generate` with the request body in Step details 10.4 | HTTP 202, body contains "Task enqueued for metadata cache generation." | Detect: n/a (always a new POST tied to the parent just created) | → FP-10.1 |
| 10.5 | Poll the parent to completion on a bounded schedule | `LifeSciMobileMetadataRecord.Status` | Query the parent every 30 s, max 40 attempts (~20 min); normal completion is about 2 min. If still not `Active` at the bound, run FP-10.2 once (mark the stuck parent `Inactive`, create one new parent per 10.3, poll it with the same bound); report `BLOCKED` with both Ids only if that parent also stalls. Never create a third without new approval | Parent `Status` goes `ValidationCompleted` → `Published` → `Loading` → `Processing` → `Active`; `Published`, `Loading` and `Processing` are in-flight (one vocabulary, also FP-10.2). The job creates the children itself (`Active`): one per profile assigned to the `DbSchema_*` records. On an org where another profile keeps assignments (10.0a, 10.1b) that profile gets a child too; this is expected. Do not pre-create or change a child. The generation error log may hold two warnings ("No ARC developer names found in Account FlexiPages" and "No StoreCheckFeature developer names found, skipping FlexiPage metadata collection"): record a note (`KNOWN_LIMITATION`); they are harmless when `Store_Visit` with its Store Check component is in `ui.json` (10.7) | Detect: if the parent is still in flight past the bound, leave it and report; never re-POST generate against it | → FP-10.2 |
| 10.6 | Download the generated cache for inspection | `ContentVersion` VersionData | Find the file: `SELECT Id, Name, ProfileId, MetadataDocumentId FROM LifeSciMobileMetadataRecord WHERE ParentMobileMetadataRecId = '<ID:parentRec>' AND ProfileId = '<ID:FIELD_REP_PROFILE>'` (the job-created rep child; without the `ProfileId` filter the query returns one row per assigned profile; `MetadataDocumentId` is a ContentDocument Id; if null on the child, read the parent), then `SELECT Id FROM ContentVersion WHERE ContentDocumentId = '<that Id>' AND IsLatest = true` → `capturedIds.childContentVersionId`. Then `GET /services/data/v<API_VER>/sobjects/ContentVersion/<ID:childContentVersionId>/VersionData` and save the binary response body as `<run>/artifacts/10.6/mobile-cache-<PFX>.zip` (raw bytes: `VersionData` is binary, and an HTTPS client or bridge that decodes the body as text corrupts the ZIP; never `metadata/actions/download`) | File downloaded, non-zero size, valid ZIP | Detect → re-download is safe (read-only GET) | → FP-10.5 |
| 10.7 | Verify ZIP acceptance criteria | ZIP contents | Local unzip + inspect | **File count 13 plus one per translation language** (`ui.json`, `nav.json`, `permissions.json`, `config.json`, `ast.json`, `flows.json`, `reporting.json`, `contextDefinition.json`, `decisionTable.json`, `expressionSet.json`, `upsertAllowlist.json`, `sobjects.json`, `db.json`); `arcConfig.json` is optional (only with a relationship graph), while `translations/<lang>.json` is required (one per active translation language, 10.1d; `translations/en_US.json` gives 14 files): no `translations/` file → 10.1d is missing; fix it and regenerate (10.8) before 10.7a. Extra translation files are expected, not a failure. `contextDefinition.json`/`decisionTable.json`/`expressionSet.json` non-empty and reference `<PRICING_PROCEDURE>` + `<CONTEXT_DEF>`; only the `ACTIVE` pricing version is serialized; `expressionSet.json` holds `ResetToListForOverride` and the `CurrencyIsoCode` input on both tier steps. `db.json`/`sobjects.json` list every active `DbSchema_*` schema **except the two whose SObject is `LifeSciConfigRecord`** (`DbSchema_ProfileBasedAppSettings`, `DbSchema_QuoteDocumentSettings`): active `DbSchema_*` records − 2 = 53 + 4 (10.1a) + 1 (10.1b) − 2 = **56 of 58** (55 of 57 if 10.1b was skipped). `LifeSciConfigRecord` is a Tooling-only setup object (not in the data API; no object permission can be granted), and `config.json` lists no settings records either. **Known outcome: `PASSED_WITH_NOTES`, tag `KNOWN_LIMITATION` (K7); do not stop, create a permission set or regenerate for this.** Settings delivery is confirmed on the device at 11.5. **Page changes are verified in `ui.json`** (not on the device; files sit under `<profile>/metadata/`; keys: `nav.json` top-level `standard-Quote`; `ui.json` `.flexiPages.Store_Visit`, `.flexiPages.lsc4ce_Store_Account_Record`, `.flexiPages.LifeScience_Quote_Record.flexiPageRegions`, `.pageLayouts["Quote-Quote Layout"]`): `nav.json` has a `standard-Quote` entry; `Store_Visit` holds the Store Check component and its Quoted Order tab; `lsc4ce_Store_Account_Record` is present; the `LifeScience_Quote_Record` page has the header with only highlights + stage path, the 4 tabs Quote Line Items \| Details \| Related \| Approval, the `transactionSummary` footer, `displayFields` with the 9 fields, `enableQuickAdd` / `enableSidepanel` true, 2 Details sections; the Quote layout carries `VisitId`; `sobjects.json` has a `ProviderVisit` entry (10.1b) and its `Quote` entry carries `"compactLayoutAssignment":"<PFX>Quote_Compact"` (8.9c). **0 `@@@` tokens in every `ui.json` page entry** (count them across the whole file; any token → back to 8.9, then 10.8, before Checkpoint 10; this is the last check before the device sync) | Detect: re-run 10.6/10.7 after a fix without redoing 10.3–10.5 only while the parent is still pre-`Active`; once `Active`, any fix needs a new parent (10.8) | → FP-10.3, FP-10.6 |
| 10.7a | 👤 HUMAN web re-check of the Log a Visit route (9.23 carry-over) | n/a | The person, as `<FIELD_REP_USER>` on web (Rep-session rule; Setup → Users → **Login** next to `<FIELD_REP_USER>`), in a new rep session after 10.1b: Visits → New → **In-Person** → Next, then **Remote** → Next, as in 9.23; cancel without saving. **Report back:** whether each form loads; the exact text and a screenshot of any modal | Both forms load (the Visit Engagement form renders Account, Place, Planned Start/End, Save/Submit; no modal). A modal "We couldn't perform this action because the metadata is out of date…" means the rep's cache has no `ProviderVisit`: check the 10.1b assignment and `sobjects.json` (10.7) and fix through 10.1b. "Translation Language Settings for the required languages or the initial metadata cache are missing" means the cache has no `translations/<lang>.json`: check 10.1d and the 10.7 ZIP and fix through 10.1d (K26). Then regenerate once (10.8) and re-check in a new rep session. Still shown after that → `FAILED`, report in the P5 format; it does not block Act 11 (the iPad does not use this web component). 10.1b skipped by the customer → `PASSED_WITH_NOTES` + `KNOWN_LIMITATION` (K26) | Read-only re-run | — |
| 10.8 | Regeneration rule for every later change (standing step; **batch changes, regenerate once**) | `LifeSciMobileMetadataRecord` | Make all pending changes first, then regenerate **exactly once** at the end of the current Act (its checkpoint), then **one** device sync (11.x) and **one** app relaunch. Triggers: any change to a `DbSchema_*` record or 10.1 `LifeSciConfigRecord`; the rep permission set's field or object permissions (9.24, 9.26); any FlexiPage, layout, compact layout or app page-assignment change (8.9, 8.9c, 9.25); the rep profile's tabs; Translation Workbench or a new translation language (10.1d); pricing (Revenue Settings procedure, decision tables, expression sets, `QuoteSettings_OrgLevel`); price adjustment schedule and tier effective dates (7.10a); and `OrderProductViewsSettings` / `ApplicationSettings` / `QuoteSettings` changes incl. waterfall statuses (not in the ZIP files, but regenerating makes the device pick them up). Regeneration = 10.3 (new parent), 10.4, 10.5, 10.6, 10.7, the device sync and the relaunch. **FLS and page changes reach the iPad only through a new cache.** After the device syncs the new cache, fully close and reopen the app (physical iPad: swipe away and reopen; simulator: terminate and relaunch), then check the UI change. If it still does not show: present in `ui.json` → `PASSED_WITH_NOTES` + `KNOWN_LIMITATION`; absent → the change was not written: fix it and regenerate once more | The newest parent is `Active`; its ZIP contains the fix (10.7); the device has synced it and the app was relaunched | Always a new parent; never re-POST generate against an `Active` one | → FP-10.1, FP-10.2 |

#### Step details

**10.1 Configuration writes**

The categories and records below are written through the Tooling API ([Speed rule 2](how-the-agent-runs-this-thread.md), *Config records through the Tooling API*), one composite call per record, built from these bodies; the profile is one `PUT /headless/metadata`. The member list below is the list of names those writes use (the 4 categories, the 56 records). The hand-off `package.xml` keeps only the `FieldSet` block, plus a `LifeSciConfigRecord` block for any record Tooling rejected.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Package xmlns="http://soap.sforce.com/2006/04/metadata">
  <types>
    <members>ApplicationSettings</members>
    <members>DbSchema</members>
    <members>ProfileBasedAppSettings</members>
    <members>StoreCheckSetting</members>
    <name>LifeSciConfigCategory</name>
  </types>
  <types>
    <!-- Store Check baseline: 39 profile-scoped DbSchema records -->
    <members>DbSchema_Account</members>
    <members>DbSchema_ActionPlan</members>
    <members>DbSchema_ActionPlanItem</members>
    <members>DbSchema_ActionPlanTemplate</members>
    <members>DbSchema_ActionPlanTemplateAssignment</members>
    <members>DbSchema_ActionPlanTemplateItem</members>
    <members>DbSchema_ActionPlanTemplateItemValue</members>
    <members>DbSchema_ActionPlanTemplateVersion</members>
    <members>DbSchema_AssessmentIndDefinedValue</members>
    <members>DbSchema_AssessmentIndValue</members>
    <members>DbSchema_AssessmentIndicatorDefinition</members>
    <members>DbSchema_AssessmentTask</members>
    <members>DbSchema_AssessmentTaskDefinition</members>
    <members>DbSchema_AssessmentTaskIndDefinition</members>
    <members>DbSchema_Assortment</members>
    <members>DbSchema_AssortmentProduct</members>
    <members>DbSchema_ContactPointAddress</members>
    <members>DbSchema_DeviceSyncTransactionRecord</members>
    <members>DbSchema_LifeSciProductAcctRstrc</members>
    <members>DbSchema_LifeSciStageAction</members>
    <members>DbSchema_LifeSciStageObject</members>
    <members>DbSchema_LifeSciStageOperation</members>
    <members>DbSchema_LifeSciStageOperationAction</members>
    <members>DbSchema_LifeSciStageOperationCondn</members>
    <members>DbSchema_LifeSciStagePath</members>
    <members>DbSchema_LifeSciStageValue</members>
    <members>DbSchema_ObjectTerritory2Association</members>
    <members>DbSchema_Product2</members>
    <members>DbSchema_ProductTerrDtlAvailability</members>
    <members>DbSchema_ProductTerritoryAvailability</members>
    <members>DbSchema_ProfileBasedAppSettings</members>
    <members>DbSchema_ProviderAcctTerritoryInfo</members>
    <members>DbSchema_RecordType</members>
    <members>DbSchema_RetailStoreKpi</members>
    <members>DbSchema_RetailVisitKpi</members>
    <members>DbSchema_StoreAssortment</members>
    <members>DbSchema_Territory2</members>
    <members>DbSchema_User</members>
    <members>DbSchema_Visit</members>
    <!-- Quote, pricing, signature and document additions -->
    <members>DbSchema_AppUsageAssignment</members>
    <members>DbSchema_ComplianceStatementDef</members>
    <members>DbSchema_DigitalSignature</members>
    <members>DbSchema_DocumentRecipient</members>
    <members>DbSchema_PriceAdjustmentSchedule</members>
    <members>DbSchema_PriceAdjustmentTier</members>
    <members>DbSchema_Pricebook2</members>
    <members>DbSchema_PricebookEntry</members>
    <members>DbSchema_ProductCategoryProduct</members>
    <members>DbSchema_Quote</members>
    <members>DbSchema_QuoteDocument</members>
    <members>DbSchema_QuoteDocumentSettings</members>
    <members>DbSchema_QuoteLineItem</members>
    <members>DbSchema_SalesTransactionType</members>
    <!-- App settings -->
    <members>ApplicationSettings_OrgLevel</members>
    <members>ProfileBasedAppSettings_OrgLevel</members>
    <members>StoreCheckSetting_OrgLevel</members>
    <name>LifeSciConfigRecord</name>
  </types>
  <types>
    <members>AssortmentProduct.Store_Check_Fields</members>
    <members>Product2.Store_Check_Attributes</members>
    <name>FieldSet</name>
  </types>
  <types>
    <members><FIELD_REP_PROFILE></members>
    <name>Profile</name>
  </types>
  <version><API_VER></version>
</Package>
```

**Category bodies** (Tooling `POST …/tooling/sobjects/LifeSciConfigCategory`; reuse a category that already exists): `DeveloperName`, `MasterLabel` and `Category` = the name; `Type` = `List` for `DbSchema` and `Hierarchical` for `ApplicationSettings`, `ProfileBasedAppSettings` and `StoreCheckSetting` (the XML `<type>`; always send it). Field reference:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<LifeSciConfigCategory xmlns="http://soap.sforce.com/2006/04/metadata">
    <category>StoreCheckSetting</category>
    <masterLabel>StoreCheckSetting</masterLabel>
    <type>Hierarchical</type>
</LifeSciConfigCategory>
```

Build each record from the templates below. The record's **`DeveloperName`** is the member name; it is scoped to the rep profile by its assignment, not by a suffix. Hand-off ZIP layout (field sets): `package.xml`, `objects/Product2.object` and `objects/AssortmentProduct.object` (each holding a `<fieldSets>` element with the field set's inner `<fullName>`; no extra object `fullName`, or the deploy rejects the duplicate); a record Tooling rejected adds `lifeSciConfigRecords/<DeveloperName>.lifeSciConfigRecord` (file name = `DeveloperName`). **Every data `DbSchema` body carries the same 12 field values; only `SObject` and `WhereSoql` vary.** One body per record:

```xml
<LifeSciConfigRecord xmlns="http://soap.sforce.com/2006/04/metadata">
    <assignments><assignedTo>Custom-<FIELD_REP_PROFILE></assignedTo><assignmentLevel>Profile</assignmentLevel></assignments>
    <fieldValues><dataType>PICKLIST</dataType><fieldName>AttachmentsSupport</fieldName><hasBooleanValue>false</hasBooleanValue></fieldValues>
    <fieldValues><dataType>PICKLIST</dataType><fieldName>Type</fieldName><hasBooleanValue>false</hasBooleanValue><picklistValue>DATA</picklistValue></fieldValues>
    <fieldValues><dataType>TEXT</dataType><fieldName>Category</fieldName><hasBooleanValue>false</hasBooleanValue></fieldValues>
    <fieldValues><dataType>OBJECT</dataType><fieldName>SObject</fieldName><hasBooleanValue>false</hasBooleanValue><objectValue><SOBJECT_API_NAME></objectValue></fieldValues>
    <fieldValues><dataType>BOOLEAN</dataType><fieldName>OneWaySync</fieldName><hasBooleanValue>false</hasBooleanValue></fieldValues>
    <fieldValues><dataType>FIELD</dataType><fieldName>DeltaDateField</fieldName><fieldValue>LastModifiedDate</fieldValue><hasBooleanValue>false</hasBooleanValue></fieldValues>
    <fieldValues><dataType>LONGTEXT</dataType><fieldName>PermissionSets</fieldName><hasBooleanValue>false</hasBooleanValue></fieldValues>
    <fieldValues><dataType>BOOLEAN</dataType><fieldName>EnableDataUploadNotification</fieldName><hasBooleanValue>false</hasBooleanValue></fieldValues>
    <fieldValues><dataType>PICKLIST</dataType><fieldName>Status</fieldName><hasBooleanValue>false</hasBooleanValue><picklistValue>Valid</picklistValue></fieldValues>
    <fieldValues><dataType>LONGTEXT</dataType><fieldName>Errors</fieldName><hasBooleanValue>false</hasBooleanValue></fieldValues>
    <fieldValues><dataType>LONGTEXT</dataType><fieldName>SobjectPlatformEvents</fieldName><hasBooleanValue>false</hasBooleanValue></fieldValues>
    <fieldValues><dataType>LONGTEXT</dataType><fieldName>WhereSoql</fieldName><hasBooleanValue>false</hasBooleanValue><longTextValue><WHERE_SOQL></longTextValue></fieldValues>
    <isActive>true</isActive><isOrgLevel>false</isOrgLevel><lifeSciConfigCategory>DbSchema</lifeSciConfigCategory><masterLabel>DbSchema_<SOBJECT_API_NAME></masterLabel><type>DATA</type>
</LifeSciConfigRecord>
```

- **Config-record schemas** (`DbSchema_ProfileBasedAppSettings`, `DbSchema_QuoteDocumentSettings`): `SObject` = `LifeSciConfigRecord`, `Type` = `CONFIGURATION`, `Category` (TEXT) = the category name (`ProfileBasedAppSettings` / `QuoteDocumentSettings`), `<type>CONFIGURATION</type>`, same profile assignment. Never in the cache (10.7).
- **Org-level records** (`ApplicationSettings_OrgLevel`, `ProfileBasedAppSettings_OrgLevel`, `StoreCheckSetting_OrgLevel`): `isOrgLevel` true, **no** `<assignments>`, `isActive` true, their own category. `<lifeSciConfigCategory>` = the record name without `_OrgLevel`. Each `fieldValues` element carries `dataType`, `fieldName`, `hasBooleanValue` (`true` only for a true BOOLEAN) and, when set, one value element (`integerValue`, `picklistValue`, `textValue`). Values (unlisted value = no value element):
  - `ApplicationSettings_OrgLevel` (15): BOOLEAN true: `EnableBackgroundNotifications`, `EnableViewOnlineOnHomeScreen`, `EnableDynamicActions`, `EnableFlows`, `IsCustomReportRender`, `EnableAdvancedSearch`, `EnablePlatformEventsPublishing`; BOOLEAN false: `EnableInlineHelpText`, `SuppressAppUpgrade`, `DefaultAdvancedSearchForLookups`; `AllocatedRefreshesPerHour` INTEGER 1; `PasswordPolicy` PICKLIST `Numeric`; `DefaultBrowser` PICKLIST `Safari`; `AppLoadingIcon` TEXT `OCE Spinner`; `IosMdmUrl` URL (no value).
  - `ProfileBasedAppSettings_OrgLevel` (4): `MobileAppName` PICKLIST `lsc4ce__lifeSciencesCommercial`; `MinuteInterval` INTEGER 5; `BulkActionUser` BOOLEAN true; `IsOrgInMaintenance` BOOLEAN false.
  - `StoreCheckSetting_OrgLevel` (9): BOOLEAN true: `UploadImage`, `ShowFilterOptions`, `CaptureGeolocationOnStart`, `ShowTheCollapseAllAction`, `ShowTheSearchBar`; `MaxAllowedVisitDistance` INTEGER 50; `ProductFieldSet` PICKLIST `Store_Check_Attributes`; `AssortmentProductFieldSet` and `SelectScheduledFlowForTriggeringBatchJob` PICKLIST (no value).
- **No-template data schemas** (`DbSchema_AppUsageAssignment`, `DbSchema_PriceAdjustmentSchedule`, `DbSchema_PricebookEntry`, `DbSchema_SalesTransactionType`): data template, change `SObject` only, `WhereSoql` empty.
- **Field sets.** `StoreCheckSetting_OrgLevel` sets `ProductFieldSet` = `Store_Check_Attributes` (on `Product2`) and leaves **`AssortmentProductFieldSet` blank** (a value would add that field set's columns to the iPad Store Check grid, which the design does not want). `Store_Check_Fields` (on `AssortmentProduct`) is still created here so the count stays 63, but is **not referenced**. A fresh org has neither, so both go in the hand-off ZIP (`FieldSet` members above). `Store_Check_Attributes` displays `ProductCode`, `Type`, `Description`. `Store_Check_Fields` displays `AssortmentId`, `IsRequired`, `ProductId`, `Assortment.Name`, `Assortment.UsageType`, `Product.IsActive`, `Product.ProductCode`, `Product.Family`, `Product.IsAssetizable`; all with `isFieldManaged` and `isRequired` false. If the customer prefers not to create them, leave both setting values blank and skip the hand-off (expected count 61, not 63).
- **Profile.** The `<FIELD_REP_PROFILE>` change is only `tabVisibilities` (`standard-Quote`, `DefaultOn`). Follow the Write safety rule (How the agent runs this thread): `GET` the profile first (as in 4.2), `PUT` the full body plus the tab element; after the write compare the counts of object permissions, field permissions, tab visibilities, record-type visibilities and layout assignments with the `GET`; if any dropped, `PUT` the `GET` full profile plus the tab element again (Write safety rule, step 5).
- All DbSchema records are written here, once: 39 baseline (Store Check) plus the Quote, pricing and document additions. `<WHERE_SOQL>` is empty for every object except these five territory filters (`{USER.TERRITORYID}` and `{OT2A.OBJ.IDS}` are literal sync tokens; write `'` as `&apos;`):

| `SObject` | `WhereSoql` |
| :-- | :-- |
| `Account` | `Id IN (SELECT AccountId FROM ProviderAcctTerritoryInfo WHERE IsAvailableOffline = true AND Territory2Id = '{USER.TERRITORYID}' AND AccountId IN ({OT2A.OBJ.IDS}))` |
| `Visit` | `AccountId IN (SELECT AccountId FROM ProviderAcctTerritoryInfo WHERE IsAvailableOffline = true AND Territory2Id = '{USER.TERRITORYID}')` |
| `Product2` | `Id in ( Select RelatedProduct2Id from ProductTerrDtlAvailability Where TerritoryId = '{USER.TERRITORYID}' AND IsActive = true ) AND Id NOT IN ( Select RelatedProduct2Id from ProductTerritoryAvailability Where TerritoryId = '{USER.TERRITORYID}' AND AlignmentType = 'Territory Exclusion' AND UsageType = 'LifeSciences' AND Status = 'Active' )` |
| `ProductTerritoryAvailability` | `TerritoryId = '{USER.TERRITORYID}' AND AlignmentType = 'Territory Exclusion' AND UsageType = 'LifeSciences' AND Purpose = 'Visit' AND Status = 'Active'` |
| `ObjectTerritory2Association` | `Territory2Id = '{USER.TERRITORYID}'` |

- On the hand-off route, a record whose file name does not exactly match its `DeveloperName` is **silently dropped** by the admin's deploy — no error, the component is simply absent (→ FP-10.7). Always diff the `package.xml` count against the count the admin reports.
- `DbSchema_Quote`/`DbSchema_QuoteLineItem`, `DbSchema_Pricebook2`/`DbSchema_PricebookEntry` and `DbSchema_PriceAdjustmentSchedule`/`DbSchema_PriceAdjustmentTier` ship as pairs; a half pair produces `MISSING_PROFILE_SCOPED_DBSCHEMA_QUOTELINEITEM` symptoms (→ FP-10.4).
- The Quotes tab in `nav.json` is not a separate record: it appears when the `Quote`/`QuoteLineItem` schemas are in the cache and `standard-Quote` is `DefaultOn` on `<FIELD_REP_PROFILE>` (verified at 10.7).
- **Scope:** Store Check and Quote schema sets are written first and generate together in one cycle. If the combined cache ZIP fails acceptance in a way that does not isolate cleanly, fall back to two sequential generation cycles (Store Check first, then Quote-only) and record `PASSED_WITH_NOTES`.

**10.1a Photo sync schemas (Store Check photo save)**

Four `DbSchema_*` records, each a copy of the `DbSchema_RetailVisitKpi` body (10.1 template, rep-profile assignment, `isActive` true, `isOrgLevel` false) with these values changed:

| Record (`DeveloperName`) | `SObject` | `WhereSoql` | `MandatoryFields` | Delta date field | `AttachmentsSupport` |
| :-- | :-- | :-- | :-- | :-- | :-- |
| `DbSchema_Image` | `Image` | empty (no territory filter) | as copied | `SystemModstamp` | `BACKGROUND` |
| `DbSchema_ContentVersion` | `ContentVersion` | `ContentDocumentId IN ({CONT.DOCS}) AND IsLatest = true` | as copied | `SystemModstamp` | `BACKGROUND` |
| `DbSchema_ContentDocument` | `ContentDocument` | `Id IN ({CONT.DOCS})` | `Id,CreatedDate,CreatedById,LastModifiedDate,LastModifiedById` | `SystemModstamp` | `BACKGROUND` |
| `DbSchema_ContentDocumentLink` | `ContentDocumentLink` | `LinkedEntityId IN ({RELATED.ENTITIES}) AND ContentDocument.LatestPublishedVersion.IsLatest = true` | `Id,ContentDocumentId,IsDeleted,LinkedEntityId` | `SystemModstamp` | `BACKGROUND` |

- `{CONT.DOCS}` and `{RELATED.ENTITIES}` are literal sync tokens, not placeholders. `MandatoryFields` is the record's mandatory-field list: "as copied" means: the `DbSchema_RetailVisitKpi` template has no `MandatoryFields` element, so omit the element for `DbSchema_Image` and `DbSchema_ContentVersion`; `DbSchema_ContentDocument` and `DbSchema_ContentDocumentLink` carry the explicit list in the table as a `LONGTEXT` `fieldValues` entry (`<fieldName>MandatoryFields</fieldName>`, `<longTextValue>` = the list). Apply the sync outcomes in the 10.1a row if the device still fails.
- Rep access to `Image` is 9.26. Without these records the device logs "table Image has no column named offlinelastmodifieddate" (then the same for `contentdocumentlink`).

**10.1b Why `DbSchema_ProviderVisit`**

- Web Log a Visit (Visits → New → In-Person / Remote; the `lsc4ce__LAV` component) loads `sobjects/ProviderVisit/recordTypes/Master.json` from the rep's cache static resource (`Metadata<FIELD_REP_PROFILE>`). Without a rep-assigned `DbSchema_ProviderVisit` that file returns 404 and the component shows "We couldn't perform this action because the metadata is out of date…". Before Act 10 there is no rep cache at all, hence the other text, "Translation Language Settings for the required languages or the initial metadata cache are missing". After Act 10 that same text means the cache has no `translations/<lang>.json`: Translation Workbench is off or no translation language is active (fresh orgs; 10.1d). The generation adds that file, and the static resource `MetadataTranslations_<lang>`, only for an active language.
- Adding the rep assignment and regenerating once makes both forms load on web; on the iPad, In-Person and Remote New Visit open the same form, and Store Check, Quotes and the View Database counts are unchanged.

**10.3 Create the LifeSciMobileMetadataRecord parent**

```json
// request body: POST …/sobjects/LifeSciMobileMetadataRecord, then PATCH <ID:parentRec> with {"Status":"ValidationCompleted"}
{
  "ApplicationVersionName": "lsc4ce__lifeSciencesCommercial",
  "ApplicationVersionNumber": "<API_VER>",
  "Status": "New"
}
```

- `ApplicationVersionNumber`: the org API version in `<API_VER>` form (for example `68.0`); when parents already exist, use the same value as theirs.
- Create as `New` (any other status fails on insert), take the returned `id` as `<ID:parentRec>`, `PATCH` it to `ValidationCompleted`, and pass it to 10.4. Do not send `Name`, `ProfileId` or a child record.
- Always create a fresh parent; never reuse one regardless of status (→ FP-10.1, FP-10.2).

**10.4 Generate request**

```json
// request body: POST …/connect/life-sciences/commercial/metadata/actions/generate
{
  "parentMetadataRecordId": "<ID:parentRec>",
  "apiVersion": "<API_VER>",
  "prefix": "lsc4ce"
}
```

- Expected: HTTP 202, body "Task enqueued for metadata cache generation."
- POSTing against a parent that is already `Active` errors (it must be `ValidationCompleted`), which is why 10.3 always creates a new parent (→ FP-10.1).

**10.6–10.7 Download and verify**

```bash
# GET /services/data/v<API_VER>/sobjects/ContentVersion/<ID:childContentVersionId>/VersionData → save the raw response bytes as <run>/artifacts/10.6/mobile-cache-<PFX>.zip
unzip -l "<run>/artifacts/10.6/mobile-cache-<PFX>.zip"
grep -c '@@@' <each extracted ui.json entry> || true   # prints 0 = pass; exit 1 on zero matches is expected
```

- Never call `.../metadata/actions/download` to check the result (it can create a `ContentDocumentLink`; → FP-10.5). `/connect/life-sciences/commercial/configurations` is not a verification endpoint from a raw client (404; → FP-10.6): verify through the ZIP.
- The two `LifeSciConfigRecord` schemas cannot be cached: do not fix this (no permission set, no regeneration). 11.5 (Store Check tasks visible) is the live test; if it fails, follow the 11.5 row (check the two records, fix through 10.1, regenerate once per 10.8).
- If `contextDefinition.json`/`decisionTable.json`/`expressionSet.json` come back as empty `{}`: check every selector agrees on `<PRICING_PROCEDURE>`: the org-wide Revenue Settings `QocalPricingProcedure` (7.17); the profile-scoped `OrderProductViewsSettings.PricingProcedure` `LifeSciConfigRecord` (8.10) and, if created, the org-level record (8.10b); and `QuoteSettings_OrgLevel` binding `Quote_Record_Type` to `lsc4ce_pricing_mobile_tpt` (8.14). Any one missing gives an empty file and no error (→ FP-10.3).

### End State

| Area | End state | Where to see it | Verified by |
| :---- | :---- | :---- | :---- |
| Configuration records | All DbSchema/settings records for Quotes + Store Check (56 records, 60 with the 10.1a photo schemas; plus the rep assignment on `DbSchema_ProviderVisit`, 10.1b), 4 categories, 2 field sets and the rep profile's Quote tab (`DefaultOn`) written (63 components; 61 without field sets); profile-scoped records assigned to `<FIELD_REP_PROFILE>` | `LifeSciConfigRecord` list filtered to `AssignmentLevel='Profile'` | Every Tooling call 2xx; Tooling counts 56 / 60; the hand-off reports `Succeeded` for the field sets |
| Mobile metadata records | One new parent `Status = "Active"` and its job-created children `Status = "Active"`, one per assigned profile; the rep's has `ProfileId = <ID:FIELD_REP_PROFILE>` | `LifeSciMobileMetadataRecord` for `<FIELD_REP_PROFILE>`, sorted by `Name` descending | Query after bounded poll |
| Mobile cache | ZIP has 13 files (+ optional `translations/<lang>.json`); pricing files non-empty with `<PRICING_PROCEDURE>`/`<CONTEXT_DEF>`; `db.json`/`sobjects.json` list 56 of 58 schemas (K7), including `ProviderVisit`; `nav.json` has `standard-Quote`; `Store_Visit` with the Store Check component is in `ui.json`; 0 `@@@` tokens. Later changes are batched into one regeneration (10.8) | Local inspection of `mobile-cache-<PFX>.zip` | Unzip + grep per 10.7 |

### Checkpoint 10

Report: status (`PASSED` / `PASSED_WITH_NOTES` if the poll ran long, or for 56 of 58, the two generation-log warnings, children for other assigned profiles (10.5), or K26 when the customer skipped 10.1b / `FAILED` if 10.7a still shows a cache message after the 10.1b fix and one regeneration / `BLOCKED` if the parent never reached `Active` within the bound), changed (config records, field sets, profile tab, the `DbSchema_ProviderVisit` rep assignment, new parent and job-created children with the rep child's Id) / reused (records 10.0a classified as reuse) / verified (ZIP contents per 10.7), where to see it (`LifeSciMobileMetadataRecord` by `Name` descending, downloaded ZIP), open items (schemas rewritten, pricing-empty incidents, the 56-of-58 note, 10.0a collisions and how each was handled, the two warnings, 10.7a), the standing reminder that later changes are batched into one regeneration (10.8), actual duration; update the run manifest.

Act 10 is complete. Ready to continue to Act 11: iPad onboarding & first sync?
