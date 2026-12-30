<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Act 1 — Pre-install foundation

**Purpose.** Enable every org-level feature and setting the package install (Act 2) and later Acts require, before any package is on the org. On an org where 0.9 found `lsc4ce` already installed, every step still runs its detect-first check and applies only what is missing; a setting already in effect is `reused`. **Estimated duration:** 90 agent minutes + 5–10 human minutes (inputs and consents answered `ask`; 20 if `PLAYWRIGHT_AVAILABLE = no`). **Depends on:** Act 0 (API version, Settings baseline, placeholder values).

### Story

Steps 1.2 (Chatter), 1.4, 1.8, 1.9, 1.11, 1.13 and 1.18 have no API write on this path, so the agent drives them in the browser (a human follows the same click path only when `PLAYWRIGHT_AVAILABLE = no`). Where Company Information has a Security Contact field, the Multi-Currency checkbox silently fails to persist while it is empty, so 1.9 checks first. An org-active record type is not visible to any profile, so `Business_Account` gets a permission set at once; Person Accounts creates a second record type with the same trap (1.8a). Everything else is one API call per component (REST or `/headless/metadata`), with no human step.

### User Thread

| User Thread | Needed (features, settings, services) | Known Gaps |
| :---- | :---- | :---- |
| 🤖 Agent: four changes can't be undone or are hard to reverse (base package features, State/Country, Person Accounts, Multi-Currency); it re-checks each precondition and asks if you chose `ask` or anything differs (C1–C4) *(P4)*. | ⏸ consent STOP rows at 1.1, 1.3, 1.7, 1.10 | No supported undo path; reverting is a support engagement. |
| 🧑‍💼 Admin: "Enable the base features." 🤖 Agent: done; Document Management entities also need a legacy permission with no customer path, so it notes that and moves on *(P5)*. | Chatter (Setup UI); `PUT` `IndustriesSettings` / `Industries` | The Life Sciences Cloud for Customer Engagement org permission (`IndustriesLSOCE`): no grant path (`KNOWN_LIMITATION`, K9, no stop). |

### Build steps

