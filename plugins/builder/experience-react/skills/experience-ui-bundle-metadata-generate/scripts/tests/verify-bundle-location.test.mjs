import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, writeFileSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const SCRIPT = join(dirname(fileURLToPath(import.meta.url)), '..', 'verify-bundle-location.mjs');

const withProject = (fn) => {
  const dir = mkdtempSync(join(tmpdir(), 'verify-bundle-'));
  try {
    return fn(dir);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
};

const cli = (cwd, args) => {
  const r = spawnSync(process.execPath, [SCRIPT, ...args], { cwd, encoding: 'utf8' });
  return { code: r.status, out: r.stdout, err: r.stderr };
};

// The remediation hint is the only line that parses as a JSON object with an argv.
const remediation = (stderr) =>
  stderr
    .split('\n')
    .filter((line) => line.startsWith('{'))
    .map((line) => JSON.parse(line))
    .find((obj) => Array.isArray(obj.argv));

test('a complete default-location bundle passes', () =>
  withProject((dir) => {
    const bundle = join(dir, 'force-app/main/default/uiBundles/MyApp');
    mkdirSync(join(bundle, 'src'), { recursive: true });
    writeFileSync(join(bundle, 'package.json'), '{}');
    writeFileSync(join(bundle, 'index.html'), '<html></html>');
    assert.equal(cli(dir, ['MyApp']).code, 0);
  }));

test('bundle names with shell metacharacters are rejected and never echoed', () =>
  withProject((dir) => {
    const r = cli(dir, ['Bad;rm -rf ~']);
    assert.equal(r.code, 1);
    assert.match(r.out, /letters and digits/);
    assert.doesNotMatch(r.out + r.err, /rm -rf/);
  }));

test('output dirs with control characters are rejected', () =>
  withProject((dir) => {
    const r = cli(dir, ['MyApp', 'out\nsf org delete']);
    assert.equal(r.code, 1);
    assert.match(r.out, /control characters/);
  }));

test('a hostile output dir is returned as one argv element, not a shell line', () =>
  withProject((dir) => {
    const hostile = 'out"$(touch PWNED)"`id`';
    const bundle = join(dir, hostile, 'MyApp');
    mkdirSync(bundle, { recursive: true });
    writeFileSync(join(bundle, 'MyApp.uibundle-meta.xml'), '<UIBundle/>');

    const r = cli(dir, ['MyApp', hostile, 'react']);
    assert.notEqual(r.code, 0);
    const hint = remediation(r.err);
    assert.ok(hint, 'expected a JSON remediation hint on stderr');
    assert.equal(hint.executable, 'sf');
    assert.deepEqual(hint.argv, [
      'template', 'generate', 'ui-bundle', '-n', 'MyApp', '--template', 'reactbasic', '--output-dir', hostile,
    ]);
    assert.doesNotMatch(r.err, /^sf template generate/m);
    assert.ok(!readdirSync(dir).includes('PWNED'));
  }));
