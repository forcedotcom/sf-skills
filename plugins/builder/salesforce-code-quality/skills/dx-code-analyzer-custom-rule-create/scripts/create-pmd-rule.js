#!/usr/bin/env node
// Creates a PMD XPath custom rule (XML ruleset file + config reference)
// Usage: node create-pmd-rule.js --name <name> --xpath <expression> --message <msg> [options]

const fs = require("fs");
const path = require("path");

function printUsage() {
  console.error(`Usage: node create-pmd-rule.js --name <name> --xpath <expression> --message <msg> [options]

Required:
  --name <name>              Rule name (PascalCase, no spaces)
  --xpath <expression>       XPath expression to match violations
  --message <msg>            Violation message shown to users

Optional:
  --description <desc>       Detailed rule description (default: same as message)
  --language <lang>          PMD language (default: apex)
  --priority <1-5>           PMD priority (default: 3)
  --example <code>           Example violating code snippet
  --config-file <path>       Path to code-analyzer.yml (default: ./code-analyzer.yml)
  --ruleset-dir <dir>        Directory for ruleset XML (default: ./custom-rules)

Examples:
  node create-pmd-rule.js --name NoSystemDebug --xpath "//MethodCallExpression[@FullMethodName='System.debug']" --message "System.debug not allowed" --priority 3
  node create-pmd-rule.js --name SoqlInLoop --xpath "//ForEachStatement//SoqlExpression" --message "SOQL inside loop" --priority 2`);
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
  xpath: null,
  message: null,
  description: null,
  language: "apex",
  priority: 3,
  example: null,
  configFile: "./code-analyzer.yml",
  rulesetDir: "./custom-rules",
};

for (let i = 0; i < args.length; i++) {
  switch (args[i]) {
    case "--name": options.name = args[++i]; break;
    case "--xpath": options.xpath = args[++i]; break;
    case "--message": options.message = args[++i]; break;
    case "--description": options.description = args[++i]; break;
    case "--language": options.language = args[++i]; break;
    case "--priority": options.priority = parseInt(args[++i], 10); break;
    case "--example": options.example = args[++i]; break;
    case "--config-file": options.configFile = args[++i]; break;
    case "--ruleset-dir": options.rulesetDir = args[++i]; break;
    default:
      console.error(`Unknown option: ${args[i]}`);
      printUsage();
  }
}

// Validate required fields
if (!options.name) { console.error("Error: --name is required"); process.exit(1); }
if (!options.xpath) { console.error("Error: --xpath is required"); process.exit(1); }
if (!options.message) { console.error("Error: --message is required"); process.exit(1); }

// Validate rule name
// "/" is not allowed: the name is used as a file name and PMD rule names cannot contain it.
const RULE_NAME_PATTERN = /^[A-Za-z@][A-Za-z_0-9@\-]*$/;
if (!RULE_NAME_PATTERN.test(options.name)) {
  console.error(`Error: Invalid rule name "${options.name}". Must match: ${RULE_NAME_PATTERN}`);
  process.exit(1);
}

assertInsideProject(options.configFile, "--config-file");
assertInsideProject(options.rulesetDir, "--ruleset-dir");

// Validate priority
if (!Number.isInteger(options.priority) || options.priority < 1 || options.priority > 5) {
  console.error("Error: Priority must be 1-5");
  process.exit(1);
}

// Validate language
const VALID_LANGUAGES = ["apex", "visualforce", "html", "xml", "javascript"];
if (!VALID_LANGUAGES.includes(options.language.toLowerCase())) {
  console.error(`Error: Invalid language "${options.language}". Supported: ${VALID_LANGUAGES.join(", ")}`);
  process.exit(1);
}

// Set defaults
if (!options.description) {
  options.description = options.message;
}

// Make a string safe to embed inside a CDATA section. "]]>" would terminate the
// section early (allowing XML injection), so split it across two CDATA sections.
function cdataSafe(value) {
  return String(value).replace(/]]>/g, "]]]]><![CDATA[>");
}