| # | Step | API / metadata name | Mechanism | Postcondition (query/check) | Idempotency (detect → reuse, else create) | Playbook |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 1.in | Ask this Act's inputs: `ADMIN_USER` (confirm; `SECURITY_CONTACT` is asked later, at 1.9, and only if the field exists) | n/a | 👤 HUMAN — ask each key still missing or `PENDING` in the frozen copy, with its recommended answer and source from the [Runtime input schema](runtime-input-schema.md). Validate, then write to the frozen copy and manifest (`answered`, `accepted recommendation` or `default applied`) | Every key listed is filled; none `PENDING` | Filled keys are not re-asked; none missing → no stop | — |
| 1.0 | Assign admin PSL/PS ladder (runs first, before any setting) | `PermissionSetLicenseAssign` + `PermissionSetAssignment` (`IndustriesLSC4CEPsl` → `LifeSciencesCommercialAdmin` → `HealthCloudStarter` PSL → `HealthCloudStarter` PS) | Resolve the five `<ID:…>` values below into `capturedIds` (queries in step detail), then two sObject Collections calls, never one: call 1 = the two `PermissionSetLicenseAssign` records (`allOrNone: true`), read both back; call 2 = the two `PermissionSetAssignment` records. Ids: `<ID:ADMIN_USER>`, `<ID:PSL:IndustriesLSC4CEPsl>`, `<ID:PSL:HealthCloudStarter>`, `<ID:PS:LifeSciencesCommercialAdmin>`, `<ID:PS:HealthCloudStarter>` | `SELECT Id FROM PermissionSetAssignment WHERE AssigneeId=:adminUserId AND PermissionSet.Name IN ('LifeSciencesCommercialAdmin','HealthCloudStarter')` → 2 rows, plus a `PermissionSetLicenseAssign` row per PSL | Query first; any rung already assigned → drop it from its call, keep the rest | FP-4.4 |
| 1.1 | ⏸ STOP — before enabling base package/Industries features | n/a | If all four 1.2 fields already read `true` at the 0.5 baseline: C1 `not applicable (already in effect)`, no stop. Otherwise consent **C1**: if pre-consented and the precondition passes (the 1.2 fields still read as in the 0.5 baseline), record `pre-consented (C1)` and continue; otherwise 👤 HUMAN confirms live: Chatter + base Industries flags are org-wide and not self-service reversible | Consent (`pre-consented (C1)`, live "yes" or `not applicable (already in effect)`) recorded in manifest before 1.2 runs | n/a | — |
| 1.2 | Enable Chatter and the base Industries settings | `ChatterSettings.enableChatter`; `IndustriesSettings.enableLifeSciencesCustomerEngagementBase`, `enableLSC4CEPackage`, `enableLSC4CEDocumentManagement` | `PUT /headless/metadata` `IndustriesSettings` / `Industries` with the three Industries fields (*Metadata bodies* below). `ChatterSettings` cannot be written on this path ([Speed rule 2](how-the-agent-runs-this-thread.md)): 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`) — Setup → Chatter Settings (`/lightning/setup/CollaborationSettings/home`; the classic page loads in a frame) → **Edit** → tick **Enable** → **Save** (fallback: admin hand-off, [Speed rule 2](how-the-agent-runs-this-thread.md)) | `GET` `IndustriesSettings` → the 3 Industries fields read back `true`; Chatter: Tooling `SELECT Metadata FROM ChatterSettings` → `enableChatter` = `true` ([Speed rule 2](how-the-agent-runs-this-thread.md); while Chatter is off it reads `false` and the `FeedItem` describe returns `NOT_FOUND`). `LifeScienceDocument` still not describable is the expected outcome (REST describe returns `NOT_FOUND` / `The requested resource does not exist`): the step ends `PASSED_WITH_NOTES` with **`KNOWN_LIMITATION`** (K9; step detail), not a failure | Read current value first; already `true` → skip that field, else include in the write (Chatter: Tooling `enableChatter` already `true` → skip the UI step). On an org with `lsc4ce` installed, a rejected write or a field still `false` → ⏸ STOP in the P5 format with the field name; no second write | FP-1.3 |
| 1.3 | ⏸ STOP — before State/Country Picklists conversion | n/a | If the Account describe already has `BillingCountryCode` (0.6): C2 `not applicable (already in effect)`, 1.4 `reused`, no stop. Otherwise consent **C2**: if pre-consented and the precondition passes (Account describe has no `BillingCountryCode`, as in the 0.6 baseline; `Address.settings` has no picklist flag), record `pre-consented (C2)` and continue; otherwise 👤 HUMAN confirms live: hard to reverse (disabling is offered in Setup, but the code fields it creates stay in use by later Acts) and affects every Address field org-wide. Also count Account, Contact and Lead rows with a non-null address country or state and record the count (1.4 converts them) | Consent (`pre-consented (C2)`, live "yes" or `not applicable (already in effect)`) recorded before 1.4 runs | n/a | — |
| 1.4 | Convert to State and Country Picklists | n/a (Visualforce wizard, no Metadata/REST equivalent) | 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`) — open `sf org open --target-org <ORG_ALIAS> --path /lightning/setup/AddressCleanerOverview/home --url-only` (Setup → State and Country/Territory Picklists); the wizard runs in a Setup iframe (*[Tools and browser automation](how-the-agent-runs-this-thread.md)*). Stages: Scan (asynchronous) → Convert identified data → Convert Countries → Convert States → Confirm and Clean Up → `Finish and Enable Picklists`. On the overview page the first two stages ("Scan for state and country/territory data." and "Convert identified data.") are links, not buttons: locate them by link text. Notes in step detail | Account describe includes `BillingCountryCode` and `BillingStateCode` (Contact: `MailingCountryCode`, `MailingStateCode`); the overview page reads enabled | Account describe first; `BillingCountryCode` already present → skip the wizard | — |
| 1.5 | Create the `Business_Account` record type | `RecordType` (`Account.Business_Account`) | `POST /headless/metadata` `RecordType` / `Account.Business_Account` (its own call; 1.6 is separate) | `SELECT Id, DeveloperName, IsActive FROM RecordType WHERE SobjectType='Account' AND DeveloperName='Business_Account'` → 1 row, `IsActive=true` | Query first; exists → reuse Id, else `POST` | — |
| 1.6 | Create + assign Business Account record-type visibility permission set | `PermissionSet` (`<PFX>Business_Account_RT_Access`, label `<PFX_LABEL> Business Account RT Access`) | `POST /headless/metadata` `PermissionSet` / `<PFX>Business_Account_RT_Access`, then `PermissionSetAssignment` insert for `<ADMIN_USER>` | `SELECT Id FROM PermissionSetAssignment WHERE PermissionSetId=:psId AND AssigneeId=:adminUserId` → 1 row | Query the set by `Name` and the assignment first. Set absent → `POST`. Set present → `GET` it, add only a missing `recordTypeVisibilities` entry to the full body and `PUT` it (Write safety: a permission-set `PUT` replaces the whole set), never the snippet. Assignment exists → skip insert, else create | FP-1.1 |
| 1.7 | ⏸ STOP — before Person Accounts enablement | n/a | If the Account describe already has `IsPersonAccount`: C3 `not applicable (already in effect)`, 1.8 `reused`, no stop (1.5, 1.6 and 1.8a still run). Otherwise consent **C3**: if pre-consented and the precondition passes (1.5–1.6 done; Account describe has no `IsPersonAccount`, because `Organization.IsPersonAccountEnabled` does not exist at API 68.0), record `pre-consented (C3)` and continue; otherwise 👤 HUMAN confirms live: org-wide, cannot be disabled | Consent (`pre-consented (C3)`, live "yes" or `not applicable (already in effect)`) recorded before 1.8 runs | n/a | — |
| 1.8 | Enable Person Accounts | n/a (Setup page with setup cards, acknowledgement dialog and confirm dialog; no supported API) | 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`) — `/lightning/setup/PersonAccountSettings/home` (Setup → Feature Settings → Sales → Accounts → Person Accounts; the older `/lightning/setup/PersonAccounts/home` returns "Page not found"). Click `View Org Impacts` → tick the acknowledgement checkbox (click its label, not the input) → `Continue` → `Check Readiness` → `Enable Person Accounts` → confirm dialog `Enable`. Cards: step detail | Account describe lists `IsPersonAccount` and `PersonContactId` (the `PersonAccount` record type is created with it) | Account describe first; `IsPersonAccount` already present → skip | — |
| 1.8a | Make the `PersonAccount` record type visible to the admin | `PermissionSet` (`<PFX>Business_Account_RT_Access`, now with two `recordTypeVisibilities`) | `GET` `PermissionSet` / `<PFX>Business_Account_RT_Access` (`.pre`), add a second `recordTypeVisibilities` entry for `PersonAccount.PersonAccount` (`visible=true`; already assigned to `<ADMIN_USER>`). Do not change default record types | Account describe: the `PersonAccount` record type info reads `available=true` for the admin (`false` right after 1.8). If still `false`, re-describe once after 60 s; then ⏸ STOP in the P5 format | Check the permission set's `GET` body, not only the admin describe (the admin profile may already grant the type): skip only when `<PFX>Business_Account_RT_Access` already contains the `PersonAccount.PersonAccount` entry (the rep gets this set in Act 4 and needs both types; 5.5 checks the set); else add the entry to the `GET` body and `PUT` the whole body (Write safety), not the 1.6 snippet | FP-1.1, FP-1.5 |
| 1.9 | Set org Security Contact (only if the field exists) | `Organization.securitycontact` (Company Information UI field, where present) | 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`). Read-only first: Setup → Company Information → Edit, look for a Security Contact field. **Absent** (as at API 68.0): close Edit without saving, record `securityContactField = absent` and `SECURITY_CONTACT = not applicable` in `decisions`, go to 1.10 — not a stop. **Field present**: ask `SECURITY_CONTACT` now (recommended `<ADMIN_USER>`), set it, Save (separate save, before 1.11) | Absent: the decision is recorded. Present: the re-opened Company Information page shows the saved contact. Use the UI read-back only: the Connect API endpoint reports writable on `GET` but `PATCH` returns resource-not-found | Read UI value first; already set → skip; field absent → skip | FP-1.2 |
| 1.10 | ⏸ STOP — before Multi-Currency activation | n/a | If Tooling `SELECT Metadata FROM CurrencySettings` → `enableMultiCurrency` is already `true` (0.3): C4 `not applicable (already in effect)`, 1.11 `reused`, no stop; the non-default rule below still applies. Otherwise consent **C4**: if pre-consented and the precondition passes (Multi-Currency still off: Tooling `enableMultiCurrency` is `false`; `CurrencyType` fails with `sObject type 'CurrencyType' is not supported` or returns only the 0.7 row; 1.9 done), record `pre-consented (C4)` and continue; otherwise 👤 HUMAN confirms live: once activated, Multi-Currency cannot be deactivated. **Non-default case** (`CORP_CCY` ≠ `CORP_CCY_DISCOVERED`, or `ACTIVE_CCYS` not empty; [Currency note](runtime-input-schema.md)): always a live ⏸ STOP, even when C4 is pre-consented — show the planned currencies and rates before 1.11 | Consent (`pre-consented (C4)`, live "yes" or `not applicable (already in effect)`) recorded before 1.11 runs; non-default: the list and rates confirmed | n/a | — |
| 1.11 | Activate Multi-Currency | `CurrencySettings.enableMultiCurrency` (not writable on this path); Company Information UI checkbox "Activate Multiple Currencies" | `CurrencySettings` cannot be written on `/headless/metadata` ([Speed rule 2](how-the-agent-runs-this-thread.md)), so: 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`) — Company Information → Edit → "Activate Multiple Currencies" (a yellow permanent-change warning is expected) → Save. If the save is rejected, ⏸ STOP in the P5 format with the request to send Salesforce Support to allow activation. 1.9 must already have run | Tooling `SELECT Metadata FROM CurrencySettings` → `enableMultiCurrency` = `true`; `SELECT IsoCode, IsCorporate, IsActive FROM CurrencyType` returns the corporate row (before activation it fails with `sObject type 'CurrencyType' is not supported`); a fresh reload of Company Information shows the Corporate Currency row. `Organization.IsMultiCurrencyOrganization` does not exist at API 68.0 | Tooling read first; already `true` → skip, and never send a `CurrencySettings` body (it updates currency rows by ISO code and could reset rates); missing codes go through 1.12 only | FP-1.2 |
| 1.12 | Add active currencies / set corporate currency | `CurrencyType` | Query first. For any code still missing: REST `POST /sobjects/CurrencyType` per `<ACTIVE_CCYS>` code (`IsoCode`, `ConversionRate`, `DecimalPlaces`, `IsActive=true`); if rejected, 🖱️ UI (same rule as 1.11) "Manage Currencies" → "New". If `<CORP_CCY>` ≠ org default: 🖱️ UI "Change Corporate Currency" (never edit the corporate row directly); if Multi-Currency was already active at 0.3, do not change the corporate currency or any existing rate: ⏸ STOP in the P5 format showing both values. **Default case** ([Currency note](runtime-input-schema.md)): no action, the 1.11 read-back is the check. **Non-default case:** the stop was taken at 1.10; run the four checks in the [Currency note](runtime-input-schema.md) now | `SELECT IsoCode, IsCorporate, IsActive FROM CurrencyType` matches `<CORP_CCY>`/`<ACTIVE_CCYS>` | Query first; row already present and active → skip | — |
| 1.13 | Enable Enterprise Territory Management | `Territory2Settings.enableTerritoryManagement2` | **C14 check ([Irreversible-action consent list](irreversible-action-consent-list.md))** first (Enable Sales Territory). `Territory2Settings` cannot be written on `/headless/metadata` ([Speed rule 2](how-the-agent-runs-this-thread.md)): 🖱️ UI (same rule as 1.4) — `/ui/setup/territory2/TerritoryManagement2EnablePage`, click by accessible role + exact name | Tooling `SELECT Metadata FROM Territory2Settings` → `enableTerritoryManagement2` = `true` ([Speed rule 2](how-the-agent-runs-this-thread.md); never trust a click alone). Once it is on, the enable page redirects to the Territory Settings page | Tooling read first; already `true` → skip the click | FP-1.4 |
| 1.14–1.17 | Enable the four org preferences in one scripted pass: `InventoryCountEnabled` (1.14), `InventoryBatchManagement` (1.15), `PrdInventoryOperationsPref` (1.16), `CarePlansPreference` (1.17) | `OrgPreference` per name | **C14 check ([Irreversible-action consent list](irreversible-action-consent-list.md))** first. `PATCH /services/data/v<API_VER>/setup/org/preferences/<PreferenceName>` `{"desiredState":true}` once per name (skeleton in step detail) | Each response `{"isPreferenceEnabled":true}` | `GET` first; already `true` → skip that `PATCH` | — |
| 1.18 | Enable Surveys | `Survey.enableSurvey` | **C14 check ([Irreversible-action consent list](irreversible-action-consent-list.md))** first. `SurveySettings` cannot be written on `/headless/metadata` ([Speed rule 2](how-the-agent-runs-this-thread.md)): 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`) — Setup → Survey Settings (`/lightning/setup/SurveySettings/home`, page title "Surveys") → turn on the **Surveys** toggle (the toggle has no accessible name "Surveys": its visible label reads Enabled/Disabled and it sits in a frame, so find the checkbox inside the card whose text contains "Surveys" and click its toggle; once on, the toggle is locked and cannot be turned off; fallback: admin hand-off, [Speed rule 2](how-the-agent-runs-this-thread.md)). 1.18a is a separate call | Tooling `SELECT Metadata FROM SurveySettings` → `enableSurvey` = `true` ([Speed rule 2](how-the-agent-runs-this-thread.md)) | Tooling read first; already `true` → skip | — |
| 1.18a | Enable Account Plans | `AccountPlan.enableAccountPlan` (Settings component `AccountPlan`, element `AccountPlanSettings`) | **C14 check ([Irreversible-action consent list](irreversible-action-consent-list.md))** (Account Plans) first, then `PUT /headless/metadata` `AccountPlanSettings` / `AccountPlan` with `enableAccountPlan=true` | `GET` `AccountPlanSettings` → `enableAccountPlan=true`; `AccountPlan` and `AccountPlanParticipant` describe succeed (both `NOT_FOUND` before); `AccountPlanEnabled` preference reads `true` | Read-back first (0.5 baseline, 0.10 preference); already `true` → skip | FP-2.7 |
| 1.19 | Write Act 1 summary | n/a | Write `act-1-summary.md` | File exists, matches Checkpoint 1 report | Overwrite on every run | — |

