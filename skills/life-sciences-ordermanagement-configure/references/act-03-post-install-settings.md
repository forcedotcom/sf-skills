<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Act 3 — Post-install settings

**Purpose.** Turn on the package-specific settings and mobile-admin permissions that Store Check, Order Management and the Field Rep persona build on. **Estimated duration:** 10 agent minutes (+5 human minutes if `PLAYWRIGHT_AVAILABLE = no` and a UI fallback is needed). **Depends on:** Act 2 (package installed, admin provisioned).

### User Thread

| User Thread | Needed (features, settings, services) | Known Gaps |
| :---- | :---- | :---- |
| 🤖 Agent: one `PUT` of `IndustriesSettings` turns on Store Check and Group Membership; it verifies the setting changed, not just that the write returned *(P3)*. | `PUT` then `GET` `IndustriesSettings` / `Industries` | — |
| 🤖 Agent: checks whether standard Quotes are already on and skips if so; grants one consolidated permission set for mobile metadata generation *(P1, P3)*. | `QuoteSettings` / `Quote`; custom permission set with 4 user permissions for `<ADMIN_USER>` | Act 6 (6.4) also enables Quotes; detect-first avoids redoing it. |
| 🤖 Agent: the RSVP toggle can show "Off" when the service is on, so it checks the records *(P5)*. | `EmailServicesFunction` / `EmailServicesAddress` query | The toggle read-back is unreliable (FP-3.2). |

### Build steps

Metadata writes for 3.1–3.6 are one `/headless/metadata` call each ([Speed rule 2](how-the-agent-runs-this-thread.md)): 3.1 and 3.5 `PUT` `IndustriesSettings` / `Industries`, 3.2 `PUT` `QuoteSettings` / `Quote`, 3.6 `POST` `PermissionSet` / `<PFX>Mobile_Metadata_Admin` (absent) or `PUT` of the whole set (present).

