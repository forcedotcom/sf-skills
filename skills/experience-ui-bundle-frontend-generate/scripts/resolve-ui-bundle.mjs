#!/usr/bin/env node
// Resolve the single UI bundle directory for this project.
// Usage: node resolve-ui-bundle.mjs [project-root]   (default: current directory)
//
// Reads sfdx-project.json's packageDirectories[0].path, looks under
// <that-path>/main/default/uiBundles/, and prints the resolved bundle
// directory to stdout on success.
//
// Always invoke via `node` (never as a bare executable) so this works on
// Windows cmd/PowerShell as well as macOS/Linux/Git Bash. Quote the
// project-root argument so paths with spaces or Windows backslashes stay
// a single argv.
//
// Exit 0: exactly one bundle directory found — printed to stdout.
// Exit 1: sfdx-project.json missing/invalid, no uiBundles/* subdirectory found
//         at all (not a scaffolded SFDX project yet), or a
//         packageDirectories[0].path (or bundle entry) that is absolute or
//         resolves outside the project root (path traversal, e.g. "../../x" or
//         a symlink pointing elsewhere) — rejected, never used.
// Exit 2: multiple uiBundles/* subdirectories found — caller MUST ask the
//         user which one they mean rather than guessing; candidate names are
//         printed to stderr.

import fs from "node:fs";
import path from "node:path";

const PROJECT_ROOT = path.resolve(process.argv[2] ?? ".");
const SFDX_PROJECT = path.join(PROJECT_ROOT, "sfdx-project.json");

function fail(code, message) {
  console.error(message);
  process.exit(code);
}

if (!fs.existsSync(SFDX_PROJECT) || !fs.statSync(SFDX_PROJECT).isFile()) {
  fail(1, `ERROR: sfdx-project.json not found at ${SFDX_PROJECT}`);
}

let sourcePath = "";
try {
  const data = JSON.parse(fs.readFileSync(SFDX_PROJECT, "utf8"));
  const dirs = data?.packageDirectories ?? [];
  sourcePath = dirs[0]?.path ?? "";
} catch {
  sourcePath = "";
}

if (!sourcePath) {
  fail(1, "ERROR: sfdx-project.json is invalid or has no packageDirectories[0].path");
}

// True only if `child` is `parent` itself or lives strictly inside it.
function isInside(parent, child) {
  const rel = path.relative(parent, child);
  return (
    rel === "" ||
    (rel !== ".." && !rel.startsWith(`..${path.sep}`) && !path.isAbsolute(rel))
  );
}

// sfdx-project.json is untrusted input: reject absolute paths and any path
// that escapes the project root before touching the filesystem with it.
if (typeof sourcePath !== "string" || path.isAbsolute(sourcePath) || sourcePath.includes("\0")) {
  fail(1, "ERROR: sfdx-project.json packageDirectories[0].path must be a relative path inside the project");
}

const BUNDLES_DIR = path.resolve(PROJECT_ROOT, sourcePath, "main", "default", "uiBundles");

if (!isInside(PROJECT_ROOT, BUNDLES_DIR)) {
  fail(1, `ERROR: packageDirectories[0].path "${sourcePath}" resolves outside the project root; refusing to use it`);
}

if (!fs.existsSync(BUNDLES_DIR) || !fs.statSync(BUNDLES_DIR).isDirectory()) {
  fail(1, `ERROR: No uiBundles/ directory found at ${BUNDLES_DIR}`);
}

// Re-check after resolving symlinks so a symlinked path cannot escape the project.
const REAL_ROOT = fs.realpathSync(PROJECT_ROOT);
if (!isInside(REAL_ROOT, fs.realpathSync(BUNDLES_DIR))) {
  fail(1, `ERROR: ${BUNDLES_DIR} resolves (via symlink) outside the project root; refusing to use it`);
}

const bundleDirs = fs
  .readdirSync(BUNDLES_DIR, { withFileTypes: true })
  .filter((entry) => entry.isDirectory())
  .map((entry) => path.join(BUNDLES_DIR, entry.name))
  .filter((dir) => isInside(REAL_ROOT, fs.realpathSync(dir)))
  .sort();

if (bundleDirs.length === 0) {
  fail(1, `ERROR: ${BUNDLES_DIR} exists but contains no bundle subdirectories`);
}

if (bundleDirs.length > 1) {
  console.error(
    "AMBIGUOUS: Multiple UI bundle directories found — ask the user which one they mean before editing or running any command:",
  );
  for (const dir of bundleDirs) {
    console.error(`  - ${dir}`);
  }
  process.exit(2);
}

console.log(bundleDirs[0]);
process.exit(0);
