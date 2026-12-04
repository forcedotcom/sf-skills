<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Build inventory

| Artifact (API name) | Type | Created/changed in step |
| :-- | :-- | :-- |
| `runs/run-NN/` (frozen inputs, manifest, learnings log, Act summaries, artifacts) | Local folder | 0.1, 0.12 |
| `ChatterSettings.enableChatter` | Settings field (Setup UI; Tooling read-back) | 1.2 |
| `IndustriesSettings.enableLifeSciencesCustomerEngagementBase`, `IndustriesSettings.enableLSC4CEPackage`, `IndustriesSettings.enableLSC4CEDocumentManagement` | Settings field (`PUT`, merge) | 1.2 |
| `Address` State/Country Picklists conversion | Org-wide config (UI wizard) | 1.4 |
| `Account.Business_Account` | RecordType | 1.5 |
| `<PFX>Business_Account_RT_Access` | PermissionSet | 1.6 |
| `Account.IsPersonAccount` (evidence: Account describe) | Org-wide config (UI page) | 1.8 |
| `PersonAccount.PersonAccount` visibility in `<PFX>Business_Account_RT_Access` | PermissionSet (recordTypeVisibilities) | 1.8a |
| `Organization` Security Contact | Org field (UI only, Playwright; only where the field exists) | 1.9 |
| `CurrencySettings.enableMultiCurrency` | Org-wide config (Setup UI; Tooling read-back) | 1.11 |
| `CurrencyType` rows for `<ACTIVE_CCYS>`/`<CORP_CCY>` | Data | 1.12 |
| `Territory2Settings.enableTerritoryManagement2` | Settings field (Setup UI; Tooling read-back) | 1.13 |
| `OrgPreference: InventoryCountEnabled`, `OrgPreference: InventoryBatchManagement`, `OrgPreference: PrdInventoryOperationsPref`, `OrgPreference: CarePlansPreference` | Org preference | 1.14–1.17 |
| `SurveySettings.enableSurvey` | Settings field (Setup UI; Tooling read-back) | 1.18 |
| `AccountPlanSettings.enableAccountPlan` | Settings field (`PUT`, merge) | 1.18a |
| `IndustriesLSC4CEPsl` / `LifeSciencesCommercialAdmin` / `HealthCloudStarter` PSL / `HealthCloudStarter` PS | PermissionSetLicenseAssign / PermissionSetAssignment (two sObject Collections calls: licences, then permission sets) | 1.0, 2.1 |
| `lsc4ce` installed package (`<PKG_VERSION_ID>`; only when this thread installed it) | InstalledSubscriberPackage | 2.3 |
| `IndustriesSettings.enableStoreCheck` | Settings field (`PUT`, merge; UI fallback) | 3.1 |
| `QuoteSettings.enableQuote` (on after 3.2); `enableQuotesWithoutOppEnabled` (false after 3.2, true after the 6.4 Turn On, checked at 6.5) | Settings field (`PUT`, merge; UI fallback) | 3.2, 6.5 |
| `IndustriesSettings.enableGroupMembershipPref` | Settings field (`PUT`, merge; UI fallback) | 3.3 |
| `IndustriesSettings.enableLifeSciRecTypeRoutgPref` | Settings field (`PUT`, merge) | 3.5 |
| `<PFX>Mobile_Metadata_Admin` | PermissionSet | 3.6 |
| `<FIELD_REP_PROFILE>` | Profile | 4.1, 4.2 |
| `<FIELD_REP_PS>` | PermissionSet | 4.1, 4.2 |
| `<FIELD_REP_USER>` | User | 4.3 |
| `ActionPlansPsl`, `ContextServiceRuntimePsl`, `CorePricingRunTime`, `DocumentBuilderUserPsl`, `HealthCloudStarter`, `IndustriesLSC4CEPsl`, `IndustriesVisitPsl`, `ProductCatalogManagementViewerPsl`, `ProductDiscoveryUserPsl`, `RevenueLifecycleManagementUserPsl` | PermissionSetLicenseAssign (10) | 4.4 |
| `ActionPlans`, `ContextServiceRuntimePsl`, `CorePricingRunTimeUser`, `DocumentBuilderUser`, `HealthCloudStarter`, `IndustriesVisit`, `LifeSciencesCore`, `LifeSciencesFieldSalesRepresentative`, `ProductCatalogManagementViewer`, `ProductDiscoveryUser`, `RevLifecycleManagementQuotePricesTaxes`, `<FIELD_REP_PS>` | PermissionSetAssignment (11 at 4.5; the 12th, `RevLifecycleManagementQuotePricesTaxes`, at 4.9a) | 4.5, 4.9a |
| `<PFX>Temp_CLI_OAuth_Approval` | PermissionSet (temporary, only when 4.7 runs; its assignment is deleted after use and the set is left in place, unassigned) | 4.7 |
| `<TERRITORY_TYPE>`, `<TERRITORY_MODEL>`, `<TERRITORY>` | Territory2Type / Territory2Model / Territory2 | 5.1, 5.3 |
| `<STORE_n>` Account, `<STORE_n>` Place, `<STORE_n>` territory link, `<STORE_n>` PATI | Account (Business Account RT) / ContactPointAddress / ObjectTerritory2Association / ProviderAcctTerritoryInfo | 5.6 |
| Order Management feature set (Core CPQ, Quotes, Context Service, Salesforce Pricing, Transaction Processor, Draft Order Capture) | Org feature settings | 6.4 |
| Standard `Pricebook2` | sObject (activated) | 6.4 (activation), 7.6 (per-product PBE activation) |
| Quote record `FlexiPage` | FlexiPage (created by the 6.4 Turn On) | 6.4 |
| PermissionSetAssignment (`CorePricingRunTimeUser`, `ContextServiceRuntimePsl`, `RevLifecycleManagementQuotePricesTaxes`, `ProductDiscoveryUser`, `ProductCatalogManagementViewer` → `<ADMIN_USER>`; optional) | PermissionSetAssignment (data) | 6.5b |
| `<CONTEXT_DEF>` | `ContextDefinition` | 6.6, 6.7, 6.8 |
| `QuoteEntitiesMapping` default flag | `ContextMapping` | 6.7 |
| `<PFX>LSCDefaultRecipe` | `PricingRecipe` | 6.9, 7.15 (activated + linked) |
| ListPrice table mapping | `PricingRecipeTableMapping` | 6.9 |
| `<CATALOG>`, `<CATEGORY_n>`, `<PRODUCT_n>`, Selling models + options, Category membership | `ProductCatalog` / `ProductCategory` / `Product2` / `ProductSellingModel` / `ProductSellingModelOption` / `ProductCategoryProduct` | 7.1–7.5 |
| `<PRICEBOOK_n>`, Price book entries | `Pricebook2` / `PricebookEntry` | 7.6 |
| Territory availability (Quote) | `ProductTerritoryAvailability` → `ProductTerrDtlAvailability` (+shares) | 7.7, 7.8 |
| Catalog/territory shares | `ProductCatalogShare` / `ProductTerritoryAvailabilityShare` | 7.8 |
| `<PFX>EssentialsVolumeSchedule`, `<PFX>DisplayTierSchedule`, Tier rows | `PriceAdjustmentSchedule` / `PriceAdjustmentTier` | 7.10, 7.11 |
| Decision tables (Range/Slab/List Price) | `DecisionTable` (refreshed) | 7.12, 7.20 |
| `<PRICING_PROCEDURE>` | `ExpressionSetDefinition` | 7.13 |
| `<PRICING_PROCEDURE>` version (V1 on a fresh org; each later change is a new version, the previous one kept inactive) | `ExpressionSetVersion` (20 steps with the floor group, 17 without; 15 variables) | 7.13, 7.14 (simulated), 7.15 (Rank set, activated, read back, then the old version deactivated) |
| `<STT_NAME>` | `SalesTransactionType` | 7.16 |
| `<PFX>STT_Procedure_Link` (Read / Edit on the STT procedure-link fields; assigned to `<ADMIN_USER>` only) | PermissionSet | 7.16, 7.16a, 8.11a (repair) |
| Org-default pricing-procedure selector | Revenue Settings (`QocalPricingProcedure`) | 7.17 |
| Header Adjustments (`enableRevenueAdjustment` = `true`) | `RevenueManagementSettings` (Setup UI) | 7.17b |
| Product Configurator (`enableProductConfigurator` = `true`; only if 7.17c ran) | `ProductConfiguratorSettings` (admin hand-off) | 7.17c |
| `<PFX>Browse_Product_Catalog` flow + `Settings:ProductDiscovery` (`discoverProductsFlowNameOrgValue`) | Flow (UI copy; Tooling activation), `Settings` / `ProductDiscovery` (retrieve by the agent; deploy, or admin hand-off) | 7.18 |
| `Quote.Quote_Record_Type` | RecordType (`POST` in the `<CustomObject><recordTypes>` wrapper) | 8.1 |
| `Quote-Quote Layout` | Layout (`VisitId` Edit, `Status` Readonly; Quote Line Items related-list columns, Related tab only) | 8.2, 8.2a |
| `<FIELD_REP_PROFILE>` | Profile (recordTypeVisibilities, layoutAssignments; `PUT`, merge) | 8.3, 8.4 |
| `lsc4ce__lifeSciencesCommercial` | CustomApplication (`subscriberTabs`; `PUT` replaces the whole component) | 8.5 |
| `<FIELD_REP_PS>` | PermissionSet (tabSettings, fieldPermissions; `PUT` replaces the whole component) | 8.6, 8.13 |
| `LifeScience_Quote_Record` | FlexiPage (template, header = highlights + stage path, tabs Quote Line Items / Details (2 sections) / Related / Approval, Quote Summary footer, line-table `displayFields` incl. `AdditionalFreeItemQty` and `enableQuickAdd` / `enableSidepanel` true, plain-text section labels, Details `Record.Status` `uiBehavior` `readonly`; write with API version ≥ 65) | 8.7, 8.8, 8.9, 8.9a, 8.9b |
| Profile overrides for the Quote View action (Large and Small) | CustomApplication `profileActionOverrides` | 8.9b |
| `Quote.<PFX>Quote_Compact` (primary compact layout, Account for Quote in the iPad header) | CompactLayout; `CustomObject` `Quote` `compactLayoutAssignment` | 8.9c |
| Embedded in this runbook as Appendix B (it lists each file, its step and the substitution): `LSC_Quote_Lock_and_Unlock_Approval_Process`, `LSC_Quote_Notifications_for_Lock_and_Unlock`, `LSC_Quote_Set_Status_In_Review`, `Notification_when_Quote_is_locked_and_Unlocked`, `Generate_Quote_Flow`, `lsc4ce_Quote_Document.flexipage-meta.xml` | Flow (admin hand-off) / CustomNotificationType / FlexiPage | 8.21a, 8.23, 8.24 |
| `OrderProductViewsSettings_<ID:fieldRepProfile>` | LifeSciConfigRecord (Tooling composite; the waterfall statuses Draft / Submitted and retention 5 are saved in the Admin Console) | 8.10 |
| `OrderProductViewsSettings_OrgLevel` | LifeSciConfigRecord (Tooling composite; org level, no assignments) | 8.10b |
| `LifeSciConfigAssignment` (OrderProductViewsSettings → `System Administrator` profile) | Tooling API record | 8.10a |
| `<STT_NAME>` | SalesTransactionType (data) | 7.16 (confirmed in 8.11) |
| PermissionSetAssignment (CPQ-licensed PS → `<FIELD_REP_USER>`) | PermissionSetAssignment (data) | 8.12 |
| `QuoteSettings_OrgLevel` | LifeSciConfigRecord (Tooling composite) | 8.14 |
| PermissionSetAssignment (Quote-Create PS → `<FIELD_REP_USER>`) | PermissionSetAssignment (data) | 8.15 |
| `QuoteStatus` | StandardValueSet | 8.16 |
| `StagePathPermissionsHandler` (Active state) | `LifeScienceTriggerHandler` setup record (set by Tooling PATCH; Admin Console is the human fallback) | 8.17 |
| Lifecycle graph (`LifeSciStagePath`/`Value`/`Operation`/`Object`/`Action`/`OperationAction`, Draft→Submitted) | data | 8.18 |
| `LifeSciStageActionShare` | data | 8.19 |
| `ComplianceStatementDefShare` | data | 8.28 |
| Lifecycle graph (gated branch: Request for Unlock/In Review/Rejected) | data | 8.21 |
| `DigitalSignatureType` | StandardValueSet | 8.22 |
| Quote Document template FlexiPage (type `ServiceDocument`) | FlexiPage | 8.23 |
| DocGen Flow (clone of `ls_ordermgmt__GenerateLsQuoteDoc`) | Flow (admin hand-off) | 8.24 |
| PermissionSetAssignment (`DocumentBuilderUserPsl`+`DocumentBuilderUser` → admin) | PermissionSetAssignment (data) | 8.25 |
| `<FIELD_REP_PS>_Signature` | PermissionSet | 8.26 |
| PermissionSetAssignment (signature PS → `<FIELD_REP_USER>`); `FlowDefinition.activeVersionNumber` | PermissionSetAssignment (data); config | 8.27 |
| ComplianceStatementDef (`<DISCLAIMER_TEXT>`/`<DISCLAIMER_COUNTRY>`) | data | 8.28 |
| `QuoteDocumentSettings` (profile-scoped) | LifeSciConfigRecord (Admin Console UI only: Playwright, or 👤 HUMAN if `PLAYWRIGHT_AVAILABLE = no`) | 8.29 |
| Draft Quote + QuoteLineItem (smoke-test, disposable) | data | 8.30, 8.31 |
| System Administrator profile (`Admin`; `recordTypeVisibilities` `Quote.Quote_Record_Type`, default) | Profile (`PUT`, merge) | 8.30b |
| System Administrator profile (`Admin`; `recordTypeVisibilities` `Visit.In_Person`, `Visit.Remote`, `Visit.Store_Check` default; only if `ADMIN_VISIT_ACCESS = yes`) | Profile (`PUT`, merge) | 9.8b |
| `LifeSciConfigAssignment` rows: System Administrator profile on the rep's `DbSchema_*` records (only if `ADMIN_VISIT_ACCESS = yes`) | Tooling data | 10.1c |
| `IndustriesSettings.enableStoreCheck` | Settings field (`PUT`, merge) | 9.3 |
| `RecordType:Visit.Store_Check` | RecordType (`POST` in the `<CustomObject><recordTypes>` wrapper) | 9.5 |
| `Layout:Visit-Store Check Visit Record Page` (carries the `Quotes` related list for the Quoted Order tab) | Layout | 9.5, 9.9 |
| `FlexiPage:Store_Visit` | FlexiPage | 9.5, 9.9 |
| `CustomApplication:lsc4ce__lifeSciencesCommercial` | CustomApplication (`PUT` replaces the whole component) | 9.5, 9.10 |
| `Profile:<FIELD_REP_PROFILE>` | Profile (`PUT`, merge) | 9.5, 9.8 |
| `LifeSciConfigCategory:ObjectRecordTypeRoutingConfiguration` | LifeSciConfigCategory (Tooling composite) | 9.5 |
| `LifeSciConfigRecord:Store_Check_New` | LifeSciConfigRecord (Tooling composite) | 9.5 |
| `LifeSciConfigRecord:Store_Check_Edit`, `LifeSciConfigRecord:HCP_Visit_New/Edit, Remote/Remote_Edit` | LifeSciConfigRecord (Tooling composite) | 9.6, 9.7 |
| `LifeSciConfigRecord:Create_Quote_From_Visit` | LifeSciConfigRecord (Tooling composite; `isOrgLevel` false, no assignments) | 8.34, 8.34a, 9.5a |
| `PermissionSet:<FIELD_REP_PS>` (tabSettings) | PermissionSet (`PUT` replaces the whole component) | 9.10 |
| `FieldPermissions` on `<FIELD_REP_PS>`: `Quote.GrandTotal` (Read), `QuoteLineItem.AdditionalFreeItemQty` (Read, Edit) | FieldPermissions (data) | 9.24 |
| `lsc4ce_Store_Account_Record` | FlexiPage (new Account record page: highlights header, Details / Related tabs) | 9.25 |
| `lsc4ce__lifeSciencesCommercial` `profileActionOverrides` (View, Large, `Account.Business_Account`, `<FIELD_REP_PROFILE>`) | CustomApplication (`GET`, merged, `PUT` of the whole component) | 9.25 |
| `ObjectPermissions` on `<FIELD_REP_PS>` for `Image` (Read, Create, Edit) | ObjectPermissions (data) | 9.26 |
| `ObjectPermissions` on `<FIELD_REP_PS>` for `QuoteDocumentCreationEvent` (Read, Create) | ObjectPermissions (data) | 8.24a |
| `LifeSciStageObject/Path/Value/Operation/Action/OperationAction` (+3 shares), `Assortment`, `AssortmentProduct`, `StoreAssortment`, `AssessmentTaskDefinition` ×3, `AssessmentIndicatorDefinition` ×22, `AssessmentIndDefinedValue`, `AssessmentTaskIndDefinition` ×22, `RetailStoreKpi`, `ActionPlanTemplate` ×3 + version/items/values/assignment | Data (12 rows) / Data | 9.11–9.20 |
| Internal org-wide sharing Public Read Only for `AssessmentIndicatorDefinition`, `AssessmentTaskDefinition`, `ProductTerritoryAvailability` (only on approval) | CustomObject `sharingModel` | 9.20a |
| `ActionPlanTemplateShare`/`AssortmentShare`/`AssessmentTaskDefinitionShare` (optional after 9.20a)/`RetailStoreKpiShare` (10 rows after an approved 9.20a, 13 if declined) | Data | 9.21 |
| `ProductTerritoryAvailability`/`ProductTerrDtlAvailability` (+shares; the PTA share optional after 9.20a: 3 share rows approved, 6 declined) | Data | 9.22 |
| `DbSchema_Quote`, `DbSchema_QuoteLineItem`, `DbSchema_Pricebook2`, `DbSchema_PricebookEntry`, `DbSchema_PriceAdjustmentSchedule`, `DbSchema_PriceAdjustmentTier`, `DbSchema_ProductCategoryProduct`, `DbSchema_DigitalSignature`, `DbSchema_DocumentRecipient`, `DbSchema_QuoteDocument`, `DbSchema_ComplianceStatementDef`, `DbSchema_AppUsageAssignment`, `DbSchema_QuoteDocumentSettings`, `DbSchema_SalesTransactionType` (the full list is the 10.1 list: 63 components; its 2 Store Check field sets are the admin hand-off, so the agent writes 61) | `LifeSciConfigRecord` (profile-scoped; Tooling composite) | 10.1 |
| `DbSchema_Visit`, `DbSchema_StoreAssortment`, `DbSchema_Assortment`, `DbSchema_AssortmentProduct`, `DbSchema_RetailVisitKpi`, `DbSchema_AssessmentTask`, `DbSchema_AssessmentTaskDefinition`, `DbSchema_AssessmentTaskIndDefinition`, `DbSchema_AssessmentIndicatorDefinition`, `DbSchema_AssessmentIndValue`, `DbSchema_AssessmentIndDefinedValue`, `DbSchema_ActionPlan` (+ `Item`/`Template`/`TemplateAssignment`/`TemplateItem`/`TemplateItemValue`/`TemplateVersion`) | `LifeSciConfigRecord` (profile-scoped; Tooling composite) | 10.1 |
| `DbSchema_Image`, `DbSchema_ContentVersion`, `DbSchema_ContentDocument`, `DbSchema_ContentDocumentLink` (photo sync, `AttachmentsSupport=BACKGROUND`) | `LifeSciConfigRecord` (profile-scoped; Tooling composite) | 10.1a |
| `ApplicationSettings`, `ProfileBasedAppSettings`, `StoreCheckSetting` (`Custom-<FIELD_REP_PROFILE>`) | `LifeSciConfigRecord` (profile-scoped; Tooling composite) | 10.1 |
| `<FIELD_REP_PROFILE>` tab visibility for standard `Quote` tab | Profile (`PUT`, merge) | 10.1 |
| New `LifeSciMobileMetadataRecord` parent+child pair | custom object record | 10.3 |
| `mobile-cache-<PFX>.zip` | downloaded `ContentVersion`/`ContentDocument` | 10.6 |
| `UserDevice` registration for `<FIELD_REP_USER>` | observed, not created by this runbook | 11.4 |
| Store Check `Visit`, `AssessmentTask`, `AssessmentIndValue`, `RetailVisitKpi`, `ActionPlan` (applied Act 9 templates) | record / records / record (system rollup) | 12.3–12.16 |
| Draft `Quote` (`<STORE_n>`), `QuoteLineItem` (Draft Quote) | record / records | 13.3–13.14 |
| `Quote.Status` → `Submitted`, `DigitalSignature`, `DocumentRecipient`, `QuoteDocument`, Second `Quote` + `QuoteLineItem` (`<STORE_n>`) | field update / record / records | 14.5–14.12 |
| Run manifest final close-out | document | 15.6–15.7 |
