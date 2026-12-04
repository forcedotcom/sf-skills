#!/usr/bin/env node
// Creates a regex custom rule in code-analyzer.yml
// Usage: node create-regex-rule.js --name <name> --regex <pattern> --description <desc> [options]

const fs = require("fs");
const path = require("path");

function printUsage() {
  console.error(`Usage: node create-regex-rule.js --name <name> --regex <pattern> --description <desc> [options]

Required:
  --name <name>              Rule name (PascalCase, no spaces)
  --regex <pattern>          Regex in /pattern/flags format
  --description <desc>       What the rule checks

Optional:
  --violation-message <msg>  Message shown on violation
  --severity <1-5>           Severity level (default: 3)
  --tags <tag1,tag2>         Comma-separated tags (default: Recommended,Custom)
  --file-extensions <exts>   Comma-separated extensions (e.g., .cls,.trigger)
  --regex-ignore <pattern>   Negative pattern to exclude matches
  --config-file <path>       Path to code-analyzer.yml (default: ./code-analyzer.yml)

Examples:
  node create-regex-rule.js --name NoHardcodedIds --regex "/[0-9a-zA-Z]{18}/g" --description "Detects hardcoded IDs" --severity 2 --file-extensions ".cls,.trigger"
  node create-regex-rule.js --name NoTodos --regex "/TODO|FIXME/gi" --description "Flags TODO comments" --severity 4`);
  process.exit(1);
}

// Refuse to read/write outside the project (current working directory). Symlinks are
// resolved on the nearest existing ancestor so a link cannot be used to escape.
function assertInsideProject(target, flag) {
  const root = fs.realpathSync(process.cwd());
  let probe = path.resolve(target);
  const tail = [];
  while (!fs.lstatSync(probe, { throwIfNoEntry: false }) && path.dirname(probe) !== probe) {
    tail.unshift(path.basename(probe));
    probe = path.dirname(probe);
  }
  let base;
  try { base = fs.realpathSync(probe); } catch { console.error(`Error: ${flag} cannot be resolved (broken symlink?): ${target}`); process.exit(1); }
  const real = path.join(base, ...tail);
  if (real !== root && !real.startsWith(root + path.sep)) {
    console.error(`Error: ${flag} resolves outside the project (${real}). Paths must stay inside ${root}.`);
    process.exit(1);
  }
}

// Parse arguments
const args = process.argv.slice(2);
if (args.length < 1 || args[0] === "--help" || args[0] === "-h") {
  printUsage();
}

const options = {
  name: null,
  regex: null,
  description: null,
  violationMessage: null,
  severity: 3,
  tags: ["Recommended", "Custom"],
  fileExtensions: null,
  regexIgnore: null,
  configFile: "./code-analyzer.yml",
};

for (let i = 0; i < args.length; i++) {
  switch (args[i]) {
    case "--name": options.name = args[++i]; break;
    case "--regex": options.regex = args[++i]; break;
    case "--description": options.description = args[++i]; break;
    case "--violation-message": options.violationMessage = args[++i]; break;
    case "--severity": options.severity = parseInt(args[++i], 10); break;
    case "--tags": options.tags = args[++i].split(",").map(t => t.trim()); break;
    case "--file-extensions": options.fileExtensions = args[++i].split(",").map(e => e.trim()); break;
    case "--regex-ignore": options.regexIgnore = args[++i]; break;
    case "--config-file": options.configFile = args[++i]; break;
    default:
      console.error(`Unknown option: ${args[i]}`);
      printUsage();
  }
}

// Validate required fields
if (!options.name) { console.error("Error: --name is required"); process.exit(1); }
if (!options.regex) { console.error("Error: --regex is required"); process.exit(1); }
if (!options.description) { console.error("Error: --description is required"); process.exit(1); }

// Validate rule name
const RULE_NAME_PATTERN = /^[A-Za-z@][A-Za-z_0-9@\-/]*$/;
if (!RULE_NAME_PATTERN.test(options.name)) {
  console.error(`Error: Invalid rule name "${options.name}". Must match: ${RULE_NAME_PATTERN}`);
  process.exit(1);
}