#### Step details

**Metadata bodies (every Act 1 write).** Each file below is the `xmlRep` of one `/headless/metadata` call ([Speed rule 2](how-the-agent-runs-this-thread.md)); the file names only label the run artifacts. Bodies for types this path cannot write are kept for the admin hand-off fallback.

| Steps | Body | `type` / `fullName` | Call |
| :-- | :-- | :-- | :-- |
| 1.2 | `Industries.settings-meta.xml` (`Chatter.settings-meta.xml`: hand-off only) | `IndustriesSettings` / `Industries` | `PUT`; Chatter 🖱️ UI |
| 1.5 | `Business_Account.recordType-meta.xml` | `RecordType` / `Account.Business_Account` | `POST` |
| 1.6, 1.8a | `<PFX>Business_Account_RT_Access.permissionset-meta.xml` | `PermissionSet` / `<PFX>Business_Account_RT_Access` | `POST` (absent); `PUT` of the whole set (present) |
| 1.11 | `Currency.settings-meta.xml` (hand-off only) | `CurrencySettings`: not writable on this path | 🖱️ UI |
| 1.13, 1.18 | `Territory2.settings-meta.xml`, `Survey.settings-meta.xml` (hand-off only) | `Territory2Settings`, `SurveySettings`: not writable on this path | 🖱️ UI |
| 1.18a | `AccountPlan.settings-meta.xml` | `AccountPlanSettings` / `AccountPlan` | `PUT` |