// Generate the PMD ruleset XML
function buildRulesetXml() {
  const safeXpath = cdataSafe(options.xpath);
  const safeExample = options.example ? cdataSafe(options.example) : null;
  const escMessage = options.message.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const escDescription = options.description.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

  let xml = `<?xml version="1.0" encoding="UTF-8"?>
<ruleset name="${options.name}CustomRules"
    xmlns="http://pmd.sourceforge.net/ruleset/2.0.0"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    xsi:schemaLocation="http://pmd.sourceforge.net/ruleset/2.0.0 https://pmd.sourceforge.io/ruleset_2_0_0.xsd">

    <description>Custom rules for ${options.name}</description>

    <rule name="${options.name}"
          language="${options.language}"
          message="${escMessage}"
          class="net.sourceforge.pmd.lang.rule.xpath.XPathRule">

        <description>${escDescription}</description>
        <priority>${options.priority}</priority>

        <properties>
            <property name="xpath">
                <value><![CDATA[
${safeXpath}
]]></value>
            </property>
        </properties>`;

  if (safeExample) {
    xml += `

        <example>
<![CDATA[
${safeExample}
]]>
        </example>`;
  }

  xml += `
    </rule>
</ruleset>
`;

  return xml;
}

// Quote a string for YAML output (single quotes when special characters are present).
function yamlQuote(value) {
  if (/[\\'"]/.test(value)) {
    return `'${value.replace(/'/g, "''")}'`;
  }
  return `"${value}"`;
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

// Add the ruleset path to engines.pmd.custom_rulesets in the config text.
// Returns the updated text (unchanged if the path is already referenced).
function addRulesetToConfig(configContent, rulesetRef) {
  const eol = configContent.includes("\r\n") ? "\r\n" : "\n";
  const lines = configContent === "" ? [] : configContent.split(/\r?\n/);
  const sec = ensureYamlPath(lines, ["engines", "pmd", "custom_rulesets"], true);

  for (let i = sec.start; i < sec.end; i++) {
    const t = lines[i].trim();
    if (!t.startsWith("-")) continue;
    const item = t.slice(1).replace(/(^|\s)#.*$/, "").trim().replace(/^(["'])(.*)\1$/, "$2");
    if (item === rulesetRef) return configContent; // already referenced - no duplicate entry
  }

  lines.splice(sec.insertAt, 0, `${" ".repeat(sec.childIndent)}- ${yamlQuote(rulesetRef)}`);
  let out = lines.join(eol);
  if (!out.endsWith(eol)) out += eol;
  return out;
}

const rulesetDir = path.resolve(options.rulesetDir);
const rulesetFileName = `${options.name}-pmd-ruleset.xml`;
const rulesetPath = path.join(rulesetDir, rulesetFileName);

assertInsideProject(rulesetPath, "ruleset file");
if (fs.lstatSync(rulesetPath, { throwIfNoEntry: false })) {
  console.error(`Error: Ruleset file already exists: ${rulesetPath}`);
  process.exit(1);
}

// Compute the config update BEFORE writing anything so a config problem leaves no partial state.
const configPath = path.resolve(options.configFile);
const rulesetRelativePath = path.relative(path.dirname(configPath), rulesetPath).split(path.sep).join("/");
const rawConfig = fs.existsSync(configPath) ? fs.readFileSync(configPath, "utf8") : "";
// A leading UTF-8 BOM would be read as indentation by the YAML editor and hide the first key
// (e.g. `engines:`), so edit the text without it and restore it on write.
const hasBom = rawConfig.charCodeAt(0) === 0xFEFF;
const existingConfig = hasBom ? rawConfig.slice(1) : rawConfig;
let updatedConfig;
try {
  updatedConfig = addRulesetToConfig(existingConfig, rulesetRelativePath);
} catch (e) {
  console.error(`Error: Could not update ${configPath}: ${e.message}`);
  process.exit(1);
}

const rulesetXml = buildRulesetXml();
if (!fs.existsSync(rulesetDir)) {
  fs.mkdirSync(rulesetDir, { recursive: true });
}
fs.writeFileSync(rulesetPath, rulesetXml, { encoding: "utf8", flag: "wx" });
if (updatedConfig !== existingConfig) {
  fs.mkdirSync(path.dirname(configPath), { recursive: true });
  fs.writeFileSync(configPath, (hasBom ? "\uFEFF" : "") + updatedConfig, "utf8");
}

console.log(JSON.stringify({
  status: "success",
  ruleName: options.name,
  engine: "pmd",
  language: options.language,
  rulesetFile: rulesetPath,
  configFile: configPath,
  message: `Rule "${options.name}" created. Validate with: sf code-analyzer rules --rule-selector pmd:${options.name}`
}));
