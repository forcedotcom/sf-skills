# Data import — protocol, batching, and reference resolution

Detail for the **data** step. Source of truth: reference `org-setup.mjs` data step
(lines 1622-1764), `buildApexInsert` (1016-1061), and `org-setup-utils.mjs`
`parseApexInsertResults` (134-183) + `planApexBatches` (204-222).

Run this step **only** when a data plan exists (`data-plan.json` in the `data/` dir). If it is
absent, no-op cleanly. **Always ask the user before importing or cleaning data** —
cleaning deletes existing records.

## Inputs

- `data-plan.json` (in the `data/` dir) — an array of entries, in **import order**:
  ```json
  [{ "sobject": "Account", "files": ["accounts.json"], "saveRefs": true },
   { "sobject": "Contact", "files": ["contacts.json"] }]
  ```
- Each file is `{ "records": [ { "attributes": {...}, "Field": value, ... } ] }`
  (SFDX data-tree shape). `attributes.referenceId` is the record's ref handle.
- Optional `prepare-import-unique-fields.js` — stamps unique fields so repeat
  imports don't collide. Run `scripts/find-prep-script.sh` (exit 0: path;
  1: none; 2: several — stop and ask). Show the user the path and run it only
  after they approve that exact file; never run a project copy silently. If there is none:
  1. Copy `assets/prepare-import-unique-fields.js` (bundled with this skill) into
     the project's `data/` directory.
  2. **Customize the `keyField` mapping** in the copied script based on the actual
     sobjects in `data-plan.json`. Map each sobject to its natural unique field
     (e.g., `Account: 'Name'`, `Contact: 'Email'`, custom object `Property__c: 'Address__c'`).
     Only sobjects listed in `keyField` will get `UniqueKey__c` stamped. Read the
     comment block in the script for guidance.
  3. Run it:
     ```bash
     cd data/
     node prepare-import-unique-fields.js
     ```
  The script self-locates via `import.meta.url` and requires `data-plan.json`
  to exist in the same directory.

## Sequence

1. **Prepare** (optional): run the prep script only after the user approves the exact file (by path).
2. **Clean** (reverse plan order) — gated, see "Clean safety protocol" below. For
   each sobject, from last plan entry to first, run `assets/data-delete.apex`.
   Children are deleted before parents so FK constraints don't block the sweep. The
   delete is scoped to the plan's own rows (`WHERE <KEY_FIELD> LIKE '<KEY_PREFIX>%'`)
   and caps at `LIMIT 5000` per sobject (delete and an approved purge each count
   against the 10,000 DML-row limit). If `found` equals 5000, re-run; surplus rows
   survive until then and a unique-field re-import may collide, so tell the user
   rather than assuming a clean slate.
3. **Import** (forward plan order): for each entry, for each file, resolve
   references, batch the records, and run `assets/data-import.apex` per batch.

## Clean safety protocol