// Validate regex format — must be /pattern/flags with no surrounding whitespace
// and the flags portion must contain only valid JavaScript regex flag characters.
options.regex = options.regex.trim();
if (!options.regex.startsWith("/") || options.regex.lastIndexOf("/") <= 0) {
  console.error(`Error: Regex must be in /pattern/flags format. Got: "${options.regex}"`);
  process.exit(1);
}
const lastSlash = options.regex.lastIndexOf("/");
const flags = options.regex.slice(lastSlash + 1);
if (!flags) {
  console.error(`Error: Regex must include flags after the closing /. Use /pattern/g at minimum. Got: "${options.regex}"`);
  process.exit(1);
}
// Strict flags validation — only valid JS regex flag chars allowed, no spaces, no junk.
if (!/^[gimsuy]+$/.test(flags)) {
  console.error(`Error: Invalid regex flags "${flags}". Allowed: g, i, m, s, u, y (no spaces, no other characters). Got: "${options.regex}"`);
  process.exit(1);
}
// Code Analyzer regex rules require the global flag.
if (!flags.includes("g")) {
  console.error(`Error: Regex must include the global flag 'g'. Got flags: "${flags}"`);
  process.exit(1);
}

// The pattern must compile, must not match everything, and must not contain nested
// quantifiers (catastrophic backtracking would hang every scan).
function validatePattern(spec, flag) {
  const idx = spec.lastIndexOf("/");
  const body = spec.slice(1, idx);
  const fl = spec.slice(idx + 1);
  if (body === "") {
    console.error(`Error: ${flag} pattern is empty and would match everywhere.`);
    process.exit(1);
  }
  try { new RegExp(body, fl); } catch (e) {
    console.error(`Error: ${flag} is not a valid regular expression: ${e.message}. A bad pattern would stop the whole regex engine from loading.`);
    process.exit(1);
  }
  if (/^\.[*+?]?$/.test(body)) {
    console.error(`Error: ${flag} "${spec}" matches every character and would flag the whole codebase. Use a more specific pattern.`);
    process.exit(1);
  }
  // Catastrophic backtracking cannot be detected reliably by inspecting the text, so
  // run the pattern against adversarial probe strings in a child process with a timeout.
  const letters = [...new Set((body.match(/[A-Za-z0-9]/g) || []))].slice(0, 6);
  const probes = [...new Set(["a", "0", " ", ".", "-", "\n", ...letters])].map(ch => ch.repeat(45) + "!");
  const probe = require("child_process").spawnSync(process.execPath, ["-e",
    "const [b,f,...p]=process.argv.slice(1);const r=new RegExp(b,f);for(const s of p){r.lastIndex=0;r.test(s);}",
    "--", body, fl, ...probes], { timeout: 3000, stdio: "ignore" });
  if (probe.error && probe.error.code === "ETIMEDOUT") {
    console.error(`Error: ${flag} backtracks catastrophically on short inputs (ReDoS) and would hang scans. Rewrite it without overlapping quantified alternatives or nested quantifiers.`);
    process.exit(1);
  }
}
validatePattern(options.regex, "--regex");

if (options.regexIgnore) {
  options.regexIgnore = options.regexIgnore.trim();
  const ri = options.regexIgnore;
  const riFlags = ri.slice(ri.lastIndexOf("/") + 1);
  if (!ri.startsWith("/") || ri.lastIndexOf("/") <= 0 || !/^[gimsuy]+$/.test(riFlags) || !riFlags.includes("g")) {
    console.error(`Error: --regex-ignore must be in /pattern/flags format and include the global flag 'g' (e.g. /\\/\\/.*$/g). Got: "${ri}"`);
    process.exit(1);
  }
  validatePattern(ri, "--regex-ignore");
}

assertInsideProject(options.configFile, "--config-file");

// Validate severity
if (!Number.isInteger(options.severity) || options.severity < 1 || options.severity > 5) {
  console.error("Error: Severity must be 1-5");
  process.exit(1);
}

// Validate tags and file extensions. These are written into YAML, so only a
// conservative character set is accepted (no quotes, newlines, colons, etc.).
const SAFE_TAG_PATTERN = /^[A-Za-z0-9_.-]+$/;
const SAFE_EXTENSION_PATTERN = /^\.[A-Za-z0-9][A-Za-z0-9_.-]*$/;

function safeTag(tag) {
  return SAFE_TAG_PATTERN.test(tag);
}

function safeExtension(ext) {
  return SAFE_EXTENSION_PATTERN.test(ext);
}

