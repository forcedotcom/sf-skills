import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, delimiter, dirname, join } from 'node:path';
import { after, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { classify, GROUPS, NOT_SECURITY_REVIEWED_MESSAGE, summaryRows } from '../scripts/classify.mjs';
import { buildPlan, MAX_PUSH_LIMIT, PLAN_FILE, renderMarkdown, WAVES_DIR, WAVES_OWNER_FILE, wavesDirFor, writeWaveFiles } from '../scripts/plan.mjs';
import { assertOrgAlias, completeRecords, IncompleteQueryError, isMain, sf, SfError, windowsArgs } from '../scripts/lib/sf.mjs';
import { parseVersion, parseWholeNumber } from '../scripts/lib/versions.mjs';

const fixture = () => JSON.parse(readFileSync(new URL('./fixtures/state.json', import.meta.url), 'utf8'));
const names = (orgs) => orgs.map((o) => o.orgName);
// Real path of a new temp folder. On macOS os.tmpdir() is a symlink (/var -> /private/var), and the
// scripts print real paths, so expected paths must be built from the real path too.
// Every temp folder is removed after the tests.
const tempDirs = [];
const tmp = (prefix = 'plan-test-') => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), prefix)));
  tempDirs.push(dir);
  return dir;
};
after(() => tempDirs.forEach((dir) => rmSync(dir, { recursive: true, force: true })));
const scriptPath = (name) => fileURLToPath(new URL(`../scripts/${name}`, import.meta.url));
const skillDir = dirname(dirname(scriptPath('plan.mjs')));

test('sorts subscribers into groups', () => {
  const { groups, counts } = classify(fixture());
  assert.deepEqual(names(groups.migrated), ['Prod migrated', 'Sandbox migrated elsewhere']);
  assert.deepEqual(names(groups.scheduled), ['Prod scheduled']);
  assert.equal(counts.sandboxReady, 6);
  assert.deepEqual(names(groups.productionReady), ['Demo 1', 'Prod 1', 'Prod failed push', 'Trial 1']);
  assert.deepEqual(names(groups.behind), ['Prod old', 'Sandbox old']);
  assert.equal(counts.sandboxBehind, 1);
  assert.equal(counts.productionBehind, 1);
  assert.deepEqual(names(groups.ahead), ['Prod newer']);
  assert.deepEqual(names(groups.unknownVersion), ['Prod unknown']);
});

test('leaves uninstalled and inactive orgs out of every group', () => {
  const state = fixture();
  const excluded = state.subscribers.filter((s) => s.installedStatus !== 'i' || s.orgStatus === 'Inactive').map((s) => s.orgName);
  assert.equal(excluded.length, 2);
  const { groups } = classify(state);
  assert.equal(groups.notEligible, undefined);
  const all = Object.values(groups).flat().map((o) => o.orgName);
  for (const name of excluded) assert.ok(!all.includes(name));
  const md = renderMarkdown(buildPlan(state));
  for (const name of excluded) assert.ok(!md.includes(name));
});

test('includes trial and demo orgs in production migration', () => {
  const { groups } = classify(fixture());
  assert.ok(groups.productionReady.some((o) => o.orgStatus === 'Trial'));
  assert.ok(groups.productionReady.some((o) => o.orgStatus === 'Demo'));
});

test('production waves go trial, then demo, then active, by name within each status', () => {
  const state = fixture();
  state.subscribers.push(
    { ...state.subscribers.find((s) => s.orgName === 'Prod 1'), orgKey: '00D00000000PR90', orgName: 'Free 1', orgStatus: 'Free' },
    { ...state.subscribers.find((s) => s.orgName === 'Trial 1'), orgKey: '00D00000000PR91', orgName: 'A trial' },
  );
  const plan = buildPlan(state, { pushLimit: 2 });
  assert.deepEqual(names(plan.production.ready), ['A trial', 'Trial 1', 'Demo 1', 'Prod 1', 'Prod failed push', 'Free 1']);
  assert.deepEqual(plan.production.waves.map(names), [['A trial', 'Trial 1'], ['Demo 1', 'Prod 1'], ['Prod failed push', 'Free 1']]);
  const md = renderMarkdown(plan);
  assert.ok(md.includes('trial orgs first, then demo orgs, then active orgs'));
});

test('sandbox waves come before production waves', () => {
  const md = renderMarkdown(buildPlan(fixture()));
  const lastSandbox = md.lastIndexOf('#### Sandbox wave');
  const firstProduction = md.indexOf('#### Production wave');
  assert.ok(lastSandbox >= 0 && firstProduction > lastSandbox);
});

test('refuses a package that isn\'t security reviewed: support is coming in the next version', () => {
  const state = { ...fixture(), securityReviewed: false };
  assert.throws(() => classify(state), { message: NOT_SECURITY_REVIEWED_MESSAGE });
  assert.throws(() => buildPlan(state), { message: NOT_SECURITY_REVIEWED_MESSAGE });
  assert.ok(/coming soon, in the next version/.test(NOT_SECURITY_REVIEWED_MESSAGE));
  assert.ok(/supports only security-reviewed packages/.test(NOT_SECURITY_REVIEWED_MESSAGE));

  const dir = tmp();
  const statePath = join(dir, 'state.json');
  writeFileSync(statePath, JSON.stringify(state));
  for (const name of ['classify.mjs', 'plan.mjs']) {
    const script = scriptPath(name);
    const result = spawnSync(process.execPath, [script, '--state', statePath], { cwd: dir, encoding: 'utf8' });
    assert.equal(result.status, 1);
    assert.equal(JSON.parse(result.stderr).error, NOT_SECURITY_REVIEWED_MESSAGE);
  }
  assert.ok(!existsSync(join(dir, PLAN_FILE)));
  assert.ok(!existsSync(join(dir, WAVES_DIR)));
});

test('a failed push leaves the org ready to migrate again', () => {
  const org = classify(fixture()).groups.productionReady.find((o) => o.orgName === 'Prod failed push');
  assert.equal(org.lastPushStatus, 'Failed');
});

test('waves default to 5 orgs', () => {
  const plan = buildPlan(fixture());
  assert.equal(plan.pushLimit, 5);
  assert.equal(plan.pushLimitSource, 'default');
  assert.deepEqual(plan.sandbox.waves.map((w) => w.length), [5, 1]);
  assert.deepEqual(plan.production.waves.map((w) => w.length), [4]);
});

test('waves follow the given push limit', () => {
  const plan = buildPlan(fixture(), { pushLimit: 2, pushLimitSource: 'input' });
  assert.deepEqual(plan.sandbox.waves.map((w) => w.length), [2, 2, 2]);
  assert.deepEqual(plan.production.waves.map((w) => w.length), [2, 2]);
});

test('behind orgs get a note and their own table, but aren\'t in the waves', () => {
  const plan = buildPlan(fixture());
  const listed = [...plan.sandbox.waves.flat(), ...plan.production.waves.flat(), ...plan.sandbox.ready, ...plan.production.ready];
  assert.ok(!listed.some((o) => ['Prod old', 'Sandbox old'].includes(o.orgName)));
  const md = renderMarkdown(plan);
  assert.ok(md.includes('#### Sandboxes on an older 1GP version'));
  assert.ok(md.includes('#### Production orgs on an older 1GP version'));
  assert.ok(/\| Sandbox old \| 00D00000000SB07 \| Sandbox \| Active \| NA3 \| 2\.1\.0 \|/.test(md));
  assert.ok(/\| Prod old \| 00D00000000PR05 \| Production \| Active \| NA2 \| 2\.1\.0 \|/.test(md));
  // Not in any wave table: each name appears once, in its own table.
  assert.equal(md.split('Sandbox old').length - 1, 1);
  assert.equal(md.split('Prod old').length - 1, 1);
  assert.ok(md.includes('1 sandbox on an older 1GP version isn\'t included in this step. It can be migrated after it\'s upgraded to 1GP version 2.3.0.'));
  assert.ok(md.includes('1 production org on an older 1GP version isn\'t included in this step.'));
});