| # | Step | API / metadata name | Mechanism | Postcondition (query/check) | Idempotency (detect → reuse, else create) | Playbook |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 3.1 | Enable Store Check | `IndustriesSettings.enableStoreCheck` | One `PUT` `IndustriesSettings` / `Industries` with `enableStoreCheck=true` and `enableGroupMembershipPref=true` (also covers 3.3). If the read-back stays `false`: 🖱️ UI fallback (fallback: 👤 HUMAN) via Playwright (👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`): Salesforce Go Store Check feature page, click "Turn On" (opens a confirmation modal), then "Turn On" inside the modal (this click persists it) | `GET` `IndustriesSettings` / `Industries` → `enableStoreCheck=true` | Read-back first; already `true` → skip the write and both clicks | FP-3.1 |
| 3.2 | Enable Standard Quotes | `QuoteSettings.enableQuote` | `PUT` `QuoteSettings` / `Quote` with `enableQuote=true` only. If the read-back stays `false`: 🖱️ UI fallback (unverified — fallback: same tool rules as 3.1, 👤 HUMAN) `/lightning/setup/QuoteSettings/home`: "Enable Quotes" checkbox → Save | `GET` `QuoteSettings` / `Quote` → `enableQuote=true`; record `enableQuotesWithoutOppEnabled` (expected `false` on a new org, `true` where Order Management is already On; either value is recorded, not a failure; 6.5 checks it after the Turn On) | Read-back first; already `true` (a later Act enabled it first) → skip | — |
| 3.3 | Enable Group Membership | `IndustriesSettings.enableGroupMembershipPref` | Covered by the 3.1 `PUT`. If the read-back stays `false`: 🖱️ UI fallback (unverified — fallback: same tool rules as 3.1, 👤 HUMAN) `/lightning/setup/GroupMembershipSettings/home`: click the switch's **visible label**, not the switch control | `GET` `IndustriesSettings` / `Industries` → `enableGroupMembershipPref=true` | Read-back first; already `true` → skip | — |
| 3.4 | Verify Consent Management | `PartyDataModelSettings.enableConsentManagement` | Read-only check | Tooling `SELECT Metadata FROM PartyDataModelSettings` → `enableConsentManagement` = `true` ([Speed rule 2](how-the-agent-runs-this-thread.md); on is the package default). If `false`: `PartyDataModelSettings` cannot be written on `/headless/metadata`, so 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`) — open `/lightning/setup/ConsentManagement/home` and turn it on (unverified — fallback: admin hand-off, [Speed rule 2](how-the-agent-runs-this-thread.md)), then repeat the query | Read-only unless found `false` | — |
| 3.5 | Set Record Type Routing preference | `IndustriesSettings.enableLifeSciRecTypeRoutgPref` | `PUT` `IndustriesSettings` / `Industries` with this one field | `GET` `IndustriesSettings` / `Industries` → `enableLifeSciRecTypeRoutgPref=true` | Read-back first; already `true` → skip | — |
| 3.6 | Create + assign mobile-admin permission set | `PermissionSet` (`<PFX>Mobile_Metadata_Admin`): `PermissionsGenerateLifeSciencesMetadata`, `PermissionsManageLifeSciMobileMetadata`, `PermissionsSkipVldBefMetadataGeneration`, `PermissionsViewDeveloperName` | `POST` (absent) or `PUT` of the whole set (present), then `PermissionSetAssignment` insert for `<ADMIN_USER>` | `SELECT PermissionsGenerateLifeSciencesMetadata, PermissionsManageLifeSciMobileMetadata, PermissionsSkipVldBefMetadataGeneration, PermissionsViewDeveloperName FROM PermissionSet WHERE Name='<PFX>Mobile_Metadata_Admin'` → all four `true`; `SELECT Id FROM PermissionSetAssignment WHERE PermissionSet.Name='<PFX>Mobile_Metadata_Admin' AND AssigneeId='<ID:ADMIN_USER>'` → 1 row | Query the set by `Name` and the assignment first. Set absent → `POST`. Set present → `GET` it, add only the missing permissions to the full body and `PUT` it (Write safety), compare counts with `.pre`. Assignment exists → skip insert, else create | — |
| 3.7 | Verify RSVP email service | `EmailServicesFunction` + `EmailServicesAddress` | Read-only `SELECT Id, FunctionName, IsActive FROM EmailServicesFunction` and `SELECT Id, LocalPart, IsActive FROM EmailServicesAddress`; also check no RSVP Apex class exists. Do NOT rely on the Setup toggle | Both have a row with `IsActive=true` → `PASSED`. Zero rows in both and no RSVP Apex class → `PASSED_WITH_NOTES` + `KNOWN_LIMITATION` **(K3)**: the install does not provision RSVP; nothing later in this thread depends on it; list it at Checkpoint 3 and continue (not a stop). A `LifeScienceRSVP` `EmailServicesFunction` row with no `EmailServicesAddress` row is the same outcome: `PASSED_WITH_NOTES` + `KNOWN_LIMITATION` (K3); record both counts | Read-only; never create it through the API. If the customer wants RSVP, that is a follow-up with their Salesforce account team | FP-3.2 |
| 3.8 | Write Act 3 summary | n/a | Write `act-3-summary.md` | File exists, matches Checkpoint 3 report | Overwrite on every run | — |

#### Step details

**3.1 Settings body** (`xmlRep` for `IndustriesSettings` / `Industries`)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<IndustriesSettings xmlns="http://soap.sforce.com/2006/04/metadata">
    <enableStoreCheck>true</enableStoreCheck>
    <enableGroupMembershipPref>true</enableGroupMembershipPref>
</IndustriesSettings>
```
- `GET` after the `PUT`. For 3.2 `PUT` `QuoteSettings` / `Quote` with `<enableQuote>true</enableQuote>` in a `<QuoteSettings>` root the same way. Verify by `GET`, not by a modal closing.

**3.5 Record Type Routing** (`xmlRep` for `IndustriesSettings` / `Industries`)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<IndustriesSettings xmlns="http://soap.sforce.com/2006/04/metadata">
    <enableLifeSciRecTypeRoutgPref>true</enableLifeSciRecTypeRoutgPref>
