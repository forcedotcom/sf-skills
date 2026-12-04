#!/usr/bin/env node
// Parse Code Analyzer JSON results and extract summary data
// Usage: node parse-results.js <path-to-results.json>

const fs = require("fs");

if (process.argv.length < 3) {
  console.error("Usage: node parse-results.js <results-file.json>");
  process.exit(1);
}

const filePath = process.argv[2];
const data = JSON.parse(fs.readFileSync(filePath, "utf8"));
const runDir = data.runDir || "";

// Engine failures (e.g. UninstantiableEngineError when Java/Python is missing) are
// reported by the CLI as exit-0 "violations". Report them separately so they are
// never presented as code findings.
const isEngineError = v => /^(Uninstantiable|Unexpected)EngineError$/.test(v.rule || "") &&
  (!Array.isArray(v.locations) || v.locations.length === 0 || v.locations.every(l => !l.file || l.file === "unknown"));
const engineErrors = data.violations.filter(isEngineError).map(v => ({
  engine: v.engine, rule: v.rule, message: String(v.message || "").split("\n")[0].slice(0, 300)
}));
data.violations = data.violations.filter(v => !isEngineError(v));
const c = { total: 0, sev1: 0, sev2: 0, sev3: 0, sev4: 0, sev5: 0 };
data.violations.forEach(v => { c.total++; if (v.severity >= 1 && v.severity <= 5) c["sev" + v.severity]++; });

// Summary counts
const summary = {
  total: c.total, sev1: c.sev1, sev2: c.sev2, sev3: c.sev3, sev4: c.sev4, sev5: c.sev5,
  engineErrors,
  topViolations: [],
  topRules: [],
  topFiles: []
};

// Top 10 violations sorted by severity
const sorted = data.violations.slice().sort((a, b) => a.severity - b.severity || a.rule.localeCompare(b.rule));
sorted.slice(0, 10).forEach(v => {
  const loc = v.locations && v.locations[0] || {};
  let file = loc.file || "unknown";
  if (runDir && file.startsWith(runDir)) file = file.substring(runDir.length + 1);
  file = file.split("/").pop();
  summary.topViolations.push({ rule: v.rule, engine: v.engine, sev: v.severity, file: file, line: loc.startLine || 0 });
});

// Top 10 rules by frequency
const ruleCounts = {};
const ruleEngines = {};
data.violations.forEach(v => {
  ruleCounts[v.rule] = (ruleCounts[v.rule] || 0) + 1;
  if (!ruleEngines[v.rule]) ruleEngines[v.rule] = v.engine;
});
Object.entries(ruleCounts).sort((a, b) => b[1] - a[1]).slice(0, 10).forEach(([rule, count]) => {
  summary.topRules.push({ rule, engine: ruleEngines[rule], count });
});

// Top 5 files by violation count
const fileCounts = {};
data.violations.forEach(v => {
  const loc = v.locations && v.locations[0] || {};
  let file = loc.file || "unknown";
  if (runDir && file.startsWith(runDir)) file = file.substring(runDir.length + 1);
  fileCounts[file] = (fileCounts[file] || 0) + 1;
});
Object.entries(fileCounts).sort((a, b) => b[1] - a[1]).slice(0, 5).forEach(([file, count]) => {
  summary.topFiles.push({ file, count });
});

console.log(JSON.stringify(summary));
if (engineErrors.length > 0) {
  console.error("WARNING: " + engineErrors.length + " engine error(s) - an engine did not run, so the results are INCOMPLETE. Do not report these as code violations; tell the user which engine failed and why (see references/error-handling.md).");
}
