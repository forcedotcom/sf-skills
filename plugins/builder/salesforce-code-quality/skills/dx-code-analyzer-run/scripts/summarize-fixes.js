#!/usr/bin/env node
// Summarize applied fixes by severity and rule
// Usage: node summarize-fixes.js <path-to-results.json>

const fs = require("fs");

if (process.argv.length < 3) {
  console.error("Usage: node summarize-fixes.js <results-file.json>");
  process.exit(1);
}

const filePath = process.argv[2];
const data = JSON.parse(fs.readFileSync(filePath, "utf8"));

// Outcome written by apply-fixes.js (next to the results file). The summary
// must not claim success if any write failed or the apply step never ran.
let applyResult = null;
try {
  applyResult = JSON.parse(fs.readFileSync(require("path").resolve(filePath) + ".apply-result.json", "utf8"));
} catch {
  applyResult = null;
}

const fixesByRule = {};
const fixesBySeverity = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 };

// Prefer what was actually applied (apply-fixes.js records it) over what was merely available.
const applied = applyResult && applyResult.appliedByRule;
if (applied) {
  Object.assign(fixesByRule, applied);
  Object.entries(applyResult.appliedBySeverity || {}).forEach(([sev, n]) => { fixesBySeverity[sev] = n; });
}
(applied ? [] : data.violations).forEach(v => {
  if (v.fixes && v.fixes.length > 0) {
    const fixCount = v.fixes.length;
    fixesByRule[v.rule] = (fixesByRule[v.rule] || 0) + fixCount;
    fixesBySeverity[v.severity] += fixCount;
  }
});

const topRules = Object.entries(fixesByRule)
  .sort((a, b) => b[1] - a[1])
  .slice(0, 10)
  .map(([rule, count]) => ({ rule, count }));

const writeErrors = applyResult && Array.isArray(applyResult.writeErrors) ? applyResult.writeErrors : [];
const success = !!applyResult && applyResult.success === true && writeErrors.length === 0;

console.log(JSON.stringify({
  success,
  applyResultFound: !!applyResult,
  filesModified: applyResult ? applyResult.filesModified : undefined,
  fixesApplied: applyResult ? applyResult.fixesApplied : undefined,
  fixesSkipped: applyResult ? applyResult.fixesSkipped : undefined,
  writeErrors,
  ledgerErrors: applyResult && Array.isArray(applyResult.ledgerErrors) ? applyResult.ledgerErrors : [],
  fixesByRule: topRules,
  fixesBySeverity,
}));
if (applyResult && Array.isArray(applyResult.ledgerErrors) && applyResult.ledgerErrors.length > 0) {
  console.error("WARNING: " + applyResult.ledgerErrors.length + " modified file(s) are not recorded in the apply ledger. Do NOT run apply-fixes.js on any other results file (including a filtered copy) for them; re-scan first to get fresh offsets.");
}
if (success) {
  console.error("SUCCESS: Summary script completed. Present results to user and offer re-scan (Step 6.7).");
} else if (!applyResult) {
  console.error("WARNING: No apply result found; cannot confirm what was applied. Do NOT re-run apply-fixes.js on this results file: fixes may already be written and its offsets are now stale, so a second run would corrupt files. Check `git diff`, then re-scan for a fresh results file before applying again.");
  process.exitCode = 1;
} else {
  console.error("FAILED: " + writeErrors.length + " file(s) could not be fixed. Report the failures to the user; do not claim all fixes were applied.");
  process.exitCode = 1;
}
