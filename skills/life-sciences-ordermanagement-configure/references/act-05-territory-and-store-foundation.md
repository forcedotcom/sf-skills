<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Act 5 — Territory & store foundation

**Purpose.** Stand up one Enterprise Territory Management (ETM) territory, assign the Field Rep to it, and create each store as a Business-Account-record-type Account plus its billing-address "Place" record, wired into the territory via `ObjectTerritory2Association` and `ProviderAcctTerritoryInfo` (PATI). **Estimated duration:** ~15 agent minutes for the territory + first store (+ 5–10 human minutes: inputs step and store decisions), +~5 agent minutes per additional `<STORE_n>`. **Depends on:** Act 1 (ETM enabled, `Account.Business_Account` record type exists), Act 4 (`<FIELD_REP_USER>` exists; `<MANAGER_USER>` frozen at 4.in).

### Story

Activating the territory model is org-wide and not cleanly reversible once associations exist, so it gets a stop (5.2). The admin creating stores also needs `Account.Business_Account` record-type **visibility**, not only an active record type: the small permission set from 1.6, assigned to the Field Rep here (5.5), before any store create. Every store carries its full billing address on the Account itself, because the iPad Store Check subtitle renders the Account's Billing fields.

### User Thread

| User Thread | Known Gaps |
| :---- | :---- |
| 🧑‍💼 Admin: "One territory, the rep assigned to it." 🤖 Agent: checks for an existing `<TERRITORY_MODEL>`/`<TERRITORY>`, else creates type and model in one call, then the leaf territory; activation is org-wide and not cleanly reversible, so it asks first *(P1, P3, P4)*. | None. |
| 🧑‍💼 Admin: "Create the first store." 🤖 Agent: Account first, then the Place and territory link, then the territory info; on `INVALID_CROSS_REFERENCE_KEY` on the Account it re-checks 5.5 and retries once (nothing was created) *(P5)*. More stores: the same three calls per `<STORE_n>`, keyed by a stable identifier *(P3)*. | Pre-empted by running 5.5 before 5.6. Large store loads are out of scope. |

### Build steps

