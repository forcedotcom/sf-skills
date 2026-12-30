<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Act 7 — Catalog, price books & pricing

**Purpose.** Build the catalog, categories, products, selling models, price books and territory availability the field rep needs on the iPad; create the volume/tier pricing schedules; author, simulate and activate the one final pricing-procedure version deferred from Act 6; route Quotes to it via a Sales Transaction Type (STT) and an org-default selector; and prove the chain with one accepted simulation.
**Estimated duration:** ~60 agent minutes + 5–10 human minutes (inputs step and decisions; +5–10 if `PLAYWRIGHT_AVAILABLE = no`). **Depends on:** Act 5 (territory & store foundation), Act 6 (Order Management bundle, context definition, pricing recipe shell).

### Story

This Act builds the data the iPad needs plus the pricing logic that prices a Quote line. Order: `ProductCatalog`, categories, products, one shared selling model with an option per product, category membership, Standard Price Book Entries, then one custom `Pricebook2` per `<PRICEBOOK_n>` with a `PricebookEntry` per active currency. `ProductCatalog` and the territory-availability pair are Private, so the rep gets explicit `Share` rows; anything under a product or category inherits (`ControlledByParent`). `Pricebook2` has no `Share` object and `UserRecordAccess.MaxAccessLevel` is unreliable for it: the only trustworthy check is querying it as the field-rep user.

### User Thread

| User Thread | Needed (features, settings, services) | Known Gaps |
| :---- | :---- | :---- |
| 🧑‍💼 Admin: "Build the catalog." 🤖 Agent: `<CATALOG>`, categories, `<PRODUCT_n>`, selling models and `<PRICEBOOK_n>` in dependency order *(P1)*. "The rep can't see it": `ProductCatalog` and territory availability are Private, so explicit Share rows are added *(P5)*. | sObject Collections `allOrNone=true` per object family; `Share` writes | `Pricebook2` visibility is queried as `<FIELD_REP_USER>`. Category/product/membership visibility is inherited; do not over-grant. |
| 🧑‍💼 Admin: "Set up discount tiers, then the real pricing logic." 🤖 Agent: tiers are built now (they need products and a price book); one procedure version is simulated before activation, and only one is ever active *(P2, P4)*. | `PriceAdjustmentSchedule`/`PriceAdjustmentTier` via sObject Collections; Expression Set authoring and simulation endpoints; decision-table refresh | A rejected single-pass POST stops with the error (7.13); 7.14 gates activation. Act 10's pricing files stay empty until Act 8's selector and binding are done *(P3)*. |

### Build steps

ID placeholders (`<ID:…>`): each is the Id returned, or read back by natural key, in the step that creates it: `catalog-id` 7.1, `product-id` 7.3, `psm-id` 7.4, `pricebook-id` (the first `<PRICEBOOK_n>`) 7.6, `sched1-id`/`sched2-id` 7.10, the three decision-table ids 7.12, `expression-set-definition-id` (= `pricing-procedure-definition-id`), the `9QA` Id from 7.13, `pricing-procedure-version-id` the `9QM` Id from 7.13, `version-definition-id` 7.14. From earlier Acts: `context-definition-id` and `salestransaction-mapping-id` (6.7/6.8), `TERRITORY` (Act 5), `field-rep-user-id` (= `<ID:FIELD_REP_USER>`, Act 4). `standard` = `SELECT Id FROM Pricebook2 WHERE IsStandard=true`.

