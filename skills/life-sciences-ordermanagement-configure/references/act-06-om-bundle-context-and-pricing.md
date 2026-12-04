<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Act 6 — OM bundle, context & pricing

**Purpose.** Turn on the Order Management feature bundle (Core CPQ, which is built into the platform and is not the Salesforce CPQ managed package; Context Service, Transaction Processor, Draft Order Capture, Standard Price Book activation), extend the shipped Sales Transaction context so Quotes have their own mapping, and build the pricing recipe shell, the one piece of pricing foundation with no catalog dependency. The pricing procedure is built in Act 7.
**Estimated duration:** ~30 agent minutes + 0–5 human minutes (only if C7 was answered `ask`; the 3 clicks run through Playwright). **Depends on:** Act 2 (package install, admin access), Act 3 (post-install settings).

### Story

Quotes then need their own context. The shipped `SalesTransactionContext__stdctx` is extended into `<CONTEXT_DEF>` (default `SalesTransactionContextAuto`), which inherits 14 mappings; `QuoteEntitiesMapping` is the one Quotes use. Extension resets every inherited mapping's default flag to false, and one must be default before activation. Set `QuoteEntitiesMapping` as default at creation (6.7), before any pricing procedure is attached: once an Expression Set is attached the platform blocks mapping edits, and recovery (detach, deactivate, edit, reactivate, reattach) is a five-write, non-atomic sequence kept only in FP-6.3.

### User Thread

| User Thread | Needed (features, settings, services) | Known Gaps |
| :---- | :---- | :---- |
| 🧑‍💼 Admin: "Turn on Order Management." 🤖 Agent: a one-time, irreversible switch (Core CPQ, Quotes, Context Service, Pricing, Transaction Processor, Draft Order Capture, Standard Price Book, Quote page); confirms, clicks Get Started and Turn On, then asks once more before the final click *(P4)*. | `lsc-order-management` feature card; fresh accessibility-tree read before the final click | No supported disable path for most of the 11 settings. Nothing proves "nothing happened yet" except absent Setup Audit Trail rows. |
| 🤖 Agent: Turn On finished (11 settings, Standard Price Book active, Quote page created by Turn On); creates the Quote context with Quotes as the default mapping from the start *(P3)*. | Postcondition queries (6.5); Context Service Business REST API (`/connect/context-definitions`) | 7 enabled items have no read-back API (accepted). The UI custom-logic endpoint returns a generic 404 that means "wrong caller". |

### Build steps