test('plan has no time estimates', () => {
  const md = renderMarkdown(buildPlan(fixture(), { pushLimit: 1, caseThresholdWaves: 0 }));
  assert.ok(!/\bdays?\b|estimate/i.test(md));
});

test('recommends a limit-increase case only when production migration is too slow', () => {
  assert.equal(buildPlan(fixture()).recommendLimitCase, false);
  assert.equal(buildPlan(fixture(), { pushLimit: 1, caseThresholdWaves: 4 }).recommendLimitCase, false);
  assert.equal(buildPlan(fixture(), { pushLimit: 1, caseThresholdWaves: 3 }).recommendLimitCase, true);
});

test('plan says push migration needs a security-reviewed package', () => {
  const md = renderMarkdown(buildPlan(fixture()));
  assert.ok(md.includes('Push migration only works if the package is security reviewed.'));
  assert.ok(!/Apex certif|can check only/i.test(md));
  assert.ok(md.includes('Specify a package that has passed the AppExchange security review.'));
  assert.ok(!/sf package install|sf org login web|self-install|subscriber install/i.test(md));
});

test('plan has its sections and steps in order', () => {
  const headings = [
    '## 1. Overview', '## 2. Subscriber summary', '## 3. Things to check first', '## 4. Migration steps',
    '### Step A: Sandbox migration', '### Step B: Testing', '### Step C: Production org migration', '### Next: Move to 2GP finalization',
    '## 5. Orgs that can\'t migrate to this 2GP version yet',
  ];
  const md = renderMarkdown(buildPlan(fixture()));
  const positions = headings.map((h) => md.indexOf(h));
  assert.ok(positions.every((p) => p >= 0), 'missing heading');
  assert.deepEqual([...positions].sort((a, b) => a - b), positions);
});

test('push plan has a command for each wave that reads the wave\'s org file', () => {
  const md = renderMarkdown(buildPlan(fixture()));
  assert.equal(md.split('sf package push-upgrade schedule').length - 1, 3); // 2 sandbox waves + 1 production wave
  for (const file of ['sandbox-wave-1.csv', 'sandbox-wave-2.csv', 'production-wave-1.csv']) {
    assert.ok(md.includes(`  --org-file "${WAVES_DIR}/${file}" \\`), file);
  }
  assert.ok(!md.includes('--org-list'));
  assert.ok(md.includes('from the folder that contains this plan'));
  assert.ok(md.includes('Sandbox 6 \\| pipe'));
  assert.ok(!/freeze/i.test(md));
});

test('plan points to finalization with no readiness status', () => {
  const md = renderMarkdown(buildPlan(fixture()));
  assert.ok(md.includes('use the move-to-2GP skill (dx-packaging-move-to-2gp-migrate) to finalize the move to 2GP.'));
  assert.ok(!/Step D|ready to finalize|Not yet\.|Caution/i.test(md));
  const plan = buildPlan(fixture());
  assert.ok(!('readyToFinalize' in plan) && !('remainingBeforeFinalization' in plan));
});

test('no sandbox subscribers is called out', () => {
  const state = fixture();
  state.subscribers = state.subscribers.filter((s) => s.orgType !== 'Sandbox');
  state.migratedSubscribers = state.migratedSubscribers.filter((s) => s.orgType !== 'Sandbox');
  assert.equal(buildPlan(state).sandbox.status, 'no-sandboxes');
});

test('plan lists every wave with its file, org count, and what it contains', () => {
  const plan = buildPlan(fixture());
  const md = renderMarkdown(plan, { wavesDir: '/work/2gp-migration-plan-waves' });
  assert.ok(md.includes('| Wave files | `/work/2gp-migration-plan-waves` (3 file(s), listed in section 4) |'));
  const summary = md.indexOf('### Waves at a glance');
  assert.ok(summary > md.indexOf('## 4. Migration steps') && summary < md.indexOf('### Step A: Sandbox migration'));
  assert.ok(md.includes(`| 1 | A | Sandbox wave 1 | \`${WAVES_DIR}/sandbox-wave-1.csv\` | 5 | 5 Sandbox (Active) |`));
  assert.ok(md.includes(`| 2 | A | Sandbox wave 2 | \`${WAVES_DIR}/sandbox-wave-2.csv\` | 1 | 1 Sandbox (Active) |`));
  assert.ok(md.includes(`| 3 | C | Production wave 1 | \`${WAVES_DIR}/production-wave-1.csv\` | 4 | 1 Production (Trial), 1 Production (Demo), 2 Production (Active) |`));

  const state = fixture();
  state.subscribers = state.subscribers.filter((s) => s.installedStatus !== 'i' || s.orgStatus === 'Inactive');
  assert.ok(renderMarkdown(buildPlan(state)).includes('No waves right now: no orgs are ready to migrate.'));
});

test('wave files hold one 15-character org ID per line, matching the wave', () => {
  const dir = tmp();
  const plan = buildPlan(fixture());
  assert.deepEqual(writeWaveFiles(plan, dir), [
    `${WAVES_DIR}/sandbox-wave-1.csv`, `${WAVES_DIR}/sandbox-wave-2.csv`, `${WAVES_DIR}/production-wave-1.csv`,
  ]);
  for (const section of [plan.sandbox, plan.production]) {
    section.waves.forEach((wave, i) => {
      const lines = readFileSync(join(dir, section.waveFiles[i]), 'utf8').split('\n').filter(Boolean);
      assert.deepEqual(lines, wave.map((o) => o.orgKey.slice(0, 15)));
      // The CLI keeps only lines that match this and silently drops the rest.
      for (const line of lines) assert.match(line, /^00D[a-zA-Z0-9]{12}$/);
    });
  }
});

test('writes the standard plan file and replaces it on the next run', () => {
  const dir = tmp();
  const statePath = join(dir, 'state.json');
  writeFileSync(statePath, JSON.stringify(fixture()));
  const script = scriptPath('plan.mjs');
  const run = (limit) => spawnSync(process.execPath, [script, '--state', statePath, '--push-limit', String(limit)], { cwd: dir, encoding: 'utf8' });

  let result = run(5);
  assert.equal(result.status, 0, result.stderr);
  const planPath = join(dir, PLAN_FILE);
  assert.equal(JSON.parse(result.stdout).planPath, planPath);
  assert.ok(readFileSync(planPath, 'utf8').includes('| Daily push migration limit | 5 |'));

  assert.deepEqual(readdirSync(join(dir, WAVES_DIR)).sort(), ['.plan-file', 'production-wave-1.csv', 'sandbox-wave-1.csv', 'sandbox-wave-2.csv']);

  // A partner's own file in the waves folder is left alone; stale wave files are removed.
  writeFileSync(join(dir, WAVES_DIR, 'notes.txt'), 'keep me');
  result = run(2);
  assert.equal(result.status, 0, result.stderr);
  const md = readFileSync(planPath, 'utf8');
  assert.ok(md.includes('| Daily push migration limit | 2 |'));
  assert.ok(!md.includes('| Daily push migration limit | 5 |'));
  const summary = JSON.parse(result.stdout);
  assert.equal(summary.wavesDir, join(dir, WAVES_DIR));
  assert.equal(summary.waveFiles.length, 5);
  assert.deepEqual(readdirSync(join(dir, WAVES_DIR)).sort(), [
    '.plan-file', 'notes.txt', 'production-wave-1.csv', 'production-wave-2.csv', 'sandbox-wave-1.csv', 'sandbox-wave-2.csv', 'sandbox-wave-3.csv',
  ]);

  // Fewer waves on a later run: the extra files from the earlier run are gone.
  result = run(10);
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(readdirSync(join(dir, WAVES_DIR)).sort(), ['.plan-file', 'notes.txt', 'production-wave-1.csv', 'sandbox-wave-1.csv']);
});

