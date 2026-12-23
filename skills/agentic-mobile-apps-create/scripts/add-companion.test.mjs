// Run with: node --test scripts/add-companion.test.mjs
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';

import { PLUGIN_KEYS, uiBundleUrl } from './add-companion.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const script = path.join(here, 'add-companion.mjs');
const skillRoot = path.dirname(here);

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'add-companion-'));
const run = (cwd, args) => spawnSync(process.execPath, [script, ...args], { cwd, encoding: 'utf8' });
const walk = (dir) =>
  fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    return entry.isDirectory() ? walk(full) : [full];
  });
const read = (file) => JSON.parse(fs.readFileSync(file, 'utf8'));

const INSTANCE = 'https://acme.my.salesforce.com';
const golden = ['--name', 'Demo_Companion', '--label', 'Demo', '--url', 'https://example.com/app', '--instance-url', INSTANCE, '--plugins', 'camera'];

test('golden: writes the metadata files with the right values', () => {
  const cwd = tmp();
  const result = run(cwd, golden);
  assert.equal(result.status, 0, result.stderr);

  const base = path.join(cwd, 'force-app/main/default');
  const files = walk(base);
  assert.equal(files.length, 8);
  assert.equal(result.stdout.trim().split('\n').length, 8);

  const bundle = path.join(base, 'digitalExperiences/experiencecontainer/Demo_Companion');
  for (const file of files.filter((f) => f.endsWith('.json'))) read(file);

  const app = read(path.join(bundle, 'experience__camaAppMetadata/appMetadata/content.json')).contentBody;
  assert.equal(app.url, INSTANCE);
  assert.equal(app.description, '');
  assert.deepEqual(Object.keys(app.plugins), PLUGIN_KEYS);
  for (const [key, enabled] of Object.entries(app.plugins)) assert.equal(enabled, key === 'camera', key);

  const screen = read(path.join(bundle, 'experience__camaScreen/uem_home/content.json'));
  const components = screen.contentBody.viewBody.view.components;
  assert.equal(components.length, 1);
  assert.equal(components[0].definition, 'cama/webApp');
  assert.equal(components[0].properties.url, 'https://example.com/app');
  assert.equal(read(path.join(bundle, 'experience__camaScreen/uem_home/_meta.json')).path, '');

  const container = fs.readFileSync(path.join(base, 'experienceContainers/Demo_Companion.experienceContainer-meta.xml'), 'utf8');
  assert.match(container, /<space>Demo_Companion--experiencecontainer<\/space>/);
  assert.match(container, /<type>CAMA<\/type>/);
  const bundleXml = fs.readFileSync(path.join(bundle, 'Demo_Companion.digitalExperience-meta.xml'), 'utf8');
  assert.match(bundleXml, /<label>Demo<\/label>/);
});

test('escapes XML and JSON values', () => {
  const cwd = tmp();
  const result = run(cwd, ['--name', 'Esc', '--label', 'A & "B" <c>', '--description', 'say "hi"', '--url', 'https://example.com/?a=1&b=2', '--instance-url', INSTANCE]);
  assert.equal(result.status, 0, result.stderr);
  const base = path.join(cwd, 'force-app/main/default');
  const xml = fs.readFileSync(path.join(base, 'experienceContainers/Esc.experienceContainer-meta.xml'), 'utf8');
  assert.match(xml, /A &amp; &quot;B&quot; &lt;c&gt;/);
  const app = read(path.join(base, 'digitalExperiences/experiencecontainer/Esc/experience__camaAppMetadata/appMetadata/content.json'));
  assert.equal(app.contentBody.name, 'A & "B" <c>');
  assert.equal(app.contentBody.description, 'say "hi"');
  assert.equal(app.contentBody.url, INSTANCE);
});

test('second run fails and changes nothing', () => {
  const cwd = tmp();
  assert.equal(run(cwd, golden).status, 0);
  const snapshot = (dir) => walk(dir).map((f) => [f, fs.readFileSync(f, 'utf8')]);
  const before = snapshot(cwd);
  const second = run(cwd, [...golden.slice(0, 8), '--label', 'Changed']);
  assert.equal(second.status, 1);
  assert.match(second.stderr, /^add-companion: /);
  assert.deepEqual(snapshot(cwd), before);
});

