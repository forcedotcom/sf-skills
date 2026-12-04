<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Appendix A — Step dependencies

Rows are in execution order; the step tables keep their numbers, so the run order differs from the numbering here: 4.9a runs as 6.5a; 4.9b and 4.9c run as 7.16a; 8.16 runs first in Act 8 and 8.13 inside the 8.1–8.9a run; 8.25 before 8.24; 8.34a after 9.5; 9.9d inside 9.11a; 13.13 before 13.11; 15.5 before 15.4; 6.5b runs after 8.30a, only when `SMOKE_AS_REP = no`. 

**Run-order options.** These reorder only what the rows below already allow; every step, STOP and consent still runs, and nothing needs concurrent execution. An agent that does not use them runs the listed order.

| Option | May run early or during a wait | Guard |
| :-- | :-- | :-- |
| O1 | The next Act's `N.in` questions, asked while the current Act runs (speed rule 6) | Written to the frozen inputs only when `N.in` runs; `N.in` still validates and re-asks a key whose recommendation changed |
| O2 | 8.30a–8.33a while the 8.24 Flow Builder recovery waits on a person; 9.17–9.20 after the 9.20a (C13) question is sent and before it is answered | The STOP stays open in the manifest; 8.30b does not write the profile while the human is saving in Setup; 9.21–9.22 still wait for 9.20a |
| O3 | 11.1 (app install) and the build read of 11.in during Acts 8–10, while the device is idle | 11.2 login and 11.3 sync stay after 10.7 and the accepted Act 10 checkpoint; the early request says it is for Act 11 |