test('org aliases with shell characters are refused; usernames and simple aliases are accepted', () => {
  for (const alias of ['x & calc', 'a|b', 'a^b', 'a"b', 'my org', '%PATH%', 'a;b', 'a>b', '']) {
    assert.throws(() => assertOrgAlias(alias, '--devhub'), SfError, alias);
  }
  for (const alias of ['my-devhub', 'pkg_org.1', 'admin+test@example.com']) assert.equal(assertOrgAlias(alias, '--devhub'), alias);

  const script = scriptPath('fetch-state.mjs');
  const result = spawnSync(process.execPath, [script, '--packaging-org', 'pkg & calc', '--devhub', 'dh',
    '--package', '033000000000001', '--version', '04t000000000001'], { encoding: 'utf8' });
  assert.equal(result.status, 1);
  assert.match(JSON.parse(result.stderr).error, /^--packaging-org must be an org alias or username/);
});

test('Windows arguments are quoted so paths with spaces survive cmd.exe', () => {
  assert.deepEqual(windowsArgs(['data', 'query', '--file', 'C:\\Users\\Jane Doe\\query.soql']),
    ['"data"', '"query"', '"--file"', '"C:\\Users\\Jane Doe\\query.soql"']);
  assert.throws(() => windowsArgs(['a"b']), SfError);
});

test('wrapped CLI errors keep the original error as the cause', () => {
  const path = process.env.PATH;
  process.env.PATH = tmp('no-sf-');
  try {
    assert.throws(() => sf(['org', 'list']), (err) => err instanceof SfError && /was not found on PATH/.test(err.message) && err.cause?.code === 'ENOENT');
  } finally {
    process.env.PATH = path;
  }
});

test('an uninstalled or inactive org with an open push job isn\'t counted as scheduled', () => {
  const state = fixture();
  const base = state.subscribers.find((s) => s.orgName === 'Prod 1');
  state.subscribers.push(
    { ...base, orgKey: '00D00000000PR80', orgName: 'Uninstalled after push', installedStatus: 'u' },
    { ...base, orgKey: '00D00000000PR81', orgName: 'Inactive after push', orgStatus: 'Inactive' },
  );
  for (const orgKey of ['00D00000000PR80', '00D00000000PR81']) {
    state.pushJobs.push({ orgKey, status: 'Pending', lastModified: '2026-10-22T10:00:00.000Z', pushRequestId: '0DV000000000003' });
  }
  const before = buildPlan(fixture());
  const plan = buildPlan(state);
  assert.deepEqual(names(plan.groups.scheduled), ['Prod scheduled']);
  const all = Object.values(plan.groups).flat().map((o) => o.orgName);
  assert.ok(!all.includes('Uninstalled after push') && !all.includes('Inactive after push'));
  assert.deepEqual(plan.counts, { ...before.counts, scheduled: plan.counts.scheduled });
});

test('step A isn\'t complete while a sandbox on an unmatched or newer version remains', () => {
  for (const [versionId, label] of [['04t000000000999AAA', 'unmatched'], ['04t000000000240AAA', 'newer']]) {
    const state = fixture();
    state.subscribers = state.subscribers.filter((s) => s.orgType !== 'Sandbox');
    state.subscribers.push({ ...fixture().subscribers[0], orgKey: '00D00000000SB90', orgName: `Sandbox ${label}`, versionId });
    const plan = buildPlan(state);
    assert.ok(plan.sandbox.migrated.length >= 1, label);
    assert.equal(plan.sandbox.status, 'in-progress', label);
    const md = renderMarkdown(plan);
    assert.ok(!md.includes('sandbox subscriber(s) have migrated'), label);
    assert.ok(md.includes("1 sandbox(es) can't migrate to this 2GP version yet (see section 5). In the meantime, you can test"), label);
  }
});

test('plans written with different --out names in one folder keep their own wave files', () => {
  assert.equal(WAVES_DIR, '2gp-migration-plan-waves');
  assert.equal(wavesDirFor('/x/plan-a.md'), 'plan-a-waves');

  const dir = tmp();
  const script = scriptPath('plan.mjs');
  const run = (name, state) => {
    const statePath = join(dir, `${name}.json`);
    writeFileSync(statePath, JSON.stringify(state));
    const result = spawnSync(process.execPath, [script, '--state', statePath, '--out', `${name}.md`], { cwd: dir, encoding: 'utf8' });
    assert.equal(result.status, 0, result.stderr);
    return JSON.parse(result.stdout);
  };
  const a = run('plan-a', fixture());
  const aWave = readFileSync(join(dir, 'plan-a-waves', 'production-wave-1.csv'), 'utf8');
  const other = fixture();
  other.subscribers = other.subscribers.filter((s) => s.orgName === 'Prod 1');
  const b = run('plan-b', other);

  assert.equal(a.wavesDir, join(dir, 'plan-a-waves'));
  assert.equal(b.wavesDir, join(dir, 'plan-b-waves'));
  assert.equal(readFileSync(join(dir, 'plan-a-waves', 'production-wave-1.csv'), 'utf8'), aWave);
  assert.deepEqual(readdirSync(join(dir, 'plan-b-waves')).sort(), ['.plan-file', 'production-wave-1.csv']);
  assert.ok(readFileSync(join(dir, 'plan-a.md'), 'utf8').includes('--org-file "plan-a-waves/production-wave-1.csv"'));
  assert.ok(readFileSync(join(dir, 'plan-b.md'), 'utf8').includes('--org-file "plan-b-waves/production-wave-1.csv"'));
});

