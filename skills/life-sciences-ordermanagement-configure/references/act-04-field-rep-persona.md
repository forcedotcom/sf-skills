<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Act 4 — Field Rep persona

**Purpose.** Create the custom Field Rep profile and permission set, provision the Field Rep user, grant the standard Order Management/Store Check runtime licences and permission sets, and prove the Field Rep's effective access, without ever broadening access as a side effect of fixing an error. **Estimated duration:** ~20 agent minutes + 5–10 human minutes (inputs step and rep decisions; +5 if `RUN_REP_CLI_CHECK = yes`). **Depends on:** Act 2 (package installed), Act 3 (Store Check and Quotes enabled), Act 1 (`Account.Business_Account` record type, Enterprise Territory Management enabled). **Deferred steps:** 4.9a-4.9c (the Quote permission set and the Sales Transaction Type grant) cannot run here, because the permission set and the object do not exist until the Order Management Turn On (Act 6) and the Act 7 pricing prerequisite. They are defined here and run from 6.5a (after 6.5) and 7.16a (after 7.16).

### Story

The riskiest decision is Quote/App Usage Assignment (AUA) access. `AppUsageAssignment` has no row-level sharing: anyone who can read it reads **every** AUA record. The only standard set that lets the Field Rep create a Quote also grants AUA Read/Create, with no narrower replacement. Quote creation is in scope; the assignment is consent row C14d, so 4.9a runs the C14 check first, and the Checkpoint 4 disclosure states the side effect. The Quote set (`RevLifecycleManagementQuotePricesTaxes`) is created by the Act 6 Turn On, so the exposure starts at 4.9a, not 4.5.

Salesforce silently drops a Permission Set License (PSL) about a second after the only permission set using it is removed. Hence PSLs first, then permission sets, in separate calls, and never a removal as a side effect.

### User Thread

| User Thread | Known Gaps |
| :---- | :---- |
| 🧑‍💼 Admin: "Set up the Field Rep's access." 🤖 Agent: clones `Minimum Access - Salesforce` into `<FIELD_REP_PROFILE>` and builds `<FIELD_REP_PS>` (the Sales Transaction Type grant comes at 4.9b), confirming names first *(P1, P3)*. | None. |
| 🧑‍💼 Admin: "Why read every App Usage Assignment?" 🤖 Agent: AUA has no row-level sharing, so any Quote-creating user gets org-wide AUA Read; granted and disclosed in the Act summary *(P4)*. | Accepted, not mitigated; no narrower standard set exists. |
| 🧑‍💼 Admin: "How do I know the rep sees what I gave them?" 🤖 Agent: reads `UserRecordAccess`/UI API as the admin; with `RUN_REP_CLI_CHECK = yes` it runs a short-lived CLI session as the rep. Removing the sole set that needs a PSL auto-unassigns it, so both lists are read before and after any removal *(P1, P2, P5)*. | The CLI session needs one human OAuth-consent click. No removal is planned here. |

### Build steps

