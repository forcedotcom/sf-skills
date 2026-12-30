#!/usr/bin/env node
// Flatten a `sf template generate project` result into the target root.
//
// Usage: node <skill_dir>/scripts/flatten-project.mjs <srcDir> <destDir> [--overwrite]
//   <srcDir>      — the generated project dir (the `<name>` subfolder the CLI nests output under)
//   <destDir>     — the target root the contents should land in (so sfdx-project.json sits at <destDir>/sfdx-project.json)
//   --overwrite   — allow generated entries to replace existing paths in <destDir>
//
// Moves every generated entry (incl. dotfiles) from <srcDir> up into <destDir>. Unrelated files
// already in <destDir> are left untouched. If a generated entry already exists in <destDir>, the
// flatten refuses and changes nothing unless overwrite is set — replacing is destructive (a
// recursive delete of the existing path), so it must be an explicit, user-approved choice.
// <srcDir> must sit inside <destDir>, so the move can never reach outside it, and no entry may
// target a folder that contains <srcDir> (replacing it would delete the source mid-move).
// Requires Node ≥ 16.7 for rmSync.
//
// Always invoke via `node` (never as a bare executable) so this works on Windows cmd/PowerShell
// as well as macOS/Linux/Git Bash. Uses fs/path APIs only — no shell-out — so path separators and
// move semantics are correct on every OS.

import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

function assertInside(src, dest) {
  const srcAbs = path.resolve(src);
  const destAbs = path.resolve(dest);
  const rel = path.relative(destAbs, srcAbs);
  if (!rel || rel.startsWith("..") || path.isAbsolute(rel)) {
    throw new Error(`source ${srcAbs} must be inside destination ${destAbs}`);
  }
  return [srcAbs, destAbs];
}

// Case-insensitive on purpose: on macOS/Windows `Scripts` and `scripts` are the same folder.
function containsPath(dir, p) {
  const rel = path.relative(dir.toLowerCase(), p.toLowerCase());
  return rel === "" || (!rel.startsWith("..") && !path.isAbsolute(rel));
}

// Entries of <src> that already exist in <dest> (the paths a flatten would replace).
export function findConflicts(src, dest) {
  const [srcAbs, destAbs] = assertInside(src, dest);
  return fs
    .readdirSync(srcAbs)
    .map((entry) => path.join(destAbs, entry))
    .filter(pathExists);
}

// lstat, not existsSync: a dangling symlink still occupies the name and would be
// replaced. Only a missing path counts as free; any other failure (permissions,
// I/O) is rethrown so the conflict check never passes on an unreadable target.
function pathExists(p) {
  try {
    fs.lstatSync(p);
    return true;
  } catch (err) {
    if (err.code === "ENOENT") return false;
    throw err;
  }
}

export function flattenProject(src, dest, { overwrite = false } = {}) {
  const [srcAbs, destAbs] = assertInside(src, dest);
  if (!fs.existsSync(path.join(srcAbs, "sfdx-project.json"))) {
    throw new Error("generated project has no sfdx-project.json: " + srcAbs);
  }

  const entries = fs.readdirSync(srcAbs);
  const enclosing = entries.map((e) => path.join(destAbs, e)).filter((t) => containsPath(t, srcAbs));
  if (enclosing.length > 0) {
    throw new Error(`generated entry would replace the folder being flattened: ${enclosing.join(", ")}`);
  }

  const conflicts = findConflicts(srcAbs, destAbs);
  if (conflicts.length > 0 && !overwrite) {
    throw new Error(
      `refusing to replace ${conflicts.length} existing path(s) without overwrite: ${conflicts.join(", ")}`,
    );
  }

  for (const entry of entries) {
    const target = path.join(destAbs, entry);
    fs.rmSync(target, { recursive: true, force: true });
    fs.renameSync(path.join(srcAbs, entry), target);
  }
}

function main() {
  const args = process.argv.slice(2);
  const overwrite = args.includes("--overwrite");
  const [src, dest, ...extra] = args.filter((a) => a !== "--overwrite");

  if (!src || !dest || extra.length > 0) {
    console.error("usage: node <skill_dir>/scripts/flatten-project.mjs <srcDir> <destDir> [--overwrite]");
    process.exit(1);
  }

  try {
    flattenProject(src, dest, { overwrite });
  } catch (err) {
    console.error(err.message);
    process.exit(1);
  }
}

// Only run as a CLI when invoked directly (not when imported by generate-project.mjs).
// pathToFileURL handles Windows drive letters/backslashes correctly (a manual
// `file://${path}` string would not).
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main();
}