test('wave file paths are quoted so --out names with spaces work, and unsafe names are rejected', () => {
  const dir = tmp();
  const script = scriptPath('plan.mjs');
  const statePath = join(dir, 'state.json');
  writeFileSync(statePath, JSON.stringify(fixture()));
  const run = (out) => spawnSync(process.execPath, [script, '--state', statePath, '--out', out], { cwd: dir, encoding: 'utf8' });

  const ok = run('migration plan.md');
  assert.equal(ok.status, 0, ok.stderr);
  assert.ok(readFileSync(join(dir, 'migration plan.md'), 'utf8').includes('--org-file "migration plan-waves/sandbox-wave-1.csv"'));

  const bad = run('a"b.md');
  assert.equal(bad.status, 1);
  assert.match(JSON.parse(bad.stderr).error, /--out file name can't contain/);
  assert.ok(!existsSync(join(dir, 'a"b.md')));
});

test('scripts run when the skill folder is reached through a symlink', { skip: process.platform === 'win32' }, () => {
  const dir = tmp();
  const link = join(dir, 'skill-link');
  symlinkSync(skillDir, link, 'dir');
  const statePath = join(dir, 'state.json');
  writeFileSync(statePath, JSON.stringify(fixture()));
  const run = (name, args) => spawnSync(process.execPath, [join(link, 'scripts', name), ...args], { cwd: dir, encoding: 'utf8' });

  const classified = run('classify.mjs', ['--state', statePath]);
  assert.equal(classified.status, 0, classified.stderr);
  assert.deepEqual(JSON.parse(classified.stdout).counts, classify(fixture()).counts);

  const planned = run('plan.mjs', ['--state', statePath]);
  assert.equal(planned.status, 0, planned.stderr);
  assert.equal(JSON.parse(planned.stdout).planPath, join(dir, PLAN_FILE));
  assert.ok(existsSync(join(dir, PLAN_FILE)));
  assert.equal(readdirSync(join(dir, WAVES_DIR)).filter((n) => n.endsWith('.csv')).length, 3);

  // fetch-state.mjs always runs; through the symlink it still reports a bad alias instead of exiting silently.
  const fetched = run('fetch-state.mjs', ['--packaging-org', 'pkgA;x', '--devhub', 'dh', '--package', '033000000000001', '--version', '04t000000000001']);
  assert.equal(fetched.status, 1);
  assert.match(JSON.parse(fetched.stderr).error, /^--packaging-org must be an org alias/);
});

test('isMain is false when a script is imported or there is no script argument', () => {
  assert.equal(isMain(new URL('../scripts/classify.mjs', import.meta.url).href), false);
  const argv1 = process.argv[1];
  try {
    process.argv[1] = undefined;
    assert.equal(isMain(import.meta.url), false);
    process.argv[1] = join(tmp(), 'missing.mjs');
    assert.equal(isMain(import.meta.url), false);
  } finally {
    process.argv[1] = argv1;
  }
});

test('--push-limit and --case-threshold-waves accept plain whole numbers only', () => {
  const dir = tmp();
  const statePath = join(dir, 'state.json');
  writeFileSync(statePath, JSON.stringify(fixture()));
  const run = (...args) => spawnSync(process.execPath, [scriptPath('plan.mjs'), '--state', statePath, ...args], { cwd: dir, encoding: 'utf8' });

  for (const limit of ['0x10', '1e1', ' 7 ', '7 ', '0', '-1', '2.5', '', 'five', '+3', '010']) {
    const result = run(`--push-limit=${limit}`);
    assert.equal(result.status, 1, `push limit ${JSON.stringify(limit)}`);
    assert.match(JSON.parse(result.stderr).error, /^--push-limit must be a whole number from 1 to/);
  }
  for (const limit of ['1', '25']) {
    const result = run('--push-limit', limit);
    assert.equal(result.status, 0, result.stderr);
    assert.equal(JSON.parse(result.stdout).pushLimit, Number(limit));
  }
  for (const threshold of ['1e1', '-1', '2.5', '', ' 3 ', '0x10', '010']) {
    assert.equal(run(`--case-threshold-waves=${threshold}`).status, 1, `threshold ${JSON.stringify(threshold)}`);
  }
  assert.equal(run('--case-threshold-waves', '0').status, 0);
  assert.equal(run('--case-threshold-waves', '12').status, 0);
});

test('converted versions are checked exactly as given, never trimmed', () => {
  assert.deepEqual(parseVersion('2.3'), { major: 2, minor: 3, patch: 0 });
  assert.deepEqual(parseVersion('2.3.1'), { major: 2, minor: 3, patch: 1 });
  for (const text of [' 2.3.0', '2.3.0 ', '2.3.0\n', '2.3.0; sf org list', 'v2.3.0', '2.3.0.1', '2', '', undefined]) {
    assert.equal(parseVersion(text), null, JSON.stringify(text));
  }
});

test('classify prints a plain-language summary that matches the counts', () => {
  const dir = tmp();
  const statePath = join(dir, 'state.json');
  writeFileSync(statePath, JSON.stringify(fixture()));
  const result = spawnSync(process.execPath, [scriptPath('classify.mjs'), '--state', statePath], { encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  const { summary, counts } = JSON.parse(result.stdout);
  assert.equal(summary.length, GROUPS.length);
  assert.deepEqual(summary.map((r) => r.orgs), GROUPS.map((g) => counts[g]));
  assert.deepEqual(Object.keys(summary[0]), ['group', 'orgs', 'next']);
  const text = JSON.stringify(summary);
  // The plan doesn't exist yet when this is shown, and the skill's own steps are numbered 1 to 5.
  for (const key of GROUPS.filter((g) => /[A-Z]/.test(g))) assert.ok(!text.includes(key), key);
  assert.ok(summary.every((r) => !GROUPS.includes(r.group)));
  assert.ok(!/\bstep [A-C]\b|section \d/i.test(text));
  assert.equal(summary[2].next, 'Migrated first, in the sandbox waves.');
  assert.equal(summary[3].next, 'Migrated after the sandboxes are tested, in the production waves.');
});

test('the plan\'s subscriber summary uses the same labels and counts', () => {
  const plan = buildPlan(fixture());
  const md = renderMarkdown(plan);
  assert.ok(md.includes('| Group | Orgs | What happens next |'));
  for (const row of summaryRows(plan.counts, plan.convertedVersion, { forPlan: true })) {
    assert.ok(md.includes(`| ${row.label} | ${row.orgs} | ${row.next} |`), row.label);
  }
  assert.ok(md.includes('| Sandboxes ready to migrate | 6 | Migrate in step A. |'));
  assert.ok(md.includes('| Production orgs ready to migrate (includes trial and demo orgs) | 4 | Migrate in step C. |'));
  assert.ok(md.includes('| On an older 1GP version | 2 | Upgrade to 2.3.0, then run the skill again. |'));
});

test('SKILL.md maps every counts key, and the reference names no objects to query', (t) => {
  // SKILL.md sits in the skill folder once exported; in the repo the body is in sor.yaml one level up.
  const bodyFile = [join(skillDir, 'SKILL.md'), join(skillDir, '..', 'SKILL.md'), join(skillDir, '..', 'sor.yaml')].find(existsSync);
  if (!bodyFile) return t.skip('no SKILL.md or sor.yaml next to the skill');
  const body = readFileSync(bodyFile, 'utf8');
  // Every counts key has its own row in the key-to-label table (or, for the two sub-counts, its own note).
  const { counts } = classify(fixture());
  for (const key of Object.keys(counts)) {
    assert.ok(new RegExp(`^\\s*(\\| \`${key}\` \\||\`counts\` also has .*\`${key}\`)`, 'm').test(body), `SKILL.md doesn't map counts key ${key}`);
  }
  // The served text names no object or field the agent could use to build a subscriber or security-review query.
  const reference = readFileSync(join(skillDir, 'references', 'commands.md'), 'utf8');
  for (const name of ['PackageSubscriber', 'SubscriberPackageVersion', 'IsSecurityReviewed', 'MetadataPackageVersion', 'PackagePushJob', 'Package2Version', 'ConvertedFrom']) {
    assert.ok(!reference.includes(name), `references/commands.md names ${name}`);
    assert.ok(!body.includes(name), `${basename(bodyFile)} names ${name}`);
  }
});

// fetch-state.mjs against a fake sf CLI (tests/fake-sf/sf) that answers from a JSON config.
const PKG = '033000000000001AAA';
const V2GP = '04t000000000230AAA';
const records = (list) => ({ result: { records: list, totalSize: list.length, done: true } });
const fakeOrg = () => ({
  'MetadataPackage@pkg': records([{ Id: PKG, Name: 'Acme Billing', NamespacePrefix: 'acmebill' }]),
  'SubscriberPackageVersion@hub': records([{ Id: V2GP, Name: 'Spring', IsSecurityReviewed: true }]),
  'Package2Version@hub': records([{ Id: '05i000000000001AAA', Package2Id: '0Ho000000000001AAA', ConvertedFromVersionId: '04t000000000230' }]),
  'Package2@hub': records([{ Id: '0Ho000000000001AAA', ConvertedFromPackageId: '033000000000001' }]),
  'MetadataPackageVersion@pkg': records([
    { Id: '04t000000000210AAA', Name: 'Winter', MajorVersion: 2, MinorVersion: 1, PatchVersion: 0, ReleaseState: 'Released' },
    { Id: '04t000000000230AAA', Name: 'Spring', MajorVersion: 2, MinorVersion: 3, PatchVersion: 0, ReleaseState: 'Released' },
    { Id: '04t000000000240AAA', Name: 'Summer', MajorVersion: 2, MinorVersion: 4, PatchVersion: 0, ReleaseState: 'Released' },
  ]),
  'PackageSubscriber@pkg': records([
    { OrgKey: '00D00000000PR01', OrgName: 'Prod 1', OrgType: 'Production', OrgStatus: 'Active', InstanceName: 'NA1', InstalledStatus: 'i', MetadataPackageVersionId: '04t000000000230AAA' },
  ]),
  'PackageSubscriber@hub': records([]),
  'PackagePushJob@hub': records([]),
});
const runFetch = (org, extra = []) => {
  const dir = tmp();
  const config = join(dir, 'fake-sf.json');
  writeFileSync(config, JSON.stringify(org));
  const log = join(dir, 'queries.log');
  writeFileSync(log, '');
  const soqlLog = join(dir, 'soql.log');
  writeFileSync(soqlLog, '');
  const fakeSf = fileURLToPath(new URL('./fake-sf', import.meta.url));
  const result = spawnSync(process.execPath, [scriptPath('fetch-state.mjs'), '--packaging-org', 'pkg', '--devhub', 'hub',
    '--package', PKG, '--version', V2GP, '--out-dir', join(dir, 'out'), ...extra], {
    encoding: 'utf8',
    env: { ...process.env, PATH: `${fakeSf}${delimiter}${process.env.PATH}`, FAKE_SF_CONFIG: config, FAKE_SF_LOG: log, FAKE_SF_SOQL_LOG: soqlLog },
  });
  return {
    ...result,
    out: result.status === 0 ? JSON.parse(result.stdout) : null,
    error: result.status === 0 ? null : JSON.parse(result.stderr).error,
    queries: readFileSync(log, 'utf8').trim().split('\n').filter(Boolean),
    soql: readFileSync(soqlLog, 'utf8').trim().split('\n').filter(Boolean),
    wroteState: existsSync(join(dir, 'out', 'state.json')),
    state: () => JSON.parse(readFileSync(join(dir, 'out', 'state.json'), 'utf8')),
  };
};
const readsSubscribers = (run) => run.queries.some((q) => q.startsWith('PackageSubscriber@'));
const fakeSfTest = (name, fn) => test(name, { skip: process.platform === 'win32' }, fn);

fakeSfTest('fetch-state takes the converted 1GP version from the conversion record', () => {
  const run = runFetch(fakeOrg());
  assert.equal(run.status, 0, run.stderr);
  assert.equal(run.out.convertedVersion, '2.3.0');
  assert.equal(run.out.convertedVersionSource, 'conversion');
  assert.deepEqual(run.out.warnings, []);
  assert.deepEqual(run.state().convertedVersion, { major: 2, minor: 3, patch: 0 });
  // The provenance check runs before any subscriber is read.
  const firstSubscriberRead = run.queries.findIndex((q) => q.startsWith('PackageSubscriber@'));
  assert.ok(run.queries.indexOf('Package2@hub -') < firstSubscriberRead);
  assert.ok(run.queries.indexOf('MetadataPackageVersion@pkg -') < firstSubscriberRead);

  // Migrated orgs are read whatever their install status, so classify can judge them on the 2GP record.
  const migratedSoql = run.soql.filter((q) => q.startsWith('hub\t') && /FROM PackageSubscriber\b/.test(q));
  assert.equal(migratedSoql.length, 1);
  assert.doesNotMatch(migratedSoql[0], /InstalledStatus\s*=/);

  // A matching --converted-version is accepted, in either form.
  for (const v of ['2.3', '2.3.0']) assert.equal(runFetch(fakeOrg(), ['--converted-version', v]).status, 0);
});

fakeSfTest('fetch-state rejects a 2GP version that wasn\'t converted from this 1GP package or version', () => {
  const cases = {
    'another 1GP package': (org) => { org['Package2@hub'] = records([{ Id: '0Ho000000000001AAA', ConvertedFromPackageId: '033000000000999' }]); },
    'a native 2GP package': (org) => { org['Package2@hub'] = records([{ Id: '0Ho000000000001AAA', ConvertedFromPackageId: null }]); },
    'no conversion source version': (org) => { org['Package2Version@hub'].result.records[0].ConvertedFromVersionId = null; },
    'not a 2GP version in this Dev Hub': (org) => { org['Package2Version@hub'] = records([]); },
    'a source version not in this package': (org) => { org['Package2Version@hub'].result.records[0].ConvertedFromVersionId = '04t000000000999'; },
  };
  for (const [label, change] of Object.entries(cases)) {
    const org = fakeOrg();
    change(org);
    const run = runFetch(org);
    assert.equal(run.status, 1, label);
    assert.ok(!readsSubscribers(run), `${label}: read subscribers`);
    assert.ok(!run.wroteState, `${label}: wrote state`);
  }
  // The 033 is compared with the 1GP package the 2GP package was converted from, never with the 2GP package's own ID.
  const org = fakeOrg();
  org['Package2@hub'] = records([{ Id: '0Ho000000000001AAA', ConvertedFromPackageId: '033000000000999', SubscriberPackageId: PKG }]);
  assert.match(runFetch(org).error, /converted from 1GP package 033000000000999, not 033000000000001AAA/);
});

fakeSfTest('fetch-state rejects a --converted-version that differs from the conversion record', () => {
  const run = runFetch(fakeOrg(), ['--converted-version', '2.1.0']);
  assert.equal(run.status, 1);
  assert.match(run.error, /--converted-version 2\.1\.0 doesn't match 2\.3\.0/);
  assert.ok(!readsSubscribers(run));
  assert.ok(!run.wroteState);
});

fakeSfTest('fetch-state stops when a query result is incomplete, and writes no state', () => {
  const sub = fakeOrg()['PackageSubscriber@pkg'].result.records[0];
  const truncated = {
    result: { records: [sub], totalSize: 100, done: true },
    warnings: ['The query result is missing 99 records due to a 1 record limit. Increase the number of records returned by setting the config value "org-max-query-limit" or the environment variable "SF_ORG_MAX_QUERY_LIMIT" to 100 or greater than 1.'],
  };
  for (const object of ['PackageSubscriber@pkg', 'PackageSubscriber@hub', 'PackagePushJob@hub', 'MetadataPackageVersion@pkg']) {
    const org = fakeOrg();
    org[object] = { ...truncated, raised: truncated };
    const run = runFetch(org);
    assert.equal(run.status, 1, object);
    assert.match(run.error, /returned only 1 of 100 records/, object);
    assert.ok(!run.wroteState, `${object}: wrote state`);
    // It tried once more with the record limit raised to the full count.
    assert.ok(run.queries.includes(`${object} 100`), `${object}: no retry`);
  }

  // Malformed results aren't taken as empty.
  for (const result of [null, { records: [] }, { records: 'x', totalSize: 0, done: true }, { records: [], totalSize: 0 }, { records: [], totalSize: 0, done: false }]) {
    const org = fakeOrg();
    org['PackageSubscriber@hub'] = { result };
    const run = runFetch(org);
    assert.equal(run.status, 1, JSON.stringify(result));
    assert.match(run.error, /isn't a query result|returned only|returned part of/);
    assert.ok(!run.wroteState);
  }
});

fakeSfTest('fetch-state reads every record when raising the record limit returns them all, and passes on other warnings', () => {
  const sub = fakeOrg()['PackageSubscriber@pkg'].result.records[0];
  const all = Array.from({ length: 3 }, (_, i) => ({ ...sub, OrgKey: `00D00000000PR0${i}`, OrgName: `Prod ${i}` }));
  const org = fakeOrg();
  org['PackageSubscriber@pkg'] = {
    result: { records: all.slice(0, 1), totalSize: 3, done: true },
    warnings: ['The query result is missing 2 records due to a 1 record limit. Increase ...'],
    raised: { ...records(all), warnings: ['Some other CLI warning.'] },
  };
  const run = runFetch(org);
  assert.equal(run.status, 0, run.stderr);
  assert.equal(run.out.subscriberRecords, 3);
  assert.deepEqual(run.out.warnings, ['Some other CLI warning.']);
  assert.ok(run.queries.includes('PackageSubscriber@pkg 3'));
});

fakeSfTest('fetch-state stops when reading the rest of a short result fails, even for the migrated and push lookups', () => {
  const short = (object) => {
    const base = fakeOrg()['PackageSubscriber@pkg'].result.records[0];
    const record = object.startsWith('PackagePushJob')
      ? { SubscriberOrganizationKey: base.OrgKey, Status: 'Succeeded', SystemModstamp: '2026-10-22T10:00:00.000Z', PackagePushRequestId: '0DV000000000001' }
      : base;
    return { result: { records: [record], totalSize: 2, done: false } };
  };
  const retries = {
    'a CLI error': { error: 'Temporary error, try again.' },
    'output that isn\'t JSON': { stdout: '<html>502 Bad Gateway</html>' },
    'no output at all': { crash: true },
    'a result that is still short': { result: { records: [], totalSize: 2, done: false } },
    // Not taken for a missing-access error: the first run worked.
    'a not-supported error': { error: 'sObject type \'PackageSubscriber\' is not supported.' },
  };
  for (const object of ['PackageSubscriber@hub', 'PackagePushJob@hub', 'PackageSubscriber@pkg']) {
    for (const [label, raised] of Object.entries(retries)) {
      const org = fakeOrg();
      org[object] = { ...short(object), raised };
      const run = runFetch(org);
      assert.equal(run.status, 1, `${object}, ${label}: ${run.stdout}`);
      assert.match(run.error, /returned only \d of 2 records/, `${object}, ${label}`);
      assert.match(run.error, /Nothing was written/, `${object}, ${label}`);
      assert.ok(!run.wroteState, `${object}, ${label}: wrote state`);
      assert.ok(run.queries.includes(`${object} 2`), `${object}, ${label}: no retry`);
    }
  }
});

fakeSfTest('fetch-state keeps warnings from the first run of a query when the second run reads every record', () => {
  const sub = fakeOrg()['PackageSubscriber@pkg'].result.records[0];
  const org = fakeOrg();
  org['PackageSubscriber@pkg'] = {
    result: { records: [sub], totalSize: 2, done: true },
    warnings: ['The query result is missing 1 records due to a 1 record limit. Increase ...', 'A warning only the first run printed.'],
    raised: { ...records([sub, { ...sub, OrgKey: '00D00000000PR02' }]), warnings: ['A warning from the second run.'] },
  };
  const run = runFetch(org);
  assert.equal(run.status, 0, run.stderr);
  assert.deepEqual(run.out.warnings, ['A warning only the first run printed.', 'A warning from the second run.']);
});

fakeSfTest('fetch-state stops when the packaging org returns a 1GP version number that isn\'t valid', () => {
  for (const change of [{ MajorVersion: -1 }, { MinorVersion: 1.5 }, { PatchVersion: '0' }, { MajorVersion: null }, { MinorVersion: 1_000_000 }]) {
    const org = fakeOrg();
    Object.assign(org['MetadataPackageVersion@pkg'].result.records[1], change);
    const run = runFetch(org);
    assert.equal(run.status, 1, JSON.stringify(change));
    assert.match(run.error, /isn't a valid version number/);
    assert.ok(!readsSubscribers(run), JSON.stringify(change));
    assert.ok(!run.wroteState);
  }
  // A missing patch number still means 0.
  const org = fakeOrg();
  delete org['MetadataPackageVersion@pkg'].result.records[1].PatchVersion;
  assert.equal(runFetch(org).status, 0);
});

fakeSfTest('fetch-state says how to get subscriber access when the packaging org can\'t read subscribers', () => {
  const org = fakeOrg();
  delete org['PackageSubscriber@pkg'];
  const run = runFetch(org);
  assert.equal(run.status, 1);
  assert.match(run.error, /push upgrades enabled for the packaging org/);
  assert.ok(!run.wroteState);
  const denied = fakeOrg();
  denied['PackageSubscriber@pkg'] = { error: 'INSUFFICIENT_ACCESS: insufficient access rights on object id' };
  assert.match(runFetch(denied).error, /push upgrades enabled for the packaging org/);
});

fakeSfTest('fetch-state warns when the packaging org returns no subscribers at all', () => {
  const org = fakeOrg();
  org['PackageSubscriber@pkg'] = records([]);
  const run = runFetch(org);
  assert.equal(run.status, 0, run.stderr);
  assert.equal(run.out.subscriberRecords, 0);
  assert.ok(run.out.warnings.some((w) => /returned no subscribers/.test(w) && /push upgrades/.test(w)));
  assert.ok(!runFetch(fakeOrg()).out.warnings.some((w) => /returned no subscribers/.test(w)));
});

fakeSfTest('fetch-state still only warns when the migrated or push lookups fail for another reason', () => {
  const org = fakeOrg();
  org['PackagePushJob@hub'] = { error: 'INVALID_TYPE: sObject type \'PackagePushJob\' is not supported.' };
  const run = runFetch(org);
  assert.equal(run.status, 0, run.stderr);
  assert.match(run.out.warnings[0], /Couldn't check for scheduled push migrations/);
});

fakeSfTest('fetch-state stops at a version that isn\'t security reviewed, after the provenance check', () => {
  const org = fakeOrg();
  org['SubscriberPackageVersion@hub'].result.records[0].IsSecurityReviewed = false;
  const run = runFetch(org);
  assert.equal(run.status, 0, run.stderr);
  assert.equal(run.out.supported, false);
  assert.ok(!readsSubscribers(run));
  assert.ok(!run.wroteState);
});

test('completeRecords accepts only a complete query result', () => {
  assert.deepEqual(completeRecords({ records: [], totalSize: 0, done: true }), []);
  assert.deepEqual(completeRecords({ records: [{ a: 1 }], totalSize: 1, done: true }), [{ a: 1 }]);
  assert.throws(() => completeRecords({ records: [{ a: 1 }], totalSize: 1, done: true }, ['The query result is missing 5 records due to a 1 record limit.']), IncompleteQueryError);
  assert.throws(() => completeRecords({ records: [{ a: 1 }], totalSize: 2, done: true }), IncompleteQueryError);
  assert.throws(() => completeRecords(undefined), IncompleteQueryError);
  assert.throws(() => completeRecords({ records: [{ a: 1 }], totalSize: 1, done: false }), /returned part of the records/);
  assert.throws(() => completeRecords({ records: [{ a: 1 }], totalSize: 2, done: false }), /returned only 1 of 2 records/);
});

test('a migrated org counts only while its 2GP record is installed and active', () => {
  const state = fixture();
  const sb99 = state.migratedSubscribers.find((s) => s.orgName === 'Sandbox migrated elsewhere');
  const pr11 = state.migratedSubscribers.find((s) => s.orgName === 'Prod migrated');
  // Inactive or uninstalled on the 2GP side: not migrated, and not offered for migration either.
  pr11.orgStatus = 'Inactive';
  sb99.installedStatus = 'u';
  let { groups } = classify(state);
  assert.deepEqual(names(groups.migrated), []);
  assert.ok(!Object.values(groups).flat().some((o) => ['Prod migrated', 'Sandbox migrated elsewhere'].includes(o.orgName)));

  // Active with the 2GP version installed counts, even if the 1GP record shows it uninstalled.
  const again = fixture();
  again.subscribers.find((s) => s.orgName === 'Prod migrated').installedStatus = 'u';
  ({ groups } = classify(again));
  assert.deepEqual(names(groups.migrated), ['Prod migrated', 'Sandbox migrated elsewhere']);
  // And an installed record wins over an uninstalled one for the same org.
  again.migratedSubscribers.push({ ...again.migratedSubscribers[0], installedStatus: 'u' });
  again.migratedSubscribers.unshift({ ...again.migratedSubscribers[0], installedStatus: 'u' });
  assert.deepEqual(names(classify(again).groups.migrated), ['Prod migrated', 'Sandbox migrated elsewhere']);
});

test('an old uninstalled 2GP record doesn\'t hide an org that still has the 1GP version installed', () => {
  const state = fixture();
  const prod = state.subscribers.find((s) => s.orgName === 'Prod 1');
  const sandbox = state.subscribers.find((s) => s.orgType === 'Sandbox' && s.installedStatus === 'i' && s.orgStatus !== 'Inactive');
  for (const sub of [prod, sandbox]) {
    state.migratedSubscribers.push({ ...sub, installedStatus: 'u', versionId: state.version2gp.id });
  }
  const before = classify(fixture());
  const { groups, counts } = classify(state);
  assert.deepEqual(counts, before.counts);
  assert.ok(names(groups.productionReady).includes('Prod 1'));
  assert.ok(names(groups.sandboxReady).includes(sandbox.orgName));
  // An installed 2GP record that shows the org as inactive leaves the org out, whatever the 1GP record says.
  const inactive = structuredClone(state);
  Object.assign(inactive.migratedSubscribers.at(-1), { installedStatus: 'i', orgStatus: 'Inactive' });
  assert.ok(!Object.values(classify(inactive).groups).flat().some((o) => o.orgName === sandbox.orgName));
  // An uninstalled one doesn't: the org was inactive when it uninstalled 2GP, and the 1GP record is current.
  const oldInactive = structuredClone(state);
  Object.assign(oldInactive.migratedSubscribers.at(-1), { installedStatus: 'u', orgStatus: 'Inactive' });
  assert.ok(names(classify(oldInactive).groups.sandboxReady).includes(sandbox.orgName));
  // With two 2GP records for one org, the installed one decides, in either order.
  for (const order of [['u', 'i'], ['i', 'u']]) {
    const two = structuredClone(state);
    const base = two.migratedSubscribers.pop();
    two.migratedSubscribers.push(...order.map((st) => ({ ...base, installedStatus: st, orgStatus: st === 'i' ? 'Inactive' : 'Active' })));
    assert.ok(!Object.values(classify(two).groups).flat().some((o) => o.orgName === sandbox.orgName), order.join());
  }
  // The org still goes through the usual checks: an open push job puts it under scheduled.
  state.pushJobs.push({ orgKey: prod.orgKey, status: 'Pending', lastModified: '2026-10-22T10:00:00.000Z', pushRequestId: '0DV000000000003' });
  assert.ok(names(classify(state).groups.scheduled).includes('Prod 1'));
  // With the 2GP version installed and active, the 2GP record wins, whatever the 1GP record says.
  const migrated = fixture();
  migrated.migratedSubscribers.push({ ...prod, versionId: migrated.version2gp.id });
  const after = classify(migrated);
  assert.ok(names(after.groups.migrated).includes('Prod 1'));
  assert.ok(!names(after.groups.productionReady).includes('Prod 1'));
  // An org that's eligible on neither side stays out of every group.
  const neither = fixture();
  neither.subscribers.find((s) => s.orgName === 'Prod 1').installedStatus = 'u';
  neither.migratedSubscribers.push({ ...prod, installedStatus: 'u', versionId: neither.version2gp.id });
  assert.ok(!Object.values(classify(neither).groups).flat().some((o) => o.orgName === 'Prod 1'));
});

test('a plan never writes through a linked waves folder into another plan\'s wave files', { skip: process.platform === 'win32' }, () => {
  const a = tmp();
  const b = tmp();
  for (const dir of [a, b]) writeFileSync(join(dir, 'state.json'), JSON.stringify(fixture()));
  const run = (dir, ...args) => spawnSync(process.execPath, [scriptPath('plan.mjs'), '--state', 'state.json', '--out', 'plan.md', ...args], { cwd: dir, encoding: 'utf8' });
  assert.equal(run(a).status, 0);
  const snapshot = () => Object.fromEntries(readdirSync(join(a, 'plan-waves')).map((n) => [n, readFileSync(join(a, 'plan-waves', n), 'utf8')]));
  const before = snapshot();
  symlinkSync(join(a, 'plan-waves'), join(b, 'plan-waves'), 'dir');
  // Another plan with the same file name, with every org already migrated, and with a different limit.
  const empty = fixture();
  empty.subscribers = [];
  writeFileSync(join(b, 'empty.json'), JSON.stringify(empty));
  for (const args of [['--state', 'empty.json'], ['--push-limit', '1']]) {
    const result = run(b, ...args);
    assert.equal(result.status, 1, args.join(' '));
    assert.match(JSON.parse(result.stderr).error, /isn't a plain folder/);
    assert.ok(!existsSync(join(b, 'plan.md')));
  }
  assert.deepEqual(snapshot(), before);
  // A link to a folder that holds no plan yet is refused the same way.
  const d = tmp();
  writeFileSync(join(d, 'state.json'), JSON.stringify(fixture()));
  symlinkSync(tmp(), join(d, 'plan-waves'), 'dir');
  assert.match(JSON.parse(run(d).stderr).error, /isn't a plain folder/);
  // A file in place of the folder is refused too.
  const c = tmp();
  writeFileSync(join(c, 'state.json'), JSON.stringify(fixture()));
  writeFileSync(join(c, 'plan-waves'), 'not a folder');
  assert.equal(run(c).status, 1);
  // A folder with a wave file's name inside the waves folder is refused before anything is written.
  const e = tmp();
  writeFileSync(join(e, 'state.json'), JSON.stringify(fixture()));
  mkdirSync(join(e, 'plan-waves', 'production-wave-1.csv'), { recursive: true });
  const odd = run(e);
  assert.equal(odd.status, 1);
  assert.match(JSON.parse(odd.stderr).error, /isn't a file/);
  assert.ok(!existsSync(join(e, 'plan.md')));
  assert.ok(!existsSync(join(e, 'plan-waves', WAVES_OWNER_FILE)));
  // A link in the plan file's place isn't written through.
  const f = tmp();
  writeFileSync(join(f, 'state.json'), JSON.stringify(fixture()));
  const target = join(tmp(), 'elsewhere.md');
  writeFileSync(target, 'keep');
  symlinkSync(target, join(f, 'plan.md'));
  const through = run(f);
  assert.equal(through.status, 1);
  assert.match(JSON.parse(through.stderr).error, /isn't a plain file/);
  assert.equal(readFileSync(target, 'utf8'), 'keep');
  assert.ok(!existsSync(join(f, 'plan-waves')));
  // The plan's own folder can be reached through a link: the plan, its folder and its waves move together.
  const linked = join(tmp(), 'linked');
  symlinkSync(a, linked, 'dir');
  assert.equal(run(linked).status, 0);
});

test('a plan file name that starts or ends with a space can be regenerated', () => {
  const dir = tmp();
  writeFileSync(join(dir, 'state.json'), JSON.stringify(fixture()));
  const run = (out) => spawnSync(process.execPath, [scriptPath('plan.mjs'), '--state', 'state.json', '--out', out], { cwd: dir, encoding: 'utf8' });
  for (const out of [' plan.md', ' plan.md', 'plan.md ', 'plan.md ']) {
    const result = run(out);
    assert.equal(result.status, 0, `${JSON.stringify(out)}: ${result.stderr}`);
  }
  assert.equal(readFileSync(join(dir, ' plan-waves', WAVES_OWNER_FILE), 'utf8'), ' plan.md\n');
});

test('plan files that map to the same waves folder don\'t replace each other\'s wave files', () => {
  const dir = tmp();
  const statePath = join(dir, 'state.json');
  writeFileSync(statePath, JSON.stringify(fixture()));
  const run = (out, ...args) => spawnSync(process.execPath, [scriptPath('plan.mjs'), '--state', statePath, '--out', out, ...args], { cwd: dir, encoding: 'utf8' });
  const waves = () => readdirSync(join(dir, 'plan-waves')).sort();

  assert.equal(run('plan.md').status, 0);
  const before = waves();
  const wave1 = readFileSync(join(dir, 'plan-waves', 'sandbox-wave-1.csv'), 'utf8');
  // plan.MD is a different file from plan.md only on a case-sensitive disk.
  const caseSensitive = !existsSync(join(dir, 'PLAN.md'));
  for (const other of caseSensitive ? ['plan', 'plan.MD'] : ['plan']) {
    const result = run(other, '--push-limit', '1');
    assert.equal(result.status, 1, other);
    assert.match(JSON.parse(result.stderr).error, /belongs to the plan file plan\.md, not /);
    assert.ok(!existsSync(join(dir, other)), `${other} was written`);
    assert.deepEqual(waves(), before, other);
    assert.equal(readFileSync(join(dir, 'plan-waves', 'sandbox-wave-1.csv'), 'utf8'), wave1, other);
  }
  // The same plan can be regenerated.
  assert.equal(run('plan.md', '--push-limit', '1').status, 0);
  assert.ok(waves().includes('sandbox-wave-6.csv'));

  // A folder from before owner files existed is kept for a plan file already next to it.
  const legacy = tmp();
  writeFileSync(join(legacy, 'state.json'), JSON.stringify(fixture()));
  const runIn = (out) => spawnSync(process.execPath, [scriptPath('plan.mjs'), '--state', 'state.json', '--out', out], { cwd: legacy, encoding: 'utf8' });
  assert.equal(runIn('plan.md').status, 0);
  rmSync(join(legacy, 'plan-waves', WAVES_OWNER_FILE));
  assert.equal(runIn('plan').status, 1);
  assert.equal(runIn('plan.md').status, 0);

  // An empty owner file counts as no owner, and a lock left by a deleted plan file says how to clear it.
  writeFileSync(join(legacy, 'plan-waves', WAVES_OWNER_FILE), '');
  rmSync(join(legacy, 'plan.md'));
  assert.equal(runIn('plan').status, 0);
  rmSync(join(legacy, 'plan'));
  writeFileSync(join(legacy, 'plan-waves', WAVES_OWNER_FILE), 'plan.md');
  const stale = runIn('plan');
  assert.equal(stale.status, 1);
  assert.match(JSON.parse(stale.stderr).error, /If plan\.md was deleted on purpose, delete the plan-waves\/ folder/);
});

test('numbers are whole, safe, and in range, and are checked before anything is written', () => {
  for (const text of ['9007199254740993.0', '9007199254740993.1.0', '1.9007199254740993', '1000000.0']) {
    assert.equal(parseVersion(text), null, text);
  }
  assert.deepEqual(parseVersion('999999.0.999999'), { major: 999999, minor: 0, patch: 999999 });
  assert.equal(parseWholeNumber('9007199254740993'), null);
  assert.equal(parseWholeNumber('5', { min: 1, max: 10 }), 5);
  assert.equal(parseWholeNumber('11', { min: 1, max: 10 }), null);

  const dir = tmp();
  const statePath = join(dir, 'state.json');
  writeFileSync(statePath, JSON.stringify(fixture()));
  const run = (...args) => spawnSync(process.execPath, [scriptPath('plan.mjs'), '--state', statePath, ...args], { cwd: dir, encoding: 'utf8' });
  for (const args of [['--push-limit', '1'.repeat(400)], ['--push-limit', String(MAX_PUSH_LIMIT + 1)], ['--case-threshold-waves', '9'.repeat(400)]]) {
    const result = run(...args);
    assert.equal(result.status, 1, args.join(' '));
    assert.ok(!existsSync(join(dir, PLAN_FILE)) && !existsSync(join(dir, WAVES_DIR)), `${args.join(' ')} wrote output`);
  }
  const ok = run('--push-limit', String(MAX_PUSH_LIMIT));
  assert.equal(ok.status, 0, ok.stderr);
  assert.equal(JSON.parse(ok.stdout).pushLimit, MAX_PUSH_LIMIT);

  // A version part too big to be a real version is rejected before any org call.
  const fetched = spawnSync(process.execPath, [scriptPath('fetch-state.mjs'), '--packaging-org', 'pkg', '--devhub', 'hub',
    '--package', PKG, '--version', V2GP, '--converted-version', '9007199254740993.0'], { encoding: 'utf8', env: { ...process.env, PATH: '' } });
  assert.equal(fetched.status, 1);
  assert.match(JSON.parse(fetched.stderr).error, /^--converted-version must look like/);
});
