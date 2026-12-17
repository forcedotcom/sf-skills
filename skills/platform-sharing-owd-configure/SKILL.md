---
name: platform-sharing-owd-configure
description: "Use when the user wants to retrieve or update Organization-Wide Default (OWD) sharing settings for Salesforce objects. TRIGGER on org-wide defaults, checking/viewing sharing defaults, changing default access levels (Private, Public Read Only, Public Read/Write, Controlled by Parent), internal/external access for standard or custom objects, making records private, or sharingModel in .object-meta.xml files. DO NOT TRIGGER for sharing rules, criteria-based sharing, role hierarchy, or manual sharing — delegate to platform-sharing-rules-generate."
metadata:
  relatedSkills:
    - "platform-metadata-deploy"
    - "platform-sharing-rules-generate"
  version: "1.2"
  domains: ["Platform"]
  cliTools:
    - tool: ["sf"]
      semver: ">=2.0.0"
---

# Managing Org-Wide Defaults

Retrieve and update Organization-Wide Default (OWD) sharing settings for standard and custom objects in a Salesforce org. OWDs define the baseline level of access users have to records they do not own.

## Scope

- **In scope**: Retrieving current OWD settings, updating internal/external access levels for standard and custom objects
- **Out of scope**: Sharing rules, role hierarchy configuration, manual sharing, permission sets, criteria-based sharing — delegate to appropriate skills

---

## Clarifying Questions

Before proceeding, confirm with the user if not already clear:

- Which object(s) do you want to get or update OWD settings for?
- What access level do you want to set? (Private, Public Read Only, Public Read/Write, Controlled by Parent)
- Do you need to change both internal and external access, or just one?

---

## Required Inputs

Gather or infer before proceeding:

- **Target org**: The org alias or username to query/update (use default org if not specified)
- **Object name(s)**: Standard object API name (e.g., `Account`, `Contact`) or custom object API name (e.g., `Invoice__c`)
- **Operation**: Get (retrieve current settings) or Update (change access levels)
- **Access levels** (for update): Internal access and/or external access values

Defaults unless specified:
- Use the default connected org
- If only one access level is provided, assume it applies to internal access, except when moving an object off `ControlledByParent`: then also set the external level in the same change and confirm it with the user

---

## Workflow

All steps are sequential. Do not skip or reorder.

### Phase 1 — Retrieve Current Settings

1. **Query current OWD settings** using the Salesforce CLI Tooling API:
   `sf data query --query "SELECT QualifiedApiName, InternalSharingModel, ExternalSharingModel FROM EntityDefinition WHERE QualifiedApiName = '<ObjectName>'" --use-tooling-api --target-org <org>`

   For standard objects, also read the real value from `Organization` and use it as the "before" value, for example for Contact: `sf data query --query "SELECT DefaultContactAccess FROM Organization" --target-org <org>`. `EntityDefinition.InternalSharingModel` has no `ControlledByParent` value, so for a child object it returns the parent's value (for example `ReadWrite` from Account), which is not the object's own OWD.

2. **For retrieving all OWD settings at once:**
   `sf data query --query "SELECT QualifiedApiName, InternalSharingModel, ExternalSharingModel FROM EntityDefinition WHERE IsCustomizable = true ORDER BY QualifiedApiName" --use-tooling-api --target-org <org>`

3. **Present results clearly** — read `references/access_levels.md` for valid values and display a formatted table to the user. For standard objects, show the `Organization` value where it differs from `EntityDefinition`.

### Phase 2 — Update Settings (if requested)

4. **Check for immutable/fixed OWD** — read `references/access_levels.md` "Immutable / Fixed OWD Objects" section. If the requested change targets a fixed value (e.g., Price Book external OWD), **stop immediately** and explain to the user that this value is platform-fixed and cannot be changed by any means. Do not attempt a deploy.

5. **Validate the requested access level** — read `references/access_levels.md` to confirm the value is valid for the target object. If the value is not in the allowed set for that object, explain what values are valid and ask the user to choose one. Do not guess alternative values.

6. **Retrieve the object metadata** using the Metadata API (same command for both standard and custom objects), into a scratch SFDX project so the user's own project files are not overwritten. Create the scratch project, move into it, then retrieve:

   ```bash
   SCRATCH=$(mktemp -d) && cd "$SCRATCH" && sf project generate --name owd-scratch && cd owd-scratch
   sf project retrieve start --metadata CustomObject:<ObjectName> --target-org <org>
   ```

   Run the remaining edit, deploy and verify steps from inside this scratch project; do not touch the user's project. This retrieves `<ObjectName>.object-meta.xml` containing `<sharingModel>` and `<externalSharingModel>`, plus the object's fields and list views. See `references/metadata_api_approach.md` for the full procedure.

7. **Modify the sharing settings** — update the `<sharingModel>` (internal access) and/or `<externalSharingModel>` (external access) in the object's `.object-meta.xml`. Read `references/metadata_api_approach.md` for details.

