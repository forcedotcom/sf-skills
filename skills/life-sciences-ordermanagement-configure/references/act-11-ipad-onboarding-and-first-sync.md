<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Act 11 — iPad onboarding & first sync

**Purpose.** Get the LSC iPad app installed, signed in as the field rep, and synced with the Act 10 mobile cache, so the device has Store Check and Quotes data. **Estimated duration:** about 10 agent minutes (server-side verification and waiting on the device) + 15–25 human minutes (install, login, sync are device actions the agent cannot perform) **Depends on:** Act 10 (Active mobile cache); Act 4 (`<FIELD_REP_USER>` exists with `<FIELD_REP_PROFILE>`/`<FIELD_REP_PS>`). 11.1 and the build read of 11.in may run during Acts 8–10 (Appendix A, O3); 11.2 onward waits for Act 10

### User Thread

| User Thread | Needed (features, settings, services) | Known Gaps |
| :---- | :---- | :---- |
| 🤖 Agent: cannot install an app or tap a touchscreen, so the human does the device steps and reports what they see; the agent confirms server-side *(P1, P4)*. | Human hands on the iPad; `<IPAD_APP_BUILD>`; `<FIELD_REP_USER>` credentials | Stale data after sync: a background sync may still be completing; leave the app open (11.3). |
| 👤 Human: "Device shows Pending Approval." 🤖 Agent: expected for a new device *(P5)*. | `UserDevice` query; View Database (11.5) | No server-side sync timestamp exists; confirm by View Database and data presence. |

### Build steps

| # | Step | API / metadata name | Mechanism | Postcondition (query/check) | Idempotency (detect → reuse, else create) | Playbook |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 11.in | Ask this Act's inputs: `IPAD_APP_BUILD` | n/a | 👤 HUMAN — list each of these keys that is still missing or `PENDING` in the frozen copy, with its recommended answer and source from the [Runtime input schema](runtime-input-schema.md); the customer accepts, edits or answers. Validate, then write to the frozen copy and the manifest (`answered` or `accepted recommendation`) | Every key listed is filled; none `PENDING` | Keys already filled are not asked again; if none are missing, the step passes with no stop. `IPAD_APP_BUILD` is read, not asked, when the app is installed: Profile & Territory → View Database shows the App Version (record as `accepted recommendation`). Ask only if the app is not installed and no build was named | — |
| 11.1 | Install the LSC iPad app build | n/a | 👤 HUMAN — install `<IPAD_APP_BUILD>`. Simulator path: the agent may launch the already-installed app and read the screen | Human (or agent, simulator path) reports the app opens and its build string | Skip if already installed at the correct build | — |
| 11.1a | Check that no action plan template the rep can read has more than one version | `ActionPlanTemplate`, `ActionPlanTemplateVersion`, `UserRecordAccess` | Agent query, before the rep's first login: `GET …/queryAll?q=SELECT ActionPlanTemplateId, COUNT(Id) FROM ActionPlanTemplateVersion GROUP BY ActionPlanTemplateId HAVING COUNT(Id) > 1` (`queryAll`: deleted and purged version rows still count), then `SELECT RecordId, HasReadAccess FROM UserRecordAccess WHERE UserId = '<ID:FIELD_REP_USER>' AND RecordId IN (<those template Ids>)` | No template returned by the first query is readable by `<FIELD_REP_USER>`. Any readable one breaks the rep's first sync with `UNKNOWN_EXCEPTION` (FP-11.4): list each by `Name`, `OwnerId`, version count and `Status`, then apply FP-11.4 before 11.2 | Read-only; re-run after the fix. No rows from the first query: pass with no stop | FP-11.4, FP-9.7 |
| 11.2 | Log in as the field rep | n/a | 👤 HUMAN — sign in as `<FIELD_REP_USER>`. The human always enters the passcode and credentials, including on a simulator; the agent never records the passcode and never taps Reset Passcode or Log out | Login screen cleared, home screen shown (human report, or agent screen read on the simulator path) | Skip if already logged in as `<FIELD_REP_USER>` | — |
| 11.3 | Trigger first manual sync | n/a | 👤 HUMAN — first read Profile & Territory → **View Database** → **Last Synced** and record it as `lastSyncedBefore` (blank on a first sync), then Profile & Territory → Begin Sync → confirm Sync (two taps; same on iPad and simulator). Simulator path: the agent may tap; if the "Begin Sync?" alert ignores the first tap, tap once more (not a failure) | Profile & Territory → **View Database** shows **Last Synced** later than `lastSyncedBefore` (or populated, if it was blank) and **Total Sync Time** populated. Do not wait for a "Syncing" indicator to vanish: "Syncing" is also a static field label on the Quote page | Re-run any number of times; sync is not destructive | FP-11.1 |
| 11.4 | Confirm device registration server-side | `UserDevice` | Agent query: `SELECT Id, Status, IsVerified FROM UserDevice WHERE UserId = '<ID:FIELD_REP_USER>' ORDER BY LastModifiedDate DESC LIMIT 1` | A row exists for `<FIELD_REP_USER>`; `Status = "Pending Approval"` and `IsVerified = false` are expected (K17) and do not block sync; do not "fix" them | Confirms existing registration; nothing to create | FP-11.2 |
| 11.5 | Confirm cache delivery | Device View Database panel; mobile data presence | Human (or agent, simulator path) reports the Quotes tab after sync, reads Profile & Territory → View Database (Store Check task templates are seen there as Action Plan Template rows; **do not open Store Check or Begin Visit on an existing Visit to look at them**: opening Store Check creates `NotStarted` `AssessmentTask` rows that sync to the server, and Begin Visit leaves the Visit In Progress; the tasks themselves are checked at 12.7) (see "11.5 View Database check"), and opens Quotes → New to read the Quote section headers, then cancels without saving. Single evidence row for sync, app version and cache selection | Quotes tab visible and Action Plan Template rows > 0 in View Database; **Metadata Updated** = the rep-profile child of the Active LSMMR pair from Act 10; per-object row counts equal server counts (`ProductTerritoryAvailability` = 0 is correct, K12); Quote section headers are plain text (see details). If Store Check tasks or the Quotes tab are absent, this is the live test of the two `LifeSciConfigRecord` settings schemas missing from the cache (10.7): Tooling-query both settings records (`DeveloperName`, `IsActive`, assignment to `<FIELD_REP_PROFILE>`); fix any difference through 10.1, then regenerate once (10.8), sync (11.3) and relaunch. Still absent → `BLOCKED` (FP-10.4) | If absent, first re-check that Act 10's `Active` LSMMR pair is the one selected (greatest `Name` for the profile), then re-sync | FP-10.4 |
| 11.6 | Record app-build vs. package-version note | Run manifest | Agent compares the **App Version** from 11.5 with the pinned package version (Act 2, or detected at 0.9) | Note recorded, never blocking. Any skew (app newer or older): `KNOWN_LIMITATION` (K6), `PASSED_WITH_NOTES`, continue | n/a | FP-11.3 |

