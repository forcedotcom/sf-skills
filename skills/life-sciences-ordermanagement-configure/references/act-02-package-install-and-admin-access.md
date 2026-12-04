<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Act 2 — Package install & admin access

**Purpose.** Confirm the admin access granted in step 1.0, then install the LSC for Customer Engagement package (when 0.9 found it already installed, 2.2 and 2.3 are `reused` at the detected version; every other check runs). Act 1 set every prerequisite the installer checks, so one attempt is expected; any failure maps to a known signature and fix. **Estimated duration:** 20 agent minutes + 2–5 human minutes (package ID and install consent). **Depends on:** Act 1.

### User Thread

| User Thread | Needed (features, settings, services) | Known Gaps |
| :---- | :---- | :---- |
| 🤖 Agent: checks the licence and permission-set ladder from Act 1 before installing *(P3)*. | Read-only SOQL (2.1) | None. |
| 🧑‍💼 Admin: "Install." 🤖 Agent: expects one attempt; on failure it matches the error to a known missing setting and fixes it before retrying *(P1, P4, P5)*. | Tooling `PackageInstallRequest`, bounded polling, the 2.4 table; FP-2.1 to FP-2.5, FP-2.7; `InstalledSubscriberPackage` query | A NEW error signature is a stop-and-report condition, not a guess-and-retry one. |

### Build steps

