#!/usr/bin/env node
// Install dependencies for a generated UI bundle starter project: the
// project root `package.json`, plus the `package.json` of the one bundle this
// run generated, force-app/main/default/uiBundles/<name>/ (the toolchain the
// preview server loads). Other bundles already in the project are not
// touched — installing them would run their install scripts unasked. Then
// verify node_modules landed everywhere it was installed.
//
// Usage: node <skill_dir>/scripts/install-deps.mjs <dest> <name>
//   <dest> — the project root (same value passed to generate-project.mjs)
//   <name> — the project name (same value passed to generate-project.mjs)
//
// Always invoke via `node` (never as a bare executable, and never wrap this
// in a bash/cmd/PowerShell script) so this works on Windows cmd/PowerShell
// as well as macOS/Linux/Git Bash. Runs `npm install` via spawnSync with an
// explicit `cwd` (no `cd &&` subshell chaining). A shell is used only on
// Windows, where `npm` is a `.cmd` shim spawn() cannot find without one; no
// argument value is passed through it.
//
// Exit 0 if every install succeeded (or there was nothing to install).
// Exit 1 with a summary of which installs failed — surface it, don't hand
// off a half-installed project.

import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";

const [dest, name, ...extra] = process.argv.slice(2);

if (!dest || !name || extra.length > 0) {
  console.error("usage: node <skill_dir>/scripts/install-deps.mjs <dest> <name>");
  process.exit(1);
}
if (!/^[A-Za-z0-9]+$/.test(name)) {
  console.error(`ERROR: invalid project name "${name}": use letters and digits only`);
  process.exit(1);
}

function npmInstall(cwd) {
  console.log(`Running "npm install" in ${cwd} ...`);
  const result = spawnSync("npm", ["install"], { cwd, stdio: "inherit", shell: process.platform === "win32" });
  if (result.error) {
    return `${cwd}: ${result.error.message}`;
  }
  if (result.status !== 0) {
    return `${cwd}: npm install exited with code ${result.status}`;
  }
  return null;
}

const failures = [];

// 1. Project root.
if (fs.existsSync(path.join(dest, "package.json"))) {
  const failure = npmInstall(dest);
  if (failure) failures.push(failure);
} else {
  console.error(`ERROR: no package.json found at project root: ${dest}`);
  failures.push(`${dest}: missing package.json`);
}

// 2. The UI bundle this run generated (and only that one).
const bundleDir = path.join(dest, "force-app", "main", "default", "uiBundles", name);
const bundleDirs = fs.existsSync(bundleDir) && fs.statSync(bundleDir).isDirectory() ? [bundleDir] : [];
if (bundleDirs.length === 0) {
  console.error(`ERROR: generated UI bundle not found: ${bundleDir}`);
  failures.push(`${bundleDir}: missing UI bundle directory`);
}

for (const bundleDir of bundleDirs) {
  if (fs.existsSync(path.join(bundleDir, "package.json"))) {
    const failure = npmInstall(bundleDir);
    if (failure) failures.push(failure);
  }
}

// 3. Verify node_modules landed everywhere it was installed.
console.log("\nVerifying installs:");
let allInstalled = true;
if (fs.existsSync(path.join(dest, "package.json"))) {
  const ok = fs.existsSync(path.join(dest, "node_modules"));
  console.log(`  ${ok ? "OK" : "MISSING"}: ${path.join(dest, "node_modules")}`);
  allInstalled = allInstalled && ok;
}
for (const bundleDir of bundleDirs) {
  if (fs.existsSync(path.join(bundleDir, "package.json"))) {
    const ok = fs.existsSync(path.join(bundleDir, "node_modules"));
    console.log(`  ${ok ? "OK" : "MISSING"}: ${path.join(bundleDir, "node_modules")}`);
    allInstalled = allInstalled && ok;
  }
}

if (failures.length > 0 || !allInstalled) {
  console.error("\nFAILED: one or more installs did not complete:");
  for (const failure of failures) {
    console.error(`  - ${failure}`);
  }
  process.exit(1);
}

console.log("\nOK: all dependencies installed.");
process.exit(0);