| # | Step | API / metadata name | Mechanism | Postcondition (query/check) | Idempotency (detect → reuse, else create) | Playbook |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 5.in | Ask this Act's inputs: `TERRITORY_MODEL` / `TERRITORY_TYPE` / `TERRITORY`, `STORE_n`, `CONTEXT_DEF` (for Act 6); not asked: the store owner defaults to `<FIELD_REP_USER>` | n/a | 👤 HUMAN — list each of these keys that is still missing or `PENDING` in the frozen copy, with its recommended answer and source from the [Runtime input schema](runtime-input-schema.md); the customer accepts, edits or answers. Validate, then write to the frozen copy and the manifest (`answered` or `accepted recommendation`) | Every key listed is filled; none `PENDING`. Store owner = `<FIELD_REP_USER>` for every store, recorded in the manifest as `STORE_OWNER = field rep` (`accepted recommendation`) | Keys already filled are not asked again; if none are missing, the step passes with no stop | — |
| 5.1 | Create Territory Type + Model + leaf Territory | `Territory2Type`, `Territory2Model`, `Territory2` | Two calls (step detail): sObject Collections `POST …/composite/sobjects` (`allOrNone=true`) for the type and model, then `POST …/sobjects/Territory2` with their Ids | `Territory2Type` (`DeveloperName=<TERRITORY_TYPE>`) exists; `Territory2Model` (`DeveloperName=<TERRITORY_MODEL>`) exists in `Planning` state; leaf `Territory2` (`DeveloperName=<TERRITORY>`) exists, no parent, `AccountAccessLevel=Read` | Before creating anything, read `Territory2Model`: another model already `Active` → ⏸ STOP in the P5 format naming it and offer two choices: (a) use that model as `<TERRITORY_MODEL>`, create only the type and the leaf territory in it, and skip the activation in 5.3 (C6 is not asked; the customer's model is never deactivated or edited); (b) stop the Act. Create nothing until the customer answers. Then query each by `DeveloperName`; reuse if present and matching, else create (FP-5.4) | — |
| 5.2 | ⏸ STOP — activating a territory model is org-wide and drives Account sharing from this point forward | `Territory2Model` | Consent **C6**: if pre-consented and the precondition passes (5.1 done, model `State=Planning`, no other model `Active`), record `pre-consented (C6)` and continue; otherwise 👤 HUMAN confirms live | Consent recorded before 5.3 runs | n/a | — |
| 5.3 | Activate the territory model | `Territory2Model` | REST `PATCH /sobjects/Territory2Model/<ID:TERRITORY_MODEL>` `{"State":"Activating"}`, then bounded poll (every 5s, max 12 attempts / 60s) on `State` | `Territory2Model.State=Active` | Skip if already `Active`; if `Activating` and stuck past the poll budget, stop `BLOCKED` for reconciliation; do not re-issue the PATCH | FP-5.1 |
| 5.4 | Assign `<FIELD_REP_USER>` to `<TERRITORY>` | `UserTerritory2Association` | REST `POST /sobjects/UserTerritory2Association` | Row exists for `(UserId=<ID:FIELD_REP_USER>, Territory2Id=<ID:TERRITORY>)`, no `RoleInTerritory2` set | Query by both fields; reuse if present, else create | — |
| 5.4a | Assign `<MANAGER_USER>` to `<TERRITORY>` (needed by Act 14's unlock notification flow); tell the customer first (manager-territory disclosure, Checkpoint 5) | `UserTerritory2Association` | After the disclosure: **C14 check ([Irreversible-action consent list](irreversible-action-consent-list.md))** (grants record access). REST `POST /sobjects/UserTerritory2Association` for `<MANAGER_USER>` on `<TERRITORY>`, no role. Reversible (delete the row). Gives the manager Read on the territory's stores; disclose at the checkpoint | Row exists for `(UserId=<ID:MANAGER_USER>, Territory2Id=<ID:TERRITORY>)`. Without it the Act 14 unlock approval errors on a missing territory and the request is withdrawn | Query by both fields; reuse if present (including when `<MANAGER_USER>` = `<ADMIN_USER>` and already assigned), else create | — |
| 5.5 | Grant `Account.Business_Account` record-type visibility to the Field Rep | `PermissionSet:<PFX>Business_Account_RT_Access` (created and assigned to the admin in 1.6) | **No write** (a one-row `PUT` replaces the whole set and strips `PersonAccount` from the admin). REST `POST /sobjects/PermissionSetAssignment` for `<FIELD_REP_USER>`; read back the admin's 1.6 assignment | PS has exactly the two `recordTypeVisibilities` rows left by 1.8a (`Account.Business_Account`, `PersonAccount.PersonAccount`, both visible=true, default=false), 0 object rows, 0 system permissions. Any other row count: stop `BLOCKED_RT_PS_DRIFT` and re-run 1.8a (do not write the PS here). Admin: UI API Account describe shows `Business_Account available=true`; `default` must equal its Act 0 value (an existing org's admin profile may already default to it; never change it). Field Rep: a rep describe needs a rep session (only if `RUN_REP_CLI_CHECK = yes`); otherwise verify from the admin side (rep holds the PS assignment; rep profile keeps the Business Account default the platform seeded at 4.1 (often visible+default=true when it is the org's only business record type); record it, do not change it) and record `PASSED` on that evidence | Read back the PS and both assignments; skip whatever already matches | FP-5.2 |
| 5.6 | Per `<STORE_n>`: create the store Account, its billing-address Place, and both territory-linkage records | `Account` (RT `Business_Account`), `ContactPointAddress`, `ObjectTerritory2Association`, `ProviderAcctTerritoryInfo` | Three calls in order (step detail): `POST …/sobjects/Account`; then one Collections call for the Place and the `ObjectTerritory2Association` with the new Account Id; then `POST …/sobjects/ProviderAcctTerritoryInfo` with the Account and Place Ids. Omit any address key whose `<STORE_n.*>` value is blank (e.g. `state` where the country has none); never send an empty string | Account exists (`RecordTypeId=Business_Account`, Billing fields populated, owned by `<FIELD_REP_USER>`; every non-blank `<STORE_n.*>` address value is on the Account); `ContactPointAddress` named `"<STORE_n.name> - Billing Address"` with `IsPrimary=IsDefault=IsActive=true`; `ObjectTerritory2Association` links Account↔`<TERRITORY>`; `ProviderAcctTerritoryInfo` links Account↔`<TERRITORY>` with `PreferredAddressId`=the Place | Query `Account` by `SourceSystemIdentifier` (not `Name`); found with matching fields → reuse it, then query the Place (`SourceSystemIdentifier` `-ADDR`), the `ObjectTerritory2Association` (`ObjectId` + `Territory2Id`) and the PATI (`-PATI`) and create only the missing ones; nothing found → create all 4 in the three calls | FP-5.3 |
| 5.7 | Verify store visibility and Store Check subtitle readiness | — | Default (no rep session): admin-side `SELECT RecordId, HasReadAccess, HasEditAccess FROM UserRecordAccess WHERE UserId = '<ID:FIELD_REP_USER>' AND RecordId IN (<Account, ContactPointAddress and ProviderAcctTerritoryInfo ids>)`. SOQL as `<FIELD_REP_USER>` only if `RUN_REP_CLI_CHECK = yes` | **Pass rule:** `HasReadAccess=true` for the Account, Place and PATI row, and the Account's own Billing street, city and country are populated (plus state and postal code wherever `<STORE_n.state>` / `<STORE_n.postal>` are non-blank). Account OWD is Read/Write by default in this build, so no manual share is expected. Because `<FIELD_REP_USER>` owns all three, access comes from ownership and non-owner territory sharing is not tested: record `PASSED_WITH_NOTES` + `KNOWN_LIMITATION` and keep the watch item for Act 9/12. A missing Billing field: PATCH it on the Account (owner unchanged) and re-check. `HasReadAccess=false` on any of the three: stop `BLOCKED_STORE_NOT_VISIBLE`; do not add shares or broaden permissions | Re-run anytime; no state change | — |
| 5.8 | Check rep and store currencies match | `Account.CurrencyIsoCode`, `User.DefaultCurrencyIsoCode` | Read-only SOQL: `SELECT Name, CurrencyIsoCode FROM Account WHERE Id IN (<ID:STORE_n>)` and the 4.8 user query | Every store's currency equals the rep's `DefaultCurrencyIsoCode` | Read-only; on mismatch ⏸ STOP — fix the store or the rep (4.8) before Act 7 | FP-4.8 |

#### Step details

Lookups used below: `<ID:Account.Business_Account>` = `SELECT Id FROM RecordType WHERE SobjectType='Account' AND DeveloperName='Business_Account'`; `<ID:TERRITORY>`, `<ID:TERRITORY_MODEL>` = `SELECT Id FROM Territory2` / `Territory2Model` `WHERE DeveloperName='<TERRITORY>'` / `'<TERRITORY_MODEL>'`; `<ID:STORE_n>` = the Account Id from 5.6. Each must return exactly one row.

**5.1 Territory type/model/territory**

Call 1 — `POST /services/data/v<API_VER>/composite/sobjects`:
```json
{
  "allOrNone": true,
  "records": [
    {"attributes":{"type":"Territory2Type"},"DeveloperName":"<TERRITORY_TYPE>","MasterLabel":"<TERRITORY_TYPE_LABEL>","Priority":1},
    {"attributes":{"type":"Territory2Model"},"DeveloperName":"<TERRITORY_MODEL>","Name":"<TERRITORY_MODEL_LABEL>","CurrencyIsoCode":"<CORP_CCY>"}
  ]
}
```
Call 2 — `POST /services/data/v<API_VER>/sobjects/Territory2`, with the two Ids from call 1's response (in record order):
```json
{"DeveloperName":"<TERRITORY>","Name":"<TERRITORY_LABEL>","Territory2TypeId":"<type Id>","Territory2ModelId":"<model Id>","AccountAccessLevel":"Read","OpportunityAccessLevel":"None","CaseAccessLevel":"None","CurrencyIsoCode":"<CORP_CCY>"}
```
- A re-run after a failed call 2 finds the type and model by `DeveloperName` (5.1 idempotency) and sends only call 2.
- `<X_LABEL>`: use the label the customer gave for `<X>` in Act 0; else `<X>` with underscores replaced by spaces, shown at the Act 5 checkpoint.
- Send `CurrencyIsoCode` on `Territory2Model`, `Territory2` and `Product2` (7.3) only when the object's describe lists the field; otherwise omit the key. Cache the describe in the manifest with the Act 0 discovery results.
- Flat, single-territory model (no parent, no roles). For a hierarchy later, extend `Territory2` with `ParentTerritory2Id`.

**5.3 Activation**
```http
PATCH /services/data/v<API_VER>/sobjects/Territory2Model/<ID:TERRITORY_MODEL>
{"State": "Activating"}
```
- Poll `GET` the record's `State` every 5 s, up to 12 attempts; if not `Active`, report `BLOCKED` and do not re-PATCH. Gated by the 5.2 STOP, not by a single-use phrase. Once associations exist on an Active model there is no supported path back to `Planning`.

**5.5 Record-type visibility (no write)**
- `<PFX>Business_Account_RT_Access` exists from 1.6 with two `recordTypeVisibilities` rows after 1.8a. This step only assigns it. The rep therefore also sees `PersonAccount` as available and non-default (expected). No object, field or system permissions (API Enabled, Modify All Data etc. all `false`). Master stays the admin's default record type.
- Run this **before** 5.6: an active org-level record type is not visible to a profile automatically, including the admin's. Skipping it gives `400 INVALID_CROSS_REFERENCE_KEY — "Business Account record type is not valid for the executing user"` on the first Account insert; nothing is created because the Account is the first call (fix and retry once). → FP-5.2.

**5.6 Store records (repeat per `<STORE_n>`)**

Call 1 — `POST /services/data/v<API_VER>/sobjects/Account`:
```json
{
  "Name":"<STORE_n.name>","SourceSystemIdentifier":"<STORE_n.sourceKey>",
  "RecordTypeId":"<ID:Account.Business_Account>","OwnerId":"<ID:FIELD_REP_USER>","CurrencyIsoCode":"<STORE_n.currency>",
  "BillingStreet":"<STORE_n.street>","BillingCity":"<STORE_n.city>","BillingStateCode":"<STORE_n.state>",
  "BillingCountryCode":"<STORE_n.country>","BillingPostalCode":"<STORE_n.postal>"
}
```
Call 2 — `POST /services/data/v<API_VER>/composite/sobjects`, with `<ID:STORE_n>` from call 1:
```json
{
  "allOrNone": true,
  "records": [
    {"attributes":{"type":"ContactPointAddress"},
     "Name":"<STORE_n.name> - Billing Address","ParentId":"<ID:STORE_n>","OwnerId":"<ID:FIELD_REP_USER>",
     "SourceSystemIdentifier":"<STORE_n.sourceKey>-ADDR",
     "Street":"<STORE_n.street>","City":"<STORE_n.city>","StateCode":"<STORE_n.state>","CountryCode":"<STORE_n.country>","PostalCode":"<STORE_n.postal>",
     "AddressType":"Billing","UsageType":"Work","IsPrimary":true,"IsDefault":true,"IsActive":true,
     "IsValidated":false,"IsTerrAssignmentExcluded":false},
    {"attributes":{"type":"ObjectTerritory2Association"},
     "ObjectId":"<ID:STORE_n>","Territory2Id":"<ID:TERRITORY>","AssociationCause":"Territory2Manual"}
  ]
}
```
Call 3 — `POST /services/data/v<API_VER>/sobjects/ProviderAcctTerritoryInfo`, with the Place Id from call 2 (first record):
```json
{"AccountId":"<ID:STORE_n>","Territory2Id":"<ID:TERRITORY>","OwnerId":"<ID:FIELD_REP_USER>",
 "CurrencyIsoCode":"<STORE_n.currency>","IsTargetedAccount":false,"IsAvailableOffline":true,
 "PreferredAddressId":"<Place Id>","IsActive":true,"SourceSystemIdentifier":"<STORE_n.sourceKey>-PATI"}
```
- The three calls are not one transaction. A failure after call 1 leaves the Account in place: re-run 5.6, which reuses what exists (idempotency column) and creates only the missing records.
- Billing fields are set on the Account as well as the Place (the Store Check subtitle reads the Account). If a later Act needs Shipping, add `Shipping*` to this same create.
- Place name `"<STORE_n.name> - Billing Address"` is the pattern the Visit `Place` picker displays; keep it identical across stores.
- Owner: `OwnerId=<FIELD_REP_USER>` on Account, Place and PATI for every store (`STORE_OWNER = field rep`, 5.in). Do not mix ownership models. Admin ownership is outside this path: change all stores at once and add explicit shares.
- Blank address value: drop its key from both bodies (`BillingStateCode` and `StateCode`); never send `""`.
- Territory membership alone grants no access on `ObjectTerritory2Association` or `ProviderAcctTerritoryInfo` to a non-owner; here access is from ownership. Acceptance is 5.7.

### End State

| Area | End state | Where to see it | Verified by |
| :---- | :---- | :---- | :---- |
| Territory | `<TERRITORY_TYPE>`/`<TERRITORY_MODEL>` (Active)/`<TERRITORY>` exist; `<FIELD_REP_USER>` and `<MANAGER_USER>` assigned | Setup → Territories | SOQL `Territory2Model.State`, `UserTerritory2Association` |
| Business Account access | `<ADMIN_USER>` and `<FIELD_REP_USER>` have `Account.Business_Account` visible, non-default (the shared set also carries `PersonAccount.PersonAccount`) | Admin: Account describe. Rep: assignment + profile | `recordTypeInfos` (admin); assignment + `recordTypeVisibilities` (rep) |
| Store(s) | Per `<STORE_n>`: one `Account` (Business Account RT, full Billing address), one `ContactPointAddress`, one `ObjectTerritory2Association`, one `ProviderAcctTerritoryInfo` | Account record, related Addresses | SOQL on all 4 objects |
| Store Check subtitle readiness | Account Billing fields populated (not Place-only) | Account detail page | Visual check once Store Check UI is reachable (Act 12) |

### Checkpoint 5
Report: status, changed/reused/verified (territory type/model/territory, user-territory associations (Field Rep, Manager), Business-Account-access permission set + 2 assignments, N stores × 4 records each), where to see each, **disclose that `<MANAGER_USER>` now holds the territory's Account Read access on its stores (reversible)**, open items (Act 4's deferred 4.9a after 6.5 and 4.9b–4.9c after 7.16; non-owner sharing on `ObjectTerritory2Association`/`ProviderAcctTerritoryInfo` not confirmed, a watch item for Act 9/12), actual duration; update the run manifest. Then ask: **"Act 5 is complete. Ready to continue to Act 6: OM bundle, context & pricing?"**