**1.0 Admin PSL/PS ladder — ids and two Collections calls**

Resolve the ids (one row per name; fewer rows means the org lacks that licence or permission set → ⏸ STOP in the P5 format):

```sql
SELECT Id FROM User WHERE Username='<preferred_username from GET /services/oauth2/userinfo>'      -- <ID:ADMIN_USER>
SELECT Id, DeveloperName FROM PermissionSetLicense WHERE DeveloperName IN ('IndustriesLSC4CEPsl','HealthCloudStarter')  -- <ID:PSL:…>
SELECT Id, Name FROM PermissionSet WHERE Name IN ('LifeSciencesCommercialAdmin','HealthCloudStarter')                   -- <ID:PS:…>
```

`AssigneeId` takes a User Id, never a username. Send each body to `POST /services/data/v<API_VER>/composite/sobjects`. A PSL and the permission set that depends on it in one atomic call fail with `DUPLICATE_VALUE` / `PROCESSING_HALTED` and roll back (→ FP-4.4, which also covers this step).

```json
// Call 1 — licences; read both rows back before call 2
{ "allOrNone": true, "records": [
  { "attributes": { "type": "PermissionSetLicenseAssign" }, "PermissionSetLicenseId": "<ID:PSL:IndustriesLSC4CEPsl>", "AssigneeId": "<ID:ADMIN_USER>" },
  { "attributes": { "type": "PermissionSetLicenseAssign" }, "PermissionSetLicenseId": "<ID:PSL:HealthCloudStarter>", "AssigneeId": "<ID:ADMIN_USER>" } ] }
```
```json
// Call 2 — permission sets
{ "allOrNone": true, "records": [
  { "attributes": { "type": "PermissionSetAssignment" }, "PermissionSetId": "<ID:PS:LifeSciencesCommercialAdmin>", "AssigneeId": "<ID:ADMIN_USER>" },
  { "attributes": { "type": "PermissionSetAssignment" }, "PermissionSetId": "<ID:PS:HealthCloudStarter>", "AssigneeId": "<ID:ADMIN_USER>" } ] }
```
- `LifeSciencesCommercialAdmin` supplies the `UserProductInventoryOperations` user permission the install checks later.

