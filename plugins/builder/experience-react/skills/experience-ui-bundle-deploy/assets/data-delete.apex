/*
 * Anonymous Apex — clean the rows THIS PLAN SEEDED for ONE sobject before re-import.
 *
 * Adapted from the reference org-setup.mjs data delete sweep (lines 1649-1659), but
 * SCOPED: the query is restricted to rows whose unique key field starts with the
 * plan's key prefix, so pre-existing / non-seed rows in the object are never touched.
 * Apply this template as-is; do NOT invent your own delete Apex, and do NOT remove
 * the WHERE scope.
 *
 * ORDER MATTERS: run one delete per sobject in REVERSE data-plan order (children
 * before parents) so foreign-key constraints don't block the delete. The import
 * runs in forward plan order; the delete runs in the reverse of that list.
 *
 * WHY allOrNone = false + a per-row result check + an opt-in purge:
 *   - Database.delete(recs, false) deletes what it can and SKIPS records that
 *     can't be deleted (e.g. a Contact still linked to a Case) instead of
 *     aborting the whole batch. Skips are NOT swallowed: every Database.DeleteResult
 *     is inspected, ok/failed rows are counted, and the totals are reported in the
 *     CLEANUP_RESULT_JSON marker so the caller can see exactly what was skipped.
 *   - The delete is a soft delete: rows go to the recycle bin and can be restored.
 *     Database.emptyRecycleBin (a PERMANENT purge) runs ONLY when <PURGE> is true,
 *     which needs its own explicit yes, separate from the delete approval. It frees
 *     the deleted rows' unique values so the next import doesn't collide, and only
 *     touches rows this run actually deleted (never skipped rows).
 *   - There is NO blanket try/catch. An unexpected exception (bad field name, no
 *     access, etc.) must fail the run loudly, not look like a clean slate.
 *
 * OUTPUT MARKER (parse the |DEBUG| line, see references/data-import.md):
 *   CLEANUP_RESULT_JSON {"sobject":"<SObject>","found":N,"deleted":N,"skipped":N,"purged":N}
 *   found   = rows matched by the scoped query (capped at LIMIT 5000 (delete + emptyRecycleBin both count against the 10,000 DML-row limit))
 *   deleted = rows actually deleted (soft delete, still in the recycle bin)
 *   skipped = rows that could not be deleted (found - deleted)
 *   purged  = deleted rows permanently purged from the recycle bin (0 unless <PURGE> is true)
 * A missing marker is a failure, never "0 skipped". skipped > 0 means seed rows
 * (and their unique values) still exist.
 *
 * HOW TO FILL THIS IN:
 *   <SObject>    = the object API name.
 *   <KEY_FIELD>  = the unique key field the plan stamps on its rows (e.g. UniqueKey__c,
 *                  as set by prepare-import-unique-fields.js).
 *   <KEY_PREFIX> = the plan's key prefix for this sobject (e.g. 'account:' — the
 *                  lower-cased sobject name plus ':' as stamped by
 *                  prepare-import-unique-fields.js). Use the exact prefix the plan's
 *                  rows carry; never an empty string.
 *   <PURGE>      = false, unless the user separately answered yes to permanently
 *                  purging the deleted rows (approval to clean is not approval to purge).
 *   Validate <SObject> and <KEY_FIELD> against ^[A-Za-z0-9_]+$ — letters, digits, and
 *   underscores only (validateApiName, org-setup-utils.mjs 106-116) — FIRST, since
 *   they are interpolated into a dynamic SOQL string; reject a malformed name as a
 *   fixture bug, never pass it through. <KEY_PREFIX> is passed as a bind variable
 *   (not concatenated into SOQL), but still reject a value containing ' \ % or a
 *   control char, or a blank value. '_' is escaped as '\_' in the LIKE pattern.
 */

String keyPrefix = '<KEY_PREFIX>';
Boolean purge = <PURGE>;
if (String.isBlank(keyPrefix)) {
  throw new IllegalArgumentException('KEY_PREFIX must not be empty');
}
if (keyPrefix.contains('%')) {
  throw new IllegalArgumentException('KEY_PREFIX must not contain %');
}
String likePattern = keyPrefix.replace('_', '\\_') + '%';
List<sObject> recs = Database.query(
  'SELECT Id FROM <SObject> WHERE <KEY_FIELD> LIKE :likePattern LIMIT 5000'
);
Integer found = recs.size();
Integer deleted = 0;
Integer skipped = 0;
Integer purged = 0;
if (!recs.isEmpty()) {
  List<Database.DeleteResult> results = Database.delete(recs, false);
  List<sObject> deletedRecs = new List<sObject>();
  for (Integer i = 0; i < results.size(); i++) {
    if (results[i].isSuccess()) {
      deleted++;
      deletedRecs.add(recs[i]);
    } else {
      skipped++;
    }
  }
  if (purge && !deletedRecs.isEmpty()) {
    Database.emptyRecycleBin(deletedRecs);
    purged = deletedRecs.size();
  }
}
System.debug('CLEANUP_RESULT_JSON {"sobject":"<SObject>","found":' + found
  + ',"deleted":' + deleted + ',"skipped":' + skipped + ',"purged":' + purged + '}');