| # | Step | API / metadata name | Mechanism | Postcondition (query/check) | Idempotency (detect → reuse, else create) | Playbook |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 6.1 | Open the Order Management feature card | `lsc-order-management` (Salesforce Go feature) | 🖱️ UI (Playwright; 👤 HUMAN only if `PLAYWRIGHT_AVAILABLE = no`): Setup has no Quick Find entry. Setup Home → the "Achieve Popular Business Goals" card **Customer Engagement- Order Management** → **Set Up** (path `/lightning/setup/page/feature/lsc-order-management/home`). On the feature page click **Get Started** (the page can show Get Started again on reload while the plan is In Progress; read the inner task state from the plan view, not the button). Get Started sets the plan to "In Progress" (an 11-item list at about 9%) and mutates nothing else | Before: page shows "Get Started". After: plan "In Progress" with the 11-item list; zero new Setup Audit Trail rows | Label "Get Started" → click; On every fresh page load the card shows "Get Started" even while In Progress; clicking it again only re-opens the plan (no audit rows). Click it, then read the inner task state from the list it shows: not yet On → 6.2; On → 6.5; inner task "On" → skip to 6.5. A lock, "Purchase required" or "Contact Sales" on the card instead of Set Up / Get Started → FP-6.4 | FP-6.1, FP-6.4 |
| 6.2 | Open the Turn On confirmation | — | 🖱️ UI (same tool rules as 6.1): on the plan page click **Turn On**; opens a dialog, dispatches nothing | Dialog title reads "Turn on Customer Engagement- Order Management?" (no space before the hyphen; compare ignoring whitespace around the hyphen); zero new audit rows. The plan behind it lists 11 UI items (e.g. "Set up Transaction Pricing", "Enable Quote Capture", "Set up Standard Price Book", "Activate Quote Record Page"), not the names in 6.4; record them in the manifest, since 6.5 verifies by effect | Re-run safely; no side effect | FP-6.1 |
| 6.3 | ⏸ STOP — irreversible, org-wide, no supported disable path | — | Consent **C7** (the consent list names the 11 settings of 6.4): if pre-consented and the precondition passes (6.2 title matches ignoring hyphen whitespace, feature not yet On), record `pre-consented (C7)` and continue; Order Management already On → C7 `not applicable (already in effect)`, go to 6.5. If `PKG_STATE = installed` and 0.9a shows Quote rows or an active custom price book, always a live ⏸ STOP showing the counts by status and the price books, even when pre-consented; otherwise (title differs in wording) list the 11 settings and 👤 HUMAN confirms live, then re-read the title immediately before the click and gate the click on that exact title | Consent (or `not applicable (already in effect)`) recorded before 6.4 runs | N/A | — |
| 6.4 | Confirm Turn On (fires the Turn On composite) | 11 settings, named as the feature plan labels them (feature-plan labels, not API names: only `enableSalesforcePricing` (`IndustriesPricing`) and `enableTransactionProcessor` (`RevenueManagement`) are Metadata API settings fields; `enableQuotes` is `Quote.enableQuote` and `enablePriceWaterfall` is `IndustriesPricing.enablePricingWaterfall`; the other seven have no settings field. 6.5 verifies by effect, not by name): `enableRevenueCloud`, `enableQuotes`, `enableDocumentBuilder`, `enableAdvancedApprovals`, `enableContextService`, `enableSalesforcePricing`, `enablePriceWaterfall`, `enableTransactionProcessor`, `enableOrderCapture`, `activateStandardPricebook`, `deployQuoteRecordPage` | 🖱️ UI (same tool rules as 6.1): in the dialog click the inner **Turn On**; the only click in 6.1-6.4 that dispatches anything. Re-read the accessibility tree immediately before the click; never replay a recorded node ID | See 6.5 | Once on, re-running is a no-op; the card no longer offers "Turn On" | FP-6.1 |
| 6.5 | Verify Turn On completed | — | Postcondition queries (6.5 details) | The 11 settings pass their checks and the feature-plan inner task reads On (audit trail: about 11 setup actions plus a Lightning page for the Quote record page and one for each utility bar the org does not already have; on a new org, 13 rows: 11 actions, LifeScience Quote Record and Price Management App Utility Bar); 7 residual items accepted as unverifiable (K28; 6.5 details). `QuoteSettings` `enableQuotesWithoutOppEnabled` ends `true` (it was `false` after 3.2; if still `false`, `GET` then `PUT` `QuoteSettings`/`Quote` with `enableQuote=true` and `enableQuotesWithoutOppEnabled=true` merged into the `GET` body as in 3.2, `GET` again; still `false` → stop `BLOCKED`). Known outcomes, `PASSED_WITH_NOTES` + `KNOWN_LIMITATION`, never a stop: Quotes without Opportunity enabled (expected); no separate price-book audit row; the mobile `TransactionProcessingType` may not yet be readable by the admin (checked at 8.14) | Re-query only; no write | — |
| 6.5a | Run Act 4 step 4.9a now (grant the Quote permission set to the Field Rep), then continue | `PermissionSetAssignment` for `RevLifecycleManagementQuotePricesTaxes` → `<FIELD_REP_USER>` | 4.9a is the single definition; the set exists only after Turn On. Run it, then return to 6.6 | 4.9a passes (Quote CRUD, AUA Read/Create, no View All/Modify All); the 4.6 checks re-run there | Detect existing assignment; reuse | FP-4.3 |
| 6.5b | Give the admin the pricing and catalog permission sets, **only if `SMOKE_AS_REP = no`** (or the admin will price quotes or demo Browse Catalogs). `SMOKE_AS_REP` is asked at 8.30a: default `yes` → record `skipped`; if the answer at 8.30a is `no`, run this before 8.30b | `PermissionSetAssignment` → `<ADMIN_USER>` | REST `POST /sobjects/PermissionSetAssignment`, assignment only (no `PermissionSetLicenseAssign`, FP-4.4). **Pricing:** `CorePricingRunTimeUser`, `ContextServiceRuntimePsl`, `RevLifecycleManagementQuotePricesTaxes` (only if the admin prices quotes; they do not fix the admin "configure the transaction processing type and pricing procedure" error, which 8.10a fixes). **Browse Catalogs:** `ProductDiscoveryUser`, `ProductCatalogManagementViewer` (without them the action is missing for the admin). A rep-only run needs none. **Rejected for a missing licence:** record which set, set `SMOKE_AS_REP = yes`, return to the yes path at 8.30a (ask C12), record `PASSED_WITH_NOTES` + `KNOWN_LIMITATION`; if the customer insists on the admin path, stop `BLOCKED_ADMIN_LICENCE` | `SELECT PermissionSet.Name FROM PermissionSetAssignment WHERE AssigneeId = '<ID:ADMIN_USER>' AND PermissionSet.Name IN ('CorePricingRunTimeUser','ContextServiceRuntimePsl','RevLifecycleManagementQuotePricesTaxes','ProductDiscoveryUser','ProductCatalogManagementViewer')` returns those requested | Query by (AssigneeId, PermissionSetId) → `reused`; else create. `skipped` when `SMOKE_AS_REP = yes` | FP-4.4 |
| 6.6 | Create the extended context definition (inactive) | `ContextDefinition` via `POST /services/data/v<API_VER>/connect/context-definitions` | REST (Context Service Business API) | New definition exists, inactive, `baseReference=SalesTransactionContext__stdctx`, 14 inherited mappings, all `isDefault=false` | Detect by `developerName=<CONTEXT_DEF>`; found and `baseReference`/`contextTtl`/`startDate` match → reuse (the definition-level `startDate` reads `null`: read it from `contextDefinitionVersionList[0].startDate`); else create | FP-6.2 |
| 6.7 | Set `QuoteEntitiesMapping` as the sole default mapping | `ContextMapping` via `PATCH /services/data/v<API_VER>/connect/context-definitions/{id}/context-mappings` | REST, one call carrying only the mapping to flip | GET shows exactly one default mapping, `QuoteEntitiesMapping` | GET first; already `QuoteEntitiesMapping` → skip | FP-6.3 |
| 6.8 | Activate the context definition | — | `PATCH /services/data/v<API_VER>/connect/context-definitions/{id}` `{"isActive": true}` | GET: `contextDefinitionVersionList[].isActive=true` (definition-level `isActive` reads `null`); exactly one `<CONTEXT_DEF>` row org-wide | Check `isActive` first; already true → skip | — |
| 6.9 | Create the pricing recipe shell (inactive) + List Price, Volume Discount and Tier Discount table mappings | `PricingRecipe` (`<PFX>LSCDefaultRecipe`) + 3 × `PricingRecipeTableMapping` | Two calls (step detail): `POST …/sobjects/PricingRecipe` for the shell, then one sObject Collections `POST …/composite/sobjects` (`allOrNone=true`) with the three mappings carrying the recipe Id | Recipe exists, `IsActive=false`, `PricingUsageSubType=LifeSciencesCommercial`, `DefaultPricingProcedureId=null`; exactly three mappings: `ListPrice` → the active Price Book Entry decision table, `VolumeDiscount` → `Price_Adjustment_Tier_Decision_Table`, `VolumeTierDiscount` → `Tiered_Adjustment_Tier_Decision_Table`. If a discount decision table does not exist yet, build the recipe with the mappings possible, record `PASSED_WITH_NOTES`, and add the rest at 7.12a (Act 7 cannot create the procedure without all three) | Detect by `DeveloperName=<PFX>LSCDefaultRecipe`: found → reuse and add any missing mapping; not found → create. A recipe with another `DeveloperName` and `PricingUsageSubType=LifeSciencesCommercial` belongs to the customer: never add mappings to it, never reuse it; if it is active, ⏸ STOP in the P5 format naming it before 7.15 activates this recipe (FP-6.9). The platform's `NGPDefaultRecipe` (other subtype) is left untouched | FP-7.1 (forward reference) |