**1.2 Chatter + base Industries settings** (the `Industries` body is the `PUT` `xmlRep`; the `Chatter` body is kept for the admin hand-off fallback)

```xml
<!-- Chatter.settings-meta.xml -->
<?xml version="1.0" encoding="UTF-8"?>
<ChatterSettings xmlns="http://soap.sforce.com/2006/04/metadata">
    <enableChatter>true</enableChatter>
</ChatterSettings>
```
```xml
<!-- Industries.settings-meta.xml -->
<?xml version="1.0" encoding="UTF-8"?>
<IndustriesSettings xmlns="http://soap.sforce.com/2006/04/metadata">
    <enableLifeSciencesCustomerEngagementBase>true</enableLifeSciencesCustomerEngagementBase>
    <enableLSC4CEPackage>true</enableLSC4CEPackage>
    <enableLSC4CEDocumentManagement>true</enableLSC4CEDocumentManagement>
</IndustriesSettings>
```
- `enableLSC4CEDocumentManagement` turns on the *setting*; the entities (`LifeScienceDocument` and related) also need the Life Sciences Cloud for Customer Engagement org permission (`IndustriesLSOCE`), which has no customer-facing grant path. **`KNOWN_LIMITATION` (K9):** `LifeScienceDocument` staying `INVALID_TYPE` is the documented outcome; record it, `PASSED_WITH_NOTES`, no stop. → FP-1.3