| # | Step | API / metadata name | Mechanism | Postcondition (query/check) | Idempotency (detect → reuse, else create) | Playbook |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 7.in | Ask this Act's inputs: `CATALOG`, `CATEGORY_n`, `PRODUCT_n`, `PRICEBOOK_n`, `PRICING_TIERS`, `MANUAL_DISCOUNT_SCOPE`, `PRICE_FLOOR`, `STT_NAME`, `PRICING_PROCEDURE`, `RUN_BROWSE_CATALOGS_CHECK` | n/a | 👤 HUMAN — list each of these keys still missing or `PENDING` in the frozen copy, with its recommended answer and source from the [Runtime input schema](runtime-input-schema.md); the customer accepts, edits or answers. Validate, then write to the frozen copy and the manifest (`answered` or `accepted recommendation`). Derived, not asked, recorded as `accepted recommendation`: `TIER_EFFECTIVE_FROM` = `<current year>-01-01T00:00:00.000Z`, `TIER_EFFECTIVE_TO` = `2099-12-31T00:00:00.000Z` (ISO 8601 date-times, used at 7.10 and 7.10a) | Every key listed is filled; none `PENDING` | Keys already filled (pre-filled or answered earlier) are not asked again; if none are missing the step passes with no stop | — |
| 7.1 | Create the product catalog | `ProductCatalog` (`<CATALOG>`) | `POST /services/data/v<API_VER>/sobjects/ProductCatalog` `{"Name":"<CATALOG>","Code":"<CATALOG.code>","CurrencyIsoCode":"<CORP_CCY>"}` (`CurrencyIsoCode` only on a multi-currency org) | Row exists, `Name=<CATALOG>`, `Code=<CATALOG.code>` | Detect by `Name`; reuse if found | — |
| 7.2 | Create categories | `ProductCategory` per `<CATEGORY_n>` | `POST .../composite/sobjects` (Collections, `allOrNone=true`), `CatalogId` set | One row per `<CATEGORY_n>`, correct `CatalogId` | Detect by `Name`+`CatalogId`; reuse existing | — |
| 7.3 | Create products | `Product2` per `<PRODUCT_n>` | Collections, `allOrNone=true`; body in Step details 7.3 | One row per `<PRODUCT_n>`, `IsActive=true`, `CurrencyIsoCode=<CORP_CCY>` if multi-currency org | Detect by `ProductCode`; reuse existing | — |
| 7.4 | Create the selling model + one option per product | `ProductSellingModel` (`<PFX>One_Time`) + `ProductSellingModelOption` per product | The platform allows only one `ProductSellingModel` per selling-model type / pricing term / term unit, so one model per product is impossible. Build **one shared** PSM `{"Name":"<PFX>One_Time","SellingModelType":"OneTime","Status":"Active"}` (no `CurrencyIsoCode`, even on a multi-currency org: it fails `INVALID_FIELD`; `SellingModelType` values are `OneTime`, `TermDefined`, `Evergreen`), then Collections (`allOrNone=true`) with one `ProductSellingModelOption` per product (`Product2Id`, `ProductSellingModelId`). No customer stop | 1 PSM with `SellingModelType=OneTime` + one PSMO per `<PRODUCT_n>` pointing at it. The shared PSM Id is `<ID:psm-id>` in 7.6, 7.7, 7.10 and 7.14 | Detect the PSM by `SellingModelType=OneTime` and `Status=Active` (any name) and reuse it; a `OneTime` model in `Draft` or `Inactive` is not reused (create this thread's own, `Status=Active`); detect PSMO by `Product2Id`+`ProductSellingModelId`; reuse existing | — |
| 7.5 | Assign category membership | `ProductCategoryProduct` | Collections, `allOrNone=true` | One row per product→category pairing | Detect by `ProductId`+`ProductCategoryId`; reuse existing | — |
| 7.6 | Activate Standard Price Book Entry, then create custom price books + entries | `Pricebook2` (Standard, then `<PRICEBOOK_n>`) + `PricebookEntry` per active currency | Confirm `Pricebook2.IsStandard=true,IsActive=true` (Act 6, step 6.5) first. Standard PBE, per product × currency × selling model: none exists → `POST sobjects/PricebookEntry` `{"Pricebook2Id":"<ID:standard>","Product2Id":…,"ProductSellingModelId":…,"UnitPrice":<list price for that product in the first `<PRICEBOOK_n>` with that currency>,"CurrencyIsoCode":…,"IsActive":true}`; exists but inactive → `PATCH sobjects/PricebookEntry/{id} {"IsActive":true}`. Custom (Step details 7.6): Collections, `allOrNone=true` — first one call inserting every `<PRICEBOOK_n>` `Pricebook2`, then the `PricebookEntry` rows (one per `<PRICEBOOK_n>`×product×currency) in calls of at most 200 records. More than one value in `<ACTIVE_CCYS>` is `(unverified — fallback: create one currency's entries first, confirm the Standard and custom entries activate, then the rest)` | Standard PBE active for every `<PRODUCT_n>`; one `Pricebook2` per `<PRICEBOOK_n>`; one active `PricebookEntry` per product per active currency, each with `ProductSellingModelId` (the shared PSM); per price book, active custom entries = products × currencies, else stop `BLOCKED_PBE_CURRENCY` listing the missing combinations. Visibility: query `Pricebook2` as `<FIELD_REP_USER>`. With `RUN_REP_CLI_CHECK = no` (no rep session) the admin-side check is the check: the price book is active, has entries in the Quote currency, and `SELECT InternalSharingModel FROM EntityDefinition WHERE QualifiedApiName='Pricebook2'` returns `ReadSelect` (View/Use); record `PASSED` and list the substitution in the report | Detect Standard PBE by `Product2Id`+`Pricebook2Id=<standard>`+`CurrencyIsoCode`+`ProductSellingModelId` (an entry for the same product and currency with another or no selling model is not this thread's: leave it and create; create if absent, activate if inactive); detect custom `Pricebook2` by `Name`; reuse existing, insert only missing entries, never PATCH an existing `UnitPrice`; on an org where `lsc4ce` was already installed, an inactive existing entry is activated only on the customer's yes (⏸ STOP listing them); an existing entry whose price differs from the input → ⏸ STOP showing both values | FP-7.5 |
| 7.7 | Grant territory availability for Quotes | `ProductTerritoryAvailability` (`Purpose='Quote'`) → platform-generated `ProductTerrDtlAvailability` | `POST sobjects/ProductTerritoryAvailability`, one row per product × `<TERRITORY>`: `{"ProductId":…,"TerritoryId":"<ID:TERRITORY>","AlignmentType":"Territory Inclusion","Purpose":"Quote","UsageType":"LifeSciences","Status":"Queued"}`, plus `"CurrencyIsoCode":"<CORP_CCY>"` only when the describe lists it (same shape as 9.22). Never insert `ProductTerrDtlAvailability`; the platform generates it. The platform processes both asynchronously: 7.10–7.11 do not depend on this step, so run them while it processes | Every PTA row `Status='Active'` and at least one generated detail row per PTA (`SELECT Id FROM ProductTerrDtlAvailability WHERE ProdtTerritoryAvailabilityId IN (<PTA ids>)`; the lookup field is `ProdtTerritoryAvailabilityId`). Poll every 10 s, up to 180 s, on every PTA `Status` and on the detail-row count; on timeout stop `BLOCKED_PTA_NOT_ACTIVE` (7.8 needs the detail rows), do not re-insert | Detect PTA by `ProductId`+`TerritoryId`+`Purpose`; reuse existing | — |
| 7.8 | Share catalog + territory availability with the field rep | `Share` rows on `ProductCatalog`, `ProductTerritoryAvailability` and `ProductTerrDtlAvailability` | **Needs 7.7 passed.** First read each object's org-wide default: `SELECT QualifiedApiName, InternalSharingModel FROM EntityDefinition WHERE QualifiedApiName IN ('ProductCatalog','ProductTerritoryAvailability','ProductTerrDtlAvailability')`. Share only the objects whose `InternalSharingModel` is `Private`: `POST sobjects/ProductCatalogShare` / `ProductTerritoryAvailabilityShare` / `ProductTerrDtlAvailabilityShare` (Step details 7.8), `AccessLevel=Read`, `RowCause=Manual`. An object at `Read` or `ReadWrite` needs no share and rejects a Manual Read share (`FIELD_INTEGRITY_EXCEPTION`, "trivial share level Read") | One Share row for `<FIELD_REP_USER>` per record of each `Private` object: `1 + <PTA rows> + <detail rows>` when all three are `Private` (7 for three products with one detail row each); drop the PTA term when its default is `Read` or higher. `<FIELD_REP_USER>` query for the catalog/PTA rows returns them (verified as that user, not as admin). With `RUN_REP_CLI_CHECK = no` the admin-side check is the check: `SELECT RecordId, HasReadAccess FROM UserRecordAccess WHERE UserId='<ID:field-rep-user-id>' AND RecordId IN (<catalog, PTA and detail ids>)` returns `HasReadAccess=true` for every id, plus the price book default checked in 7.6; record `PASSED` and list the substitution in the report. The `UserRecordAccess` check covers every id, including objects that need no share | Detect the default first, then existing Share rows for the user on the `Private` objects only; reuse. Zero shares on an object whose default is `Read` or higher is the expected state, not a gap | — |
| 7.9 | *(not applicable)* `LifeSciProductAcctRstrc` | — | No action. The restriction object is only needed when per-account product eligibility differs from territory-level availability; 7.7 grants it at territory level, which covers every account in `<TERRITORY>` | N/A | N/A | — |
| 7.10 | Create volume/tier pricing schedules (inactive, **with effective dates**) | `PriceAdjustmentSchedule` (`<PFX>EssentialsVolumeSchedule` `ScheduleType=Volume`, `AdjustmentMethod=Range`; `<PFX>DisplayTierSchedule` `ScheduleType=Volume`, `AdjustmentMethod=Slab`) + `PriceAdjustmentTier` children: the `Range` entry of `<PRICING_TIERS>` builds the first schedule, the `Slab` entry the second, one tier per band | Two sObject Collections calls (`POST …/composite/sobjects`, `allOrNone=true`): both schedules (with `EffectiveFrom`/`EffectiveTo`), then every tier (with its own dates) carrying the schedule Ids the first response returned; the product and selling model sit on each **tier**, not on the schedule; schedules `IsActive=false`. Body in Step details 7.10 | Exactly two schedules with those names, each with one tier per band of its `<PRICING_TIERS>` entry, all inactive, and **no such schedule or tier with an empty `EffectiveFrom` or `EffectiveTo`** (checked in 7.10a) | Detect schedules by `Name`; detect tiers by schedule + `Product2Id` + `LowerBound`; reuse existing | FP-7.7 |
| 7.10a | Verify / repair effective dates (schedules first, then tiers) | `PriceAdjustmentSchedule`, `PriceAdjustmentTier` | Read-back limited to this build's two schedules (the org also ships `Standard …` schedules with an empty `EffectiveTo`: **never patch those**): `SELECT Id, Name, EffectiveFrom, EffectiveTo FROM PriceAdjustmentSchedule WHERE Name IN ('<PFX>EssentialsVolumeSchedule','<PFX>DisplayTierSchedule')` and `SELECT Id, EffectiveFrom, EffectiveTo FROM PriceAdjustmentTier WHERE PriceAdjustmentSchedule.Name IN (same two names)`. For any row with an empty date: first `PATCH` **every** one of those schedules (Collections, `allOrNone=true`) with `EffectiveFrom=<TIER_EFFECTIVE_FROM>` and `EffectiveTo=<TIER_EFFECTIVE_TO>`, and only then `PATCH` every tier (a tier date cannot be set until its parent schedule has a containing range) | Zero of those schedules and tiers with an empty `EffectiveFrom` or `EffectiveTo`. **Hard gate:** the iPad pricing engine skips tier rows with empty dates (the web engine tolerates them), so a 7.14 simulation can pass while the device charges list price → FP-7.14 | Re-run safely; rows already dated are skipped | FP-7.14 |
| 7.11 | Activate the schedules | — | **Needs 7.10a passed.** `PATCH /services/data/v<API_VER>/composite/sobjects` (Collections, `allOrNone=true`) `{"IsActive":true}` for the two schedules, only after all child tiers are present | Both schedules `IsActive=true` | Detect `IsActive` first; skip if already true | — |
| 7.12 | Refresh decision tables for the new tiers | `refreshDecisionTable` standard invocable | **Needs 7.11 done and 7.10a passed.** `POST /services/data/v<API_VER>/actions/standard/refreshDecisionTable` with one body for all three tables, `{"inputs":[{"DecisionTableApiName":"Price_Book_Entry_Decision_Table_v2"},{"DecisionTableApiName":"Price_Adjustment_Tier_Decision_Table"},{"DecisionTableApiName":"Tiered_Adjustment_Tier_Decision_Table"}]}` (each output `Status` = `Queued`), bounded poll on `RefreshStatus` (interval 5 s, max 12 polls = 60 s) | `RefreshStatus=Completed` for all three decision tables the procedure reads: `Price_Book_Entry_Decision_Table_v2`, `Price_Adjustment_Tier_Decision_Table` (Range) and `Tiered_Adjustment_Tier_Decision_Table` (Slab), each with `LastModifiedDate` later than the POST (a table can already read `Completed` at the first poll; an older date means that status is from an earlier refresh). Record their Ids (`SELECT Id, DeveloperName FROM DecisionTable WHERE DeveloperName IN (…)`) for 7.13 | Re-run is safe (recomputes); always run after any tier/PBE change **and after 7.10a** (the refresh must see the dated tier rows) | FP-7.8 |
| 7.12a | Confirm the recipe maps all three lookup tables | `PricingRecipeTableMapping` on `<PFX>LSCDefaultRecipe` | Read-only query of the recipe's mappings. If `VolumeDiscount` or `VolumeTierDiscount` is missing (6.9 could not make it), `POST sobjects/PricingRecipeTableMapping` for the missing one as in 6.9 | Exactly three mappings: `ListPrice`, `VolumeDiscount`, `VolumeTierDiscount`, each pointing at an active decision table | Detect by `PricingRecipeId`+`PricingComponentType`; add only the missing ones | FP-7.1 |
| 7.13 | Author the pricing-procedure version (inactive) | `ExpressionSetDefinition` (`<PRICING_PROCEDURE>`) + its first `ExpressionSetVersion` | `POST /services/data/v<API_VER>/connect/business-rules/expression-set` with the full body in Step details 7.13 (definition and version 1 in one call). The response `id` (prefix `9QL`, an `ExpressionSet`) is **not** the definition; `versions[0].id` (prefix `9QM`) is the version. Resolve the definition with `SELECT Id FROM ExpressionSetDefinition WHERE DeveloperName='<PRICING_PROCEDURE>'` (prefix `9QA`): this is `<ID:expression-set-definition-id>` in 7.15, 7.16 and 7.17a, and passing the `9QL` Id there fails `FIELD_INTEGRITY_EXCEPTION`. (`ExpressionSetVersion` has no `ExpressionSetDefinitionId` field; query it by `ExpressionSetId`.) If the definition already exists, add the version with `PATCH …/expression-set/<ID:expression-set-definition-id>` and the same `versions` entry `(unverified — fallback: retry with the `ExpressionSet` Id from the response (prefix `9QL`); if both are rejected, stop BLOCKED_PRICING_PROCEDURE with the response)`. If the single POST is rejected, build in stages `(unverified — fallback: stop BLOCKED_PRICING_PROCEDURE with the response)`: POST the definition with a first version holding only `PricingSetting` and `ListPrice`, then add the full graph as the next version with the PATCH, and re-run 7.14. Any other rejection: compare the error with FP-7.1, FP-7.9 and FP-7.10, fix once, then stop `BLOCKED_PRICING_PROCEDURE` with the response | **Needs 7.12 and 7.12a passed.** Definition and version exist, `rank=null`, `enabled=false`; the version GET shows 20 steps and 15 variables (17 and 15 when `PRICE_FLOOR` = `none`), no `CurrencyOutputRounding`/`RoundingValues` step. Record the `9QM` Id in the manifest. `INVALID_INPUT` "Ensure that the lookup table in the ListPrice step is valid" (or the VolumeDiscount step) means a missing recipe mapping or a recipe without `PricingUsageSubType` `LifeSciencesCommercial` (6.9 / 7.12a), not a body error | Detect by `ExpressionSetDefinition.DeveloperName=<PRICING_PROCEDURE>`; if it already exists with an equivalent step graph, reuse; else create | FP-7.1, FP-7.9, FP-7.10 |
| 7.14 | Simulate the new version | — | `PATCH /services/data/v<API_VER>/connect/omnistudio/evaluation-services/version-definitions/<ID:version-definition-id>/simulation?shouldSaveSimulationInput=false`, unwrapped `{input, config, contextInput}` body (Step details 7.14; the URL Id is not the 7.13 version Id). The version GET returns steps under `step.details`, not `steps` | Simulation `NetUnitPrice`/`Subtotal` match the hand-computed expectation for each `<PRICING_TIERS>` boundary and for one Manual Discount case in `<MANUAL_DISCOUNT_SCOPE>`. Hard gate for 7.15: on any mismatch fix the 7.13 version (still inactive) and re-simulate; never activate a version that failed simulation | Re-run safely; no persistence (query param forces no save) | FP-7.4, FP-7.6 (ContextTag naming), FP-7.13 |
| 7.15 | Rank and activate the version; activate the recipe | — | **Set the Rank before activating** (activation without a rank fails, FP-7.2). `PATCH sobjects/ExpressionSetVersion/{id} {"Rank":1}` (on a re-run: the next free rank), then `PATCH /services/data/v<API_VER>/connect/omnistudio/evaluation-services/version-definitions/<ID:version-definition-id>?action=activate` with an empty body (the same URL Id as 7.14: the version Id with its first three characters replaced by `0k1`); then `PATCH sobjects/PricingRecipe/{id} {"IsActive":true, "DefaultPricingProcedureId":"<ID:expression-set-definition-id>"}` (the `9QA` Id, see 7.13) | GET shows this version `IsActive=true`, `Rank=1`, the only active version under `<PRICING_PROCEDURE>`; recipe `IsActive=true` with `DefaultPricingProcedureId` set. **When an older version is active (re-run) `(unverified — fallback: stop and report)`:** activate the new version, read it back as active, and only then deactivate the old one (`?action=deactivate`, `{}` body). Never deactivate first: the org has no active pricing until the new activation succeeds | Detect `IsActive`/`Rank` first; skip the already-true pieces | FP-7.2 |
| 7.16 | Create the STT and expose its procedure link | `SalesTransactionType` (`<STT_NAME>`); `PermissionSet` `<PFX>STT_Procedure_Link` | In order: **(1)** assign `<ADMIN_USER>` the `RevLifecycleManagementCalculatePricesApi` permission set only (the platform then adds a `RevenueLifecycleManagementUserPsl` licence assignment: check `SELECT PermissionSetLicense.DeveloperName FROM PermissionSetLicenseAssign WHERE AssigneeId = '<ID:ADMIN_USER>'`; `User` has no `CoreCPQUser` column; never POST `PermissionSetLicenseAssign` directly, FP-7.11); `SalesTransactionType` is not visible to the admin until then. **(2)** `SalesTransactionType.PricingProcedureId` and `Description` are field-level-security fields and a fresh org has no `FieldPermissions` row for either, so describe and SOQL hide them (Tooling `FieldDefinition` still lists them). `GET …/headless/metadata?type=PermissionSet&fullName=<PFX>STT_Procedure_Link`: absent → `POST` the body in Step details 7.16; present → `PUT` the `GET` body with the two field permissions added (a permission-set `PUT` replaces the whole set, Write safety). Assign it to `<ADMIN_USER>` only, never the rep. **(3)** Read back `SELECT Field, PermissionsRead, PermissionsEdit FROM FieldPermissions WHERE Parent.Name='<PFX>STT_Procedure_Link'` (two rows, both true), then describe `SalesTransactionType` once: `PricingProcedureId` must be listed and updateable, else ⏸ STOP `STT_LINK_FIELD_HIDDEN` before creating the STT (an unlinked STT makes every Quote save fail at 8.30). **(4)** `POST sobjects/SalesTransactionType` with the body in Step details 7.16 (one POST creates the STT already linked) | `SELECT Id, Name, PricingProcedureId FROM SalesTransactionType` returns exactly one row for `<STT_NAME>` with `PricingProcedureId` = the `9QA` Id of `<PRICING_PROCEDURE>`, and no other STT points at that procedure | Detect by `Name=<STT_NAME>`; reuse existing (an existing STT with an empty link is repaired at 7.17a) | FP-7.11 |
| 7.16a | Run Act 4 steps 4.9b and 4.9c now (grant the Field Rep STT access, then re-run the 4.6 checks), then continue | `<FIELD_REP_PS>` object permission on `SalesTransactionType` | 4.9b and 4.9c are the single definition: the object is describable only after the 7.16 step (1) permission set is on `<ADMIN_USER>`. Run them from Act 4, then return to 7.17 | 4.9c passes: `SalesTransactionType` Read + View All only (the K16 carve-out, allowed from `<FIELD_REP_PS>`); the other 4.6 results unchanged | Detect current object permission; reuse if equal | FP-4.1 |
| 7.17 | Set the org-default pricing procedure | Revenue Settings selector → org value `QOCAL_PRICING_PROCEDURE` | 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`; may share one browser session with 7.18): Setup → Revenue Settings → Set Up Salesforce Pricing → Pricing Procedure → select `<PRICING_PROCEDURE>`. The selector is a button-type combobox in shadow DOM with no accessible name: locate it by position after the description text "Select the default pricing procedure for this org." under the heading "Set Up Salesforce Pricing" and before the next section heading (no "Pricing Procedure" label shows until a value is selected); empty it reads `Select an Option`; the options are the default procedure plus the custom one. **It saves on selection; there is no Save button.** The org-value endpoint is read-only: do not PATCH it | `GET /services/data/v<API_VER>/setup/org/values/QOCAL_PRICING_PROCEDURE` → `stringValue = <PRICING_PROCEDURE>`. The device uses the procedure in the rep profile's order-product-view setting (8.10) when present; this org value is the fallback. Set it anyway and keep it, 8.10 and 8.10b in agreement (FP-10.3) | GET first; already equal → `reused`; empty, or a new org → set; a different non-empty value on any org → ⏸ STOP in the P5 format showing it (org-wide, used by the customer's quoting, and other products set it too); set only on the customer's yes | FP-7.12 |
| 7.17b | Turn on Header Adjustments (Order Discount in the iPad cart footer) | `RevenueManagementSettings` `enableRevenueAdjustment` (Setup → Revenue Settings → Header Adjustments) | `RevenueManagementSettings` cannot be read or written on `/headless/metadata` ([Speed rule 2](how-the-agent-runs-this-thread.md)): 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`) — Setup → Revenue Settings → **Header Adjustments** → turn it on and change nothing else. The toggle saves as soon as it is clicked (a "Revenue Adjustment was enabled" toast appears); no Save click is needed (fallback: admin hand-off, [Speed rule 2](how-the-agent-runs-this-thread.md), with `enableRevenueAdjustment=true` as the only change). The 6.4 Turn On does not set it: it is the optional guided-setup step "Apply Header Adjustments to Quotes". Without it the iPad cart footer shows Subtotal, Discount and Grand Total but no Order Discount (Add), so the 7.13 header groups get no value from the device. FlexiPage properties, the compact layout, field access and permission sets do not bring it back (FP-7.15). The device reads it only through the generated cache (Act 10) | Re-open Revenue Settings: Header Adjustments reads on (screenshot under `<run>/artifacts/7.17b/`); the device check is 13.12a | Detect on the same page: already on → `reused` | FP-7.15 |
| 7.17c | (Only when the 7.18 Save As fails with FP-7.16) Turn on Product Configurator so Flow Builder accepts the Browse Catalog template's `ProductConfig` types | `ProductConfiguratorSettings` / `ProductConfigurator` (`enableProductConfigurator`) | **Conditional:** record `skipped (7.18 Save As succeeded)` unless the 7.18 Save As failed with `discoverProductsContext (Variable) - "apexClass" is invalid`. The template's input variable `discoverProductsContext` is typed `ProductConfig__DiscoverProductsContext`, and on some orgs Flow Builder offers `ProductConfig` types only when Product Configurator is on. The 6.4 Turn On does not set it. The setting cannot be read on `/headless/metadata` (`UNSUPPORTED_OPERATION`) or by Tooling (`INVALID_TYPE`) and has no Setup page, so this is an **admin hand-off** ([Speed rule 2](how-the-agent-runs-this-thread.md)): save under `<run>/artifacts/7.17c/` a `package.xml` (`ProductConfiguratorSettings` member `ProductConfigurator`) and `settings/ProductConfigurator.settings` = `<ProductConfiguratorSettings xmlns="http://soap.sforce.com/2006/04/metadata"><enableProductConfigurator>true</enableProductConfigurator></ProductConfiguratorSettings>`; the only change is `enableProductConfigurator` = `true`. Ask the admin to retrieve the pre-change copy first. Wait for the admin's result; 7.18 stays `IN_PROGRESS` | `DeployRequest` `Succeeded` with 1 component ([Speed rule 2](how-the-agent-runs-this-thread.md) query); the admin's re-retrieve differs from the pre-change copy only in that value. Effect check: the 7.18 Save As, redone after closing Flow Builder without saving and reloading, succeeds | Run at most once per org. If the redo still fails the same way, or the admin's deploy is rejected (no access, setting not found), Product Configurator org permission (ProductConfigurator) is not provisioned → ⏸ STOP `BLOCKED` in the P5 format; it needs a provisioning request (org ID, instance, signup template), not a Setup change. Never delete or retype the variable to force the save | FP-7.16 |
| 7.18 | Create the Browse Catalog flow copy and point Product Discovery at it | `Flow` `<PFX>Browse_Product_Catalog` (a copy of the packaged template `ls_ordermgmt__BrowseCatalog`) + `Settings` / `ProductDiscovery` (Metadata API type `Settings`) | If **Save As New Flow** fails with `discoverProductsContext (Variable) - "apexClass" is invalid`, run 7.17c, then redo the Save As (FP-7.16). Do not delete or retype the variable to force the save: the Quote passes the selected quote line group through `discoverProductsContext.groupId`. **The template cannot be retrieved** (platform template: `FlowDefinitionView` shows `IsTemplate=true`, namespace `ls_ordermgmt`; `Flow` is unsupported on `/headless/metadata` and Tooling `FlowDefinition` does not list it), so the UI copy is the primary path; detect the template with `FlowDefinitionView`. 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`): Setup → Flows → open the template (dismiss any feature popover with Escape) → **Save As New Flow** → Flow Label `<PFX> Browse Product Catalog`. The dialog's textbox labels carry a leading `*` ("*Flow Label"), so an exact label lookup fails: fill the dialog textboxes by position (first = Flow Label, second = API Name). Typing the label auto-fills the API name: **clear the API name field, type `<PFX>Browse_Product_Catalog`, and read the value back before saving** (filling without clearing appends and doubles the name). The copy saves as Draft version 1: activate it with Tooling `PATCH /tooling/sobjects/FlowDefinition/<Id>` `{"Metadata":{"activeVersionNumber":1}}` (or the Flow Builder **Activate** button). **Multi-currency fix (required when Multi-Currency is on):** `Flow` cannot be read or written on `/headless/metadata` ([Speed rule 2](how-the-agent-runs-this-thread.md)), so use the Tooling API. Tooling `SELECT Id, ActiveVersionId, LatestVersionId FROM FlowDefinition WHERE DeveloperName='<PFX>Browse_Product_Catalog'`, then `GET /services/data/v<API_VER>/tooling/sobjects/Flow/<ActiveVersionId>` (`LatestVersionId` while `ActiveVersionId` is null) and save the response as the pre-change copy under `<run>/artifacts/7.18-pre/`. In its `Metadata` replace every `elementReference` to `quoteCurrencyIsoCode` with `GetQuoteRecord.CurrencyIsoCode` (three references: the `currencyISOCode` input of both `BuildProductDetails` screen actions on `Select_Products`, and the input of the `GetAllProductsUnderCatalog` subflow; the template passes a variable that is never assigned, so otherwise Browse Catalogs lists no products and shows "Currency ISO code is required for organizations with multi-currency enabled"). Then `POST /services/data/v<API_VER>/tooling/sobjects/Flow` `{"FullName":"<PFX>Browse_Product_Catalog-<N>","Metadata":<edited Metadata>}`, `<N>` = the latest `VersionNumber` + 1 (the unversioned FullName fails `DUPLICATE_VALUE` "fullName … for Flow version is not unique", whether the existing version is Draft or Active): it creates a new inactive version and keeps the previous version inactive (a warning that an element "isn't connected" is expected, not an error). Activate it with Tooling `PATCH /tooling/sobjects/FlowDefinition/<Id>` `{"Metadata":{"activeVersionNumber":<N>}}` → FP-8.21. **Product Discovery:** the setting has no `/headless/metadata` route and no Setup page ([Speed rule 2](how-the-agent-runs-this-thread.md)). Retrieve and deploy it as type `Settings`, member `ProductDiscovery` (a Metadata API retrieve of `Settings:ProductDiscovery`; in `package.xml` use `<name>Settings</name>`, because the type name `ProductDiscoverySettings` is rejected and returns an empty package). The agent retrieves the pre-change copy and does the read-back itself; only the deploy is a hand-off if the agent cannot deploy. If `discoverProductsFlowNameOrgValue` already names another build's flow, ⏸ STOP: the change is org-wide (every quote's Browse Catalogs uses it); ask before changing it. Save the full retrieved component (a Metadata-API ZIP with `package.xml` at the root) under `<run>/artifacts/7.18/` with `discoverProductsFlowNameOrgValue` changed from `revenue_products__DiscoverProducts` to `<PFX>Browse_Product_Catalog` as the only changed value, and hand it off by the [Speed rule 2](how-the-agent-runs-this-thread.md) hand-off procedure (the pre-change copy is the agent's retrieve of `Settings:ProductDiscovery`; it normally reads `revenue_products__DiscoverProducts`). **7.18 stays `IN_PROGRESS` until the deploy is confirmed;** do not record it `PASSED` on the flow work alone | `ActiveVersionId` is not null and is the new version; the Product Discovery hand-off is confirmed: the admin reports it succeeded with one component, Tooling `SELECT Id, Status, CompletedDate FROM DeployRequest ORDER BY CompletedDate DESC LIMIT 5` shows a `Succeeded` deploy after the hand-off was sent, and a re-retrieve of `Settings:ProductDiscovery` differs from the pre-change copy only in `discoverProductsFlowNameOrgValue` (the web check is 8.33, where Browse Catalogs must open `<PFX>Browse_Product_Catalog`); on a multi-currency org the Tooling `GET` of the active version has no `quoteCurrencyIsoCode` reference. A missing `sourceTemplate` is the only other expected difference from the template. On failure report in the P5 format before continuing. The flow has no catalog binding (its Select Catalog screen lists every `ProductCatalog`, no default): the rep selects `<CATALOG>` each time (Quote → Browse Catalogs → Select Catalog → click the row → Next). It starts from a Quote record, so it is first exercised at 8.33 | Detect by Flow API name + version; the active version already has no `quoteCurrencyIsoCode` reference → skip the `POST`. If this step saved a flow with a doubled API name, ⏸ STOP: list it (name, `Status`, created in this run) and delete that inactive flow only after the customer's yes; then recreate it | FP-8.21, FP-7.16 |
| 7.17a | Verify the STT link; repair it if empty | `SalesTransactionType.PricingProcedureId` | Run after 7.18. `SELECT Id, PricingProcedureId FROM SalesTransactionType WHERE Name='<STT_NAME>'`. Equal to the `9QA` Id → done. Empty (STT created before 7.16 step (3), or a re-run): do 7.16 steps (2)–(3) now, then `PATCH sobjects/SalesTransactionType/<id>` `{"PricingProcedureId":"<ID:expression-set-definition-id>"}`. Still not updateable with `<PFX>STT_Procedure_Link` assigned → ⏸ STOP `STT_LINK_FIELD_HIDDEN`; never continue unlinked: a Quote save is rejected ("the sales transaction type for this pricing procedure is missing") until the STT is linked, whether or not the Quote's own STT field is filled | `PricingProcedureId` equals the `9QA` Id; exactly one STT per procedure | Detect current value; skip if equal | — |
| 7.19 | Confirm the flow is wired up (read-only) | — | Covered by the 7.18 read-back; nothing more to run. No UI check here: the Browse Catalogs action appears on a Quote record page only after 8.8 and the flow needs a Quote, so the on-screen check runs in 8.33. If `RUN_BROWSE_CATALOGS_CHECK = no`, the 7.18 read-back is the only check and the report says so | As 7.18 | Read-only | FP-8.21 |
| 7.20 | Final acceptance: refresh + simulate as a single check | — | Repeat 7.12's refresh, then one more simulation call against the now-fully-wired procedure (recipe active, STT routed, org-default set) | Simulation returns the expected tiered + manual-discount result end-to-end. This proves the pricing logic only: the simulation targets the version directly and has no routing input, so STT / org-default routing is first proven by the first real Quote priced in 8.32. It also cannot see missing tier dates (7.10a is that gate) | Re-run safely | FP-7.8 |

#### Step details

**7.3 Products**
```json
{"Name":"<PRODUCT_n.name>","ProductCode":"<PRODUCT_n.code>","Description":"<PRODUCT_n.description>","IsActive":true,"QuantityUnitOfMeasure":"<PRODUCT_n.UoM>","CurrencyIsoCode":"<CORP_CCY>"}
```
- `QuantityUnitOfMeasure`: read the `Product2` describe first. If the field is listed and `<PRODUCT_n.UoM>` is one of its active picklist values, send it. Otherwise omit the key for that product, record `<PRODUCT_n.UoM>` in the manifest as `not applied` and record `PASSED_WITH_NOTES` + `KNOWN_LIMITATION`; never guess a picklist value.
- `CurrencyIsoCode` is required on `Product2` only when multi-currency is enabled (0.3 `MULTI=true`); omit it otherwise. Products are created in `<CORP_CCY>`; other `<ACTIVE_CCYS>` are covered by their price book entries (7.6).

**7.6 Price books and entries**

Call 1 — every `<PRICEBOOK_n>`, `POST /services/data/v<API_VER>/composite/sobjects`:
```json
{
  "allOrNone": true,
  "records": [
    {"attributes":{"type":"Pricebook2"},"Name":"<PRICEBOOK_n.name>","Description":"<PRICEBOOK_n.description>","IsActive":true,"CurrencyIsoCode":"<PRICEBOOK_n.currency>"}
  ]
}
```
Call 2 (and more, at most 200 records each) — the entries, with each price book's Id from call 1 (in record order):
```json
{
  "allOrNone": true,
  "records": [
    {"attributes":{"type":"PricebookEntry"},"Pricebook2Id":"<ID:PRICEBOOK_n>","Product2Id":"<ID:product-id>","ProductSellingModelId":"<ID:psm-id>","UnitPrice":"<LIST_PRICE>","IsActive":true,"CurrencyIsoCode":"<PRICEBOOK_n.currency>"}
  ]
}
```
- A failure after call 1 leaves price books without entries: re-run 7.6, which finds the price books by `Name` and inserts only the missing entries.
- Standard entries must be active per product (and currency, selling model) *before* any custom `PricebookEntry` references it; otherwise the platform rejects the custom entry (FP-7.5). With more than one currency build one entry per currency, Standard first; after the inserts, per price book, the active custom-entry count equals products × currencies of that price book. Record the counts in the manifest; a shortfall stops as in the step row.
- `Pricebook2` has no `Share` object: never attempt `Pricebook2Share`. Confirm visibility by querying `Pricebook2` as `<FIELD_REP_USER>`; `UserRecordAccess.MaxAccessLevel=None` is not a reliable signal here.

**7.8 Shares**
```json
{"ParentId":"<ID:catalog-id>","UserOrGroupId":"<ID:field-rep-user-id>","AccessLevel":"Read","RowCause":"Manual"}
```
- Same shape for `ProductTerritoryAvailabilityShare` (`ParentId` = the PTA row) and `ProductTerrDtlAvailabilityShare` (`ParentId` = the generated detail row); both are needed, as in 9.22.
- `ProductCategory`, `ProductCategoryProduct` and `ProductSellingModel` need no share: the first two are `ControlledByParent`, and the selling model has read-write visibility with no share object.

**7.10 Price adjustment schedules + tiers**

Call 1 — both schedules, `POST /services/data/v<API_VER>/composite/sobjects`:
```json
{
  "allOrNone": true,
  "records": [
    {"attributes":{"type":"PriceAdjustmentSchedule"},"Name":"<PFX>EssentialsVolumeSchedule","ScheduleType":"Volume","AdjustmentMethod":"Range","EffectiveFrom":"<TIER_EFFECTIVE_FROM>","EffectiveTo":"<TIER_EFFECTIVE_TO>","IsActive":false},
    {"attributes":{"type":"PriceAdjustmentSchedule"},"Name":"<PFX>DisplayTierSchedule","ScheduleType":"Volume","AdjustmentMethod":"Slab","EffectiveFrom":"<TIER_EFFECTIVE_FROM>","EffectiveTo":"<TIER_EFFECTIVE_TO>","IsActive":false}
  ]
}
```
Call 2 — every tier, same endpoint, with the schedule Ids from call 1 (first = `Range`, second = `Slab`):
```json
{
  "allOrNone": true,
  "records": [
    {"attributes":{"type":"PriceAdjustmentTier"},"PriceAdjustmentScheduleId":"<ID:sched1>","Product2Id":"<ID:product-id>","ProductSellingModelId":"<ID:psm-id>","LowerBound":"<TIER_LOWER>","UpperBound":"<TIER_UPPER>","TierType":"AdjustmentPercentage","TierValue":"<TIER_PCT>","EffectiveFrom":"<TIER_EFFECTIVE_FROM>","EffectiveTo":"<TIER_EFFECTIVE_TO>"}
  ]
}
```
- **Effective dates are mandatory on every schedule and tier, at creation,** as ISO 8601 date-times (`YYYY-MM-DDThh:mm:ss.000Z`), not plain dates: `<TIER_EFFECTIVE_FROM>` on or before the run date, `<TIER_EFFECTIVE_TO>` = `2099-12-31T00:00:00.000Z` (set at 7.in). Tier dates must sit inside the parent schedule's range. If the dated call is rejected, create the records without dates (schedules `IsActive=false`), let 7.10a set the schedule dates first and then the tier dates, and refresh at 7.12. The iPad engine skips tier rows with empty dates and the web engine does not, so a passing simulation is not enough → FP-7.14.
- Field names in this API version: schedule `ScheduleType` and `AdjustmentMethod` (no `CalculationMethod`, no product or selling-model field on the schedule); tier `TierType`/`TierValue`, with `Product2Id` and `ProductSellingModelId` on the tier.
- Build the request from `<PRICING_TIERS>`:
  - `sched1` = the `Range` entry (`<PFX>EssentialsVolumeSchedule`); `sched2` = the `Slab` entry (`<PFX>DisplayTierSchedule`, `AdjustmentMethod` `Slab`, same body otherwise). Every tier carries the `Product2Id` of its `productCode` and the shared `ProductSellingModelId`.
  - One `PriceAdjustmentTier` per band in band order (the `sched1` bands first, then the `sched2` bands), with `<TIER_LOWER>`, `<TIER_UPPER>`, `<TIER_PCT>` from that band.
  - Both schedules go in call 1 and all tiers in call 2, each with `allOrNone: true`. The two calls are not one transaction: a failure in call 2 leaves inactive schedules without tiers; re-run 7.10, which finds the schedules by `Name` and inserts only the missing tiers. 7.11 never activates a schedule whose tiers are incomplete.
- `Volume`/`Range` = non-cumulative step tiers; `Volume`/`Slab` = non-cumulative slab tiers. These are the only two combinations the mobile offline engine supports; never build cumulative or contract tiers for a mobile-facing procedure (FP-7.7).
- Schedules stay `IsActive=false` while tiers are attached, then flip to `true` only once every tier is present (7.11): activating with a partial tier set is the documented failure mode.
- The two schedule Ids become the constants `<PFX>EssentialsVolumeScheduleId` and `<PFX>DisplayTierScheduleId` in 7.13: take them from this step's response, never hardcode.

**7.13 Pricing-procedure version — full topology**

Final step graph: list price, two tier steps (both passing currency), separate percentage and amount line discounts, header adjustments (percentage, amount, total price override) spread over the lines by Discount Distribution, and an optional price floor. Send it as written, placeholders filled only. Expected results are under Reference values.

```json
POST /services/data/v<API_VER>/connect/business-rules/expression-set
{
  "name": "<PRICING_PROCEDURE>",
  "apiName":"<PRICING_PROCEDURE>","usageType":"DefaultPricing","interfaceSourceType":"PricingProcedure","usageSubtype":"LifeSciencesCommercial",
  "contextDefinitions": [
    { "id": "<ID:context-definition-id>", "name": "<CONTEXT_DEF>" }
  ],
  "versions": [
    {
      "name": "<PRICING_PROCEDURE> V1",
      "apiName":"<PRICING_PROCEDURE>_V1","versionNumber":1,"enabled":false,"rank":null,"startDate":"<PROC_START_ISO>","showExplExternally":false,"decimalScale":2,
      "steps": [
        {
          "name": "PricingSetting",
          "description": "Pricing Setting",
          "stepType": "BusinessKnowledgeModel",
          "actionType": "PricingSettings",
          "sequenceNumber": 1,
          "resultIncluded":true,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"hasNestedExplainability":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "customElement": {
            "parameters": [
              {"name":"LineItemId","type":"Parameter","value":"LineItem","input":true,"output":false},
              {"name":"CurrencyIsoCode","type":"Parameter","value":"CurrencyIsoCode","input":true,"output":false},
              {"name":"sectionCount","type":"Literal","value":"0","input":true,"output":false},
              {"name":"selectedFunction","type":"Literal","value":"Get","input":true,"output":false},
              {"name":"IsRealTime","type":"Literal","value":"false","input":true,"output":false},
              {"name":"IsPropagationEnabled","type":"Literal","value":"false","input":true,"output":false},
              {"name":"PriceWaterfall","type":"Parameter","value":"price_water_fall","input":false,"output":true},
              {"name":"NetUnitPrice","type":"Parameter","value":"NetUnitPrice","input":false,"output":true},
              {"name":"Subtotal","type":"Parameter","value":"ItemNetTotalPrice","input":false,"output":true}
            ]
          }
        },
        {
          "name": "ListPrice",
          "description": "List Price",
          "stepType": "BusinessKnowledgeModel",
          "actionType": "ListPrice",
          "sequenceNumber": 2,
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"hasNestedExplainability":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "customElement": {
            "parameters": [
              {"name":"Product2Id","type":"Parameter","value":"Product","input":true,"output":false},
              {"name":"Pricebook2Id","type":"Parameter","value":"PriceBooks","input":true,"output":false},
              {"name":"ProductSellingModelId","type":"Parameter","value":"ProductSellingModel","input":true,"output":false},
              {"name":"Quantity","type":"Parameter","value":"LineItemQuantity","input":true,"output":false},
              {"name":"ListPriceField","type":"Parameter","value":"Constant_UnitPrice_Price_Book_Entry_Decision_Table_v2_LP","input":true,"output":false},
              {"name":"LookUpName","type":"Literal","value":"Price Book Entries V2","input":true,"output":false},
              {"name":"LookUpId","type":"Literal","value":"<ID:price-book-entry-decision-table-id>","input":true,"output":false},
              {"name":"LookUpApiName","type":"Literal","value":"Price_Book_Entry_Decision_Table_v2","input":true,"output":false},
              {"name":"IsContractEnabled","type":"Literal","value":"false","input":true,"output":false},
              {"name":"HideWaterfall","type":"Literal","value":"false","input":true,"output":false},
              {"name":"IsOutputResolutionEnabled","type":"Literal","value":"false","input":true,"output":false},
              {"name":"sectionCount","type":"Literal","value":"0","input":true,"output":false},
              {"name":"selectedFunction","type":"Literal","value":"Get","input":true,"output":false},
              {"name":"IsRealTime","type":"Literal","value":"false","input":true,"output":false},
              {"name":"ListPrice","type":"Parameter","value":"NetUnitPrice","input":false,"output":true},
              {"name":"Subtotal","type":"Parameter","value":"ItemNetTotalPrice","input":false,"output":true}
            ]
          }
        },
        {
          "name": "EssentialsVolumeDiscount",
          "description": "Essentials Volume Discount",
          "stepType": "BusinessKnowledgeModel",
          "actionType": "VolumeDiscount",
          "sequenceNumber": 3,
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"hasNestedExplainability":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "customElement": {
            "parameters": [
              {"name":"PriceAdjustmentScheduleId","type":"Parameter","value":"<PFX>EssentialsVolumeScheduleId","input":true,"output":false},
              {"name":"LowerBound","type":"Parameter","value":"LineItemQuantity","input":true,"output":false},
              {"name":"UpperBound","type":"Parameter","value":"LineItemQuantity","input":true,"output":false},
              {"name":"Product2Id","type":"Parameter","value":"Product","input":true,"output":false},
              {"name":"ProductSellingModelId","type":"Parameter","value":"ProductSellingModel","input":true,"output":false},
              {"name":"EffectiveFrom","type":"Parameter","value":"EffectiveFrom","input":true,"output":false},
              {"name":"EffectiveTo","type":"Parameter","value":"EffectiveTo","input":true,"output":false},
              {"name":"CurrencyIsoCode","type":"Parameter","value":"CurrencyIsoCode","input":true,"output":false},
              {"name":"Quantity","type":"Parameter","value":"LineItemQuantity","input":true,"output":false},
              {"name":"InputUnitPrice","type":"Parameter","value":"NetUnitPrice","input":true,"output":false},
              {"name":"TierTypeField","type":"Parameter","value":"Constant_TierType_Price_Adjustment_Tier_Decision_Table_VD","input":true,"output":false},
              {"name":"TierValueField","type":"Parameter","value":"Constant_TierValue_Price_Adjustment_Tier_Decision_Table_VD","input":true,"output":false},
              {"name":"LookUpName","type":"Literal","value":"Volume Discount Entries","input":true,"output":false},
              {"name":"LookUpId","type":"Literal","value":"<ID:volume-discount-decision-table-id>","input":true,"output":false},
              {"name":"LookUpApiName","type":"Literal","value":"Price_Adjustment_Tier_Decision_Table","input":true,"output":false},
              {"name":"IsContractEnabled","type":"Literal","value":"false","input":true,"output":false},
              {"name":"HideWaterfall","type":"Literal","value":"false","input":true,"output":false},
              {"name":"sectionCount","type":"Literal","value":"0","input":true,"output":false},
              {"name":"selectedFunction","type":"Literal","value":"Get","input":true,"output":false},
              {"name":"IsRealTime","type":"Literal","value":"false","input":true,"output":false},
              {"name":"NetUnitPrice","type":"Parameter","value":"NetUnitPrice","input":false,"output":true},
              {"name":"Subtotal","type":"Parameter","value":"ItemNetTotalPrice","input":false,"output":true}
            ]
          }
        },
        {
          "name": "DisplayTierDiscount",
          "description": "Display Tier Discount",
          "stepType": "BusinessKnowledgeModel",
          "actionType": "VolumeTierDiscount",
          "sequenceNumber": 4,
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"hasNestedExplainability":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "customElement": {
            "parameters": [
              {"name":"PriceAdjustmentScheduleId","type":"Parameter","value":"<PFX>DisplayTierScheduleId","input":true,"output":false},
              {"name":"Product2Id","type":"Parameter","value":"Product","input":true,"output":false},
              {"name":"ProductSellingModelId","type":"Parameter","value":"ProductSellingModel","input":true,"output":false},
              {"name":"EffectiveFrom","type":"Parameter","value":"EffectiveFrom","input":true,"output":false},
              {"name":"EffectiveTo","type":"Parameter","value":"EffectiveTo","input":true,"output":false},
              {"name":"CurrencyIsoCode","type":"Parameter","value":"CurrencyIsoCode","input":true,"output":false},
              {"name":"Quantity","type":"Parameter","value":"LineItemQuantity","input":true,"output":false},
              {"name":"InputUnitPrice","type":"Parameter","value":"NetUnitPrice","input":true,"output":false},
              {"name":"TierTypeField","type":"Parameter","value":"Constant_TierType_Tiered_Adjustment_Tier_Decision_Table_TD","input":true,"output":false},
              {"name":"TierValueField","type":"Parameter","value":"Constant_TierValue_Tiered_Adjustment_Tier_Decision_Table_TD","input":true,"output":false},
              {"name":"LowerBoundField","type":"Parameter","value":"Constant_LowerBound_Tiered_Adjustment_Tier_Decision_Table_TD","input":true,"output":false},
              {"name":"UpperBoundField","type":"Parameter","value":"Constant_UpperBound_Tiered_Adjustment_Tier_Decision_Table_TD","input":true,"output":false},
              {"name":"LookUpName","type":"Literal","value":"Tiered Adjustment Entries","input":true,"output":false},
              {"name":"LookUpId","type":"Literal","value":"<ID:tiered-adjustment-decision-table-id>","input":true,"output":false},
              {"name":"LookUpApiName","type":"Literal","value":"Tiered_Adjustment_Tier_Decision_Table","input":true,"output":false},
              {"name":"IsContractEnabled","type":"Literal","value":"false","input":true,"output":false},
              {"name":"HideWaterfall","type":"Literal","value":"false","input":true,"output":false},
              {"name":"sectionCount","type":"Literal","value":"0","input":true,"output":false},
              {"name":"selectedFunction","type":"Literal","value":"Get","input":true,"output":false},
              {"name":"IsRealTime","type":"Literal","value":"false","input":true,"output":false},
              {"name":"NetUnitPrice","type":"Parameter","value":"NetUnitPrice","input":false,"output":true},
              {"name":"Subtotal","type":"Parameter","value":"ItemNetTotalPrice","input":false,"output":true}
            ]
          }
        },
        {
          "name": "PercentagebasedManualdiscount",
          "description": "Percentage based Manual discount",
          "stepType": "BusinessKnowledgeModel",
          "actionType": "ManualDiscount",
          "sequenceNumber": 5,
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "customElement": {
            "parameters": [
              {"name":"AdjustmentType","type":"Parameter","value":"AdjustmentTypePercentage","input":true,"output":false},
              {"name":"AdjustmentValue","type":"Parameter","value":"ItemDiscountPercentage","input":true,"output":false},
              {"name":"Quantity","type":"Parameter","value":"LineItemQuantity","input":true,"output":false},
              {"name":"InputUnitPrice","type":"Parameter","value":"NetUnitPrice","input":true,"output":false},
              {"name":"HideWaterfall","type":"Literal","value":"false","input":true,"output":false},
              {"name":"sectionCount","type":"Literal","value":"0","input":true,"output":false},
              {"name":"selectedFunction","type":"Literal","value":"Get","input":true,"output":false},
              {"name":"IsRealTime","type":"Literal","value":"false","input":true,"output":false},
              {"name":"NetUnitPrice","type":"Parameter","value":"NetUnitPrice","input":false,"output":true},
              {"name":"Subtotal","type":"Parameter","value":"ItemNetTotalPrice","input":false,"output":true}
            ]
          }
        },
        {
          "name": "AmountbasedManualdiscount",
          "description": "Amount based Manual discount",
          "stepType": "BusinessKnowledgeModel",
          "actionType": "ManualDiscount",
          "sequenceNumber": 6,
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "customElement": {
            "parameters": [
              {"name":"AdjustmentType","type":"Parameter","value":"AdjustmentTypeAmount","input":true,"output":false},
              {"name":"AdjustmentValue","type":"Parameter","value":"ItemDiscountAmount","input":true,"output":false},
              {"name":"Quantity","type":"Parameter","value":"LineItemQuantity","input":true,"output":false},
              {"name":"InputUnitPrice","type":"Parameter","value":"NetUnitPrice","input":true,"output":false},
              {"name":"HideWaterfall","type":"Literal","value":"false","input":true,"output":false},
              {"name":"sectionCount","type":"Literal","value":"0","input":true,"output":false},
              {"name":"selectedFunction","type":"Literal","value":"Get","input":true,"output":false},
              {"name":"IsRealTime","type":"Literal","value":"false","input":true,"output":false},
              {"name":"NetUnitPrice","type":"Parameter","value":"NetUnitPrice","input":false,"output":true},
              {"name":"Subtotal","type":"Parameter","value":"ItemNetTotalPrice","input":false,"output":true}
            ]
          }
        },
        {
          "name": "HeaderPercentageGroup",
          "stepType": "ListGroup",
          "sequenceNumber": 7,
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[]
        },
        {
          "name": "HeaderPercentageFilter",
          "stepType": "AdvancedListFilter",
          "sequenceNumber": 1,
          "parentStep": "HeaderPercentageGroup",
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "advancedCondition": {
            "conditionLogic":"1 AND 2 AND 3",
            "criteria": [
              { "sequenceNumber": 1, "sourceFieldName": "AppliedDiscount__std", "operator": "IsNotNull" },
              { "sequenceNumber": 2, "sourceFieldName": "AppliedDiscountAmount__std", "operator": "IsNull" },
              { "sequenceNumber": 3, "sourceFieldName": "TotalPriceOverride__std", "operator": "IsNull" }
            ]
          }
        },
        {
          "name": "SetHeaderPercentage",
          "description": "Assignment",
          "stepType": "BusinessKnowledgeModel",
          "actionType": "AssignmentElement",
          "sequenceNumber": 2,
          "parentStep": "HeaderPercentageGroup",
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "customElement": {
            "parameters": [
              {"name":"section-0-input1","type":"Parameter","value":"AppliedDiscount__std","input":true,"output":false},
              {"name":"section-1-input1","type":"Parameter","value":"HeaderPercentage","input":true,"output":false},
              {"name":"sectionCount","type":"Literal","value":"2","input":true,"output":false},
              {"name":"sectionJsonString1","type":"Literal","value":"{\"whereConditions\":[]}","input":true,"output":false},
              {"name":"sectionJsonString2","type":"Literal","value":"{\"whereConditions\":[{\"field\":{\"dataType\":\"Numeric\",\"name\":\"section-0-input1\",\"value\":\"AppliedDiscount__std\",\"allowCompatibleDataTypes\":true},\"value\":{\"dataType\":\"Numeric\",\"name\":\"section-0-output\",\"value\":\"HeaderAdjustmentValue__std\",\"allowCompatibleDataTypes\":true}}]}","input":true,"output":false},
              {"name":"sectionJsonString3","type":"Literal","value":"{\"whereConditions\":[{\"field\":{\"dataType\":\"Text\",\"name\":\"section-1-input1\",\"value\":\"HeaderPercentage\",\"allowCompatibleDataTypes\":true},\"value\":{\"dataType\":\"Text\",\"name\":\"section-1-output\",\"value\":\"HeaderAdjustmentType__std\",\"allowCompatibleDataTypes\":true}}]}","input":true,"output":false},
              {"name":"section-0-output","type":"Parameter","value":"HeaderAdjustmentValue__std","input":false,"output":true},
              {"name":"section-1-output","type":"Parameter","value":"HeaderAdjustmentType__std","input":false,"output":true}
            ]
          }
        },
        {
          "name": "HeaderAmountGroup",
          "stepType": "ListGroup",
          "sequenceNumber": 8,
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[]
        },
        {
          "name": "HeaderAmountFilter",
          "stepType": "AdvancedListFilter",
          "sequenceNumber": 1,
          "parentStep": "HeaderAmountGroup",
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "advancedCondition": {
            "conditionLogic":"1 AND 2 AND 3",
            "criteria": [
              { "sequenceNumber": 1, "sourceFieldName": "AppliedDiscount__std", "operator": "IsNull" },
              { "sequenceNumber": 2, "sourceFieldName": "AppliedDiscountAmount__std", "operator": "IsNotNull" },
              { "sequenceNumber": 3, "sourceFieldName": "TotalPriceOverride__std", "operator": "IsNull" }
            ]
          }
        },
        {
          "name": "SetHeaderAmount",
          "description": "Assignment",
          "stepType": "BusinessKnowledgeModel",
          "actionType": "AssignmentElement",
          "sequenceNumber": 2,
          "parentStep": "HeaderAmountGroup",
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "customElement": {
            "parameters": [
              {"name":"section-0-input1","type":"Parameter","value":"AppliedDiscountAmount__std","input":true,"output":false},
              {"name":"section-1-input1","type":"Parameter","value":"HeaderAmount","input":true,"output":false},
              {"name":"sectionCount","type":"Literal","value":"2","input":true,"output":false},
              {"name":"sectionJsonString1","type":"Literal","value":"{\"whereConditions\":[]}","input":true,"output":false},
              {"name":"sectionJsonString2","type":"Literal","value":"{\"whereConditions\":[{\"field\":{\"dataType\":\"Currency\",\"name\":\"section-0-input1\",\"value\":\"AppliedDiscountAmount__std\",\"allowCompatibleDataTypes\":true},\"value\":{\"dataType\":\"Numeric\",\"name\":\"section-0-output\",\"value\":\"HeaderAdjustmentValue__std\",\"allowCompatibleDataTypes\":true}}]}","input":true,"output":false},
              {"name":"sectionJsonString3","type":"Literal","value":"{\"whereConditions\":[{\"field\":{\"dataType\":\"Text\",\"name\":\"section-1-input1\",\"value\":\"HeaderAmount\",\"allowCompatibleDataTypes\":true},\"value\":{\"dataType\":\"Text\",\"name\":\"section-1-output\",\"value\":\"HeaderAdjustmentType__std\",\"allowCompatibleDataTypes\":true}}]}","input":true,"output":false},
              {"name":"section-0-output","type":"Parameter","value":"HeaderAdjustmentValue__std","input":false,"output":true},
              {"name":"section-1-output","type":"Parameter","value":"HeaderAdjustmentType__std","input":false,"output":true}
            ]
          }
        },
        {
          "name": "HeaderOverrideGroup",
          "stepType": "ListGroup",
          "sequenceNumber": 9,
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[]
        },
        {
          "name": "HeaderOverrideFilter",
          "stepType": "AdvancedListFilter",
          "sequenceNumber": 1,
          "parentStep": "HeaderOverrideGroup",
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "advancedCondition": {
            "conditionLogic":"1 AND 2 AND 3",
            "criteria": [
              { "sequenceNumber": 1, "sourceFieldName": "AppliedDiscount__std", "operator": "IsNull" },
              { "sequenceNumber": 2, "sourceFieldName": "AppliedDiscountAmount__std", "operator": "IsNull" },
              { "sequenceNumber": 3, "sourceFieldName": "TotalPriceOverride__std", "operator": "IsNotNull" }
            ]
          }
        },
        {
          "name": "SetHeaderOverride",
          "description": "Assignment",
          "stepType": "BusinessKnowledgeModel",
          "actionType": "AssignmentElement",
          "sequenceNumber": 2,
          "parentStep": "HeaderOverrideGroup",
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "customElement": {
            "parameters": [
              {"name":"section-0-input1","type":"Parameter","value":"TotalPriceOverride__std","input":true,"output":false},
              {"name":"section-1-input1","type":"Parameter","value":"HeaderPriceOverride","input":true,"output":false},
              {"name":"sectionCount","type":"Literal","value":"2","input":true,"output":false},
              {"name":"sectionJsonString1","type":"Literal","value":"{\"whereConditions\":[]}","input":true,"output":false},
              {"name":"sectionJsonString2","type":"Literal","value":"{\"whereConditions\":[{\"field\":{\"dataType\":\"Currency\",\"name\":\"section-0-input1\",\"value\":\"TotalPriceOverride__std\",\"allowCompatibleDataTypes\":true},\"value\":{\"dataType\":\"Numeric\",\"name\":\"section-0-output\",\"value\":\"HeaderAdjustmentValue__std\",\"allowCompatibleDataTypes\":true}}]}","input":true,"output":false},
              {"name":"sectionJsonString3","type":"Literal","value":"{\"whereConditions\":[{\"field\":{\"dataType\":\"Text\",\"name\":\"section-1-input1\",\"value\":\"HeaderPriceOverride\",\"allowCompatibleDataTypes\":true},\"value\":{\"dataType\":\"Text\",\"name\":\"section-1-output\",\"value\":\"HeaderAdjustmentType__std\",\"allowCompatibleDataTypes\":true}}]}","input":true,"output":false},
              {"name":"section-0-output","type":"Parameter","value":"HeaderAdjustmentValue__std","input":false,"output":true},
              {"name":"section-1-output","type":"Parameter","value":"HeaderAdjustmentType__std","input":false,"output":true}
            ]
          }
        },
        {
          "name": "ResetToListForOverride",
          "description": "Price override replaces line discounts: reset net unit price to list price",
          "stepType": "BusinessKnowledgeModel",
          "actionType": "AssignmentElement",
          "sequenceNumber": 3,
          "parentStep": "HeaderOverrideGroup",
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "customElement": {
            "parameters": [
              {"name":"section-0-input1","type":"Parameter","value":"ListPrice","input":true,"output":false},
              {"name":"sectionCount","type":"Literal","value":"1","input":true,"output":false},
              {"name":"sectionJsonString1","type":"Literal","value":"{\"whereConditions\":[]}","input":true,"output":false},
              {"name":"sectionJsonString2","type":"Literal","value":"{\"whereConditions\":[{\"field\":{\"dataType\":\"Currency\",\"name\":\"section-0-input1\",\"value\":\"ListPrice\",\"allowCompatibleDataTypes\":true},\"value\":{\"dataType\":\"Currency\",\"name\":\"section-0-output\",\"value\":\"NetUnitPrice\",\"allowCompatibleDataTypes\":true}}]}","input":true,"output":false},
              {"name":"section-0-output","type":"Parameter","value":"NetUnitPrice","input":false,"output":true}
            ]
          }
        },
        {
          "name": "DiscountDistributionService",
          "description": "Discount Distribution Service",
          "stepType": "BusinessKnowledgeModel",
          "actionType": "DiscountDistributionService",
          "sequenceNumber": 10,
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "customElement": {
            "parameters": [
              {"name":"DiscountType","type":"Parameter","value":"HeaderAdjustmentType__std","input":true,"output":false},
              {"name":"DiscountValue","type":"Parameter","value":"HeaderAdjustmentValue__std","input":true,"output":false},
              {"name":"SpreadLogic","type":"Parameter","value":"AdjustmentDistributionLogic__std","input":true,"output":false},
              {"name":"InputSpreadType","type":"Parameter","value":"DDS_NetUnitPrice","input":true,"output":false},
              {"name":"ListPrice","type":"Parameter","value":"ListPrice","input":true,"output":false},
              {"name":"Quantity","type":"Parameter","value":"LineItemQuantity","input":true,"output":false},
              {"name":"LineItemId","type":"Parameter","value":"LineItem","input":true,"output":false},
              {"name":"InputUnitPrice","type":"Parameter","value":"NetUnitPrice","input":true,"output":false},
              {"name":"HeaderSubtotal","type":"Parameter","value":"Subtotal","input":true,"output":false},
              {"name":"LineFloorPrice","type":"Parameter","value":"MinimumNetUnitPrice","input":true,"output":false},
              {"name":"FloorPricingEnabled","type":"Literal","value":"false","input":true,"output":false},
              {"name":"RemainderAllowed","type":"Literal","value":"false","input":true,"output":false},
              {"name":"SpreadValue","type":"Parameter","value":"HeaderDiscountValue","input":false,"output":true},
              {"name":"SpreadType","type":"Parameter","value":"HeaderDistributionType","input":false,"output":true},
              {"name":"LineItemDiscountType","type":"Parameter","value":"HeaderDiscountType","input":false,"output":true}
            ]
          }
        },
        {
          "name": "PremiumFloorGroup",
          "description": "Premium Floor Group",
          "stepType": "ListGroup",
          "sequenceNumber": 11,
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"hasNestedExplainability":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[]
        },
        {
          "name": "PremiumFloorFilter",
          "stepType": "AdvancedListFilter",
          "sequenceNumber": 1,
          "parentStep": "PremiumFloorGroup",
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"hasNestedExplainability":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "advancedCondition": {
            "conditionLogic":"1",
            "criteria": [
              { "sequenceNumber": 1, "sourceFieldName": "ItemProductCode", "valueType": "Literal", "value": "'<PRICE_FLOOR.productCode>'", "operator": "Equals" }
            ]
          }
        },
        {
          "name": "PremiumFloor",
          "description": "Premium Floor",
          "stepType": "BusinessKnowledgeModel",
          "actionType": "FormulaBasedPricing",
          "sequenceNumber": 2,
          "parentStep": "PremiumFloorGroup",
          "resultIncluded":false,"shouldExposeConditionDetails":false,"shouldExposeExecPathMsgOnly":true,"shouldShowExplExternally":false,"hasNestedExplainability":false,"passedMessageTokenMappings":[],"failedMessageTokenMappings":[],"noResultMessageTokenMappings":[],
          "customElement": {
            "parameters": [
              {"name":"formula-section-0-input","type":"Formula","value":"MAX ( NetUnitPrice , <PRICE_FLOOR.value> )","input":true,"output":false},
              {"name":"formula-section-1-input","type":"Formula","value":"MAX ( NetUnitPrice , <PRICE_FLOOR.value> ) * LineItemQuantity","input":true,"output":false},
              {"name":"formulaSectionCount","type":"Literal","value":"2","input":true,"output":false},
              {"name":"HideWaterfall","type":"Literal","value":"false","input":true,"output":false},
              {"name":"sectionCount","type":"Literal","value":"0","input":true,"output":false},
              {"name":"selectedFunction","type":"Literal","value":"Get","input":true,"output":false},
              {"name":"IsRealTime","type":"Literal","value":"false","input":true,"output":false},
              {"name":"formula-section-0-output","type":"Parameter","value":"NetUnitPrice","input":false,"output":true},
              {"name":"formula-section-1-output","type":"Parameter","value":"ItemNetTotalPrice","input":false,"output":true}
            ]
          }
        }
      ],
      "variables": [
              {"name":"AdjustmentTypePercentage","description":"AdjustmentTypePercentage","type":"Constant","dataType":"Text","value":"Percentage","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"<PFX>DisplayTierScheduleId","description":"<PFX>DisplayTierScheduleId","type":"Constant","dataType":"Text","value":"<ID:sched2-id>","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"<PFX>EssentialsVolumeScheduleId","description":"<PFX>EssentialsVolumeScheduleId","type":"Constant","dataType":"Text","value":"<ID:sched1-id>","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"Constant_LowerBound_Tiered_Adjustment_Tier_Decision_Table_TD","description":"Constant_LowerBound_Tiered_Adjustment_Tier_Decision_Table_TD","type":"Constant","dataType":"Text","value":"LowerBound","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"Constant_TierType_Price_Adjustment_Tier_Decision_Table_VD","description":"Constant_TierType_Price_Adjustment_Tier_Decision_Table_VD","type":"Constant","dataType":"Text","value":"TierType","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"Constant_TierType_Tiered_Adjustment_Tier_Decision_Table_TD","description":"Constant_TierType_Tiered_Adjustment_Tier_Decision_Table_TD","type":"Constant","dataType":"Text","value":"TierType","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"Constant_TierValue_Price_Adjustment_Tier_Decision_Table_VD","description":"Constant_TierValue_Price_Adjustment_Tier_Decision_Table_VD","type":"Constant","dataType":"Text","value":"TierValue","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"Constant_TierValue_Tiered_Adjustment_Tier_Decision_Table_TD","description":"Constant_TierValue_Tiered_Adjustment_Tier_Decision_Table_TD","type":"Constant","dataType":"Text","value":"TierValue","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"Constant_UnitPrice_Price_Book_Entry_Decision_Table_v2_LP","description":"Constant_UnitPrice_Price_Book_Entry_Decision_Table_v2_LP","type":"Constant","dataType":"Text","value":"UnitPrice","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"Constant_UpperBound_Tiered_Adjustment_Tier_Decision_Table_TD","description":"Constant_UpperBound_Tiered_Adjustment_Tier_Decision_Table_TD","type":"Constant","dataType":"Text","value":"UpperBound","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"AdjustmentTypeAmount","description":"AdjustmentTypeAmount","type":"Constant","dataType":"Text","value":"Amount","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"DDS_NetUnitPrice","description":"DDS_NetUnitPrice","type":"Constant","dataType":"Text","value":"NetUnitPrice","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"HeaderPercentage","description":"HeaderPercentage","type":"Constant","dataType":"Text","value":"Percentage","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"HeaderAmount","description":"HeaderAmount","type":"Constant","dataType":"Text","value":"Amount","input":false,"output":false,"collection":false,"decimalPlaces":2},
              {"name":"HeaderPriceOverride","description":"HeaderPriceOverride","type":"Constant","dataType":"Text","value":"Override","input":false,"output":false,"collection":false,"decimalPlaces":2}
      ]
    }
  ]
}
```
- **Placeholders:**
  - `<ID:context-definition-id>`: the Act 6 `<CONTEXT_DEF>` Id (6.8 read-back).
  - `<ID:price-book-entry-decision-table-id>`, `<ID:volume-discount-decision-table-id>`, `<ID:tiered-adjustment-decision-table-id>`: the three Ids recorded in 7.12.
  - `<ID:sched1-id>` / `<ID:sched2-id>`: the `sched1` (Range) and `sched2` (Slab) schedule Ids from 7.10.
  - `<PROC_START_ISO>`: current UTC at the call, ISO 8601 (`YYYY-MM-DDThh:mm:ss.000Z`), recorded in the manifest. It must be later than the context definition's `startDate` (6.6); an earlier date is rejected.
  - `<PRICE_FLOOR.value>` / `<PRICE_FLOOR.productCode>`: from `<PRICE_FLOOR>`.
- **`PRICE_FLOOR` = `none`:** delete the last three steps (`PremiumFloorGroup`, `PremiumFloorFilter`, `PremiumFloor`). The result has 17 steps; the 15 variables stay (the floor is an inline literal). The floor runs after the header spread, so it also caps header discounts on the floor product: include the floor product in one header case at 7.14 and expect `MAX(result, floor)`; any other result is a 7.13 defect (do not activate). With more than one floor product, add one `ItemProductCode Equals` criterion per product to `PremiumFloorFilter`, join them with `OR`, and include each in the 7.14 floor case `(unverified — fallback: use one floor product and record the others as not applied)`.
- **`MANUAL_DISCOUNT_SCOPE`:** the graph applies line discounts on every line. For a listed subset, wrap each of the two line-discount steps in a `ListGroup` whose `AdvancedListFilter` has one `ItemProductCode Equals` criterion per listed product joined with `OR`; at 7.14 add one manual-discount case on a listed product (expect the discount) and one on an unlisted product (expect none). Keep both line-discount steps even when only one discount type is allowed; a step with empty input changes nothing `(unverified for a subset — fallback: if the wrapped graph is rejected or a scope case fails, stop BLOCKED_PRICING_PROCEDURE with the response)`.
- **How the graph works:**
  - Every pricing step reads and overwrites `NetUnitPrice`. The `ListPrice` step's output parameter is *named* `ListPrice` but writes to `NetUnitPrice`; never use the shipped `ListPrice → ListPrice` mapping, or `NetUnitPrice` stays null. The line's `ListPrice` tag (used by the override reset and the Proportionate spread) comes from the quote line.
  - Inside each `ListGroup`, child steps restart `sequenceNumber` at 1 and point back with `parentStep`.
  - Both tier steps pass `CurrencyIsoCode`: both decision tables match on currency, so without it a multi-currency org finds no tier.
  - **Line discounts:** `PercentagebasedManualdiscount` applies `ItemDiscountPercentage`, `AmountbasedManualdiscount` applies `ItemDiscountAmount` (per unit, not per line); an empty value changes nothing; a line with both gets the percentage first, then the amount.
  - **Header adjustments:** the three header groups are exclusive (each filter requires its own header field and the other two empty). Each copies the header value and a constant type (`Percentage`, `Amount`, `Override`) into `HeaderAdjustmentValue__std`/`HeaderAdjustmentType__std`; `DiscountDistributionService` spreads it over the lines using `AdjustmentDistributionLogic__std`. With no header adjustment it changes nothing.
  - **Total price override:** `ResetToListForOverride` resets each line's `NetUnitPrice` to list before the spread, so the override replaces the tier and line discounts and the quote lands exactly on the target (computed from the header `Subtotal`, the list-based subtotal on a real quote). Use **Proportionate** for an override: Equal can push a low-priced line below zero. Equal is acceptable for a header amount adjustment.
  - The 15 variables are all `Constant`/`Text`: seven hold decision-table column names, two hold the schedule Ids, five hold adjustment-type values (`AdjustmentTypePercentage`/`AdjustmentTypeAmount`, `HeaderPercentage`/`HeaderAmount`/`HeaderPriceOverride`), and `DDS_NetUnitPrice` names the spread input.
- **Reference values** (a line listed at 10.00 whose quantity falls in a 5 % volume band, so the tier price is 9.50; if the customer's prices differ, recompute with the same step order):
  - Simulation, line discounts: 10 % line discount 9.50 → 8.55; 1.00 amount discount 9.50 → 8.50; both set → 7.55.
  - Simulation, header: header amount 5 with Equal over two lines → −2.50 per line; total price override 80 with Proportionate → the lines sum to exactly 80.00, also with a line percentage and amount discount.
  - Web, Draft quote: Manage Header Adjustment Percentage 10 % → list 10.00 → volume 5 % −0.50 → header 10 % −0.95 → net 8.55, and Calculation Details shows a Header Adjustment row. The same action on a Submitted quote returns "Error updating Quote" (Submitted locks edits): expected. Check the Draft case on the first web quote in Act 8.
- **Never send:** the definition `id`, `resourceInitializationType` (read-only; the GET returns `"Off"` and sending it back fails), or `versions[].id`. Steps and variables have no Ids. `rank: null` is expected at creation; 7.15 sets it.
- **Changing the graph later** (any re-run that finds an active version): never edit the active version. Add a new version with `PATCH …/expression-set/<ID:expression-set-definition-id>` and a `versions` entry with the next `versionNumber` (new version only; an entry with an existing version `id` updates that version). Simulate (7.14), then rank and activate (7.15) before deactivating the old one.
- Do **NOT** add a `CurrencyOutputRounding`/`RoundingValues` step: it activates cleanly on the server, but the iPad rejects it with "Unhandled pricing procedure steps: RoundingValuesCurrencyOutputRounding" the first time a rep saves a quantity change → FP-7.10.
- Use the `ContextTag` name of a field in every binding and in simulation input, never its attribute `Title` or object field name → FP-7.6.
- If you round-trip a step body from a GET into a PATCH, replace HTML-entity quotes (`&quot;`) with `"` first → FP-7.9.

**7.14 Simulation call**

```json
PATCH /services/data/v<API_VER>/connect/omnistudio/evaluation-services/version-definitions/<ID:version-definition-id>/simulation?shouldSaveSimulationInput=false
{
  "input": {"variables": []},
  "config": {
    "versionInfo": {
      "configurationVersionId": "<ID:pricing-procedure-version-id>",
      "effectiveDate": "<PROC_START_ISO>"
    }
  },
  "contextInput": {
    "name": "<CONTEXT_DEF>",
    "value": {
      "SalesTransaction": [{
        "PriceBooks": "<ID:pricebook-id>",
        "CurrencyIsoCode": "<CORP_CCY>",
        "AppliedDiscount__std": null,
        "AppliedDiscountAmount__std": null,
        "TotalPriceOverride__std": null,
        "AdjustmentDistributionLogic__std": null,
        "SalesTransactionItem": [
          {"LineItem": "<LINE_KEY_1>", "Product": "<ID:product-id>", "ProductSellingModel": "<ID:psm-id>", "LineItemQuantity": <TEST_QTY>, "ItemProductCode": "<PRODUCT_n.code>", "ItemDiscountPercentage": null, "ItemDiscountAmount": null}
        ]
      }]
    },
    "contextMappingId": "<ID:salestransaction-mapping-id>"
  }
}
```
- **Two Ids, not one:** `configurationVersionId` = the 7.13 version Id (`9QM…`). `<ID:version-definition-id>` in the URL = the same Id with its first three characters replaced by `0k1`. Confirm with `GET /services/data/v<API_VER>/connect/omnistudio/evaluation-services/version-definitions/<ID:version-definition-id>`: it must return the 7.13 `versionNumber`, `enabled` false and the 7.13 top-level step names (under `step.details`, not `steps`); if not, stop `BLOCKED_SIMULATION_ID` and report the GET response. 7.15 activates through the same URL Id.
- `contextMappingId` = the Id of the `SalesTransaction` mapping of `<CONTEXT_DEF>` (6.7 GET), passed explicitly; the default mapping stays `QuoteEntitiesMapping`.
- One `SalesTransactionItem` per test line. `<LINE_KEY_n>` is any unique 18-character key that starts with `0QL` (the `QuoteLineItem` prefix) and ends with `GAA`, zeros and the 3-digit line number in between; it need not exist. Set each line's discount fields per its case and `null` when unused. Header fields (`AppliedDiscount__std` = header %, `AppliedDiscountAmount__std` = header amount, `TotalPriceOverride__std` = target total, `AdjustmentDistributionLogic__std` = `Proportionate` or `Equal`) sit on the `SalesTransaction` entry; leave them `null` except in header cases. For an override case also send the header `Subtotal` (sum of list price × quantity) and each line's `ListPrice`: a real quote carries both, the simulation does not fill them.
- `input.variables` stays empty: every input comes through `contextInput`. The body is unwrapped (`input`/`config`/`contextInput` top-level, no `simulationInput` wrapper, else `JSON_PARSER_ERROR`); `shouldSaveSimulationInput` is a query-string parameter, never a body field.
- **Response:** final prices are at `simulationResults[0].contextValue.SalesTransaction[0].SalesTransactionItem[].NetUnitPrice` (and `.ItemNetTotalPrice`), matched to lines by `LineItem`; the top-level `output` carries no prices. The per-step trace is `additionalOutputData.pricingWaterfall[]` (one entry per line); each line's `price_water_fall` string has `&quot;` in place of quotes, so HTML-unescape it before parsing. Lines without a discount still show zero-value discount elements: judge by `NetUnitPrice`, not trace shape.
- **Test cases (`<TEST_QTY>`).** For each `<PRICING_TIERS>` entry, simulate its `productCode` once per band at the band's lower bound, plus one product with no tier. Add one manual-discount case on a product inside `<MANUAL_DISCOUNT_SCOPE>`: 10 (%) if percentage is allowed, otherwise 1 unit of `<CORP_CCY>` per unit. When both types are allowed, add one amount-only case and one line with both set (expected: percentage, then amount). Then header cases, each its own call: header 10 % Proportionate; header amount Equal; and a total price override Proportionate with a target below the list subtotal, once with no line discounts and once with a line percentage and a line amount. When `<PRICE_FLOOR>` is set, add one floor-product line priced below the floor and one non-floor line in the same call. Send every other case as one line of a single simulation call. Record every product, quantity, discount and result in the manifest; Acts 13 and 15 reuse them.
- **Expected `NetUnitPrice`** (step order: list price → tier → line percentage → line amount → header adjustment → floor). Range: list price × (1 − band %), the band being the one the whole quantity falls in. Slab: each band's units at list price × (1 − that band's %), summed and divided by the quantity. Line percentage: × (1 − %). Line amount: − amount per unit. Header %: every line × (1 − %). Header amount Equal: split evenly across the lines, then per unit. Override Proportionate: the sum of `ItemNetTotalPrice` equals the target exactly, whatever the line discounts, each line's share in proportion to its list price. Floor (if set): `MAX(result, <FLOOR_VALUE>)`. A mismatch is a 7.13 defect: do not activate.
- There is no true zero-persistence dry run: `shouldSaveSimulationInput=false` suppresses the obvious save, but telemetry or post-hook side effects are not guaranteed absent. Read it as "no intentional persistence".

**7.16 Permission set and Sales Transaction Type**

Body of `PermissionSet` `<PFX>STT_Procedure_Link` (`<PFX_LABEL>` as in the label rule of the Runtime input schema):
```xml
<?xml version="1.0" encoding="UTF-8"?>
<PermissionSet xmlns="http://soap.sforce.com/2006/04/metadata">
    <label><PFX_LABEL> STT Procedure Link</label>
    <hasActivationRequired>false</hasActivationRequired>
    <fieldPermissions><editable>true</editable><field>SalesTransactionType.Description</field><readable>true</readable></fieldPermissions>
    <fieldPermissions><editable>true</editable><field>SalesTransactionType.PricingProcedureId</field><readable>true</readable></fieldPermissions>
    <objectPermissions><allowCreate>false</allowCreate><allowDelete>false</allowDelete><allowEdit>true</allowEdit><allowRead>true</allowRead><modifyAllRecords>false</modifyAllRecords><object>SalesTransactionType</object><viewAllRecords>false</viewAllRecords></objectPermissions>
</PermissionSet>
```
This is the `xmlRep` of `POST /headless/metadata` `PermissionSet` / `<PFX>STT_Procedure_Link` ([Speed rule 2](how-the-agent-runs-this-thread.md)). Step (1) must be done first: without `RevLifecycleManagementCalculatePricesApi` on `<ADMIN_USER>` the call is rejected (`no CustomField named SalesTransactionType.Description`). Assign with `POST sobjects/PermissionSetAssignment` `{"AssigneeId":"<ADMIN_USER id>","PermissionSetId":"<ID:STT_Procedure_Link>"}`. Read / Edit only; no Create, Delete, View All or Modify All.
```json
{"Name":"<STT_NAME>","CurrencyIsoCode":"<CORP_CCY>","PricingProcedureId":"<ID:expression-set-definition-id>"}
```
- `CurrencyIsoCode` only on multi-currency orgs; there is no `IsActive` field: never send it. `PricingProcedureId` is the `ExpressionSetDefinition` Id (`9QA`, 7.13) of `<PRICING_PROCEDURE>`.
- The platform auto-creates the matching Permission Set License assignment when `RevLifecycleManagementCalculatePricesApi` is assigned; an explicit `PermissionSetLicenseAssign` POST for the same user and license causes a duplicate-value conflict (FP-7.11).
- With two Sales Transaction Types on one procedure, the one a Quote uses is not predictable. Keep exactly one STT per active procedure.

**7.17 Revenue Settings default procedure**
- One selection only; it saves on selection, so there is no Save step. Clearing the selector **deletes** the org value: never save Revenue Settings without the procedure selected.
- The selector validates that the procedure uses the context definition from 6.6–6.8. If `<PRICING_PROCEDURE>` is not offered, check that 7.15 activated it and that 6.8 is active.

### End State

| Area | End state | Where to see it | Verified by |
| :---- | :---- | :---- | :---- |
| Catalog | `<CATALOG>` with `<CATEGORY_n>` categories, `<PRODUCT_n>` products, selling models/options, category membership all present | `ProductCatalog`/`ProductCategory`/`Product2` list views | 7.1-7.5 postconditions |
| Price books | Standard PBE active per product; `<PRICEBOOK_n>` price books with entries per `<ACTIVE_CCYS>` | `Pricebook2`/`PricebookEntry` records | 7.6 postcondition; field-rep-user query (or admin-side check) for visibility |
| Territory & sharing | PTA/PTDA present for `<TERRITORY>`; catalog and PTA shared with `<FIELD_REP_USER>` | `ProductTerritoryAvailability`; Share list views | 7.7, 7.8 |
| Pricing schedules | Both schedules active with full tier sets, **every schedule and tier dated**, decision tables refreshed after the dates. Act 10 must regenerate the mobile metadata and the device must sync before Act 13 prices on the iPad | `PriceAdjustmentSchedule`/`Tier` records | 7.10-7.12a |
| Pricing procedure | Exactly one `<PRICING_PROCEDURE>` version active, rank 1, no rounding step, recipe active and pointing at it | `ExpressionSetVersion` GET; `PricingRecipe` | 7.13-7.15; 7.14 simulation |
| Routing | `<STT_NAME>` linked to the active procedure through `<PFX>STT_Procedure_Link` (assigned to `<ADMIN_USER>` only); org-default selector set; Field Rep has STT Read + View All | `SalesTransactionType`; Revenue Settings; Permission Sets | 7.16, 7.16a, 7.17, 7.17a |
| Header adjustments | Header Adjustments on (`enableRevenueAdjustment` = `true`) | Setup → Revenue Settings: Header Adjustments on (7.17b screenshot) | 7.17b |
| Product Configurator (only if 7.17c ran) | `enableProductConfigurator` = `true` | `DeployRequest` `Succeeded` and the admin's re-retrieve; the redone 7.18 Save As succeeded | 7.17c |
| Browse Catalog | Flow copied in the UI, with an active version (Tooling-activated on multi-currency orgs); Product Discovery points at it (no catalog binding; the rep selects `<CATALOG>` on Select Catalog). On-screen check is 8.33 | `FlowDefinition` read-back + the admin's Product Discovery hand-off report | 7.18 |
| Acceptance | Final refresh + simulation returns the expected priced result | Simulation response | 7.20 |
| **Open cross-Act dependency** | Mobile pricing files will NOT populate from Act 10's generation step until Act 8 ALSO sets the profile-scoped `OrderProductViewsSettings.PricingProcedure` record | Act 8 / Act 10 | Flagged here, resolved there |

### Checkpoint 7

Report: status `PASSED`, or `PASSED_WITH_NOTES` only with a `KNOWN_LIMITATION` tag (`PRODUCT_n.UoM` not applied). An unlinked STT is never a note: it stops at 7.16 or 7.17a. Admin-side checks used under `RUN_REP_CLI_CHECK = no` and multi-currency price book counts are listed in the report without changing the status; the cross-Act dependency on Act 8's profile-scoped selector is flagged. Known outcome: PSM is one shared OneTime model. Changed: 1 catalog, `<CATEGORY_n>` categories, `<PRODUCT_n>` products + selling models/options, `<PRICEBOOK_n>` price books + entries, territory availability + shares, 2 pricing schedules + dated tiers, 1 pricing-procedure version (20 steps/15 variables; 17/15 with no price floor) + activation, 1 permission set (`<PFX>STT_Procedure_Link`) + 1 Sales Transaction Type, 1 Revenue Settings selector, 1 Product Configurator setting (only if 7.17c ran), 1 Browse Catalog flow copy (UI) with an active version (Tooling-activated on multi-currency orgs), 1 Header Adjustments setting (7.17b, Setup UI). Reused: Act 6's context definition and recipe shell (now linked). Where to see it: `ProductCatalog`/`Pricebook2`/`ExpressionSetVersion`/`SalesTransactionType` list views; Browse Catalog UI. Open items: the Product Discovery hand-off (7.18), if the admin has not reported it yet; Act 8's profile-scoped pricing selector; Act 8's Quote Settings → TPT binding. Actual duration: record at run time.

**Act 7 is complete. Ready to continue to Act 8: Quote web configuration?**