#### Step details

**6.5 Turn On verification.** Check each item individually; there is no rollup status beyond the feature-plan page.
- Feature-plan inner task "Turn on Customer Engagement- Order Management" = On, 100% (the outer page may still read "In Progress"; later non-bundled steps remain).
- `Pricebook2` (Standard): `IsActive=true`, `LastModifiedDate` later than its pre-Turn-On value.
- A `FlexiPage` for the Quote record page exists (Turn On created it). Query `SELECT DeveloperName FROM FlexiPage WHERE DeveloperName LIKE 'LifeScience_Quote%'` (Tooling API) and expect at least one row.
- Setup Audit Trail: new rows in the dispatch window (about 11 org setup actions plus 4 Lightning pages: the Quote record page and three utility bars). No separate row for price-book activation is expected; the `Pricebook2` check covers it. → `KNOWN_LIMITATION`.
- Side effects beyond the 11 settings are **asynchronous**. Poll every 30 s for up to 5 minutes (the Document Template usually appears after about 2 minutes) and verify: a draft Document Template for order forms; a default Proration Policy; `ContextDefinition` and `TransactionProcessingType` entity schemas now resolvable. On timeout: `PASSED_WITH_NOTES` + `KNOWN_LIMITATION` naming the missing items; re-check once at 8.14.
- The shipped mobile `TransactionProcessingType` (`lsc4ce_pricing_mobile_tpt`) appears within about 2 minutes, but an admin query can still return 0 rows until the Act 7 pricing permission sets (7.16). Do not block on it; 8.14 reads it back before binding it.
- **Quotes without Opportunity** is switched on by Turn On; that is expected (iPad quotes have no Opportunity). Read it back with `GET …/headless/metadata?type=QuoteSettings&fullName=Quote`: `enableQuotesWithoutOppEnabled` must be `true` (rule in the 6.5 row). Record the final value in the manifest; Act 8 re-confirms it.
- `SalesTransactionType` is not visible to the admin after Turn On; it becomes queryable only after 7.16 assigns `RevLifecycleManagementCalculatePricesApi` (CoreCPQUser). Do not check it here; the Field Rep's grant is 7.16a.
- Accept as unverifiable (no supported read-back API in this release; do not block): direct Transaction Processor preference, direct Draft Order Capture preference, Core CPQ App Usage Type inventory, document-content provisioning queue state, Context Definition packaging queue state, pricing packaging/entitlement refresh internals, Draft Order upgrade-executor internals.