`assets/data-delete.apex` placeholders: `<SObject>` (object API name),
`<KEY_FIELD>` (the unique key field the plan stamps, e.g. `UniqueKey__c`),
`<KEY_PREFIX>` (the key prefix for that sobject, e.g. `account:` — the lower-cased
sobject name plus `:` as stamped by `prepare-import-unique-fields.js`), and `<PURGE>`
(`false` unless the user approved the purge in step 2b). Validate
`<SObject>`/`<KEY_FIELD>` against `^[A-Za-z0-9_]+$`; reject a `<KEY_PREFIX>` that is
blank, contains `'`, `\`, `%`, or a control char. The Apex escapes `_` as `\_` when
building the LIKE pattern so it matches literally. Cleanup only covers objects with a
stamped key field (the prep script stamps Account/Contact by default); any other
object must be handled and confirmed by the user. A key prefix alone is not proof
that a row is seed data: the user must confirm, from sample rows, that the filter
selects their seed rows (step 2). If the plan has no unique key field
for a sobject, do NOT fall back to an unscoped delete — stop and ask the user.

Before any delete:

1. **Refuse production orgs.** Run `sf org display --target-org <org> --json` and
   check the org is a sandbox/scratch/dev org (query
   `SELECT IsSandbox, TrialExpirationDate, InstanceName FROM Organization` via
   `sf data query` if `sf org display` does not show it; also check the instance
   and login URL). If `IsSandbox` is false and it is not a scratch/trial/dev-edition
   org, refuse cleanup unless the user explicitly confirms deleting from that
   production org, naming the org.
2. **Show what will be deleted and get a yes.** For each sobject (reverse plan
   order) run a count and a sample with the same scope, e.g.
   `sf data query --target-org <org> --query "SELECT COUNT() FROM <SObject> WHERE <KEY_FIELD> LIKE '<KEY_PREFIX>%'"`
   and
   `sf data query --target-org <org> --query "SELECT Id, <KEY_FIELD>, CreatedDate, CreatedBy.Name FROM <SObject> WHERE <KEY_FIELD> LIKE '<KEY_PREFIX>%' ORDER BY CreatedDate DESC LIMIT 5"`.
   Present a table of sobject, row count, the exact WHERE scope and the sample
   rows, and ask whether these are the user's seed rows and OK to delete (deleted
   rows go to the recycle bin and can be restored). Delete nothing until the user
   answers yes.
2b. **Ask separately about the permanent purge.** Ask: "Also permanently purge the
   deleted rows from the recycle bin? This cannot be undone. Without it, the
   re-import may fail on duplicate unique values held by the deleted rows." Set
   `<PURGE>` to `true` only on an explicit yes to this question; approval to clean
   (including a standing approval) is not approval to purge. On no, run with
   `<PURGE>` = `false`; if the import then fails on duplicate values, stop and tell
   the user which rows are in the recycle bin.
3. Run the deletes and parse the marker (next section). Do not proceed to import
   until step 4 below passes.

### Result protocol — `CLEANUP_RESULT_JSON`

Each delete run emits one `USER_DEBUG` log line (match `|DEBUG|CLEANUP_RESULT_JSON`,
not just `|DEBUG|` — `sf apex run` echoes the source, including the header comment):
`CLEANUP_RESULT_JSON {"sobject":"<SObject>","found":N,"deleted":N,"skipped":N,"purged":N}`

| Field | Meaning |
|-------|---------|
| `found` | rows matched by the scoped query (max 5000) |
| `deleted` | rows actually deleted (soft delete, recycle bin) |
| `skipped` | rows that could not be deleted (e.g. a Contact still linked to a Case) |
| `purged` | deleted rows permanently purged from the recycle bin (0 unless `<PURGE>` was approved) |

A missing or unparseable marker is a **hard failure** (the Apex threw, or the log
was truncated) — never read it as "0 skipped". Report each sobject's
found/deleted/skipped/purged to the user.

4. **Stop before import if skipped rows hold unique values.** If any sobject has
   `skipped > 0`, query the skipped rows' unique fields (the same scoped query).
   If they hold values the import will re-insert (the `<KEY_FIELD>` or any other
   unique field), the import would collide: STOP, show the user which rows remain
   and why they could not be deleted, and let them decide (fix the blocker, change
   the plan's keys, or abort). Only continue if the skipped rows hold no unique
   values the import needs.

## Reference resolution (`@referenceId`)

Before building a batch, walk every field value. A string value beginning with
`@` is a forward reference to a previously-inserted record's ref handle:

- `refMap` maps `referenceId -> real Salesforce Id`, populated only from entries
  whose plan entry has `"saveRefs": true` (line 1756-1757).
- For a field value `"@acctRef"`: if `refMap` has `acctRef`, replace the value
  with the real Id. If `refMap` is non-empty but the ref is unknown, log a
  warning (`unresolved ref @acctRef`) and leave the value as-is — do NOT abort
  (lines 1687-1694).

Because refs resolve from earlier inserts, plan order is load-bearing: parents
(with `saveRefs: true`) must precede the children that reference them.

## Measured batching

Do **not** guess batch sizes. Size each record's rendered Apex and pack batches
so `overhead + sum(recordSizes)` stays under the char limit, capped at the max
record count (lines 1698-1723, `planApexBatches` 204-222):

- `APEX_CHAR_LIMIT = 25000`
- `APEX_MAX_BATCH = 200`
- **overhead** = the length of `buildApexInsert(sobject, [], [])` — the fixed DML
  boilerplate rendered with zero records — so batch sizing can't drift from the
  actual emitted Apex.
- **per-record size** = the rendered `{ Sobj r = new Sobj(); ... recs.add(r); }`
  block PLUS the record's `refId` literal length (each record also grows the
  per-batch `String[] refs = new String[]{...}` line, so its ref is counted too,
  lines 1709-1717).
- **at-least-one guarantee**: a single record larger than the limit is placed
  alone in its own batch and left for Apex to accept or reject (never dropped,
  never an empty batch — `planApexBatches` line 214).

## Result protocol — `SETUP_RESULT_JSON:`

Each import batch emits exactly one machine-readable debug line:
`SETUP_RESULT_JSON:` followed by a JSON array of `{ ref, id }` (success) or
`{ ref, err }` (failure). Parse it as `parseApexInsertResults` does (134-183):

1. Find the `SETUP_RESULT_JSON:` marker; take the rest of that line up to the
   first newline.
2. **A missing or unparseable marker is a HARD FAILURE** — never read it as
   "0 errors". A truncated log line must abort the import, not let a partial
   insert look successful (lines 139-160, 1743-1748).
3. If any entry has `err`, print up to 5 of them and abort the step
   (lines 1749-1754).
4. On success with `saveRefs: true`, add each `{ref -> id}` to `refMap` for later
   entries (lines 1756-1757).

## Failure handling

- `sf apex run` non-zero AND output lacks `Compiled successfully` → the Apex
  failed to run; surface stderr and abort (lines 1738-1741).
- Any parsed record error → abort the whole data step (do not continue to the
  next sobject with a half-loaded parent).