</IndustriesSettings>
```
- This is only the prerequisite. The rest (`Visit.Store_Check` record type, Layout, FlexiPage, CustomApplication override, Profile assignment, `LifeSciConfigCategory`/`LifeSciConfigRecord` rows) is built as separate calls in Act 9.

**3.6 Mobile-admin permission set** (`xmlRep` for `PermissionSet` / `<PFX>Mobile_Metadata_Admin`)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<PermissionSet xmlns="http://soap.sforce.com/2006/04/metadata">
    <label><PFX_LABEL> Mobile Metadata Admin</label>
    <userPermissions><enabled>true</enabled><name>GenerateLifeSciencesMetadata</name></userPermissions>
    <userPermissions><enabled>true</enabled><name>ManageLifeSciMobileMetadata</name></userPermissions>
    <userPermissions><enabled>true</enabled><name>SkipVldBefMetadataGeneration</name></userPermissions>
    <userPermissions><enabled>true</enabled><name>ViewDeveloperName</name></userPermissions>
</PermissionSet>
```
- `GenerateLifeSciencesMetadata` and `ManageLifeSciMobileMetadata` are already granted to `<ADMIN_USER>` by `LifeSciencesCommercialAdmin` (Act 2); including them keeps this set self-contained. `SkipVldBefMetadataGeneration` and `ViewDeveloperName` are the reason the set exists. `ViewDeveloperName` must be in place before the first mobile metadata bootstrap in Act 10, or a `LifeSciConfigCategory.DeveloperName` query fails with `INVALID_FIELD`.
- `<PFX_LABEL>` is `<PFX>` without its trailing underscore (see the derived-placeholder table); the API name keeps the underscore.
- Postcondition: the four `Permissions*` fields read `true` and the assignment returns 1 row. Use is confirmed in Act 10.

**3.7 RSVP** — RSVP is the inbound email service that records invitees' replies to Life Sciences event or meeting invitations; Store Check and Quotes do not use it. Setup can show the toggle "Off" after a successful enablement; the query result is ground truth (→ FP-3.2). Known outcome: both queries return 0 rows and no RSVP Apex class. Record `PASSED_WITH_NOTES` / `KNOWN_LIMITATION` (K3); not a P5 stop.

### End State

| Area | End state | Where to see it | Verified by |
| :---- | :---- | :---- | :---- |
| Store Check | Enabled | `GET` `IndustriesSettings` | Step 3.1 |
| Standard Quotes | `enableQuote` true (once, whichever Act did it); `enableQuotesWithoutOppEnabled` false until the Act 6 Turn On (6.4) sets it true (already true if Order Management was On before the run) | `GET` `QuoteSettings` | Step 3.2, then 6.5 |
| Group Membership | Enabled | `GET` `IndustriesSettings` | Step 3.3 |
| Consent Management | Confirmed on (package default) | Tooling `PartyDataModelSettings` read | Step 3.4 |
| Record Type Routing prerequisite | Single field on; the rest in Act 9 | `GET` `IndustriesSettings` | Step 3.5 |
| Mobile-admin access | `<ADMIN_USER>` holds all 4 mobile-metadata permissions | `PermissionSetAssignment` query | Step 3.6 |
| RSVP email service | Verified via records. Absent = `PASSED_WITH_NOTES` / `KNOWN_LIMITATION` (K3) | `EmailServicesFunction`/`EmailServicesAddress` query | Step 3.7 |

### Checkpoint 3
Report: status; changed (Store Check, Group Membership, Record Type Routing, mobile permission set + assignment, `act-3-summary.md`); reused (Standard Quotes if already enabled, Consent Management if already on); verified (every postcondition above); open items (Record Type Routing build in Act 9; RSVP absent as `KNOWN_LIMITATION` K3; `enableQuotesWithoutOppEnabled` re-checked at 6.5); actual duration. Update the run manifest (`resumePointer` → `4.in`, Act 3 status → terminal). Then ask: **"Act 3 is complete. Ready to continue to Act 4: Field Rep persona?"**