| Step | Depends on |
| :-- | :-- |
| 0.1 | nothing (first step) |
| 0.1a | 0.1 |
| 0.2 | 0.1a |
| 0.3 | 0.1a |
| 0.4 | 0.1a |
| 0.5 | 0.2 |
| 0.6 | 0.1a |
| 0.7 | 0.3 |
| 0.8 | 0.1a |
| 0.9 | 0.1a |
| 0.9a | 0.9 |
| 0.9b | 0.1a |
| 0.10 | 0.5 |
| 0.11 | 0.3, 0.5-0.10, 0.9a (baseline reads inform the questions) |
| 0.12 | 0.11 |
| 0.13 | 0.12 |
| 1.in | 0.12 |
| 1.0 | 1.in |
| 1.1 | 1.0, 0.5 (settings baseline) |
| 1.2 | 1.1 |
| 1.3 | 1.2 (base Industries flags on first) |
| 1.4 | 1.3 |
| 1.5 | 1.4 (Address model converted before the new record type is exercised) |
| 1.6 | 1.5 |
| 1.7 | 1.6 |
| 1.8 | 1.7 |
| 1.8a | 1.8 |
| 1.9 | 1.8 (Security Contact saved first, only if the field exists) |
| 1.10 | 1.9 |
| 1.11 | 1.10 |
| 1.12 | 1.11 |
| 1.13 | 1.2 |
| 1.14 | 1.2 |
| 1.15 | 1.2 |
| 1.16 | 1.2 |
| 1.17 | 1.2 |
| 1.18 | 1.2 |
| 1.18a | 1.2 |
| 1.19 | 1.0-1.18a |
| 2.in | 1.19 |
| 2.1 | 1.0 |
| 2.2 | 2.1 |
| 2.3 | 2.2 |
| 2.4 | 2.3 (reactive, per failed attempt) |
| 2.5 | 2.3 |
| 3.1 | 2.3 (package installed, or detected at 0.9 and `reused`) |
| 3.2 | 2.3 |
| 3.3 | 2.3 |
| 3.4 | 2.3 |
| 3.5 | 3.1 and 1.2 |
| 3.6 | 2.1 (standard admin permission set already assigned), 2.3 |
| 3.7 | 2.3 |
| 3.8 | 3.1-3.7 |
| 4.in | 3.8 |
| 4.1 | 2.3 (package installed, or detected at 0.9 and `reused`) |
| 4.2 | 4.1, 1.5 (`Account.Business_Account` exists) |
| 4.3 | 4.1 |
| 4.4 | 4.3 |
| 4.5 | 4.4 (permission set licence read-back confirmed Active) |
| 4.6 | 4.5 |
| 4.7 | 4.3 |
| 4.8 | 4.3, 0.11 (`MANAGER_USER`, store currencies) |
| 5.in | 4.8 |
| 5.1 | 1.13 (Enterprise Territory Management enabled) |
| 5.2 | 5.1 |
| 5.3 | 5.2 |
| 5.4 | 5.3, 4.3 (`<FIELD_REP_USER>` exists) |
| 5.4a | 5.4, 0.11 (`MANAGER_USER`), 4.8 |
| 5.5 | 1.5, 4.3 |
| 5.6 | 5.1, 5.5 |
| 5.7 | 5.6 |
| 5.8 | 5.6, 4.8 |
| 6.1 | 2.3, 1.0 (admin access) |
| 6.2 | 6.1 |
| 6.3 | 6.2 |
| 6.4 | 6.3 (C7 answered at 0.11, or the live stop) |
| 6.5 | 6.4 |
| 6.5a | 6.5 |
| 4.9a | 6.5 (Order Management Turn On complete; runs from 6.5a) |
| 6.5b | 6.5, 8.30a (runs after 8.30a, only when `SMOKE_AS_REP = no`) |
| 6.6 | 6.5 (Order Management on, Context Service enabled) |
| 6.7 | 6.6 (definition created, inactive) |
| 6.8 | 6.7 (sole default mapping set) |
| 6.9 | 6.8, platform-shipped `Price_Book_Entry_Decision_Table_v2` existing |
| 7.in | 6.9 |
| 7.1 | 5.3 (territory model active), 6.5 |
| 7.2 | 7.1 |
| 7.3 | 7.1 |
| 7.4 | 7.3 |
| 7.5 | 7.2, 7.3 |
| 7.6 | 6.5 (Standard Price Book active), 7.3, 7.4 |
| 7.7 | 7.1-7.6, 5.3 (products and active territory model) |
| 7.8 | 7.1, 7.7, 4.3 |
| 7.9 | not applicable |
| 7.10 | 7.3, 7.4, 7.6 (Product2, selling model, Pricebook2 exist first) |
| 7.10a | 7.10 |
| 7.11 | 7.10a (all tiers present and dated before activation) |
| 7.12 | 7.11 |
| 7.12a | 7.12, 6.9 |
| 7.13 | 6.9 (recipe and `ListPrice` table mapping), 7.10a, 7.11 (schedule IDs embedded as constants) |
| 7.14 | 7.13 (version exists, inactive), 7.12a |
| 7.15 | 7.14 passing (set the Rank before activation; activate the new version and read it back before deactivating an older one) |
| 7.16 | 7.15 |
| 7.16a | 7.16 (the slot in which 4.9b and 4.9c run; they are not prerequisites of it) |
| 4.9b | 7.16 (Sales Transaction Type exists; runs as 7.16a) |
| 4.9c | 4.9b (re-run the 4.6 checks) |
| 7.17 | 7.15 (active version selectable) |
| 7.17b | 0.5 (baseline); before the Act 10 generation |
| 7.17c | only after a 7.18 Save As failure (FP-7.16); before the 7.18 redo |
| 7.17a | 7.16, 7.17 (verify; repair only if the link is empty) |
| 7.18 | 7.1 |
| 7.19 | 7.18 |
| 7.20 | 7.12, 7.15-7.17 (full chain wired) |
| 8.in | 7.20, 7.17 |
| 8.16 | 8.in (value set only) |
| 8.1 | 4.1, 6.5, 8.16 |
| 8.2 | 8.1 |
| 8.2a | 8.2 (same layout write; cosmetic) |
| 8.3 | 8.1, 8.2, 4.1 |
| 8.4 | 8.3, 4.2 |
| 8.5 | 2.3 (`lifeSciencesCommercial` app installed) |
| 8.6 | 8.5 |
| 8.7 | 8.1-8.6 |
| 8.8 | 8.7 |
| 8.9 | 8.8 (API version 65 or higher for `displayFields`) |
| 8.9a | 8.9 |
| 8.13 | 8.1-8.3 (written in the 8.1-8.9a run; read back before 8.17) |
| 8.9b | 8.9a |
| 8.9c | 8.9b |
| 8.10 | 7.17 (`<PRICING_PROCEDURE>` org default); runtime needs 9.12 `<ASSORTMENT>`/`<PRIORITY_PRODUCTS>` |
| 8.10a | 8.10 (always run) |
| 8.10b | 8.10, 7.17 |
| 8.11 | 7.16, 7.16a |
| 8.11a | 8.11, 7.16 (the link permission set) |
| 8.12 | 2.3, 4.5 |
| 8.14 | 8.11, 8.11a, 7.15, 7.16 (admin can read the mobile TPT) |
| 8.15 | 8.12 |
| 8.16a | 8.16, 8.1, 8.13, 8.9b (the rep render is checked at 8.30) |
| 8.17 | 8.13 (FLS), 8.16 (values), 8.9 (Stage Path container) |
| 8.18 | 8.17 |
| 8.19 | 8.18 |
| 8.20 | 8.19 |
| 8.21 | 8.20 |
| 8.21a | 8.21, 5.4a |
| 8.21b | 8.21a |
| 8.21c | 8.21b, 5.4a |
| 8.22 | 8.16 |
| 8.23 | 8.22 |
| 8.25 | 8.23 (run before 8.24) |
| 8.24 | 8.25 |
| 8.24a | 4.1 (`<FIELD_REP_PS>` exists); before 14.7 |
| 8.26 | 8.24 |
| 8.27 | 8.26, 8.24 |
| 8.28 | 8.23 |
| 8.29 | 8.23, 8.22, 8.28 |
| 8.30a | 8.1-8.19 (asked just in time; non-blocking) |
| 8.30b | 8.1 (`Quote_Record_Type` exists), 6.5b (when it ran); `GET` the admin profile (`Admin`), then `PUT` (merge) with one entry |
| 8.30 | 8.30a, 8.30b, 8.1-8.19 (not 8.22-8.29; O2) |
| 8.31 | 8.30, 8.9b (record page assignment), 8.10 |
| 8.32 | 8.31 |
| 8.33 | 8.32, 8.8, 7.18, 7.19 |
| 8.33a | 8.33 |
| 8.34 | 8.10 (packaging rule), 8.13 (`VisitId` FLS) |
| 9.in | 8.34 |
| 9.1 | 5.5 (Business Account record-type visibility pattern) |
| 9.2 | 9.1 (only if 9.1 found a legacy override) |
| 9.3 | 3.1 |
| 9.4 | 9.1 |
| 9.4a | 9.4 |
| 9.4b | 9.4 |
| 9.5 | 3.5 (`enableLifeSciRecTypeRoutgPref` true), 9.4a, 9.4b |
| 8.34a | 9.5 (`Store_Check` record type exists) |
| 9.5a | 9.5 |
| 9.6 | 9.5 |
| 9.7 | 9.5 |
| 9.8 | 4.1, 9.5 |
| 9.8b | 9.4b, 9.5; `GET` the admin profile (`Admin`), then `PUT` (merge) with the three entries |
| 9.9 | 9.5 (`Store_Visit` and Store Check layout exist), 8.13 |
| 9.10 | 4.1, 9.5 |
| 9.11 | 9.5 |
| 9.11a | 9.11 (contains 9.9d) |
| 9.9d | 9.9, 9.11a steps (1)–(3); runs as sub-step (3b) of 9.11a |
| 9.12 | 5.6, 7.3, 7.5 |
| 9.13 | 9.3 |
| 9.14 | 9.13 |
| 9.15 | 9.13 |
| 9.16 | 9.13 |
| 9.17 | 9.14-9.16 |
| 9.18 | 9.13-9.16 |
| 9.19 | 9.14-9.16 (indicators exist), 9.12 |
| 9.20 | 9.12, 9.13, 9.18 |
| 9.20a | 9.13-9.16 (objects available); C13 (live stop unless pre-consented on a `test` org); answered before 9.21 and 9.22 |
| 9.21 | 9.12-9.20, 9.20a (decides whether the task-definition share rows are needed) |
| 9.22 | 5.3, 9.12, 9.20a (decides whether the PTA share is needed) |
| 9.22a | 9.5 |
| 9.23 | 9.5-9.11a |
| 9.24 | 4.1, 6.4 (Quote objects enabled) |
| 9.25 | 1.5, 4.1, 8.5 (`GET` the CustomApplication with its current tabs, then `PUT` the full component) |
| 9.26 | 4.1 |
| 10.0a | Acts 1-9 configuration written (the target record names are known) |
| 10.1 | 10.0a; Acts 1-9 configuration written (catalog, pricing, Store Check fixture, Quote web configuration) |
| 10.1a | 10.1, 9.26 (`Image` access) |
| 10.1b | 10.1 |
| 10.1c | 10.1, 10.1a, 10.1b, 9.8b; before 10.3 |
| 10.1d | before 10.3 |
| 10.2 | 10.1, 10.1a, 10.1b |
| 10.3 | 10.2 (all 10.1 records written, counted at 10.2, before any pair is created) |
| 10.4 | 10.3 |
| 10.5 | 10.4 |
| 10.6 | 10.5 |
| 10.7 | 10.6, 7.17, 8.10, 8.10b, 8.14 |
| 10.7a | 10.7, 10.1b, 9.23 |
| 10.8 | 10.7 (standing step for every later change) |
| 11.in | 10.7 (the `IPAD_APP_BUILD` read may run earlier; O3) |
| 11.1 | 11.in (may run during Acts 8-10; O3) |
| 11.1a | 9.21, 4.3 |
| 11.2 | 11.1, 11.1a, 4.3, 10.7 |
| 11.3 | 11.2 |
| 11.4 | 11.3, 10.5 (Active mobile metadata pair) |
| 11.5 | 11.4 |
| 11.6 | 11.1, 2.3 |
| 12.1 | 11.5 |
| 12.2 | 12.1, 9.8 |
| 12.3 | 12.2 |
| 12.4 | 12.3 |
| 12.5 | 12.4 |
| 12.6 | 12.5 |
| 12.7 | 12.6 |
| 12.8 | 12.7, 9.12-9.19 |
| 12.9 | 12.8 |
| 12.10 | 12.9 |
| 12.11 | 12.10 |
| 12.12 | 12.11 |
| 12.13 | merged into 12.12 |
| 12.14 | 12.12, 9.20 |
| 12.15 | 12.14 |
| 12.16 | 12.15 |
| 13.in | 12.16 |
| 13.0a | 13.in, 7.10a |
| 13.1 | 13.0a, 11.5 |
| 13.2 | 13.1, 9.5 (`Quotes` related list), 9.9, 12.16 (the Act 12 Visit) |
| 13.3 | 13.2 |
| 13.4 | 13.3 |
| 13.5 | 13.4 |
| 13.6 | 13.5, 10.1 (Pricebook2 and PricebookEntry schemas) |
| 13.7 | 13.6 |
| 13.8 | 13.7 |
| 13.8a | 13.8 |
| 13.9 | 13.8a |
| 13.10 | 13.9, 7.14 |
| 13.12 | 13.10 |
| 13.12a | 13.12, 7.17b, 10.3 |
| 13.13 | 13.12 |
| 13.11 | 13.13 (run after the 13.13 Save) |
| 13.13a | 13.11 |
| 13.14 | 13.13a, 7.14 |
| 14.1 | 8.13 (`Quote.Status` FLS), 13.13a |
| 14.2 | 8.17 (`StagePathPermissionsHandler` active) |
| 14.2a | 13.in (`TEST_UNLOCK_ROUTE`), 8.21b, 8.21c (only if `TEST_UNLOCK_ROUTE = yes`) |
| 14.3 | 13.14 (Checkpoint 13 quote reconciled), 14.1, 14.2, 14.6 |
| 14.4 | 14.3, 8.28 |
| 14.5 | 14.4, 8.26, 8.27 |
| 14.5a | 14.5 |
| 14.6 | 13.14, 14.1, 14.2 (runs before 14.3) |
| 14.7 | 14.5a, 14.6 |
| 14.8 | 14.7 |
| 14.9 | 14.8 |
| 14.10 | 14.8 |
| 14.11 | 14.8, 14.10, 8.23-8.27 (DocGen build-out, Document Builder entitlement) |
| 14.12 | 14.10, 14.11 (the Generate PDF tap produces the file) |
| 14.13 | 14.12, 14.2a |
| 14.14 | 14.13, 8.21a-8.21c |
| 14.15 | 14.14 |
| 15.0 | 14.12; 14.15 too when `TEST_UNLOCK_ROUTE = yes` (the unlock branch changes the quote status) |
| 15.1 | 15.0 |
| 15.2 | 15.1, 15.0 (source quote at `<LAST_ORDER_STATUS>`), 8.10 (`ProductsFromPreviousOrder` view) |
| 15.3 | 15.2 |
| 15.5 | 15.3 |
| 15.4 | 15.5 |
| 15.6 | 15.4 |
| 15.7 | 15.6 |
