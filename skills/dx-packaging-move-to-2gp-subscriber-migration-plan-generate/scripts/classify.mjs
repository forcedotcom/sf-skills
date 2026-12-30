#!/usr/bin/env node
// Sorts subscriber orgs into migration groups. Pure logic: reads state.json, makes no org calls.
//
// Usage: node classify.mjs --state <state.json>
import { readFileSync } from 'node:fs';
import { parseArgs } from 'node:util';
import { id15, isMain } from './lib/sf.mjs';
import { compareVersions, formatVersion } from './lib/versions.mjs';

// VERIFY: PackagePushJob status values for jobs that haven't finished yet.
const OPEN_PUSH_STATUSES = new Set(['Created', 'Pending', 'InProgress']);

export const GROUPS = [
  'migrated',        // already on the 2GP version
  'scheduled',       // a push migration is scheduled or in progress
  'sandboxReady',    // sandbox on the converted 1GP version
  'productionReady', // any non-sandbox org (production, trial, demo, free) on the converted 1GP version
  'behind',          // on an older 1GP version: upgrade to the converted version first
  'ahead',           // on a newer 1GP version: migrate after that version is converted
  'unknownVersion',  // installed version couldn't be matched to a 1GP version
];
// Orgs that uninstalled the package or are inactive can't migrate, so they're left out of every group.
// An org with the 2GP version installed and active is migrated, whatever its 1GP record says. An org with
// the 2GP version installed but inactive is left out. If the 2GP version was uninstalled, the 1GP record
// decides: an old 2GP record doesn't hide a current 1GP install.

const isEligible = (sub) => sub.installedStatus === 'i' && sub.orgStatus !== 'Inactive';

// The subscriber summary: one row per group, with a plain label. The plan's section 2 and the counts
// table the agent shows in chat both come from here, so they always match. `next` is for chat, before
// the plan exists; `planNext` is for the plan file, which can point to its own steps and sections.
export const SUMMARY_ROWS = [
  { group: 'migrated', label: 'Already migrated to 2GP', next: 'Nothing. These orgs are done.', planNext: 'Nothing. These orgs are done.' },
  { group: 'scheduled', label: 'Push migration scheduled or in progress', next: 'Wait for the push to finish.', planNext: 'Wait for the push to finish (see section 3).' },
  { group: 'sandboxReady', label: 'Sandboxes ready to migrate', next: 'Migrated first, in the sandbox waves.', planNext: 'Migrate in step A.' },
  {
    group: 'productionReady',
    label: 'Production orgs ready to migrate (includes trial and demo orgs)',
    next: 'Migrated after the sandboxes are tested, in the production waves.',
    planNext: 'Migrate in step C.',
  },
  { group: 'behind', label: 'On an older 1GP version', next: (v) => `Upgrade to ${v}, then run the skill again.`, planNext: (v) => `Upgrade to ${v}, then run the skill again.` },
  { group: 'ahead', label: 'On a newer 1GP version', next: 'Migrate later, after that version is converted.', planNext: 'Migrate after that version is converted (see section 5).' },
  { group: 'unknownVersion', label: 'Installed version couldn\'t be matched', next: 'Check the installed version.', planNext: 'Check the installed version (see section 5).' },
];

// Rows of { group, label, orgs, next } for the given counts. `forPlan` picks the plan file's wording.
export function summaryRows(counts, convertedVersion, { forPlan = false } = {}) {
  return SUMMARY_ROWS.map((row) => {
    const next = forPlan ? row.planNext : row.next;
    return { group: row.group, label: row.label, orgs: counts[row.group], next: typeof next === 'function' ? next(convertedVersion) : next };
  });
}

export const isSandbox = (org) => org.orgType === 'Sandbox';

// This version of the skill covers push migration only, which needs a security-reviewed package.
export const NOT_SECURITY_REVIEWED_MESSAGE = 'This version of the skill supports only security-reviewed packages, which migrate subscribers '
  + 'with push migration. Your converted 2GP package version isn\'t security reviewed. Support for packages that aren\'t '
  + 'security reviewed is coming soon, in the next version of the skill.';

export function assertSecurityReviewed(state) {
  if (state.securityReviewed !== true) throw new Error(NOT_SECURITY_REVIEWED_MESSAGE);
}