for (const tag of options.tags || []) {
  if (!safeTag(tag)) {
    console.error(`Error: Invalid tag ${JSON.stringify(tag)}. Tags may only contain letters, digits, '_', '.' and '-' (must match ${SAFE_TAG_PATTERN}).`);
    process.exit(1);
  }
}

if (options.fileExtensions) {
  for (const ext of options.fileExtensions) {
    if (!safeExtension(ext)) {
      console.error(`Error: Invalid file extension ${JSON.stringify(ext)}. Must start with a dot followed by letters, digits, '_', '.' or '-' (e.g. ".cls"; must match ${SAFE_EXTENSION_PATTERN}).`);
      process.exit(1);
    }
  }
}

// Free-text values are single-line YAML scalars; reject line breaks / control characters.
for (const [flag, value] of [["--regex", options.regex], ["--description", options.description], ["--violation-message", options.violationMessage], ["--regex-ignore", options.regexIgnore]]) {
  if (value && /[\u0000-\u001f\u007f]/.test(value)) {
    console.error(`Error: ${flag} must not contain newlines or control characters.`);
    process.exit(1);
  }
}

// Safely quote a string for YAML output.
// CRITICAL: regex patterns contain backslashes (`\.`, `\d`, `\\`, etc.).
// Double-quoted YAML treats `\` as an escape introducer — `\.` is an unknown
// escape and YAML rejects the file with "unknown escape sequence". Single-quoted
// YAML treats backslash as literal, which is exactly what regex needs.
// Strategy:
//   - If value contains a backslash → ALWAYS use single quotes (escape ' as '')
//   - Else if value has no quotes → double quotes (simplest, most readable)
//   - Else → single quotes (escape ' as '')
function yamlQuote(value) {
  const hasBackslash = value.includes("\\");
  const hasSingle = value.includes("'");
  const hasDouble = value.includes('"');

  if (!hasBackslash && !hasSingle && !hasDouble) {
    return `"${value}"`;
  }

  // Single-quoted YAML: only ' needs escaping (as ''). Backslashes pass through.
  const escaped = value.replace(/'/g, "''");
  return `'${escaped}'`;
}

// Build the rule YAML block
function buildRuleYaml(ruleIndent) {
  const indent = " ".repeat(ruleIndent);
  const lines = [];
  lines.push(`${indent}${options.name}:`);
  lines.push(`${indent}  regex: ${yamlQuote(options.regex)}`);
  lines.push(`${indent}  description: ${yamlQuote(options.description)}`);

  if (options.violationMessage) {
    lines.push(`${indent}  violation_message: ${yamlQuote(options.violationMessage)}`);
  }

  lines.push(`${indent}  severity: ${options.severity}`);

  if (options.tags && options.tags.length > 0) {
    lines.push(`${indent}  tags:`);
    options.tags.forEach(tag => lines.push(`${indent}    - ${yamlQuote(tag)}`));
  }

  if (options.fileExtensions && options.fileExtensions.length > 0) {
    lines.push(`${indent}  file_extensions:`);
    options.fileExtensions.forEach(ext => lines.push(`${indent}    - ${yamlQuote(ext)}`));
  }

  if (options.regexIgnore) {
    lines.push(`${indent}  regex_ignore: ${yamlQuote(options.regexIgnore)}`);
  }

  return lines.join("\n");
}

// ---------------------------------------------------------------------------
// Minimal, dependency-free, indentation-aware YAML editing.
// Edits the existing config in place (comments, ordering and unrelated keys are
// preserved) and reuses existing `engines:` / engine / list keys instead of
// creating duplicates. Only block-style YAML is supported; if a key on the path
// uses flow style (e.g. `pmd: {}` or `custom_rulesets: []`) we stop with a clear
// error rather than risk corrupting the file.
// ---------------------------------------------------------------------------
function yamlIndentOf(line) { return line.length - line.trimStart().length; }
function isYamlContent(line) { const t = line.trim(); return t !== "" && !t.startsWith("#"); }
function escapeRegExp(s) { return s.replace(/[.*+?^${}()|[\]\\\/-]/g, "\\$&"); }

// Index of `key:` at exactly `indent` within lines[start, end), or -1.
function findYamlKey(lines, start, end, indent, key) {
  const re = new RegExp(`^(?:"${escapeRegExp(key)}"|'${escapeRegExp(key)}'|${escapeRegExp(key)})\\s*:(.*)$`);
  for (let i = start; i < end; i++) {
    if (!isYamlContent(lines[i]) || yamlIndentOf(lines[i]) !== indent) continue;
    const m = re.exec(lines[i].trim());
    if (!m) continue;
    if (m[1].replace(/(^|\s)#.*$/, "").trim() !== "") {
      throw new Error(`"${key}" in the config file uses an inline/flow value ("${m[1].trim()}"). Convert it to block-style YAML and re-run.`);
    }
    return i;
  }
  return -1;
}

// Extent of the block owned by the key at keyIdx. A sequence may sit at the same
// indent as its key ("key:\n- item"), which isSeq allows for.
function yamlSection(lines, keyIdx, keyIndent, isSeq) {
  let j = keyIdx + 1;
  let insertAt = keyIdx + 1;
  for (; j < lines.length; j++) {
    if (!isYamlContent(lines[j])) continue;
    const ind = yamlIndentOf(lines[j]);
    if (ind > keyIndent || (isSeq && ind === keyIndent && lines[j].trim().startsWith("-"))) {
      insertAt = j + 1;
    } else {
      break;
    }
  }
  return { end: j, insertAt };
}

// Walks/creates the key path (e.g. ["engines", "pmd", "custom_rulesets"]).
// Returns the last key's child indent, the range of its block and an insert point.
function ensureYamlPath(lines, keys, lastIsSeq) {
  let start = 0, end = lines.length, indent = 0, sec = null;
  for (let k = 0; k < keys.length; k++) {
    let idx = findYamlKey(lines, start, end, indent, keys[k]);
    if (idx === -1) {
      let at = start;
      for (let i = start; i < end; i++) if (isYamlContent(lines[i])) at = i + 1;
      lines.splice(at, 0, " ".repeat(indent) + keys[k] + ":");
      idx = at;
      end = Math.max(end, at + 1);
    }
    sec = yamlSection(lines, idx, indent, lastIsSeq && k === keys.length - 1);
    let child = indent + 2;
    for (let i = idx + 1; i < sec.end; i++) {
      if (isYamlContent(lines[i])) { child = yamlIndentOf(lines[i]); break; }
    }
    start = idx + 1;
    end = sec.end;
    indent = child;
  }
  return { childIndent: indent, start, end, insertAt: sec.insertAt };
}

// Read or create config file
const configPath = path.resolve(options.configFile);
const rawConfig = fs.existsSync(configPath) ? fs.readFileSync(configPath, "utf8") : "";
// A leading UTF-8 BOM would be read as indentation by the YAML editor and hide the first key
// (e.g. `engines:`), so edit the text without it and restore it on write.
const hasBom = rawConfig.charCodeAt(0) === 0xFEFF;
const existingConfig = hasBom ? rawConfig.slice(1) : rawConfig;
const eol = existingConfig.includes("\r\n") ? "\r\n" : "\n";
const configLines = existingConfig === "" ? [] : existingConfig.split(/\r?\n/);

let updatedConfig;
try {
  const sec = ensureYamlPath(configLines, ["engines", "regex", "custom_rules"], false);

  // Check if the rule already exists under engines.regex.custom_rules
  if (findYamlKey(configLines, sec.start, sec.end, sec.childIndent, options.name) !== -1) {
    console.error(`Error: Rule "${options.name}" already exists in ${configPath}`);
    process.exit(1);
  }

  configLines.splice(sec.insertAt, 0, ...buildRuleYaml(sec.childIndent).split("\n"));
  updatedConfig = configLines.join(eol);
  if (!updatedConfig.endsWith(eol)) updatedConfig += eol;
} catch (e) {
  console.error(`Error: Could not update ${configPath}: ${e.message}`);
  process.exit(1);
}

// Write config
fs.mkdirSync(path.dirname(configPath), { recursive: true });
fs.writeFileSync(configPath, (hasBom ? "\uFEFF" : "") + updatedConfig, "utf8");

console.log(JSON.stringify({
  status: "success",
  ruleName: options.name,
  engine: "regex",
  configFile: configPath,
  message: `Rule "${options.name}" created. Validate with: sf code-analyzer rules --rule-selector regex:${options.name}`
}));