8. **Pre-deploy verification** — before deploying, confirm:
   - [ ] External access is not more permissive than internal access
   - [ ] Objects with Master-Detail relationships use `ControlledByParent`
   - [ ] The requested access level is valid for the target object (see `references/access_levels.md`)
   - [ ] Cross-object constraints are satisfied (see "Cross-Object Constraints" in `references/access_levels.md`)
   - [ ] The target field is not listed as immutable/fixed in `references/access_levels.md`
   - [ ] When moving an object off `ControlledByParent`, `<externalSharingModel>` is set explicitly, because leaving it `ControlledByParent` while `<sharingModel>` is `Private` fails

   Then show the user the before and after values of `<sharingModel>` and `<externalSharingModel>` and wait for explicit confirmation. An OWD change applies org-wide and triggers sharing recalculation, so do not deploy without it.

9. **Deploy the updated settings:** `sf project deploy start --metadata CustomObject:<ObjectName> --target-org <org>`. Immediately before running the deploy, record the current UTC time (for example `date -u +%Y-%m-%dT%H:%M:%SZ`) as `<deploy-time-UTC>`; step 11 uses it.

10. **Handle deploy failure (max 2 attempts):** If the deploy fails:
    - Read the error message and identify the root cause.
    - If the error indicates the value is invalid or unsupported for the object, **stop** — report the failure to the user with the exact error message and explain what is and isn't possible. Do not try alternative values unless the user explicitly requests a different valid value.
    - If the error is transient (network timeout, auth expired), retry **once**.
    - **Never attempt more than 2 total deploys for the same change.** After 2 failures, report the error, discard local edits (`sf project retrieve start --metadata CustomObject:<ObjectName> --target-org <org>`), and ask the user how to proceed. A deploy that reports `Succeeded` is not a failure, even if the old value is still returned straight afterwards (see step 11).

11. **Verify the change** only after the background OWD change has finished. The deploy returns before the change is applied, and queries can keep returning the old value for a minute or more. Poll until a **new** `owdUpdateFinished` row appears with a `CreatedDate` after the deploy time recorded in step 9 (for example every 15 seconds, for up to 5 minutes): `sf data query --query "SELECT CreatedDate, Action, Display FROM SetupAuditTrail WHERE Action = 'owdUpdateFinished' AND CreatedDate > <deploy-time-UTC> ORDER BY CreatedDate DESC LIMIT 1" --target-org <org>`. Ignore rows from before the deploy, since they belong to earlier changes. Then re-run the queries from Phase 1, Step 1. If no new `owdUpdateFinished` row appears in that time, tell the user the change may still be applying and do not redeploy or discard edits.

---

## Rules / Constraints

| Constraint | Rationale |
|-----------|-----------|
| Objects with Master-Detail relationships must use `ControlledByParent` | Platform enforces this — attempting other values fails |
| External access cannot be more permissive than internal access | Salesforce rejects configurations where external > internal |
| Some objects have immutable/fixed OWD (e.g., Price Book external, User, Activity external) | These are platform-enforced — explain impossibility upfront, never attempt a deploy |
| Price Book only accepts `Use` (`ReadSelect`) or `No Access` (`None`) for internal OWD; external is always `None` | Standard access levels (Private/Read/ReadWrite) are invalid for Price Book |
| Changing OWD to more restrictive triggers sharing recalculation | This can take significant time on large orgs — warn the user |
| Custom objects default to `Public Read/Write` when created | Users may not realize the default is permissive |
| For managed package custom objects, use the full API name including namespace prefix (e.g., `ns__Object__c`) | Namespace-prefixed objects require the prefix in both queries and metadata retrieval |
| Always verify the org connection before querying | Prevents confusing error messages |
| Maximum 2 deploy attempts per change | Prevents unbounded retry loops — after 2 failures, stop and report to the user |

---

## Gotchas

| Issue | Resolution |
|-------|------------|
| `INSUFFICIENT_ACCESS` error when updating | User needs Manage Sharing permission or System Administrator profile |
| OWD change appears stuck | Sharing recalculation is running — check Setup > Sharing Settings for progress |
| Custom object not found in query | Use the full API name including `__c` suffix |
| `ControlledByParent` not available | Object has no Master-Detail relationship — use Private, Public Read Only, or Public Read/Write |
| External access field not showing | External sharing model only appears when external org-wide defaults are enabled |
| Deploy fails with "Cannot set externalSharingModel to ControlledByParent when sharingModel is set to Private" | Set `<externalSharingModel>` explicitly together with `<sharingModel>` |
| Verification still shows the old value after a successful deploy | The OWD change runs in the background — wait for `owdUpdateFinished` in `SetupAuditTrail` (step 11) before judging the result |
| Query returns no results | Object may not be customizable or API name may be incorrect — verify spelling |
| Deploy fails with invalid value for Price Book | Price Book only accepts `Use`/`None` (internal) and external is fixed at `None` — do not retry with other values, explain to user |

---

## Output Expectations

Deliverables:
- **For get operations**: Formatted table showing object name, internal access level, and external access level
- **For update operations**: Confirmation of the change with before/after comparison

---

## Cross-Skill Integration

| Need | Delegate to |
|------|-------------|
| Creating sharing rules after restricting OWD | `platform-sharing-rules-generate` skill |
| Deploying metadata changes to another org | `platform-metadata-deploy` skill |

---

## Reference File Index

| File | When to read |
|------|-------------|
| `references/access_levels.md` | When validating or explaining OWD access level values |
| `references/metadata_api_approach.md` | When using Metadata API to update OWD instead of Tooling API |
| `examples/get_owd_output.md` | To verify formatted output matches expected structure |
| `examples/update_owd_output.md` | To verify update confirmation matches expected structure |