**1.4 State and Country Picklists wizard — page and button notes**
- **Scan is asynchronous.** Poll the scan page every 30 s to a 15-minute ceiling; done when the results list appears; at the ceiling, stop and report `BLOCKED` with the last observed state.
- **Existing addresses.** If 1.3 counted rows with address values, accept the wizard's automatic mappings (free-text names, abbreviations, variant spellings), show the mapping summary in the checkpoint report, and read back a few converted rows to confirm they carry codes. Values the scan leaves unmapped keep the wizard's default; list them in the report and record `PASSED_WITH_NOTES`.
- **Final page.** `Finish and Enable Picklists` is rendered twice. Click the first exact-name match, once. The overview may then show "Changelist may not be deployed while a deployment is already in progress" with Enable disabled: that is the normal background deployment, so never click again. Re-check the Account describe and overview every 60 s to a 10-minute ceiling, then stop and report `BLOCKED` with the last observed state.
- Target each button by accessible role and visible name. If none matches the stage's expected action, list the visible buttons and ⏸ STOP in the P5 format; never click by coordinates.

**1.5–1.6 Business Account record type and visibility permission set**

```xml
<!-- RecordType: Account.Business_Account (an object's child: wrapped in <CustomObject><recordTypes>, Speed rule 2) -->
<?xml version="1.0" encoding="UTF-8"?>
<CustomObject xmlns="http://soap.sforce.com/2006/04/metadata">
    <recordTypes>
        <fullName>Business_Account</fullName>
        <active>true</active>
        <label>Business Account</label>
    </recordTypes>
</CustomObject>
```
```xml
<!-- PermissionSet: <PFX>Business_Account_RT_Access -->
<?xml version="1.0" encoding="UTF-8"?>
<PermissionSet xmlns="http://soap.sforce.com/2006/04/metadata">
    <label><PFX_LABEL> Business Account RT Access</label>
    <recordTypeVisibilities>
        <recordType>Account.Business_Account</recordType>
        <visible>true</visible>
    </recordTypeVisibilities>
</PermissionSet>
```
- `<PFX_LABEL>` is `<PFX>` without its trailing underscore (`Acme_` → `Acme Business Account RT Access`); the API name keeps it.
- Without it the first use of `Business_Account` fails with `INVALID_CROSS_REFERENCE_KEY: Account.Business_Account is active but unavailable to the authenticated System Administrator profile.` → FP-1.1
- `<FIELD_REP_USER>` (Act 4) needs the same permission set before touching any Business Account record; note this in the manifest.