export function classify(state) {
  assertSecurityReviewed(state);
  const versionsById = new Map(state.packageVersions.map((v) => [id15(v.id), v]));
  // An org's 2GP record. If the org has more than one, an installed and active record wins, then an
  // installed one, so the result doesn't depend on the order the records came back in.
  const rank = (sub) => (isEligible(sub) ? 2 : sub.installedStatus === 'i' ? 1 : 0);
  const migratedByKey = new Map();
  for (const sub of state.migratedSubscribers ?? []) {
    const key = id15(sub.orgKey);
    if (!migratedByKey.has(key) || rank(sub) > rank(migratedByKey.get(key))) migratedByKey.set(key, sub);
  }

  const latestJobByKey = new Map();
  for (const job of state.pushJobs ?? []) {
    const key = id15(job.orgKey);
    const previous = latestJobByKey.get(key);
    if (!previous || job.lastModified > previous.lastModified) latestJobByKey.set(key, job);
  }

  const groups = Object.fromEntries(GROUPS.map((g) => [g, []]));
  const seen = new Set();

  for (const sub of state.subscribers) {
    const key = id15(sub.orgKey);
    if (seen.has(key)) continue;
    seen.add(key);

    // An installed 2GP record decides: migrated below, or left out as inactive. Only an uninstalled 2GP
    // record lets the 1GP record decide.
    const migrated = migratedByKey.get(key);
    if (migrated?.installedStatus === 'i') continue;

    const version = versionsById.get(id15(sub.versionId));
    const job = latestJobByKey.get(key);
    const entry = toEntry(sub, version ? formatVersion(version) : null, job);

    // Eligibility comes before the push job check, so an org that uninstalled the package or went inactive
    // after a push was scheduled isn't counted as scheduled.
    // VERIFY: an org with a push migration in progress still shows InstalledStatus 'i' on the 1GP side.
    if (!isEligible(sub)) {
      continue;
    } else if (job && OPEN_PUSH_STATUSES.has(job.status)) {
      groups.scheduled.push(entry);
    } else if (!version) {
      groups.unknownVersion.push(entry);
    } else {
      const cmp = compareVersions(version, state.convertedVersion);
      if (cmp === 0) (isSandbox(sub) ? groups.sandboxReady : groups.productionReady).push(entry);
      else (cmp < 0 ? groups.behind : groups.ahead).push(entry);
    }
  }

  // Migrated orgs count only while the 2GP version is installed and the org is active. They may no longer be
  // listed against the 1GP package, or may still show there as uninstalled.
  for (const [key, sub] of migratedByKey) {
    if (isEligible(sub)) groups.migrated.push(toEntry(sub, state.version2gp.name ?? null, latestJobByKey.get(key)));
  }

  for (const list of Object.values(groups)) {
    list.sort((a, b) => (a.orgName ?? '').localeCompare(b.orgName ?? '') || a.orgKey.localeCompare(b.orgKey));
  }

  const counts = Object.fromEntries(GROUPS.map((g) => [g, groups[g].length]));
  counts.sandboxBehind = groups.behind.filter(isSandbox).length;
  counts.productionBehind = counts.behind - counts.sandboxBehind;

  return { groups, counts };
}

function toEntry(sub, version, job) {
  const entry = {
    orgKey: sub.orgKey,
    orgName: sub.orgName,
    orgType: sub.orgType,
    orgStatus: sub.orgStatus,
    instance: sub.instance,
    version,
  };
  if (job) entry.lastPushStatus = job.status;
  return entry;
}

if (isMain(import.meta.url)) {
  try {
    const { values } = parseArgs({ options: { state: { type: 'string' } } });
    if (!values.state) throw new Error('--state is required.');
    const state = JSON.parse(readFileSync(values.state, 'utf8'));
    const { counts } = classify(state);
    const convertedVersion = formatVersion(state.convertedVersion);
    console.log(JSON.stringify({
      convertedVersion,
      // Show this to the partner as a Group | Orgs | What happens next table.
      summary: summaryRows(counts, convertedVersion).map(({ label, orgs, next }) => ({ group: label, orgs, next })),
      counts,
    }, null, 2));
  } catch (err) {
    console.error(JSON.stringify({ error: err.message }, null, 2));
    process.exit(1);
  }
}
