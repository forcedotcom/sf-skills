#!/usr/bin/env node
// Generates the complete step-wise migration plan from state.json. Makes no org calls.
//
// Usage:
//   node plan.mjs --state <state.json> [--push-limit N] [--case-threshold-waves N] [--out <plan file>]
//
// --push-limit defaults to 5. Writes the plan as Markdown to the standard plan file
// (2gp-migration-plan.md in the current directory) unless --out is given, replacing any plan
// from an earlier run, and prints a JSON summary. Each wave's org IDs go in their own file in a folder
// named after the plan file (2gp-migration-plan-waves/ for the standard plan file), next to the plan.
// The wave's push command reads that file with --org-file.
// Push migration only: refuses state for a package that isn't security reviewed.
import { existsSync, lstatSync, mkdirSync, readdirSync, readFileSync, realpathSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { parseArgs } from 'node:util';
import { classify, isSandbox, summaryRows } from './classify.mjs';
import { id15, isMain } from './lib/sf.mjs';
import { formatVersion, parseWholeNumber } from './lib/versions.mjs';

export const PLAN_FILE = '2gp-migration-plan.md';
// Folder for a plan's wave files, next to the plan and named after it, so plans written with different
// --out names in one folder don't share wave files. Paths in the plan are relative to the plan's folder.
export const wavesDirFor = (planFile) => `${basename(planFile).replace(/\.md$/i, '')}-waves`;
export const WAVES_DIR = wavesDirFor(PLAN_FILE);
const WAVE_FILE = /^(sandbox|production)-wave-\d+\.csv$/;
// Names the plan file that owns a waves folder. Plan files whose names differ only by ".md" or by case
// (plan.md, plan, plan.MD) share a folder name, so a plan only replaces wave files in a folder it owns.
export const WAVES_OWNER_FILE = '.plan-file';
// Production orgs migrate trial orgs first, then demo, then active. Any other status (such as Free) goes last.
export const PRODUCTION_STATUS_ORDER = ['Trial', 'Demo', 'Active'];
export const DEFAULT_PUSH_LIMIT = 5;
// Recommend asking for a higher limit when production migration needs more than this many waves.
// VERIFY: agree the threshold with the Packaging team.
export const DEFAULT_CASE_THRESHOLD_WAVES = 10;
// Upper bounds for --push-limit and --case-threshold-waves. Far above any real value; they stop a typo
// from becoming a number that rounds or prints as null.
export const MAX_PUSH_LIMIT = 100_000;
export const MAX_CASE_THRESHOLD_WAVES = 100_000;

export function buildPlan(state, {
  pushLimit = DEFAULT_PUSH_LIMIT, pushLimitSource = 'default', caseThresholdWaves = DEFAULT_CASE_THRESHOLD_WAVES, wavesDir = WAVES_DIR,
} = {}) {
  const { groups, counts } = classify(state); // throws if the package isn't security reviewed

  const sandbox = {
    ready: groups.sandboxReady,
    scheduled: groups.scheduled.filter(isSandbox),
    behind: groups.behind.filter(isSandbox),
    migrated: groups.migrated.filter(isSandbox),
    // Sandboxes that can't migrate to this version yet. They keep step A open; section 5 lists them.
    notYet: [...groups.ahead, ...groups.unknownVersion].filter(isSandbox),
  };
  const production = {
    ready: byProductionStatus(groups.productionReady),
    scheduled: groups.scheduled.filter((o) => !isSandbox(o)),
    behind: groups.behind.filter((o) => !isSandbox(o)),
    migrated: groups.migrated.filter((o) => !isSandbox(o)),
  };

  const sandboxRemaining = sandbox.ready.length + sandbox.scheduled.length + sandbox.behind.length + sandbox.notYet.length;
  let sandboxStatus;
  if (sandboxRemaining > 0) sandboxStatus = 'in-progress';
  else if (sandbox.migrated.length > 0) sandboxStatus = 'complete';
  else sandboxStatus = 'no-sandboxes';

  // Behind orgs aren't in the waves: they join a later plan once they're on the converted version.
  const productionWaves = chunk(production.ready, pushLimit);
  const sandboxWaves = chunk(sandbox.ready, pushLimit);

  return {
    generatedAt: new Date().toISOString(),
    fetchedAt: state.fetchedAt,
    package: state.package,
    version2gp: state.version2gp,
    convertedVersion: formatVersion(state.convertedVersion),
    devhub: state.devhub,
    pushLimit,
    pushLimitSource,
    wavesDir,
    counts,
    groups,
    sandbox: {
      ...sandbox,
      status: sandboxStatus,
      waves: sandboxWaves,
      waveFiles: waveFiles(sandboxWaves, 'sandbox', wavesDir),
    },
    production: {
      ...production,
      waves: productionWaves,
      waveFiles: waveFiles(productionWaves, 'production', wavesDir),
    },
    recommendLimitCase: productionWaves.length > caseThresholdWaves,
    caseThresholdWaves,
    warnings: state.warnings ?? [],
  };
}

// Stable sort: orgs keep their name order within each status.
function byProductionStatus(orgs) {
  const rank = (o) => {
    const i = PRODUCTION_STATUS_ORDER.indexOf(o.orgStatus);
    return i < 0 ? PRODUCTION_STATUS_ORDER.length : i;
  };
  return [...orgs].sort((a, b) => rank(a) - rank(b));
}

const waveFiles = (waves, kind, dir) => waves.map((_, i) => `${dir}/${kind}-wave-${i + 1}.csv`);

// Throws, before anything is written or deleted, if the waves folder belongs to a different plan file.
// A folder with wave files but no owner file was written before owner files existed: it's taken as this
// plan's only when no other plan file next to it maps to the same folder.
// The folder must be a real folder next to the plan. A symlink or junction could lead to another plan's
// folder, whose owner file names a plan with the same file name, so it's refused.
export function assertOwnsWavesDir(plan, planDir, planFile) {
  const dir = join(planDir, plan.wavesDir);
  let link;
  try {
    link = lstatSync(dir);
  } catch (err) {
    if (err.code === 'ENOENT') return; // no folder yet
    throw err;
  }
  if (link.isSymbolicLink() || !link.isDirectory() || realpathSync(dir) !== join(realpathSync(planDir), plan.wavesDir)) {
    throw new Error(`${plan.wavesDir}/ next to the plan isn't a plain folder (it's a link or a file), so it could hold another plan's wave files. `
      + `Nothing was written. Remove or rename ${plan.wavesDir}, or write the plan in another folder.`);
  }
  const odd = readdirSync(dir).find((name) => {
    if (!WAVE_FILE.test(name) && name !== WAVES_OWNER_FILE) return false;
    const entry = lstatSync(join(dir, name));
    return !entry.isFile() && !entry.isSymbolicLink();
  });
  if (odd) {
    throw new Error(`${plan.wavesDir}/${odd} isn't a file. Nothing was written. Remove it, or write the plan in another folder.`);
  }
  const ownerPath = join(dir, WAVES_OWNER_FILE);
  // Only the line break is removed: a plan file name can start or end with a space.
  let owner = existsSync(ownerPath) ? readFileSync(ownerPath, 'utf8').replace(/\r?\n$/, '') || null : null;
  if (owner === null && readdirSync(dir).some((name) => WAVE_FILE.test(name))) {
    const sameFolder = (name) => name !== planFile && wavesDirFor(name).toLowerCase() === plan.wavesDir.toLowerCase();
    owner = readdirSync(planDir).find(sameFolder) ?? null;
  }
  if (owner !== null && owner !== planFile && !sameFile(join(planDir, owner), join(planDir, planFile))) {
    throw new Error(`The wave files folder ${plan.wavesDir}/ belongs to the plan file ${owner}, not ${planFile}. `
      + 'Nothing was written. Use a --out name that differs by more than ".md" or letter case, or write the plan in another folder.'
      + (existsSync(join(planDir, owner)) ? '' : ` If ${owner} was deleted on purpose, delete the ${plan.wavesDir}/ folder and run again.`));
  }
}

// True when both paths name one existing file, as plan.md and Plan.md do on a case-insensitive disk.
function sameFile(a, b) {
  try {
    const [x, y] = [statSync(a), statSync(b)];
    return x.dev === y.dev && x.ino === y.ino;
  } catch (err) {
    if (err.code === 'ENOENT') return false;
    throw err;
  }
}

// Writes one file per wave: one 15-character org ID per line, no header, which is the format
// `sf package push-upgrade schedule --org-file` reads. Removes this plan's wave files from earlier runs first.
// planFile: the plan file's name, recorded as the folder's owner.
export function writeWaveFiles(plan, planDir, planFile = PLAN_FILE) {
  assertOwnsWavesDir(plan, planDir, planFile);
  const dir = join(planDir, plan.wavesDir);
  mkdirSync(dir, { recursive: true });
  // Removed first, so a link in its place is replaced instead of written through.
  rmSync(join(dir, WAVES_OWNER_FILE), { force: true });
  writeFileSync(join(dir, WAVES_OWNER_FILE), `${planFile}\n`);
  // Links are removed, not followed. Anything else that isn't a file (a folder with a wave file's name)
  // was checked for before anything was written.
  for (const name of readdirSync(dir)) if (WAVE_FILE.test(name)) rmSync(join(dir, name));
  const written = [];
  for (const section of [plan.sandbox, plan.production]) {
    section.waves.forEach((wave, i) => {
      writeFileSync(join(planDir, section.waveFiles[i]), `${wave.map((o) => id15(o.orgKey)).join('\n')}\n`);
      written.push(section.waveFiles[i]);
    });
  }
  return written;
}

// wavesDir: absolute path of the wave files folder, shown in the overview when given.
export function renderMarkdown(plan, { wavesDir } = {}) {
  const out = [];
  const add = (...lines) => out.push(...lines);
  const { package: pkg, counts } = plan;
  const pkgLabel = pkg.namespace ? `${pkg.name} (${pkg.namespace})` : pkg.name;

  add(`# 1GP → 2GP subscriber migration plan: ${pkgLabel}`, '');
  add('> This plan is a snapshot of the latest status. Each run of the skill replaces it with an updated plan.');
  add('> It contains your subscribers\' org names and IDs. Keep it private and don\'t commit it to source control.', '');

  // 1. Overview
  add('## 1. Overview', '');
  add('| Item | Value |', '|---|---|');
  add(`| 1GP package | ${cell(pkg.name)} |`);
  if (pkg.namespace) add(`| Namespace | ${cell(pkg.namespace)} |`);
  add(`| 1GP package ID | \`${pkg.id}\` |`);
  add(`| Converted 1GP version | ${plan.convertedVersion} |`);
  add(`| 2GP package version | ${cell(plan.version2gp.name ?? '')} |`);
  add(`| 2GP package version ID | \`${plan.version2gp.id}\` |`);
  add(`| Dev Hub | ${cell(plan.devhub)} |`);
  add('| Migration method | Push migration (your package is security reviewed) |');
  add(`| Daily push migration limit | ${plan.pushLimit}${plan.pushLimitSource === 'default' ? ' (default)' : ''} |`);
  add(`| Wave files | \`${wavesDir ?? `${plan.wavesDir}/`}\` (${plan.sandbox.waves.length + plan.production.waves.length} file(s), listed in section 4) |`);
  add(`| Status fetched | ${plan.fetchedAt} |`);
  add(`| Plan generated | ${plan.generatedAt} |`, '');
  add('> **Note:** Push migration only works if the package is security reviewed. If a push fails with');
  add('> "Specify a package that has passed the AppExchange security review.", contact Salesforce Partner Support.', '');

  // 2. Subscriber summary
  add('## 2. Subscriber summary', '');
  add('| Group | Orgs | What happens next |', '|---|---|---|');
  for (const row of summaryRows(counts, plan.convertedVersion, { forPlan: true })) add(`| ${row.label} | ${row.orgs} | ${row.next} |`);
  add('');

  // 3. Things to check first
  add('## 3. Things to check first', '');
  if (!plan.warnings.length && !plan.groups.scheduled.length) add('None.', '');
  if (plan.warnings.length) {
    add('### Warnings', '');
    for (const w of plan.warnings) add(`- ${w}`);
    add('');
  }
  if (plan.groups.scheduled.length) {
    add('### Push migrations already scheduled or in progress', '');
    add('These orgs aren\'t included in the steps below. Check their status with `sf package push-upgrade report`.', '');
    add(orgTable(plan.groups.scheduled, { status: true }), '');
  }

  // 4. Migration steps
  add('## 4. Migration steps', '');
  renderWaveSummary(add, plan);

  add('### Step A: Sandbox migration', '');
  add(`**Status:** ${{ 'in-progress': 'To do', complete: 'Complete', 'no-sandboxes': 'No sandbox subscribers found' }[plan.sandbox.status]}`, '');
  if (plan.sandbox.status === 'no-sandboxes') {
    add(`None of your subscribers' sandboxes are on version ${plan.convertedVersion}. Before migrating production orgs, migrate at least one sandbox first,`);
    add(`for example a sandbox you own with version ${plan.convertedVersion} installed, or a customer sandbox. Then run the skill again.`, '');
  } else if (plan.sandbox.status === 'complete') {
    add(`All ${plan.sandbox.migrated.length} sandbox subscriber(s) have migrated. Go on to step B.`, '');
  }
  if (plan.sandbox.notYet.length) {
    const next = plan.sandbox.migrated.length
      ? 'In the meantime, you can test in the sandboxes that have migrated (step B).'
      : 'Before migrating production orgs, migrate at least one sandbox first.';
    add(`${plan.sandbox.notYet.length} sandbox(es) can't migrate to this 2GP version yet (see section 5). ${next}`, '');
  }
  renderMigrationOrgs(add, plan, plan.sandbox, 'sandbox');
  renderBehind(add, plan, plan.sandbox.behind, 'sandbox');

  add('### Step B: Testing', '');
  add('After the sandbox migrations finish, test your application in the migrated sandboxes.');
  add('Make sure nothing is broken and everything works as expected before you migrate any production orgs.', '');

  add('### Step C: Production org migration', '');
  add('Start this step only after your testing in step B is complete.', '');
  if (!plan.production.ready.length) add('No production orgs are ready to migrate right now.', '');
  else add('Production orgs are migrated in this order: trial orgs first, then demo orgs, then active orgs. Orgs with any other status, such as free orgs, come last.', '');
  renderMigrationOrgs(add, plan, plan.production, 'production');
  if (plan.recommendLimitCase) renderCaseDraft(add, plan);
  renderBehind(add, plan, plan.production.behind, 'production');

  add('### Next: Move to 2GP finalization', '');
  add('Once you\'ve tested enough in the migrated subscriber orgs and you\'re confident nothing is breaking,');
  add('use the move-to-2GP skill (dx-packaging-move-to-2gp-migrate) to finalize the move to 2GP.', '');

  // 5. Orgs that can't migrate yet
  add('## 5. Orgs that can\'t migrate to this 2GP version yet', '');
  if (!plan.groups.ahead.length && !plan.groups.unknownVersion.length) add('None.', '');
  if (plan.groups.ahead.length) {
    add(`### On a newer 1GP version than ${plan.convertedVersion}`, '');
    add('These orgs can migrate later, after you convert the 1GP version they\'re on.', '');
    add(orgTable(plan.groups.ahead, { version: true }), '');
  }
  if (plan.groups.unknownVersion.length) {
    add('### Installed version couldn\'t be matched', '');
    add('Check these orgs\' installed version in your packaging org, then run the skill again.', '');
    add(orgTable(plan.groups.unknownVersion), '');
  }

  return out.join('\n');
}

function renderMigrationOrgs(add, plan, section, kind) {
  if (!section.ready.length) return;
  const Kind = kind === 'sandbox' ? 'Sandbox' : 'Production';
  add(`**Orgs to migrate:** ${section.ready.length}, in ${section.waves.length} wave(s) of up to ${plan.pushLimit} (your daily push migration limit).`, '');
  add(`Each wave's org IDs are in its own file in \`${plan.wavesDir}/\`, and the wave's command reads them from that file.`);
  add('Run the commands yourself, from the folder that contains this plan. Each command prints a push request ID. Check progress with:', '');
  add('```bash', `sf package push-upgrade report --push-request-id <push request ID> --target-dev-hub ${plan.devhub}`, '```', '');
  section.waves.forEach((wave, i) => {
    add(`#### ${Kind} wave ${i + 1}: ${wave.length} org(s)`, '');
    add(`Org file: \`${section.waveFiles[i]}\``, '');
    add(orgTable(wave), '');
    add('```bash', pushCommand(plan, section.waveFiles[i]), '```', '');
  });
}

function renderWaveSummary(add, plan) {
  add('### Waves at a glance', '');
  const rows = [
    ...plan.sandbox.waves.map((wave, i) => ['A', `Sandbox wave ${i + 1}`, plan.sandbox.waveFiles[i], wave]),
    ...plan.production.waves.map((wave, i) => ['C', `Production wave ${i + 1}`, plan.production.waveFiles[i], wave]),
  ];
  if (!rows.length) {
    add('No waves right now: no orgs are ready to migrate.', '');
    return;
  }
  add('Run the waves in this order. Each wave fits within your daily push migration limit. Paths are relative to the folder that contains this plan.', '');
  add('| Order | Step | Wave | Wave file | Orgs | What the wave contains |', '|---|---|---|---|---|---|');
  rows.forEach(([step, name, file, wave], i) => add(`| ${i + 1} | ${step} | ${name} | \`${file}\` | ${wave.length} | ${cell(describeWave(wave))} |`));
  add('');
}

// For example "2 Production (Trial), 1 Production (Active)", in wave order.
function describeWave(wave) {
  const counts = new Map();
  for (const o of wave) {
    const key = `${o.orgType ?? 'Unknown type'} (${o.orgStatus ?? 'unknown status'})`;
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  return [...counts].map(([key, n]) => `${n} ${key}`).join(', ');
}

function renderBehind(add, plan, orgs, kind) {
  if (!orgs.length) return;
  const one = orgs.length === 1;
  const what = kind === 'sandbox' ? (one ? 'sandbox' : 'sandboxes') : (one ? 'production org' : 'production orgs');
  add(`> **Note:** ${orgs.length} ${what} on an older 1GP version ${one ? 'isn\'t' : 'aren\'t'} included in this step. `
    + `${one ? 'It' : 'They'} can be migrated after ${one ? 'it\'s' : 'they\'re'} upgraded to 1GP version ${plan.convertedVersion}. `
    + `Run the skill again after upgrading ${one ? 'it' : 'them'}.`, '');
  add(`#### ${kind === 'sandbox' ? 'Sandboxes' : 'Production orgs'} on an older 1GP version`, '');
  add(orgTable(orgs, { version: true }), '');
}

function renderCaseDraft(add, plan) {
  add('#### Recommended: ask for a higher daily push migration limit', '');
  add(`At ${plan.pushLimit} orgs per wave, production migration needs ${plan.production.waves.length} waves.`);
  add('Consider filing a case with Salesforce Partner Support to raise your daily push migration limit. Draft case text:', '');
  add('```text');
  add(`Subject: Request to increase the daily push migration limit for ${plan.package.namespace ?? plan.package.name}`);
  add('');
  add(`Package: ${plan.package.name}${plan.package.namespace ? ` (namespace ${plan.package.namespace})` : ''}`);
  add(`1GP package ID: ${plan.package.id}`);
  add(`Converted 2GP package version ID: ${plan.version2gp.id}`);
  add(`Current daily push migration limit: ${plan.pushLimit}`);
  add(`Production orgs ready to migrate: ${plan.production.ready.length}`);
  add(`Sandbox migration: ${plan.sandbox.status === 'complete' ? 'complete' : 'in progress'}`);
  add('Requested daily limit: <your requested limit>');
  add('Reason: <your target completion date and any business reasons>');
  add('```', '');
  add('When the limit is raised, run the skill again and give it the new limit.', '');
}

function pushCommand(plan, orgFile) {
  return [
    'sf package push-upgrade schedule \\',
    `  --package ${plan.version2gp.id} \\`,
    '  --migrate-to-2gp \\',
    `  --org-file "${orgFile}" \\`,
    '  --start-time "<start time in UTC, as YYYY-MM-DDTHH:MM:SSZ>" \\',
    `  --target-dev-hub ${plan.devhub}`,
  ].join('\n');
}

function orgTable(orgs, { version = false, status = false } = {}) {
  const headers = ['Org name', 'Org ID', 'Org type', 'Org status', 'Instance'];
  if (version) headers.push('Installed 1GP version');
  if (status) headers.push('Push status');
  const rows = orgs.map((o) => {
    const row = [o.orgName, o.orgKey, o.orgType, o.orgStatus, o.instance];
    if (version) row.push(o.version ?? 'unknown');
    if (status) row.push(o.lastPushStatus ?? '');
    return `| ${row.map(cell).join(' | ')} |`;
  });
  return [`| ${headers.join(' | ')} |`, `|${headers.map(() => '---').join('|')}|`, ...rows].join('\n');
}

const cell = (value) => String(value ?? '').replace(/\|/g, '\\|').replace(/\r?\n/g, ' ');

function chunk(list, size) {
  const chunks = [];
  for (let i = 0; i < list.length; i += size) chunks.push(list.slice(i, i + size));
  return chunks;
}

if (isMain(import.meta.url)) {
  try {
    const { values } = parseArgs({
      options: {
        state: { type: 'string' },
        'push-limit': { type: 'string' },
        'case-threshold-waves': { type: 'string' },
        out: { type: 'string' },
      },
    });
    if (!values.state) throw new Error('--state is required.');

    let pushLimit = DEFAULT_PUSH_LIMIT;
    let pushLimitSource = 'default';
    // Whole numbers in plain digits only: Number() would also accept "0x10", "1e1", and " 7 ".
    if (values['push-limit'] !== undefined) {
      pushLimit = parseWholeNumber(values['push-limit'], { min: 1, max: MAX_PUSH_LIMIT });
      if (pushLimit === null) throw new Error(`--push-limit must be a whole number from 1 to ${MAX_PUSH_LIMIT} (got "${values['push-limit']}").`);
      pushLimitSource = 'input';
    }
    let caseThresholdWaves = DEFAULT_CASE_THRESHOLD_WAVES;
    if (values['case-threshold-waves'] !== undefined) {
      caseThresholdWaves = parseWholeNumber(values['case-threshold-waves'], { min: 0, max: MAX_CASE_THRESHOLD_WAVES });
      if (caseThresholdWaves === null) throw new Error(`--case-threshold-waves must be a whole number from 0 to ${MAX_CASE_THRESHOLD_WAVES}.`);
    }

    const state = JSON.parse(readFileSync(values.state, 'utf8'));
    const outPath = resolve(values.out ?? PLAN_FILE);
    // The plan quotes wave file paths in its commands, so the name can't contain characters that break the quotes.
    if (/["`$\\\r\n]/.test(basename(outPath))) throw new Error('--out file name can\'t contain ", `, $, \\, or line breaks.');
    // A link in the plan's place would be written through, to wherever it points.
    let existing = null;
    try { existing = lstatSync(outPath); } catch (err) { if (err.code !== 'ENOENT') throw err; /* no plan file yet */ }
    if (existing && !existing.isFile()) throw new Error(`${outPath} isn't a plain file (it's a link or a folder). Nothing was written. Remove it, or use another --out.`);
    const plan = buildPlan(state, { pushLimit, pushLimitSource, caseThresholdWaves, wavesDir: wavesDirFor(outPath) });
    const waveFilePaths = writeWaveFiles(plan, dirname(outPath), basename(outPath));
    writeFileSync(outPath, renderMarkdown(plan, { wavesDir: join(dirname(outPath), plan.wavesDir) }));

    console.log(JSON.stringify({
      planPath: outPath,
      wavesDir: join(dirname(outPath), plan.wavesDir),
      waveFiles: waveFilePaths,
      waves: [
        ...plan.sandbox.waves.map((wave, i) => ({ step: 'A', file: plan.sandbox.waveFiles[i], orgs: wave.length, contains: describeWave(wave) })),
        ...plan.production.waves.map((wave, i) => ({ step: 'C', file: plan.production.waveFiles[i], orgs: wave.length, contains: describeWave(wave) })),
      ],
      pushLimit: plan.pushLimit,
      pushLimitSource: plan.pushLimitSource,
      counts: plan.counts,
      sandboxStatus: plan.sandbox.status,
      sandboxWaves: plan.sandbox.waves.length,
      productionWaves: plan.production.waves.length,
      recommendLimitCase: plan.recommendLimitCase,
      warnings: plan.warnings,
    }, null, 2));
  } catch (err) {
    console.error(JSON.stringify({ error: err.message }, null, 2));
    process.exit(1);
  }
}
