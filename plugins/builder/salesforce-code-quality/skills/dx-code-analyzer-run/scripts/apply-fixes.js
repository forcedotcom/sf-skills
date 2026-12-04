#!/usr/bin/env node
// Apply engine-provided auto-fixes to source files
// Usage: node apply-fixes.js <path-to-results.json>
// WARNING: This modifies files in place. Ensure you have backups or are using version control.

const fs = require("fs");
const path = require("path");

if (process.argv.length < 3) {
  console.error("Usage: node apply-fixes.js <results-file.json>");
  process.exit(1);
}

const filePath = process.argv[2];
const data = JSON.parse(fs.readFileSync(filePath, "utf8"));
const runDir = data.runDir || "";

// Fix targets are confined to the current working directory (the project being
// fixed). loc.file and runDir come from the results JSON and are untrusted;
// resolving each target against cwd and rejecting anything that escapes it
// stops a crafted results file from writing arbitrary paths (e.g. /etc/passwd
// or ../../outside-project).
const baseDir = fs.realpathSync(process.cwd());

function isOutside(base, target) {
  const rel = path.relative(base, target);
  return rel === "" || rel.startsWith("..") || path.isAbsolute(rel);
}

function safeResolve(candidate) {
  if (typeof candidate !== "string" || !candidate) return null;
  let rel = candidate;
  // Engine output often uses absolute paths under the scan runDir; normalize
  // those to project-relative before confinement.
  if (runDir && rel.startsWith(runDir)) rel = rel.substring(runDir.length + 1);
  const resolved = path.resolve(baseDir, rel);
  // Lexical guard: rejects absolute paths and `..` traversal.
  if (isOutside(baseDir, resolved)) return null;
  // Symlink-aware guard: path.resolve/relative do not follow symlinks, so a
  // symlinked path component (e.g. `link/victim` where `link` -> outside the
  // tree) would pass the lexical check and let writeFileSync escape. Fix
  // targets are read before being written, so the file exists — resolve its
  // real path and re-check. Writing to the realpath also avoids following a
  // symlink at write time. A missing target (realpathSync throws) is skipped.
  let real;
  try {
    real = fs.realpathSync(resolved);
  } catch {
    return null;
  }
  if (isOutside(baseDir, real)) return null;
  return real;
}

// Group fixes by confined, absolute file path
const fileFixesMap = new Map();
let fixesSkippedUnsafe = 0;
data.violations.forEach(v => {
  if (v.fixes && v.fixes.length > 0) {
    v.fixes.forEach(fix => {
      const loc = fix.location;
      const filePath = safeResolve(loc.file);
      if (!filePath) {
        fixesSkippedUnsafe++;
        return;
      }

      if (!fileFixesMap.has(filePath)) fileFixesMap.set(filePath, []);
      fileFixesMap.get(filePath).push({
        startLine: loc.startLine,
        startColumn: loc.startColumn,
        endLine: loc.endLine,
        endColumn: loc.endColumn,
        fixedCode: fix.fixedCode,
        rule: v.rule,
        severity: v.severity
      });
    });
  }
});

// Sort fixes by line/column (descending) to apply bottom-up
// This ensures earlier fixes don't shift line numbers for later ones
fileFixesMap.forEach((fixes, file) => {
  fixes.sort((a, b) => {
    if (b.startLine !== a.startLine) return b.startLine - a.startLine;
    return b.startColumn - a.startColumn;
  });
});

// Apply fixes to each file
let filesModified = 0;
let fixesApplied = 0;
let fixesSkipped = 0;
const writeErrors = [];

// Outcome sidecar consumed by summarize-fixes.js so the summary reflects
// failures. Remove any stale one first so an old run is never reported.
const resultPath = path.resolve(process.argv[2]) + ".apply-result.json";
// Fingerprint of this results file: a fresh scan written to the same path has a different hash.
const resultsHash = require("crypto").createHash("sha256").update(fs.readFileSync(path.resolve(process.argv[2]))).digest("hex");
// If a previous run already applied fixes from this results file, refuse: the fix
// offsets are now stale and applying them again would corrupt the files.
try {
  const prev = JSON.parse(fs.readFileSync(resultPath, "utf8"));
  if (prev && prev.fixesApplied > 0 && (!prev.resultsHash || prev.resultsHash === resultsHash)) {
    console.error("Refusing to re-apply: fixes from this results file were already applied (" + resultPath + "). Re-scan to get a fresh results file, then apply again.");
    console.log(JSON.stringify({ success: false, alreadyApplied: true, filesModified: 0, fixesApplied: 0, fixesSkipped: 0, writeErrors: [] }));
    process.exit(1);
  }
} catch (e) { if (e && e.code !== "ENOENT" && !(e instanceof SyntaxError)) throw e; }
try { fs.unlinkSync(resultPath); } catch { /* none */ }

