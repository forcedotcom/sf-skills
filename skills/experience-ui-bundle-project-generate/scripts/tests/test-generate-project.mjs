#!/usr/bin/env node
// generate-project.mjs end to end against a stub `sf`, so it runs without the Salesforce CLI.
// The stub writes a template-shaped tree (the same top-level entries the real starters ship).
// A project name equal to a template entry (`scripts`, `config`, any case) must not delete the
// generated project mid-flatten.
//
// Run: node --test <skill_dir>/scripts/tests/test-generate-project.mjs   (macOS/Linux)

import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const SCRIPT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "generate-project.mjs");

// Mirrors `sf template generate project --name <name> --output-dir .`: nests under ./<name>/.
const STUB_SF = `#!/bin/sh
while [ $# -gt 0 ]; do
  case "$1" in --name) NAME="$2"; shift ;; esac
  shift
done
[ -n "$SF_STUB_FAIL" ] && exit 7
mkdir -p "$NAME/scripts" "$NAME/config" "$NAME/force-app/main/default/uiBundles/$NAME"
echo '{}' > "$NAME/sfdx-project.json"
echo '{}' > "$NAME/package.json"
echo 'node_modules' > "$NAME/.gitignore"
echo 'setup' > "$NAME/scripts/setup.mjs"
echo '{}' > "$NAME/config/project-scratch-def.json"
`;

function setup(t) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "gen-project-test-"));
  t.after(() => fs.rmSync(tmp, { recursive: true, force: true }));
  const binDir = path.join(tmp, "bin");
  fs.mkdirSync(binDir);
  fs.writeFileSync(path.join(binDir, "sf"), STUB_SF, { mode: 0o755 });
  const env = { ...process.env, PATH: `${binDir}${path.delimiter}${process.env.PATH}` };
  return { env, dest: path.join(tmp, "dest") };
}

function run(env, ...args) {
  return spawnSync(process.execPath, [SCRIPT, ...args], { env, encoding: "utf8", timeout: 60_000 });
}

function assertProjectRoot(dest, name) {
  for (const f of ["sfdx-project.json", "scripts/setup.mjs", "config/project-scratch-def.json"]) {
    assert.ok(fs.statSync(path.join(dest, f)).isFile(), `missing ${f}`);
  }
  assert.ok(fs.statSync(path.join(dest, "force-app/main/default/uiBundles", name)).isDirectory());
  const leftovers = fs.readdirSync(dest).filter((e) => e.startsWith(".sf-generate-"));
  assert.deepEqual(leftovers, [], "staging folder left behind");
}

const skipOnWindows = { skip: process.platform === "win32" && "stub sf is a POSIX shell script" };

for (const name of ["scripts", "Scripts", "config", "MyApp"]) {
  test(`name "${name}" lands cleanly at the target root`, skipOnWindows, (t) => {
    const { env, dest } = setup(t);
    const r = run(env, name, dest, "reactinternalapp");
    assert.equal(r.status, 0, r.stderr);
    assertProjectRoot(dest, name);
  });
}

test("name matching a template entry with --overwrite replaces the old entry", skipOnWindows, (t) => {
  const { env, dest } = setup(t);
  fs.mkdirSync(path.join(dest, "scripts"), { recursive: true });
  fs.writeFileSync(path.join(dest, "scripts/old.mjs"), "old");
  const r = run(env, "scripts", dest, "reactinternalapp", "--overwrite");
  assert.equal(r.status, 0, r.stderr);
  assertProjectRoot(dest, "scripts");
  assert.ok(!fs.existsSync(path.join(dest, "scripts/old.mjs")));
});

test("conflict refuses, flags dotfiles, and changes nothing", skipOnWindows, (t) => {
  const { env, dest } = setup(t);
  fs.mkdirSync(dest);
  fs.writeFileSync(path.join(dest, ".gitignore"), "mine");
  fs.writeFileSync(path.join(dest, "package.json"), "mine");
  const r = run(env, "MyApp", dest, "reactinternalapp");
  assert.equal(r.status, 1);
  assert.match(r.stderr, /config dotfile/);
  assert.match(r.stderr, /\.gitignore/);
  assert.match(r.stderr, /package\.json/);
  assert.deepEqual(fs.readdirSync(dest).sort(), [".gitignore", "package.json"]);
  assert.equal(fs.readFileSync(path.join(dest, ".gitignore"), "utf8"), "mine");
});

test("sf failure passes its exit code through and cleans up staging", skipOnWindows, (t) => {
  const { env, dest } = setup(t);
  const r = run({ ...env, SF_STUB_FAIL: "1" }, "MyApp", dest, "reactinternalapp");
  assert.equal(r.status, 7);
  assert.deepEqual(fs.readdirSync(dest), []);
});

for (const [name, template] of [["My-App", "reactinternalapp"], ["MyApp", "react;rm"]]) {
  test(`invalid arguments (${name}, ${template}) are rejected before any write`, skipOnWindows, (t) => {
    const { env, dest } = setup(t);
    const r = run(env, name, dest, template);
    assert.equal(r.status, 1);
    assert.match(r.stderr, /invalid/);
    assert.ok(!fs.existsSync(dest));
  });
}