**1.8 Person Accounts page — cards, actions and 1.8a**
- Four setup cards: Org Impact Acknowledgement (`View Org Impacts`), Create Accounts Record Type, Set Read Permissions, Set Organization-Wide Sharing; the last three read `Complete` once 1.5–1.6 are done. Verify by the Account describe, not the click.
- **1.8a.** Enabling creates the `PersonAccount` record type, active but not available to the admin (`available=false`; Account's default stays Master) — the 1.6 pattern.
`GET` the 1.6 set, add a second `recordTypeVisibilities` entry to the full body and `PUT` it (Write safety):
```xml
    <recordTypeVisibilities>
        <recordType>PersonAccount.PersonAccount</recordType>
        <visible>true</visible>
    </recordTypeVisibilities>
```
- Use `PersonAccount.PersonAccount`, not `Account.PersonAccount` (fails with `no RecordType named Account.PersonAccount found`, FP-1.5), although the `RecordType` SOQL shows `SobjectType = 'Account'`.
- `<FIELD_REP_USER>` gets the same permission set in Act 4, covering both record types. → FP-1.1

**1.9 / 1.11 Security Contact and Multi-Currency — two separate saves**

```text
Stage 1 (1.9): Company Information → Edit. Field present: pick a user → Save, confirm the reload shows it.
               Field absent: close Edit without saving, record the decision.
Stage 2 (1.11): Company Information → Edit → "Activate Multiple Currencies" → Save; read back with the Tooling
                CurrencySettings query. With an empty Security Contact field this checkbox silently reverts to
                unchecked on reload.
```
Admin hand-off only (this path cannot write `CurrencySettings`):
```xml
<?xml version="1.0" encoding="UTF-8"?>
<CurrencySettings xmlns="http://soap.sforce.com/2006/04/metadata">
    <enableMultiCurrency>true</enableMultiCurrency>
    <corporateCurrency><CORP_CCY></corporateCurrency>
    <currency>
        <isoCode><CORP_CCY></isoCode>
        <conversionRate>1.0</conversionRate>
        <active>true</active>
    </currency>
    <!-- one more <currency> entry per <ACTIVE_CCYS> code: isoCode, conversionRate, active=true -->
</CurrencySettings>
```
- Hand-off only: from API v68.0 an admin deploy of this body turns Multi-Currency on; `corporateCurrency` is also listed as an active `currency`, and `currency` entries are inserted or updated by ISO code. The Tooling `CurrencySettings` read and the `CurrencyType` query are the proof, not the deploy result. → FP-1.2

**1.12 Active currencies / corporate currency — fallback UI path**
- Company Information → Manage Currencies → "Add Active Currency" per `<ACTIVE_CCYS>` entry; for a different `<CORP_CCY>`, the "Change Corporate Currency Setup Assistant". Order: 1.11 UI, `POST`, this UI path, query.

**1.13 Enterprise Territory Management — exact click target and read-back** (the body is admin hand-off only)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Territory2Settings xmlns="http://soap.sforce.com/2006/04/metadata">
    <enableTerritoryManagement2>true</enableTerritoryManagement2>
</Territory2Settings>
```
- Click **Enable Sales Territory** by accessible role button and exact name (coordinates or label text silently no-op), then read back with the Tooling query (a click is not proof). → FP-1.4

**1.14–1.17 Org preference PATCH skeleton (repeat per name)**

```http
PATCH /services/data/v<API_VER>/setup/org/preferences/<PreferenceName>
Content-Type: application/json

{ "desiredState": true }          → response { "isPreferenceEnabled": true }
```
- A rejected PATCH or a response other than `true`: apply the Rejected setting change rule ([Tools and browser automation](how-the-agent-runs-this-thread.md), [How the agent runs this thread](how-the-agent-runs-this-thread.md)); name the preference and send no further PATCH.
- Never use the Setup UI's "Enable All" button (fields cannot be reviewed before they flip).

**1.18 / 1.18a Surveys and Account Plans settings** (the Survey body is admin hand-off only; the AccountPlan body is the `PUT` `xmlRep`)

```xml
<!-- Survey.settings-meta.xml -->
<?xml version="1.0" encoding="UTF-8"?>
<SurveySettings xmlns="http://soap.sforce.com/2006/04/metadata">
    <enableSurvey>true</enableSurvey>
</SurveySettings>
```
```xml
<!-- AccountPlan.settings-meta.xml -->
<?xml version="1.0" encoding="UTF-8"?>
<AccountPlanSettings xmlns="http://soap.sforce.com/2006/04/metadata">
    <enableAccountPlan>true</enableAccountPlan>
</AccountPlanSettings>
```
- Without Account Plans the install fails on the Account Plan layout (2.4). Surveys: Setup UI (1.18). Account Plans: `PUT` `AccountPlanSettings` / `AccountPlan` (1.18a), its own call; then read both describes.

### End State

| Area | End state | Where to see it | Verified by |
| :---- | :---- | :---- | :---- |
| Base package features | Chatter + base Industries flags on | Tooling `ChatterSettings` read; `GET` `IndustriesSettings` | 1.2 |
| Address model | State/Country Picklists converted | Account describe (`BillingCountryCode`) | 1.4 |
| Account record types | `Business_Account` and `PersonAccount` visible to `<ADMIN_USER>` | `RecordType` + `PermissionSetAssignment` queries, Account describe | 1.5–1.6, 1.8a |
| Person Accounts | Enabled | Account describe (`IsPersonAccount`) | 1.8 |
| Currency | Security Contact set (or recorded absent); Multi-Currency active; `<CORP_CCY>`/`<ACTIVE_CCYS>` applied (non-default only after the 1.10 live stop) | Tooling `CurrencySettings` read + `CurrencyType` query | 1.9, 1.11, 1.12 |
| Territory management | ETM enabled | Tooling `Territory2Settings` read | 1.13 |
| Org preferences | 4 preferences enabled | 4× `GET` | 1.14–1.17 |
| Surveys | Enabled | Tooling `SurveySettings` read | 1.18 |
| Account Plans | Enabled; objects describable | `GET` `AccountPlanSettings` + describe | 1.18a |
| Known gap | Document Management entities absent (no Life Sciences Cloud for Customer Engagement org permission (`IndustriesLSOCE`)); `KNOWN_LIMITATION` (K9) | Gap journal | 1.2 |

### Checkpoint 1
Report: status; changed (settings writes and Setup UI changes, record types + permission set, 4 preference PATCHes, `act-1-summary.md`); reused (fields already `true` at baseline); verified (every postcondition above); known limitations (Document Management, `KNOWN_LIMITATION`, K9); open items (non-default currency checks, if required); actual duration. Update the run manifest (`resumePointer` → `2.in`, Act 1 status → terminal). Then ask: **"Act 1 is complete. Ready to continue to Act 2: Package install & admin access?"** At the checkpoint set `resumePointer` to `2.in`.