**6.6 Create context definition** (lookup: `<ID:CONTEXT_DEF>` = the `contextDefinitionId` returned by this POST or by the detect GET)
```json
POST /services/data/v<API_VER>/connect/context-definitions
{
  "name": "<CONTEXT_DEF>",
  "developerName": "<CONTEXT_DEF>",
  "startDate": "<START_DATE_ISO>",
  "isActive": false,
  "contextTtl": 10,
  "baseReference": "SalesTransactionContext__stdctx"
}
```
- The GET carries `isActive` as `null` at definition level; read the active state from `contextDefinitionVersionList[].isActive` (here and 6.8).
- `baseReference` auto-clones the full graph (nodes, attributes, mappings); do not build it by hand.
- `contextTtl` is in minutes; keep it at 10. Set `<START_DATE_ISO>` to the current UTC time at the call (`YYYY-MM-DDThh:mm:ss.000Z`) and record it in the manifest so the definition is immediately eligible.

**6.7 Set QuoteEntitiesMapping as sole default**
```json
PATCH /services/data/v<API_VER>/connect/context-definitions/{contextDefinitionId}/context-mappings
{
  "contextMappings": [
    {"contextMappingId": "<ID:QuoteEntitiesMapping-mapping-id>", "isDefault": true}
  ]
}
```
- Resolve `<ID:QuoteEntitiesMapping-mapping-id>` from `GET /connect/context-definitions/{id}` at `contextDefinitionVersionList[0].contextMappings[]` by `name=QuoteEntitiesMapping`; never guess it (`GET .../context-mappings` returns 405).
- The single-row PATCH works only because no Expression Set is attached yet. → FP-6.3 (the `DUPLICATE_VALUE` failure, and the detach/reattach recovery if a procedure is ever attached first). It is recovery, never a planned step.

**6.9 Pricing recipe shell + three table mappings**

