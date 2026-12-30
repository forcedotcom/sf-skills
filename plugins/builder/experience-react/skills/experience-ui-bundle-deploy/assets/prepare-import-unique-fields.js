/*
 * Optional pre-import step: make re-runs idempotent by giving records a stable,
 * unique key so a fresh import can be reconciled against a prior run instead of
 * creating duplicates. Runs before the delete/import cycle when present.
 *
 * Reads each data file listed in data-plan.json, ensures every record has a
 * deterministic external key derived from a natural field, and writes the files
 * back in place.
 *
 * CUSTOMIZATION REQUIRED: Update the keyField mapping below based on the actual
 * sobjects in your data-plan.json and their natural unique fields. Common patterns:
 *   - Standard objects: Account/Contact/Lead → Name/Email
 *   - Custom objects: use a required text field that's naturally unique
 *   - Skip sobjects that lack a suitable natural key (leave them out of the map)
 *
 * Usage:
 *   cd data/
 *   node prepare-import-unique-fields.js
 *
 * Or copy this script to the project's data/ directory and run it from there.
 */
const { readFileSync, writeFileSync, realpathSync } = require('fs');
const { join, resolve, relative, isAbsolute, sep } = require('path');

const dataDir = realpathSync(__dirname);
const plan = JSON.parse(readFileSync(join(dataDir, 'data-plan.json'), 'utf8'));

// Plan-supplied file names are untrusted: resolve and confirm the real path
// stays inside dataDir (blocks ../ traversal, absolute paths and symlinks).
function safeDataPath(file) {
  if (typeof file !== 'string' || !file.endsWith('.json')) {
    throw new Error(`Refusing data file ${JSON.stringify(file)}: must be a string ending in .json`);
  }
  let target;
  try {
    target = realpathSync(resolve(dataDir, file));
  } catch (e) {
    if (e && e.code === 'ENOENT') throw new Error(`data file not found: ${file}`);
    throw e;
  }
  const rel = relative(dataDir, target);
  if (rel === '..' || rel.startsWith(`..${sep}`) || isAbsolute(rel)) {
    throw new Error(`Refusing data file '${file}': resolves outside the data directory`);
  }
  return target;
}

// CUSTOMIZE THIS: Map each sobject to its natural unique field.
// Only sobjects listed here will get UniqueKey__c stamped.
const keyField = { Account: 'Name', Contact: 'Email' };

// Resolve/validate EVERY path first so a refused file causes no partial writes.
const jobs = [];
for (const entry of plan) {
  const field = keyField[entry.sobject];
  if (!field) continue;
  for (const file of entry.files) {
    jobs.push({ entry, field, path: safeDataPath(file) });
  }
}

for (const { entry, field, path } of jobs) {
  const doc = JSON.parse(readFileSync(path, 'utf8'));
  for (const record of doc.records) {
    if (record[field]) {
      record.UniqueKey__c = `${entry.sobject}:${record[field]}`.toLowerCase();
    }
  }
  writeFileSync(path, `${JSON.stringify(doc, null, 2)}\n`);
}