| # | Step | API / metadata name | Mechanism | Postcondition (query/check) | Idempotency (detect → reuse, else create) | Playbook |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 2.in | Ask this Act's inputs: `PKG_VERSION_ID` | n/a | If `PKG_STATE = installed` (0.9): do not ask; `PKG_VERSION_ID` = the detected ID (source `detected`); run the first validation query only to record the release name and version (`IsBeta`/`IsDeprecated` recorded, never a stop); a different pre-filled value is ignored and logged as a `decisions` row. Otherwise 👤 HUMAN — ask `PKG_VERSION_ID` if missing or `PENDING` in the frozen copy, with its recommended answer and source from the [Runtime input schema](runtime-input-schema.md). Validate it with the two Tooling queries in step detail, then write to the frozen copy and manifest (`answered` or `accepted recommendation`) | Every key listed is filled; none `PENDING`; the ID resolves to a managed, non-beta, non-deprecated version of package namespace `lsc4ce` (installed path: the detected ID and its version are recorded) | Keys already filled are not asked again, but a pre-filled ID is still validated; if none are missing, the step passes with no stop | — |
| 2.1 | Confirm the admin PSL/PS ladder from step 1.0 is still in place | `PermissionSetLicenseAssign` + `PermissionSetAssignment` | Read-only: the 1.0 postcondition query and its PSL check | All four assignments present (two PSLs, two PSs) | Present → `reused`; missing → re-run step 1.0 (two Collections calls) | FP-4.4 |
| 2.2 | ⏸ STOP — before package install | n/a | `PKG_STATE = installed`: C5 `not applicable (already installed)`, no stop. Otherwise consent **C5**: if pre-consented and the precondition passes (2.1 passed; 0 `lsc4ce` rows in the unfiltered `InstalledSubscriberPackage` query of 2.3), record `pre-consented (C5)` and continue; otherwise 👤 HUMAN confirms live: proceed with the install now. A go/no-go, not an irreversible change (a failed attempt changes nothing) | Consent (`pre-consented (C5)`, live "yes" or `not applicable (already in effect)`) recorded before 2.3 runs | n/a | — |
| 2.3 | Install LSC for Customer Engagement package | `04t…` (`<PKG_VERSION_ID>`), namespace `lsc4ce` | `POST /services/data/v<API_VER>/tooling/sobjects/PackageInstallRequest` `{"SubscriberPackageVersionKey":"<PKG_VERSION_ID>","SecurityType":"None","NameConflictResolution":"Block"}` (`None` = install for admins only); poll `GET /services/data/v<API_VER>/tooling/sobjects/PackageInstallRequest/<Id>` every 30 s until `Status` is `SUCCESS` or `ERROR`, maximum 60 min, then `BLOCKED` with the last observed state (the install is async). If the `POST` is rejected: 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`) — open `/packaging/installPackage.apexp?p0=<PKG_VERSION_ID>` → **Install for Admins Only** → Install, then poll the postcondition query on the same 60-min ceiling. | Tooling `GET /services/data/v<API_VER>/tooling/query?q=SELECT+SubscriberPackage.NamespacePrefix,SubscriberPackageVersion.MajorVersion,SubscriberPackageVersion.MinorVersion,SubscriberPackageVersionId+FROM+InstalledSubscriberPackage` with **no WHERE clause** (a `WHERE` on `NamespacePrefix` is rejected; the exact error is quoted in SKILL.md); filter client-side → exactly 1 `lsc4ce` row, and its `SubscriberPackageVersionId` = `<PKG_VERSION_ID>` | Run the same query first; `lsc4ce` already installed at any version → `reused`: no install, the 0.9 pin stands (the check is its `SubscriberPackageVersionId`), 2.4 not run. Not installed → install | FP-2.1–FP-2.7 |
| 2.4 | Work the install-prerequisite ladder (only when an install attempt returns a prerequisite error) | n/a | Apply the fix matching the error signature (table in step detail), then re-run 2.3 | Each fix's own postcondition (step detail); the re-run of 2.3 succeeds | Each fix is itself idempotent — re-checked before re-applying | FP-2.1–FP-2.5, FP-2.7 |
| 2.5 | Write Act 2 summary | n/a | Write `act-2-summary.md` | File exists, matches Checkpoint 2 report | Overwrite on every run | — |

#### Step details

**2.in Validate `<PKG_VERSION_ID>`** (Tooling API)

```http
GET /services/data/v<API_VER>/tooling/query?q=SELECT+Id,SubscriberPackageId,Name,MajorVersion,MinorVersion,PatchVersion,BuildNumber,IsBeta,IsDeprecated+FROM+SubscriberPackageVersion+WHERE+Id='<PKG_VERSION_ID>'
GET /services/data/v<API_VER>/tooling/query?q=SELECT+Id,Name,NamespacePrefix+FROM+SubscriberPackage+WHERE+Id='<SubscriberPackageId from the first query>'
```
- Pass: 1 row each, `IsBeta=false`, `IsDeprecated=false`, `NamespacePrefix='lsc4ce'`. Record the version name and number in the manifest. A failing ID is re-asked, never used.

**2.3 Install**
- On `ERROR` read the request's `Errors` field and go to 2.4; on `SUCCESS` run the 2.3 postcondition query.
- (Only when installing.) Use the exact `<PKG_VERSION_ID>`. A generic "latest" alias can resolve to an older release and returns `Package Not Found`. → FP-2.6
- An admins-only install sends `SecurityType` `None` (the UI's Install for Admins Only). The installer also creates an "Inquiry Queue" queue; leave it.

**2.4 Prerequisite-signature table.** Match the error to a row, apply the fix, verify it, then re-run 2.3 **once**. Rows follow the installer's check order; the Account Plans row can appear at any point.

| Signature (exact text) | Missing prerequisite | Fix (Act 1 step) |
| :-- | :-- | :-- |
| `Accounts Missing Organization Feature: Account.RecordType` / `Missing Organization Feature: B2C` / `Missing Organization Feature: StateCountryPicklist` | Account Business record type; Person Accounts (the installer's "B2C" label means Person Accounts); State/Country picklists | 1.5, then 1.8, and 1.4 (FP-2.1) |
| `FieldSet(InventoryCountAssessment.AdHocInvHeaderFieldSet): no CustomObject named InventoryCountAssessment found` (also `AuditedInvHeaderFieldSet`) | Org preference `InventoryCountEnabled` | 1.14; confirm `InventoryCountAssessment` describes (FP-2.2) |
| `FieldSet(InventoryOperation.AdjustmentHeaderFields): no CustomObject named InventoryOperation found` (also `DisbursementHeaderFieldSet`, `ReturnHeaderFieldSet`) | Org preference `PrdInventoryOperationsPref` (the org and user permissions are already granted by the licence and by `LifeSciencesCommercialAdmin`) | 1.16; confirm `InventoryOperation` describes (FP-2.3) |
| `FieldSet(ProductDisbursement.VisitSignatureFields): In field: ProductionBatchNumber - no CustomField named ProductDisbursement.ProductionBatchNumber found` | Org preference `InventoryBatchManagement` | 1.15 (FP-2.4) |
| `Goal Assignments(GoalAssignment): The object type you specified GoalAssignment is invalid.` | Org preference `CarePlansPreference`. Use the Care Plans branch only; do not enable Benefit Management, CCM, Commerce Goals or Education Cloud as a workaround | 1.17 (FP-2.4) |
| `AFCWrapperControllerTest: Dependent class is invalid and needs recompilation: Class lsc4ce.TestUtils : Variable does not exist: Survey` (also `ATFDaoTest`) | `SurveySettings.enableSurvey` | 1.18; confirm `Survey` describes (FP-2.5) |
| `Layout(AccountPlan-Life Science Account Plan Layout)`: parent entity failed to deploy, with `QuickAction(AccountPlan.ImportStakeholder)` and `QuickAction(AccountPlanParticipant.AssociateStakeholder)` reporting an invalid object name (wording abbreviated) | Account Plans off: `AccountPlanSettings.enableAccountPlan=false`, and `AccountPlan` / `AccountPlanParticipant` describe return `NOT_FOUND` | 1.18a; confirm both describes (FP-2.7) |

- A signature not in this table: stop, report it in the P5 format with the full error text, do not re-run.

### End State

| Area | End state | Where to see it | Verified by |
| :---- | :---- | :---- | :---- |
| Admin provisioning | `<ADMIN_USER>` holds both PSLs and both PSs in the ladder | `PermissionSetAssignment`/`PermissionSetLicenseAssign` queries | Step 2.1 |
| Package install | `lsc4ce` namespace installed (by this thread, or already installed and detected at 0.9; pinned version recorded) | `InstalledSubscriberPackage` query | Step 2.3 |
| Install ladder | All prerequisite errors resolved, no unknown signature encountered | Install log + 2.4 table | Step 2.4 |

### Checkpoint 2
Report: status; changed (installed package only if this thread installed it, `act-2-summary.md`); reused (ladder rungs already assigned; the package when `PKG_STATE = installed`); verified (postcondition queries for 2.1 and 2.3); open items (none expected; note any attempt beyond one per listed signature); actual duration. Update the run manifest (`resumePointer` → `3.1`, Act 2 status → terminal). Then ask: **"Act 2 is complete. Ready to continue to Act 3: Post-install settings?"**