#### Step details

**11.3 Manual sync**

- If **Last Synced** has not advanced, re-read View Database every 60 s for up to 5 min (a background sync may still be completing); then run the manual sync once more; if still unchanged, record `BLOCKED` (sync not completing) and stop (→ FP-11.1).

**Simulator path for 11.1–11.3**

- Use when an iOS simulator with the app is supplied: the agent reads the screen and taps through a UI-automation CLI; the human enters the passcode. Device handling: the preamble, "iPad simulator and physical iPad". Do not conclude a sync started until View Database changes; times there are in the rep's Salesforce time zone.
- A physical iPad is unchanged: same two taps.

**11.5 View Database check**

- Record **Metadata Updated**, **Last Synced**, **App Version** and per-object row counts in the manifest.
- Each count must equal the server count: Store Check assessment task and indicator definitions, assortment and assortment products, store assortment, retail store KPIs, action plan templates (versions, items, assignments, item values), price books and entries, price adjustment schedules and tiers, products, `ProductTerrDtlAvailability`, and the Quote and lines already on the server. Compare against server counts scoped to what syncs, not raw org counts: action plan templates, versions, items and item values only for template versions that have an `ActionPlanTemplateAssignment`; products only with an active `PricebookEntry` in `<PRICEBOOK_n>` (`SELECT COUNT() FROM Product2 WHERE Id IN (SELECT Product2Id FROM PricebookEntry WHERE Pricebook2Id = '<ID:PRICEBOOK_n>' AND IsActive = true)`); confirm the assignment field names with a describe. An org with other templates or products shows higher raw totals; that is not a mismatch. Store Check settings are not in the cache: confirm instead that New Visit offers the Store Check type (pre-selected) at 12.2.
- **`ProductTerritoryAvailability` shows 0 rows on the device; correct when no product is excluded.** The cache schema syncs only `AlignmentType = 'Territory Exclusion'` rows, while Acts 7 and 9 create Inclusion rows. Compare `ProductTerrDtlAvailability` with the server's active rows instead.
- Quote section headers (New Quote form, Quote Details) must be plain text (8.9 writes plain labels). Raw tokens such as `@@@SFDCQuote_InformationSFDC@@@` are a failure: return to 8.9, `PUT` the page again, regenerate the cache (10.8), sync, relaunch. Only the Store Check heading token (packaged component, G5) is `KNOWN_LIMITATION` (K5).
- With 10.1b applied, In-Person and Remote New Visit open the Visit Engagement form on the device as on web; `ProviderVisit` rows sync only for provider visits in the rep's territory, so its count can be 0.
- The Quote page shows three tabs on the device (Quote Line Items, Details, Related). The Approval tab is absent by design (8.9a hides it from the rep profile); it is checked at 13.3 and not a failure.
- A stale unsynced local quote draft may be on the device. Default: leave it, record it, do not stop and do not discard it without the customer's say-so. If it reappears in Act 13 (e.g. a stray line on the test store), ask the customer, recommending "discard it on the device, then sync".

### End State

| Area | End state | Where to see it | Verified by |
| :---- | :---- | :---- | :---- |
| Device | App installed, `<FIELD_REP_USER>` logged in | Device screen (human-reported) | Human confirmation |
| Device registration | `UserDevice` row exists for `<FIELD_REP_USER>` | `UserDevice` query | 11.4 (Pending Approval/unverified accepted) |
| Mobile data | Quotes tab and Store Check templates visible; View Database counts match the server | Device; Profile & Territory → View Database | 11.5 |

### Checkpoint 11

Report: status (`PASSED_WITH_NOTES` is the normal outcome: Pending Approval, app/package skew and 0 `ProductTerritoryAvailability` are `KNOWN_LIMITATION` notes; a stale local draft is a note; raw Quote section tokens are an 8.9 defect, not a limitation) / `BLOCKED` if the Quotes tab or Store Check templates never appear after a confirmed sync and a confirmed Active-pair check, changed (device registration) / reused (n/a) / verified (`UserDevice`, View Database counts, data presence), open items (whether the manual or a background sync delivered the data), actual duration; update the run manifest.

Act 11 is complete. Ready to continue to Act 12: Store Check E2E?