test('refuses when only the bundle directory exists', () => {
  const cwd = tmp();
  fs.mkdirSync(path.join(cwd, 'force-app/main/default/digitalExperiences/experiencecontainer/Demo_Companion'), { recursive: true });
  const result = run(cwd, golden);
  assert.equal(result.status, 1);
  assert.equal(walk(path.join(cwd, 'force-app')).length, 0);
});

const invalid = {
  'double underscore': ['--name', 'A__b', '--label', 'x', '--url', 'https://e.com'],
  'trailing underscore': ['--name', 'Ab_', '--label', 'x', '--url', 'https://e.com'],
  'leading digit': ['--name', '1Ab', '--label', 'x', '--url', 'https://e.com'],
  'name too long': ['--name', 'A'.repeat(61), '--label', 'x', '--url', 'https://e.com'],
  'label too long': ['--name', 'Ab', '--label', 'x'.repeat(41), '--url', 'https://e.com'],
  'empty label': ['--name', 'Ab', '--label', '', '--url', 'https://e.com'],
  'description too long': ['--name', 'Ab', '--label', 'x', '--description', 'x'.repeat(151), '--url', 'https://e.com'],
  'missing url': ['--name', 'Ab', '--label', 'x'],
  'url with whitespace': ['--name', 'Ab', '--label', 'x', '--url', 'https://e.com/a b'],
  'plain http url': ['--name', 'Ab', '--label', 'x', '--url', 'http://e.com'],
  'protocol-relative url': ['--name', 'Ab', '--label', 'x', '--url', '//e.com/app'],
  'backslash-relative url': ['--name', 'Ab', '--label', 'x', '--url', '/\\e.com/app'],
  'bare host url': ['--name', 'Ab', '--label', 'x', '--url', 'e.com/app'],
  'url and ui-bundle together': ['--name', 'Ab', '--label', 'x', '--url', 'https://e.com', '--ui-bundle', 'inv'],
  'namespace without ui-bundle': ['--name', 'Ab', '--label', 'x', '--url', 'https://e.com', '--namespace', 'c'],
  'bad ui-bundle name': ['--name', 'Ab', '--label', 'x', '--ui-bundle', '1bad'],
  'route with dot-dot': ['--name', 'Ab', '--label', 'x', '--ui-bundle', 'inv', '--route', '/a/../b'],
  'route without slash': ['--name', 'Ab', '--label', 'x', '--ui-bundle', 'inv', '--route', 'a'],
  'missing instance-url': ['--name', 'Ab', '--label', 'x', '--url', 'https://e.com'],
  'instance-url with path': ['--name', 'Ab', '--label', 'x', '--url', 'https://e.com', '--instance-url', 'https://a.my.salesforce.com/lightning'],
  'plain http instance-url': ['--name', 'Ab', '--label', 'x', '--url', 'https://e.com', '--instance-url', 'http://a.my.salesforce.com'],
  'relative instance-url': ['--name', 'Ab', '--label', 'x', '--url', 'https://e.com', '--instance-url', '/lwr/app'],
  'unknown option': ['--name', 'Ab', '--label', 'x', '--url', 'https://e.com', '--screens', '2'],
};
for (const [title, args] of Object.entries(invalid)) {
  test(`rejects ${title} and writes nothing`, () => {
    const cwd = tmp();
    const result = run(cwd, args);
    assert.equal(result.status, 1);
    assert.match(result.stderr, /^add-companion: .+\n$/);
    assert.equal(walk(cwd).length, 0);
  });
}

test('uiBundleUrl lowercases the bundle name and defaults the namespace to c', () => {
  assert.equal(uiBundleUrl({ bundle: 'inventoryLookup' }), '/lwr/application/ai/c-inventorylookup');
  assert.equal(uiBundleUrl({ bundle: 'Inv', namespace: 'Acme', route: '/items?tab=1' }), '/lwr/application/ai/acme-inv/items?tab=1');
});