// Per-file ledger kept outside the project (survives a deleted sidecar or a filtered copy of
// the results): fixes already applied to a file whose content has not changed since are stale.
// It lives in a private per-user directory (not the shared temp dir) and is only used when
// that directory is a real, non-symlinked directory owned by this user with no group/other
// access; otherwise the ledger is skipped. Entries are read only if they are regular files and
// written via an exclusive temp file + rename, so a planted symlink is never followed.
const sha = t => require("crypto").createHash("sha256").update(t).digest("hex");
const ledgerDir = (() => {
  try {
    const dir = path.join(require("os").homedir(), ".cache", "ca-apply-ledger");
    fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
    const st = fs.lstatSync(dir);
    if (!st.isDirectory() || st.isSymbolicLink()) return null;
    if (typeof process.getuid === "function" && (st.uid !== process.getuid() || (st.mode & 0o077))) return null;
    return dir;
  } catch { return null; }
})();
const ledgerFile = filePath => path.join(ledgerDir, sha(filePath).slice(0, 32) + ".json");
const readLedger = filePath => {
  if (!ledgerDir) return null;
  try {
    const f = ledgerFile(filePath);
    if (!fs.lstatSync(f).isFile()) return null;
    return JSON.parse(fs.readFileSync(f, "utf8"));
  } catch { return null; }
};
// Returns null on success, otherwise the reason the ledger could not be written.
const writeLedger = (filePath, data) => {
  if (!ledgerDir) return "ledger directory ~/.cache/ca-apply-ledger is missing or not private to this user";
  const f = ledgerFile(filePath);
  const tmp = f + "." + process.pid + "." + require("crypto").randomBytes(6).toString("hex") + ".tmp";
  try {
    fs.writeFileSync(tmp, JSON.stringify(data), { encoding: "utf8", flag: "wx", mode: 0o600 });
    fs.renameSync(tmp, f);
    return null;
  } catch (err) {
    try { fs.unlinkSync(tmp); } catch { /* none */ }
    return err.message;
  }
};
const ledgerErrors = [];
const fixKey = f => sha([f.startLine, f.startColumn, f.endLine, f.endColumn, f.fixedCode].join("|"));
const appliedByRule = {};
const appliedBySeverity = {};

fileFixesMap.forEach((fixes, filePath) => {
  try {
    // Bind the write to the exact content the fixes are computed against:
    // edits are applied to this snapshot, and the file is re-read right before
    // writing; if it changed in between (or on any mismatch) nothing is written.
    const content = fs.readFileSync(filePath, "utf8");
    const ledger = readLedger(filePath);
    if (ledger && ledger.postHash === sha(content)) {
      const done = new Set(ledger.fixes);
      const fresh = fixes.filter(f => !done.has(fixKey(f)));
      fixesSkipped += fixes.length - fresh.length;
      fixes = fresh;
      if (fixes.length === 0) return;
    }
    const lines = content.split("\n");
    const appliedList = [];
    let appliedInFile = 0;
    let skippedInFile = 0;
    // Fixes run bottom-up; a fix that reaches past the start of the previously
    // applied one overlaps it and would corrupt the text, so skip it.
    let floor = null;

    fixes.forEach(fix => {
      const startIdx = fix.startLine - 1;
      const endIdx = fix.endLine - 1;
      if (!Number.isInteger(startIdx) || !Number.isInteger(endIdx) ||
          startIdx < 0 || endIdx >= lines.length || startIdx > endIdx ||
          typeof fix.fixedCode !== "string") {
        skippedInFile++;
        return;
      }

      if (floor && (fix.endLine > floor.line || (fix.endLine === floor.line && fix.endColumn > floor.col))) {
        skippedInFile++;
        return;
      }
      floor = { line: fix.startLine, col: fix.startColumn };

      // Handle multi-line replacements: splice out old lines, insert new content
      const firstLine = lines[startIdx];
      const lastLine = lines[endIdx];
      const before = firstLine.substring(0, fix.startColumn - 1);
      const after = lastLine.substring(fix.endColumn - 1);
      const replacement = before + fix.fixedCode + after;

      // Remove the spanned lines and insert the replacement
      lines.splice(startIdx, endIdx - startIdx + 1, replacement);
      appliedInFile++;
      appliedList.push(fix);
    });

    fixesSkipped += skippedInFile;
    if (appliedInFile === 0) return;

    if (fs.readFileSync(filePath, "utf8") !== content) {
      fixesSkipped += appliedInFile;
      writeErrors.push({ file: filePath, error: "File changed since it was read; fixes not applied" });
      console.error("Error fixing " + filePath + ": file changed since it was read; skipped");
      return;
    }

    const newContent = lines.join("\n");
    fs.writeFileSync(filePath, newContent, "utf8");
    const ledgerErr = writeLedger(filePath, { postHash: sha(newContent), fixes: appliedList.map(fixKey) });
    if (ledgerErr) {
      // The fixes are on disk but not recorded: a filtered or copied results file for this
      // file would not be recognised as already applied, so the caller must re-scan first.
      ledgerErrors.push({ file: filePath, error: ledgerErr });
      console.error("Warning: fixes applied to " + filePath + " but not recorded in the apply ledger (" + ledgerErr + "). Re-scan before applying any other results file to this file.");
    }
    appliedList.forEach(f => {
      appliedByRule[f.rule] = (appliedByRule[f.rule] || 0) + 1;
      appliedBySeverity[f.severity] = (appliedBySeverity[f.severity] || 0) + 1;
    });
    fixesApplied += appliedInFile;
    filesModified++;
  } catch (err) {
    writeErrors.push({ file: filePath, error: err.message });
    console.error("Error fixing " + filePath + ": " + err.message);
  }
});

const summary = {
  resultsHash,
  appliedByRule,
  appliedBySeverity,
  success: writeErrors.length === 0,
  filesModified,
  fixesApplied,
  fixesSkipped,
  fixesSkippedUnsafe,
  totalFixableFiles: fileFixesMap.size,
  writeErrors,
  ledgerErrors,
};
try {
  fs.writeFileSync(resultPath, JSON.stringify(summary), "utf8");
} catch (err) {
  console.error("Warning: could not write apply result file: " + err.message);
}
console.log(JSON.stringify(summary));
if (!summary.success) process.exit(1);
