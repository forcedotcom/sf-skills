<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Cleanup

Several changes cannot be undone, and the agent states this before Act 1:
- Chatter and the Industries base settings (C1: once on, they are not turned off by this thread);
- State/Country picklists;
- Person Accounts;
- Multi-Currency;
- OM Turn On (it enables Revenue Cloud features and activates the Standard Price Book);
- installing the package itself (uninstall is possible only while no package data exists; only when this thread installed it).

| Artifact class | How to undo (only on the customer's request) | Notes |
| :-- | :-- | :-- |
| Metadata writes (layouts, record types, FlexiPages, permission sets, profiles, settings) and config records | `GET` each component before its `PUT`/`POST` and keep the xmlRep as the pre-change copy (`.pre`) in the run folder; to undo, `PUT` the saved xmlRep (a PermissionSet or CustomApplication `PUT` replaces the component; a Profile or Settings `PUT` merges). Config records: Tooling update or delete. A component this thread created has no headless delete route: leave it in place and list it in the report | ⏸ STOP before any delete |
| Seed data (accounts, places, products, price books, assortment, definitions) | ⏸ STOP first: list the records and counts to delete and wait for the customer's yes; then delete in reverse dependency order with sObject Collections `DELETE …/composite/sobjects?ids=<up to 200 Ids>&allOrNone=true`, one call per level | Records referenced by Visits or Quotes cannot be deleted until those are deleted. No data delete without the STOP |
| Pricing procedure / context | Deactivate the version (`?action=deactivate`), never delete an active one; detach the context from the expression set before changing mappings | |
| Territory model | Archive the model (cannot be deleted while Active) | |
| Mobile metadata records | Records cannot be deleted; mark the stale pair Inactive and generate a new pair | Never use the metadata download action as a check (it creates links) |
| Permission set / PSL assignments (including the admin-only `<PFX>STT_Procedure_Link` set) | Remove only what this thread added, and only on request (`DELETE …/sobjects/PermissionSetAssignment/<Id>`; the permission set itself stays in place) | Removing a permission set can cascade-remove a dependent license assignment; check before removing |
| iPad data | 👤 HUMAN only, on request, after a ⏸ STOP: first confirm the last Sync completed (Profile → Begin Sync → Sync shows no pending changes); then the person holding the iPad logs out, which clears the local store. The agent never taps Log out (11.2, 14.5a) | Unsynced changes are lost |
| Sharing change (C13, 9.20a) | ⏸ STOP, then `PUT` back the `CustomObject` xmlRep saved by the 9.20a `GET`s | Internal sharing returns to Private for the three objects |
| Trigger handler (C8, 8.17) | ⏸ STOP, then Tooling `PATCH` `{"IsActive":false}` on `StagePathPermissionsHandler` (before-values in the manifest) | Org-wide; not in the Setup Audit Trail |
| Quote object, compact layout and overrides (8.9c), status values and Path (8.16a) | ⏸ STOP, then `PUT` back the xmlRep saved by the 8.9c (`CustomObject` `Quote`) and 8.16 (`StandardValueSet` `QuoteStatus`) `GET`s and reactivate the deactivated Path in Setup → Path Settings | 8.16a inactivated generic values and the Quote Path |
| Approval-flow and territory grants (8.10a assignment, 5.4a manager territory, 9.21 shares, 9.11a temporary permission set) | ⏸ STOP, then remove only the assignments and shares the manifest lists (`DELETE` each record); the 9.11a temporary permission set stays in place, unassigned | Removing a permission set can cascade (see above) |
| Login Access Policies setting (C12) | At run close (15.7, or at any terminal state: `BLOCKED`, `FAILED` or stopped, before the final report), ask: `ORG_KIND = customer` → ask the customer whether to turn *Administrators Can Log in as Any User* off again in Setup → Login Access Policies (recommended: off); `ORG_KIND = test` → leave it on. It is an org security setting, so never change it without that answer | Record the final state in the manifest |