test('--ui-bundle writes the relative URL to the screen and the instance URL to the app metadata', () => {
  const cwd = tmp();
  const result = run(cwd, ['--name', 'Inv_Companion', '--label', 'Inv', '--ui-bundle', 'inventoryLookup', '--instance-url', INSTANCE]);
  assert.equal(result.status, 0, result.stderr);
  const bundle = path.join(cwd, 'force-app/main/default/digitalExperiences/experiencecontainer/Inv_Companion');
  const expected = '/lwr/application/ai/c-inventorylookup';
  assert.equal(read(path.join(bundle, 'experience__camaAppMetadata/appMetadata/content.json')).contentBody.url, INSTANCE);
  const screen = read(path.join(bundle, 'experience__camaScreen/uem_home/content.json'));
  assert.equal(screen.contentBody.viewBody.view.components[0].properties.url, expected);
});

test('--url accepts a root-relative path for the screen and keeps it out of the app-level url', () => {
  const cwd = tmp();
  const result = run(cwd, ['--name', 'Rel', '--label', 'Rel', '--url', '/lwr/application/ai/c-app/home', '--instance-url', INSTANCE]);
  assert.equal(result.status, 0, result.stderr);
  const file = path.join(cwd, 'force-app/main/default/digitalExperiences/experiencecontainer/Rel/experience__camaAppMetadata/appMetadata/content.json');
  assert.equal(read(file).contentBody.url, INSTANCE);
});

test('unknown plugin lists the valid keys', () => {
  const cwd = tmp();
  const result = run(cwd, [...golden.slice(0, 8), '--plugins', 'camera,teleport']);
  assert.equal(result.status, 1);
  assert.match(result.stderr, /teleport/);
  for (const key of PLUGIN_KEYS) assert.ok(result.stderr.includes(key), key);
  assert.equal(walk(cwd).length, 0);
});

test('accepts the maximum lengths', () => {
  const cwd = tmp();
  const result = run(cwd, ['--name', 'A'.repeat(60), '--label', 'x'.repeat(40), '--description', 'd'.repeat(150), '--url', 'https://e.com', '--instance-url', INSTANCE]);
  assert.equal(result.status, 0, result.stderr);
});

test('--project-root writes there', () => {
  const root = tmp();
  const elsewhere = tmp();
  assert.equal(run(elsewhere, [...golden, '--project-root', root]).status, 0);
  assert.equal(walk(elsewhere).length, 0);
  assert.equal(walk(path.join(root, 'force-app')).length, 8);
});

test('the skill never mentions a specific product, host platform or caller', () => {
  const banned = [/builder central/i, /experience cloud/i, /agentforce vibes/i, /site builder/i, /portal/i];
  for (const file of walk(skillRoot)) {
    if (file.endsWith('.test.mjs')) continue;
    const text = fs.readFileSync(file, 'utf8');
    for (const pattern of banned) {
      assert.doesNotMatch(text, pattern, `${path.relative(skillRoot, file)} matches ${pattern}`);
    }
  }
});

test('--instance-url drops a trailing slash', () => {
  const cwd = tmp();
  const args = ['--name', 'Slash', '--label', 'S', '--url', '/lwr/application/ai/c-a', '--instance-url', `${INSTANCE}/`];
  assert.equal(run(cwd, args).status, 0);
  const file = path.join(cwd, 'force-app/main/default/digitalExperiences/experiencecontainer/Slash/experience__camaAppMetadata/appMetadata/content.json');
  assert.equal(read(file).contentBody.url, INSTANCE);
});

test('runs and writes files when invoked through a symlinked path', () => {
  const link = path.join(tmp(), 'scripts-link');
  fs.symlinkSync(here, link);
  const cwd = tmp();
  const result = spawnSync(process.execPath, [path.join(link, 'add-companion.mjs'), ...golden], { cwd, encoding: 'utf8' });
  assert.equal(result.status, 0, result.stderr);
  assert.equal(walk(path.join(cwd, 'force-app/main/default')).length, 8);
  assert.equal(result.stdout.trim().split('\n').length, 8);
});