| # | Step | API / metadata name | Mechanism | Postcondition (query/check) | Idempotency (detect → reuse, else create) | Playbook |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 4.in | Ask this Act's inputs: `FIELD_REP_USER`, `FIELD_REP_PROFILE`, `FIELD_REP_PS`, `MANAGER_USER`, `RUN_REP_CLI_CHECK` | n/a | 👤 HUMAN — list each of these keys that is still missing or `PENDING` in the frozen copy, with its recommended answer and source from the [Runtime input schema](runtime-input-schema.md); the customer accepts, edits or answers. Validate, then write to the frozen copy and the manifest (`answered` or `accepted recommendation`) | Every key listed is filled; none `PENDING` | Keys already filled are not asked again; if none are missing, the step passes with no stop | — |
| 4.1 | Clone Minimum Access into the Field Rep profile + create the Field Rep route-access permission set, as two `/headless/metadata` calls | `Profile:<FIELD_REP_PROFILE>`, `PermissionSet:<FIELD_REP_PS>` | Two `/headless/metadata` calls ([Speed rule 2](how-the-agent-runs-this-thread.md)): `POST` `Profile` / `<FIELD_REP_PROFILE>`, then `POST` `PermissionSet` / `<FIELD_REP_PS>` (bodies in step details). No rollback: if the permission set is rejected, the profile stays; report it and retry the permission set only. **Do not include `SalesTransactionType`**: the object does not exist yet and the write is rejected (`no CustomObject named SalesTransactionType found`). It is granted at 4.9b | **Profile** (read back through the profile-owned `PermissionSet` sObject, the authoritative view; a `GET` of the profile shows only the payload's five and omits platform-seeded defaults, so the two reads disagree by design, typically 5 vs 9): the five payload user permissions (`ActivitiesAccess`, `ApiEnabled`, `LightningConsoleAllowedForUser`, `LightningExperienceUser`, `ViewHelpLink`) are enabled; further enabled permissions are only this org's `Minimum Access - Salesforce` defaults (typically 4: the Chatter user permission, `FlowUFLRequired`, `EmailTemplateManagement`, `EmailAdministration`; varies by org/release); zero object/record-type grants; field, tab and app-visibility rows equal to this org's Minimum Access - Salesforce rows (compare with the same queries on that profile; counts vary widely). Extras or default app rows: `PASSED_WITH_NOTES` + `KNOWN_LIMITATION` **(K16)**, continue. **PS**: exists, `ViewDeveloperName` enabled, zero object-permission rows (the `SalesTransactionType` row arrives at 4.9b) | Query `Profile`/`PermissionSet` by `Name`; both exist with this exact shape → reuse (zero writes); one exists with another shape and was not created by this run → ⏸ STOP in the P5 format with the diff (adding permissions widens it for every user who has it); on the customer's yes `PUT` the `GET` body plus only the missing elements (Write safety), never the payload body over it; absent → `POST` the full bodies | FP-4.1 |
| 4.2 | Add app visibility, Account layout assignment, and the Accounts tab to the same profile/PS | `Profile:<FIELD_REP_PROFILE>` (`applicationVisibilities`, `layoutAssignments`), `PermissionSet:<FIELD_REP_PS>` (`tabSettings`) | Two `PUT` calls (4 rows in 3 element types): the profile (`applicationVisibilities`, `layoutAssignments`), then the permission set (`tabSettings`). Send the **whole** bodies (the `GET` result plus the deltas), never the delta snippets: see "Permission-set fragments replace" under 4.1 details. A new custom profile already has an `lsc4ce__lifeSciencesCommercial` `applicationVisibilities` row with `visible=false` (copied from Minimum Access): set that row to `visible=true` and do not add a second row | `applicationVisibilities` for the Life Sciences Commercial app = visible/non-default; profile `layoutAssignments` for default Account **and** `Account.Business_Account` → the standard Account layout; PS `tabSettings` for the managed Accounts tab = Visible. Read back with `GET` `Profile` / `<FIELD_REP_PROFILE>` and `GET` `PermissionSet` / `<FIELD_REP_PS>` | Read back the 4 rows; all present → reuse; else `PUT` the whole bodies | FP-4.2 |
| 4.3 | Create or reuse the Field Rep user | `User` | REST `POST /sobjects/User`. First confirm the Salesforce license has capacity: `SELECT Name, TotalLicenses, UsedLicenses FROM UserLicense WHERE Name='Salesforce'` (`UsedLicenses` < `TotalLicenses`) | User exists, `IsActive=true`, `ProfileId=<FIELD_REP_PROFILE>`, exactly one profile-owned `PermissionSetAssignment`, zero other assignments | Query `User` by `Username`; present with matching `ProfileId` → reuse; else create | — |
| 4.4 | Assign the standard runtime Permission Set Licenses (10) | `PermissionSetLicenseAssign` ×10 | sObject Collections `POST …/composite/sobjects`, `allOrNone=true`, one request, 10 records | Exactly 10 `PermissionSetLicenseAssign` rows for `<FIELD_REP_USER>`, each license usage +1 | Query by `AssigneeId`; insert only the missing PSL rows | FP-4.4 |
| 4.5 | Assign the standard + custom runtime Permission Sets (11 now; the 12th, the Quote set, follows at 4.9a) | `PermissionSetAssignment` ×11 | sObject Collections `POST …/composite/sobjects`, `allOrNone=true`, one request, 11 records, run only after 4.4's read-back shows all 10 PSLs. `RevLifecycleManagementQuotePricesTaxes` is **not** in this batch (it does not exist until 6.4, so it cannot be looked up or assigned here) | 11 non-profile-owned `PermissionSetAssignment` rows for `<FIELD_REP_USER>` (12 total with the profile-owned one); PSL count still 10; View All Data/Modify All Data/Manage Users/Customize Application all false; STT, AUA and Quote object rows **zero** | Query by `AssigneeId`; insert only the missing PS rows | FP-4.4, FP-4.3, FP-4.5 |
| 4.6 | Verify effective access, read-only (runs now and again at 4.9a and 4.9c) | — | Admin-side SOQL over the rep's assigned permission sets: `SELECT SobjectType, PermissionsRead, PermissionsCreate, PermissionsEdit, PermissionsDelete, PermissionsViewAllRecords, PermissionsModifyAllRecords FROM ObjectPermissions WHERE SobjectType IN ('SalesTransactionType','AppUsageAssignment','Quote') AND ParentId IN (SELECT PermissionSetId FROM PermissionSetAssignment WHERE AssigneeId = '<ID:FIELD_REP_USER>')`; `SELECT PermissionsViewAllData, PermissionsModifyAllData, PermissionsManageUsers, PermissionsCustomizeApplication FROM PermissionSet WHERE Id IN (SELECT PermissionSetId FROM PermissionSetAssignment WHERE AssigneeId = '<ID:FIELD_REP_USER>')`; and the exposure query `SELECT Parent.Name, Parent.IsCustom, SobjectType, PermissionsViewAllRecords, PermissionsModifyAllRecords FROM ObjectPermissions WHERE (PermissionsViewAllRecords = true OR PermissionsModifyAllRecords = true) AND ParentId IN (SELECT PermissionSetId FROM PermissionSetAssignment WHERE AssigneeId = '<ID:FIELD_REP_USER>')`. A check from the rep's own session runs only if `RUN_REP_CLI_CHECK = yes`, after 4.7 | **First run:** STT/AUA/Quote rows zero (expected while 4.9 is deferred); none of the four admin-level permissions true. **After 4.9a-4.9b:** grants match the 4.9c table. **Exposure rule:** View All only on (a) `SalesTransactionType` from `<FIELD_REP_PS>` (after 4.9b) and (b) reference/config objects from Salesforce-managed sets (`Parent.IsCustom = false`; objects such as `CodeSet`, `WorkType`, `Location`, `TimePeriod`, via `HealthCloudStarter`, `IndustriesVisit`, `LifeSciencesFieldSalesRepresentative`; the count varies by release), which is `PASSED_WITH_NOTES` + `KNOWN_LIMITATION` **(K16)**: list it, don't stop. Modify All only where the source is the standard `IndustriesVisit` set on `AssessmentIndicatorDefinition`, `GnrcVstKeyPerformanceInd`, `GenericVisitTask` and `GenericVisitTaskContext` **(K15)**, listed at Checkpoint 4 as `KNOWN_LIMITATION`. Any other Modify All, any other View All (including any from the profile or from a custom set other than (a)) is a FAIL: stop in the P5 format (FP-4.6); change no permission set | Re-run anytime; no state change | FP-4.6 |
| 4.7 | Run only if `RUN_REP_CLI_CHECK = yes` — bootstrap a short-lived Field Rep CLI session for a live-context proof | `PermissionSet:<PFX>Temp_CLI_OAuth_Approval` (`CanApproveUninstalledApps` only) | `POST` `PermissionSet` / `<PFX>Temp_CLI_OAuth_Approval` → assign to `<FIELD_REP_USER>` → `sf org login web --alias <PFX>field_rep --instance-url <MY_DOMAIN_URL>` → 👤 HUMAN signs in as the Field Rep with the rep's own credentials (the agent never sets or sees a password; a user with no credentials yet gets the standard emailed link, which the rep opens) and completes OAuth consent for the CLI connected app → remove the assignment with `DELETE /services/data/v<API_VER>/sobjects/PermissionSetAssignment/<Id>` and leave the unassigned set in place (report it at Checkpoint 4) (unverified — fallback: skip 4.7 and rely on the 4.6 admin-side check, record `PASSED` and list the substitution) | Field Rep CLI alias authenticated (Login History shows `Remote Access 2.0`/CLI success); afterwards `<FIELD_REP_USER>`'s permission-set-assignment count equals the baseline read immediately before this step (do not hard-code it) | `RUN_REP_CLI_CHECK = no` (no CLI on the rep side) → mark `skipped`; 4.6 stands and no temporary set is created. The session should persist after the assignment is removed; if it does not, re-run 4.7 for each later rep-session check | FP-4.7 |
| 4.8 | Set the rep's manager and personal currency | `User` (`ManagerId`, `DefaultCurrencyIsoCode`) | REST `PATCH /sobjects/User/<ID:FIELD_REP_USER>` `{"ManagerId":"<ID:MANAGER_USER>","DefaultCurrencyIsoCode":"<STORE_n.currency>"}`, where `<STORE_n.currency>` is the one store currency recorded in the manifest at 0.11 item (2) (the per-store rows asked at 5.in must equal it; 5.8 re-checks) | `SELECT ManagerId, DefaultCurrencyIsoCode FROM User WHERE Id = '<ID:FIELD_REP_USER>'` returns `<MANAGER_USER>` and the stores' currency | Both match → `reused`; else PATCH. The manager's territory assignment for Act 14's unlock test is created at 5.4a | FP-4.8 |
| 4.9a | **DEFERRED; runs as 6.5a, immediately after 6.5** (Turn On confirmed). Assign the Quote permission set | `PermissionSetAssignment` → `RevLifecycleManagementQuotePricesTaxes` | **C14 check ([Irreversible-action consent list](irreversible-action-consent-list.md))** first (org-wide `AppUsageAssignment` Read). REST `POST /sobjects/PermissionSetAssignment` for `<FIELD_REP_USER>`. Its PSL (`RevenueLifecycleManagementUserPsl`) was assigned in 4.4, so no PSL call | Set exists (created by 6.4); 1 new assignment row; PSL count still 10; rep holds Quote CRUD (no View All/Modify All) and AUA Read/Create: the AUA exposure disclosed at Checkpoint 4 begins here. The 4.6 exposure query then also returns one View All row on `LegalEntity` from this standard set; expected, not a finding | Query first; present → skip | FP-4.3 |
| 4.9b | **DEFERRED; runs as 7.16a, immediately after 7.16** (the 7.16 prerequisite permission set is on `<ADMIN_USER>`, so the object is describable). Grant the rep Sales Transaction Type access | `PermissionSet:<FIELD_REP_PS>` (`objectPermissions` → `SalesTransactionType`) | **`GET`** `PermissionSet` / `<FIELD_REP_PS>`, add the 4.9 block below, `PUT` the **whole `GET` body**, then compare counts with the pre-write `GET`. Precondition: `GET /sobjects/SalesTransactionType/describe` succeeds. If NOT_FOUND: confirm the 7.16 prerequisite set is assigned to `<ADMIN_USER>`, wait 30 s, retry once; still NOT_FOUND → stop `BLOCKED_STT_NOT_DESCRIBABLE` (Act 4 stays `PASSED_WITH_NOTES` with 4.9b/4.9c open); do not loop | PS read-back: `SalesTransactionType` Read + View All, no Create/Edit/Delete/Modify All; `ViewDeveloperName` and the `AccountFilter` tab setting still present (counts = pre-write `GET` plus exactly one object row) | Read back the PS; grant present → skip | FP-4.1 |
| 4.9c | Re-run the 4.6 checks and record the final Act 4 state | — | Same queries as 4.6; also `SELECT COUNT() FROM PermissionSetLicenseAssign WHERE AssigneeId = '<ID:FIELD_REP_USER>'` | 10 PSLs; permission-set assignments = 14 including the profile-owned row (12 after 4.5, +1 Quote set at 4.9a, +1 `<PFX>Business_Account_RT_Access` at 5.5); effective access = STT Read + View All, AUA Read/Create, Quote CRUD (no View All/Modify All on AUA or Quote); admin-level permissions all false; the 4.6 exposure rule holds | Re-run anytime; no state change | FP-4.6 |

#### Step details

Lookups used in the bodies (natural keys, run once before 4.4) (the licence half already ran as the 0.9b gate; a name missing now means provisioning changed since Act 0 or 0.9b was passed without all 10: ⏸ STOP and report it, the same hard stop as 0.9b, and never defer it past 4.4; the permission sets `CorePricingRunTimeUser`, `DocumentBuilderUser` and `ProductDiscoveryUser` arrive with their licences, while `RevLifecycleManagementQuotePricesTaxes` and `RevLifecycleManagementCalculatePricesApi` appear only after the Act 6 Turn On, see FP-4.5): `<ID:PSL:x>` = `SELECT Id, DeveloperName FROM PermissionSetLicense WHERE DeveloperName IN (<the 10 names below>)`; `<ID:PS:x>` = `SELECT Id, Name FROM PermissionSet WHERE Name IN (<the 11 names below, with <FIELD_REP_PS> as its value>)`. Each name must return exactly one row; otherwise stop and report the missing name.

**4.1 Profile + permission set** (`type` / `fullName`: `Profile` / `<FIELD_REP_PROFILE>`, `PermissionSet` / `<FIELD_REP_PS>`)
```xml
<!-- xmlRep: Profile / <FIELD_REP_PROFILE> -->
<Profile xmlns="http://soap.sforce.com/2006/04/metadata">
  <custom>true</custom>
  <userLicense>Salesforce</userLicense>
  <userPermissions><enabled>true</enabled><name>ActivitiesAccess</name></userPermissions>
  <userPermissions><enabled>true</enabled><name>ApiEnabled</name></userPermissions>
  <userPermissions><enabled>true</enabled><name>LightningConsoleAllowedForUser</name></userPermissions>
  <userPermissions><enabled>true</enabled><name>LightningExperienceUser</name></userPermissions>
  <userPermissions><enabled>true</enabled><name>ViewHelpLink</name></userPermissions>
</Profile>
```
```xml
<!-- xmlRep: PermissionSet / <FIELD_REP_PS> -->
<PermissionSet xmlns="http://soap.sforce.com/2006/04/metadata">
  <label><FIELD_REP_PS> (Route Access)</label>
  <hasActivationRequired>false</hasActivationRequired>
  <userPermissions><enabled>true</enabled><name>ViewDeveloperName</name></userPermissions>
</PermissionSet>
```
- Write exactly these five user permissions whatever this org's Minimum Access holds; do not clone extras. The Chatter user permission is not written: the platform copies it from Minimum Access, where it is on by default. Chatter is on by now (1.2), so Minimum Access carries it. The platform seeds a new custom profile with the org's Minimum Access defaults and default app visibilities (typically 9 user permissions, 14 app rows): a known platform outcome, not a write error. `ApiEnabled` and `LightningExperienceUser` are the only two this build adds; add nothing else.
- Do **not** add `AppUsageAssignment`, `Opportunity` or `Quote` rows to this set. AUA/Opportunity/Quote access comes entirely from the 4.5 assignments. A custom grant triggers a Metadata-API dependency chain (AUA Read needs Read on Quote, Order, Asset or Contract; Quote Read needs Opportunity Read) that only resolves with View All, which breaks least privilege. → FP-4.1.
- `ViewDeveloperName` is required: on first iPad login the app queries `LifeSciConfigCategory.DeveloperName`; without the permission login fails with `INVALID_FIELD: No such column 'DeveloperName'` even though authentication succeeded, and retrying does not help (→ FP-9.5).
- **Permission-set fragments replace, they do not merge.** A `PUT` of a permission set holding only the new element replaces the whole set and silently removes every other grant (and is rejected without `<label>`). A profile `PUT` merges, but send the whole body anyway so the count compare is the same. For every later edit (4.2, 4.9b, Acts 8 and 9): `GET` the component, add the element, `PUT` the whole body, compare counts with the pre-write `GET` (Write safety).

**4.2 App visibility, Account layout, Accounts tab** (add to the 4.1 bodies; `PUT` the whole bodies)
```xml
<!-- add to the profile -->
<applicationVisibilities>
  <application>lsc4ce__lifeSciencesCommercial</application>
  <default>false</default>
  <visible>true</visible>
</applicationVisibilities>
<layoutAssignments>
  <layout>Account-Account Layout</layout>
</layoutAssignments>
<layoutAssignments>
  <layout>Account-Account Layout</layout>
  <recordType>Account.Business_Account</recordType>
</layoutAssignments>
```
```xml
<!-- add to the permission set -->
<tabSettings>
  <tab>lsc4ce__AccountFilter</tab>
  <visibility>Visible</visibility>
</tabSettings>
```
- Without `applicationVisibilities` the installed app never shows in App Launcher for a custom profile.
- Without both `layoutAssignments` rows, any Account create/edit panel the rep opens (including a Quote "New Account" lookup) fails with `UNKNOWN_EXCEPTION: Unexpected Error when retrieving 'Account' Layout Information: Layout contains no sections!`. Leave profile-level Business Account **visibility** alone: it comes from the permission set built in 1.6 and assigned at 5.5. → FP-4.2.
- `lsc4ce__AccountFilter` is the package's own Accounts tab (not `standard-Account`, which this build does not add). A subscriber cannot edit a managed app's tab list, but a package tab needs only the permission-set `tabSettings` grant. (`subscriberTabs`, for tabs the package did not ship such as `standard-Visit`/`standard-Quote`, is used in Acts 8/9.) `tabVisibilities` is the Profile element; a PermissionSet uses `tabSettings`.
- Deferred to later Acts on this profile/PS: `standard-Quote` tab, Quote record-type visibility, Quote layout, `Quote.SalesTransactionTypeId`/`Quote.Status` FLS (Act 8); `standard-Visit` tab (via `subscriberTabs`), `Visit.Store_Check` record-type visibility and layout (Act 9).

**4.3 Field Rep user**
```json
{
  "FirstName": "<FIELD_REP_USER.firstName>", "LastName": "<FIELD_REP_USER.lastName>",
  "Alias": "<FIELD_REP_USER.alias>", "CommunityNickname": "<FIELD_REP_USER.nickname>",
  "Username": "<FIELD_REP_USER.username>", "Email": "<FIELD_REP_USER.email>",
  "ProfileId": "<ID:FIELD_REP_PROFILE>",
  "LocaleSidKey": "<FIELD_REP_USER.locale>", "LanguageLocaleKey": "<FIELD_REP_USER.language>", "TimeZoneSidKey": "<FIELD_REP_USER.timeZone>",
  "EmailEncodingKey": "UTF-8", "IsActive": true, "ManagerId": null, "UserRoleId": null
}
```
- Every value comes from `<FIELD_REP_USER>` as frozen at 4.in; never default the locale or language. `ManagerId` is set at 4.8; `UserRoleId` stays `null`. Before creating, confirm zero existing matches for `Username` and `CommunityNickname`.

**4.4 PSL assignment** — one Collections call (`POST /services/data/v<API_VER>/composite/sobjects`), separate from 4.5. Template record, repeated for each of the 10 names below:
```json
{"allOrNone": true, "records": [
  {"attributes":{"type":"PermissionSetLicenseAssign"},"AssigneeId":"<ID:FIELD_REP_USER>","PermissionSetLicenseId":"<ID:PSL:ActionPlansPsl>"}
]}
```
- The 10 PSL developer names: `ActionPlansPsl`, `ContextServiceRuntimePsl`, `CorePricingRunTime`, `DocumentBuilderUserPsl`, `HealthCloudStarter`, `IndustriesLSC4CEPsl`, `IndustriesVisitPsl`, `ProductCatalogManagementViewerPsl`, `ProductDiscoveryUserPsl`, `RevenueLifecycleManagementUserPsl`.
- Never combine a PSL assignment and the permission set that depends on it in one atomic request: it fails with `DUPLICATE_VALUE` (PSL side) and `PROCESSING_HALTED` (permission-set side) because the platform's own PSL↔set management races the explicit insert. Two sequential calls (PSLs committed and read back, then sets). → FP-4.4.

**4.5 Permission-set assignment** — one Collections call, same template with type `PermissionSetAssignment` and `"PermissionSetId":"<ID:PS:ActionPlans>"`, one record per name:
```json
{"allOrNone": true, "records": [
  {"attributes":{"type":"PermissionSetAssignment"},"AssigneeId":"<ID:FIELD_REP_USER>","PermissionSetId":"<ID:PS:ActionPlans>"}
]}
```
- The 11 permission-set names in this batch: `ActionPlans`, `ContextServiceRuntimePsl` (the set's own developer name matches its PSL's; not a typo), `CorePricingRunTimeUser`, `DocumentBuilderUser`, `HealthCloudStarter`, `IndustriesVisit`, `LifeSciencesCore`, `LifeSciencesFieldSalesRepresentative`, `ProductCatalogManagementViewer`, `ProductDiscoveryUser`, `<FIELD_REP_PS>`. The 12th, `RevLifecycleManagementQuotePricesTaxes`, is assigned at 4.9a.
- PSL each set needs (two need none, hence 12 sets and 10 PSLs): `ActionPlans` → `ActionPlansPsl`; `ContextServiceRuntimePsl` → `ContextServiceRuntimePsl`; `CorePricingRunTimeUser` → `CorePricingRunTime`; `DocumentBuilderUser` → `DocumentBuilderUserPsl`; `HealthCloudStarter` → `HealthCloudStarter`; `IndustriesVisit` → `IndustriesVisitPsl`; `LifeSciencesCore` → none; `LifeSciencesFieldSalesRepresentative` → `IndustriesLSC4CEPsl`; `ProductCatalogManagementViewer` → `ProductCatalogManagementViewerPsl`; `ProductDiscoveryUser` → `ProductDiscoveryUserPsl`; `RevLifecycleManagementQuotePricesTaxes` → `RevenueLifecycleManagementUserPsl`; `<FIELD_REP_PS>` → none.
- `RevLifecycleManagementQuotePricesTaxes` is the one standard set that both grants Quote Create and brings org-wide AUA Read/Create (see Story). Assign it at 4.9a after the C14 check (C14d); the Checkpoint 4 disclosure states the side effect.
- **Never remove a permission set from this user as a side effect of another fix.** If a PSL-licensed set is removed later, read the PSL list straight after: the platform auto-unassigns the sole dependent PSL about a second later. The right postcondition is "N-1 PSLs remain, and the dropped one is the sole dependent of the removed set", not "PSL count unchanged". → FP-4.3.
- Verify: 10 PSL assignments (unchanged), 11 non-profile-owned permission-set assignments (12 total with the profile-owned one), zero View All Data/Modify All Data/Manage Users/Customize Application in the effective stack.

**4.9 Deferred grants.** 4.9a runs as 6.5a; 4.9b and 4.9c run as 7.16a; run them from here and return to the calling step. Before Turn On the Quote set does not exist, and before the Act 7 prerequisite `SalesTransactionType` is not describable (a write carrying the STT grant is then rejected). The Turn On alone does not make STT describable: `<ADMIN_USER>` must hold the Core CPQ calculate-prices set (7.16).
Added at 4.9b (`GET` `PermissionSet` / `<FIELD_REP_PS>`, add this block, `PUT` the whole body; never this block alone):
```xml
<objectPermissions>
  <object>SalesTransactionType</object>
  <allowRead>true</allowRead>
  <viewAllRecords>true</viewAllRecords>
  <allowCreate>false</allowCreate><allowEdit>false</allowEdit><allowDelete>false</allowDelete><modifyAllRecords>false</modifyAllRecords>
</objectPermissions>
```

**4.7 CLI-session bootstrap** (`RUN_REP_CLI_CHECK = yes` only; `POST` `PermissionSet` / `<PFX>Temp_CLI_OAuth_Approval`)
```xml
<PermissionSet xmlns="http://soap.sforce.com/2006/04/metadata">
  <label><PFX_LABEL> Temporary CLI OAuth Approval</label>
  <hasActivationRequired>false</hasActivationRequired>
  <userPermissions><enabled>true</enabled><name>CanApproveUninstalledApps</name></userPermissions>
</PermissionSet>
```
- Only `CanApproveUninstalledApps`. It exists solely so the Field Rep can approve the CLI connected app's OAuth consent once (👤 HUMAN click); remove the assignment (`DELETE /services/data/v<API_VER>/sobjects/PermissionSetAssignment/<Id>`) right after the login is recorded and leave the unassigned set in place (listed at Checkpoint 4). Do not use the session for any mutation a later Act does not explicitly authorize.

### End State

| Area | End state | Where to see it | Verified by |
| :---- | :---- | :---- | :---- |
| Profile | `<FIELD_REP_PROFILE>` exists, 5 payload user permissions enabled (plus this org's Minimum Access defaults and platform-default app grants, K16), Life Sciences Commercial app visible, Account layout mapped (default + Business Account) | Setup → Profiles → `<FIELD_REP_PROFILE>` | Metadata read-back |
| Custom permission set | `<FIELD_REP_PS>` exists: `ViewDeveloperName`, Accounts tab Visible; STT Read+View All added at 4.9b | Setup → Permission Sets → `<FIELD_REP_PS>` | Metadata read-back |
| User | `<FIELD_REP_USER>` active; at the end of this Act 12 permission-set assignments (11 + profile-owned), 10 PSL assignments; the Quote set (4.9a) and 5.5's assignment follow (14 at 4.9c) | Setup → Users → `<FIELD_REP_USER>` | SOQL `PermissionSetAssignment`/`PermissionSetLicenseAssign` by `AssigneeId` |
| Effective access | After 4.9a-4.9b: Quote CRUD (no View All/Modify All), AUA Read/Create org-wide (no View All/Modify All), STT Read+View All. Before them, none of the three | Admin-side `ObjectPermissions` queries (`UserRecordAccess`/UI API describe as Field Rep if `RUN_REP_CLI_CHECK = yes`) | Steps 4.6/4.9c/4.7 |

### Checkpoint 4
Report: status, changed/reused/verified counts (profile, PS, user, 10 PSLs, 11 PSs; the 12th follows at 4.9a), where to see each, **disclose explicitly: granting `RevLifecycleManagementQuotePricesTaxes` gives the Field Rep org-wide `AppUsageAssignment` Read, any AUA record in the org regardless of owner, because AUA has no row-level sharing; it is required for Quote creation and is not mitigated; in this build it starts at 4.9a, after the Order Management Turn On**, open items (4.9a after 6.5; 4.9b-4.9c after 7.16; Quote FLS/tab/record-type deferred to Act 8; Visit tab/record-type to Act 9; profile extras and standard-set View All as K16 `KNOWN_LIMITATION`; IndustriesVisit Modify All as K15; the unassigned `<PFX>Temp_CLI_OAuth_Approval` set if 4.7 ran), actual duration; update the run manifest. Then ask: **"Act 4 is complete. Ready to continue to Act 5: Territory & store foundation?"**
