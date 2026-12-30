#!/usr/bin/env node
// Generate a `sf template generate project` starter and flatten it so the
// contents land directly at the target root (no `<name>/` wrapper subfolder).
//
// Usage: node <skill_dir>/scripts/generate-project.mjs <name> <dest> <template> [--overwrite]
//   <name>        — project name passed to `sf template generate project --name`
//                   (letters and digits only)
//   <dest>        — target root directory the contents should land in
//                   (so sfdx-project.json sits at <dest>/sfdx-project.json)
//   <template>    — the `--template` flag value from the chosen framework reference
//                   (letters, digits, hyphens and underscores only)
//   --overwrite   — allow the template to replace paths that already exist in
//                   <dest>. Without it the script refuses and lists the conflicts.
//
// Always invoke via `node` (never as a bare executable, and never wrap this
// in a bash/cmd/PowerShell script) so this works on Windows cmd/PowerShell
// as well as macOS/Linux/Git Bash. Pass <name>/<dest>/<template> as literal
// argv values — do not rely on shell variable assignment/interpolation
// (`$VAR` / `%VAR%` / `$env:VAR` differ per shell).
//
// Every value that reaches a shell is validated against a strict allowlist
// first. <dest> never reaches a shell at all: `sf` runs with cwd set to a
// staging folder and `--output-dir .`. A shell is used only on Windows, where
// globally-installed CLIs are `.cmd`/`.ps1` wrappers that spawn() cannot find
// without one.
//
// `sf` writes into a fresh, uniquely named staging folder inside <dest>, never
// into <dest>/<name> directly. A name such as `scripts` or `config` would
// otherwise be the same folder as a template entry, and the flatten would
// delete the project it is moving. The staging folder sits inside <dest> so the
// final moves are same-filesystem renames, and it is removed on every exit path.
//
// Exit 0 on success (project landed at <dest>).
// Exit 1 if an argument is invalid, the flatten would replace existing paths
// without --overwrite, the generated project has no sfdx-project.json, or the
// flatten didn't result in a valid project root. If `sf template generate
// project` fails, its exit code is passed through.

import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { flattenProject, findConflicts } from "./flatten-project.mjs";

const NAME_RE = /^[A-Za-z0-9]+$/;
const TEMPLATE_RE = /^[A-Za-z0-9_-]+$/;

class ExitError extends Error {
  constructor(message, code = 1) {
    super(message);
    this.code = code;
  }
}

// Dotfiles the template ships (.gitignore, .forceignore, .prettierrc, .husky, ...)
// are usually the user's own repo settings, so they are called out separately:
// replacing them is rarely what the user wants.
function describeConflicts(conflicts, destDir) {
  const lines = [`ERROR: the template would replace ${conflicts.length} existing path(s) in ${destDir}:`];
  for (const c of conflicts) {
    const note = path.basename(c).startsWith(".") ? "  (config dotfile — likely the user's own repo settings)" : "";
    lines.push(`  - ${c}${note}`);
  }
  lines.push("Nothing was changed. Ask the user, then re-run with --overwrite or choose an empty destination.");
  return lines.join("\n");
}

function generate(name, destDir, template, overwrite, stagingDir) {
  const srcDir = path.join(stagingDir, name);

  const result = spawnSync(
    "sf",
    ["template", "generate", "project", "--name", name, "--template", template, "--output-dir", "."],
    { cwd: stagingDir, stdio: "inherit", shell: process.platform === "win32" },
  );
  if (result.error) {
    throw new ExitError(`ERROR: failed to run "sf template generate project": ${result.error.message}`);
  }
  if (result.status !== 0) {
    throw new ExitError("", result.status ?? 1);
  }
  if (!fs.existsSync(path.join(srcDir, "sfdx-project.json"))) {
    throw new ExitError(`ERROR: generated project has no sfdx-project.json: ${srcDir}`);
  }

  let conflicts;
  try {
    conflicts = findConflicts(srcDir, destDir);
  } catch (err) {
    throw new ExitError(`ERROR: could not check ${destDir} for existing files: ${err.message}`);
  }
  if (conflicts.length > 0 && !overwrite) {
    throw new ExitError(describeConflicts(conflicts, destDir));
  }

  try {
    flattenProject(srcDir, destDir, { overwrite });
  } catch (err) {
    throw new ExitError(`ERROR: ${err.message}`);
  }

  const destProjectFile = path.join(destDir, "sfdx-project.json");
  if (!fs.existsSync(destProjectFile)) {
    throw new ExitError(`FAILED: sfdx-project.json not found at ${destProjectFile} — flatten did not run correctly`);
  }
  return destProjectFile;
}

function main() {
  const args = process.argv.slice(2);
  const overwrite = args.includes("--overwrite");
  const [name, dest, template, ...extra] = args.filter((a) => a !== "--overwrite");

  if (!name || !dest || !template || extra.length > 0) {
    throw new ExitError("usage: node <skill_dir>/scripts/generate-project.mjs <name> <dest> <template> [--overwrite]");
  }
  if (!NAME_RE.test(name)) {
    throw new ExitError(`ERROR: invalid project name "${name}": use letters and digits only`);
  }
  if (!TEMPLATE_RE.test(template)) {
    throw new ExitError(`ERROR: invalid template "${template}": use letters, digits, hyphens and underscores only`);
  }

  const destDir = path.resolve(dest);
  fs.mkdirSync(destDir, { recursive: true });
  const stagingDir = fs.mkdtempSync(path.join(destDir, ".sf-generate-"));
  try {
    const destProjectFile = generate(name, destDir, template, overwrite, stagingDir);
    console.log(`OK: project root landed at ${destDir} (${destProjectFile})`);
  } finally {
    fs.rmSync(stagingDir, { recursive: true, force: true });
  }
}

try {
  main();
} catch (err) {
  if (!(err instanceof ExitError)) throw err;
  if (err.message) console.error(err.message);
  process.exitCode = err.code;
}