Call 1 — the shell:
```json
POST /services/data/v<API_VER>/sobjects/PricingRecipe
{
  "DeveloperName": "<PFX>LSCDefaultRecipe",
  "MasterLabel": "<PFX>LSC Default Recipe",
  "Language": "en_US",
  "IsActive": false,
  "PricingUsageSubType": "LifeSciencesCommercial",
  "DefaultPricingProcedureId": null
}
```
Call 2 — the mappings, with `<ID:recipe>` from call 1 (drop any mapping that already exists, and any whose decision table does not exist yet):
```json
POST /services/data/v<API_VER>/composite/sobjects
{
  "allOrNone": true,
  "records": [
    {"attributes": {"type": "PricingRecipeTableMapping"}, "PricingRecipeId": "<ID:recipe>", "PricingComponentType": "ListPrice",
     "LookupTableId": "<ID:price-book-entry-decision-table-id>", "FileBasedDecisionTableName": null},
    {"attributes": {"type": "PricingRecipeTableMapping"}, "PricingRecipeId": "<ID:recipe>", "PricingComponentType": "VolumeDiscount",
     "LookupTableId": "<ID:volume-discount-decision-table-id>", "FileBasedDecisionTableName": null},
    {"attributes": {"type": "PricingRecipeTableMapping"}, "PricingRecipeId": "<ID:recipe>", "PricingComponentType": "VolumeTierDiscount",
     "LookupTableId": "<ID:tiered-adjustment-decision-table-id>", "FileBasedDecisionTableName": null}
  ]
}
```
- The two calls are not one transaction. A failure in call 2 leaves an inactive shell with no mappings: re-run 6.9, which finds the shell by `DeveloperName` and sends only call 2.
- **Read back with two queries** (the recipe has no exposed child relationship, so a subquery is rejected): (1) `SELECT Id, IsActive, PricingUsageSubType, DefaultPricingProcedureId FROM PricingRecipe WHERE DeveloperName='<PFX>LSCDefaultRecipe'`; (2) `SELECT PricingComponentType, LookupTableId FROM PricingRecipeTableMapping WHERE PricingRecipeId='<ID:recipe>'`.
- Decision-table IDs: `SELECT Id, DeveloperName FROM DecisionTable WHERE DeveloperName IN ('Price_Book_Entry_Decision_Table_v2','Price_Adjustment_Tier_Decision_Table','Tiered_Adjustment_Tier_Decision_Table')`. These three are platform-shipped and org-wide. The first name may differ by release: if it returns no row, list `SELECT Id, DeveloperName FROM DecisionTable WHERE DeveloperName LIKE 'Price_Book_Entry%'` and use the single active one. The second and third are the two discount tables; 7.12 refreshes all three. `VolumeDiscount` and `VolumeTierDiscount` match the `actionType` of the two discount steps in the 7.13 body.
- Without all three mappings the 7.13 POST fails with `INVALID_INPUT` "Ensure that the lookup table in the VolumeDiscount step is valid". → FP-7.1.
- Do NOT use `POST /connect/core-pricing/recipe/mapping` here: it auto-activates the recipe when it persists a nonempty mapping, removing the "inactive until Act 7" checkpoint.
- Leave `DefaultPricingProcedureId=null`; Act 7 PATCHes it once the procedure exists.

### End State

| Area | End state | Where to see it | Verified by |
| :---- | :---- | :---- | :---- |
| Order Management bundle | Core CPQ, Quotes, Context Service, Salesforce Pricing, Transaction Processor, Draft Order Capture enabled; Standard Price Book active; Quote record FlexiPage created by Turn On; `enableQuotesWithoutOppEnabled=true` | Setup → Order Management feature card; `Pricebook2` record | 6.5 |
| Sales Transaction context | `<CONTEXT_DEF>` active, extends `SalesTransactionContext__stdctx`, `QuoteEntitiesMapping` sole default | Setup → Context Definitions (Custom tab) | 6.8 GET |
| Pricing recipe | `<PFX>LSCDefaultRecipe` exists, inactive, subtype `LifeSciencesCommercial`, three tables mapped, no procedure linked | `PricingRecipe`/`PricingRecipeTableMapping` | 6.9 read-back |
| Pricing procedure | Not built yet; Act 7 | — | Story |

### Checkpoint 6

Report: status `PASSED_WITH_NOTES` (K28: 7 Turn On residuals unverifiable by design; K10 where it applies; procedure deferred; mobile `TransactionProcessingType` possibly not yet readable). Changed: Order Management bundle (11 settings plus the Quotes-without-Opportunity side effect), 1 context definition + 14 mappings + 1 default flip, 1 pricing recipe + 3 table mappings, Quote permission set granted to the Field Rep (6.5a). Reused: none. Where to see it: Setup → Order Management feature card; Setup → Context Definitions; `PricingRecipe` list view. Open items: pricing procedure version, Sales Transaction Type, Revenue Settings selector, decision-table refresh and procedure activation, all carried to Act 7. Actual duration.

**Act 6 is complete. Ready to continue to Act 7: Catalog, price books & pricing?**
