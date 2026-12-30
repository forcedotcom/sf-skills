<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Start state

| System area | Start state | Checked in |
| :-- | :-- | :-- |
| Org | New org with no `lsc4ce` package (Acts 1–2 install it), or `lsc4ce` already installed at any version (detected at 0.9; 2.2 and 2.3 `reused`; every other step still runs its detect-first check and applies only what is missing) | Act 0 |
| Edition / permissions | Life Sciences Cloud for Customer Engagement org permission (`IndustriesLSOCE`) available | Act 0 |
| Licences | The 10 permission set licences that 4.4 assigns are provisioned, each with at least one free seat for `<FIELD_REP_USER>`. The Salesforce account team provisions them; no Setup toggle, Turn On or package install creates them. Setup labels: `CorePricingRunTime` "Salesforce Pricing Run Time", `DocumentBuilderUserPsl` "Document Builder User", `ProductDiscoveryUserPsl` "Product Discovery User", `RevenueLifecycleManagementUserPsl` "Revenue Cloud User". The other six cover Life Sciences Commercial, Health Cloud, Visit, Action Plans, Context Service and Product Catalog: `IndustriesLSC4CEPsl`, `HealthCloudStarter`, `IndustriesVisitPsl`, `ActionPlansPsl`, `ContextServiceRuntimePsl`, `ProductCatalogManagementViewerPsl` (read their labels in Setup → Company Information → Permission Set Licenses) | Act 0 (0.9b) |
| Admin | System Administrator, logged in with `sf org login web` | Act 0 |
| Address | State and Country/Territory picklists off (Account describe has no `BillingCountryCode`) | Act 0 |
| Accounts | No Business Account record type; Person Accounts off (Account describe has no `IsPersonAccount`) | Act 0 |
| Currency | Single currency; Multi-Currency off (`CurrencyType` not queryable); Security Contact empty, or the field absent at this release | Act 0 |
| Territory | Enterprise Territory Management off | Act 0 |
| Industries / Revenue Cloud | Store Check, Quotes, Core CPQ (built into the platform; not the Salesforce CPQ managed package), pricing, Document Builder, Account Plans off | Act 0 |
| Product Configurator | `enableProductConfigurator` may be `false`; it cannot be read by API and has no Setup page. It matters only if the 7.18 Save As fails with FP-7.16 | Act 7 (7.17c, conditional) |
| Mobile | No mobile metadata records, no DbSchemas | Act 0 |
| iPad | App build available; not logged in | Act 11 |
