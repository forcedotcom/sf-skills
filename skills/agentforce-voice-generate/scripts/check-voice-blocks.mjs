#!/usr/bin/env node
// Compiler oracle for the skill's own examples (maintainer tool; run via
// `bash tests/run.sh --check`). Every `modality voice:` block the skill
// teaches or emits must compile against the current salesforce/agentscript
// compiler, and must survive compilation intact.
//
// What it checks:
//   1. Every fenced code block in SKILL.md, references/**/*.md and
//      assets/*.md that contains `modality voice:` — wrapped in a neutral
//      host agent and compiled.
//   2. The voice block of every tests/fixtures/*/{input,expected-output}.agent.
//   3. Fixture delta: an expected output never adds a diagnostic its input
//      didn't have (after filtering fragment noise — fixtures are excerpts).
//
// Per voice block:
//   - 0 errors, 0 warnings in the host (the host itself is clean).
//   - V1 (flat) is a failure unless marked `# check: v1-legacy` or it's a
//     fixture input (inputs are source agents and may be legacy).
//   - V2 must produce a non-empty voice2_config, keep persona_id (as
//     voice_id), and keep every pronunciation, keyword and declared language.
//
// Markers (a comment line anywhere in the fence or .agent file):
//   # check: v1-legacy           allowed legacy example (read-only docs)
//   # check: skip                not checked (partial excerpt)
//   # check: expect <code>[,..]  must produce these codes or message fragments
//
// Exit: 0 pass, 1 failures, 2 validator not found.

import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { execFileSync } from "node:child_process";

// AGENTSCRIPT_HOME must point at your own local build of the open-source
// salesforce/agentscript compiler (default: ~/dev/agentscript). This script
// imports that build's entry point and nothing else.
const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const HOME = resolve(process.env.AGENTSCRIPT_HOME || join(homedir(), "dev", "agentscript"));
const ENTRY = join(HOME, "packages", "agentforce", "dist", "index.js");
const verbose = process.argv.includes("--verbose");

if (!existsSync(ENTRY)) {
  console.error(`Validator not found at ${ENTRY}. Build it (references/offline-validator-setup.md) or set AGENTSCRIPT_HOME.`);
  process.exit(2);
}
const { compileSource } = await import(pathToFileURL(ENTRY).href);
let sha = "unknown";
try {
  sha = execFileSync("git", ["-C", HOME, "rev-parse", "--short", "HEAD"], { stdio: ["ignore", "pipe", "ignore"] }).toString().trim();
} catch {}

const V1_KEYS = ["voice_id", "outbound_speed", "outbound_stability", "outbound_similarity", "outbound_style_exaggeration",
  "outbound_filler_sentences", "inbound_keywords", "inbound_filler_words_detection", "pronunciation_dict"];
// Diagnostics that come from a fixture being an excerpt, not from the rewrite.
const NOISE = [/^Missing config block/, /^No start_agent block found/, /developer_name/,
  /^config-missing-default-agent-user$/, /^undefined-reference$/, /^set-variables-unknown-variable$/,
  /^unused-variable$/, /not found in known variables/];

const indentOf = (l) => l.length - l.trimStart().length;
const isBlank = (l) => l.trim() === "" || l.trim().startsWith("#");

// Return the lines of the top-level block that starts with `header` (e.g.
// "modality voice:"), dedented, or null.
function extractBlock(lines, header) {
  const start = lines.findIndex((l) => l.replace(/#.*$/, "").trim() === header);
  if (start < 0) return null;
  const base = indentOf(lines[start]);
  const out = [lines[start].slice(base)];
  for (let i = start + 1; i < lines.length; i++) {
    const l = lines[i];
    if (!isBlank(l) && indentOf(l) <= base) break;
    out.push(l.slice(Math.min(base, indentOf(l))));
  }
  while (out.length && out[out.length - 1].trim() === "") out.pop();
  return { start, lines: out };
}

function markers(text) {
  const m = { legacy: false, skip: false, expect: [] };
  for (const [, body] of text.matchAll(/#\s*check:\s*([^\n]+)/g)) {
    const b = body.trim();
    if (b.startsWith("v1-legacy")) m.legacy = true;
    else if (b.startsWith("skip")) m.skip = true;
    else if (b.startsWith("expect")) m.expect.push(...b.slice(6).split(",").map((s) => s.trim()).filter(Boolean));
  }
  return m;
}

function childKeys(block) {
  // Direct children of `modality voice:` (one indent level below the header).
  const kids = block.slice(1).filter((l) => !isBlank(l));
  if (!kids.length) return [];
  const lvl = Math.min(...kids.map(indentOf));
  return kids.filter((l) => indentOf(l) === lvl).map((l) => l.trim().split(":")[0]);
}

function countKeywords(block) {
  const i = block.findIndex((l) => /^\s*keywords:/.test(l));
  if (i < 0) return 0;
  const inline = block[i].split("keywords:")[1].trim();
  if (inline.startsWith("[")) return (inline.match(/"[^"]*"/g) ?? []).length;
  const lvl = indentOf(block[i]);
  let n = 0;
  for (let j = i + 1; j < block.length; j++) {
    if (isBlank(block[j])) continue;
    if (indentOf(block[j]) <= lvl) break;
    if (block[j].trim().startsWith("- ")) n++;
  }
  return n;
}

// True when the block's top-level `outbound:` (the shallowest one; per-language
// outbound blocks sit deeper) has a `persona_id:` child. Indent-relative, so
// it holds for any indent width.
function writesPersonaId(block) {
  const outs = block.map((l, i) => [i, l]).filter(([, l]) => /^\s*outbound:\s*(#.*)?$/.test(l));
  if (!outs.length) return false;
  const lvl = Math.min(...outs.map(([, l]) => indentOf(l)));
  const [start] = outs.find(([, l]) => indentOf(l) === lvl);
  const kids = [];
  for (let j = start + 1; j < block.length; j++) {
    if (isBlank(block[j])) continue;
    if (indentOf(block[j]) <= lvl) break;
    kids.push(block[j]);
  }
  if (!kids.length) return false;
  const kidLvl = Math.min(...kids.map(indentOf));
  return kids.some((l) => indentOf(l) === kidLvl && l.trim().startsWith("persona_id:"));
}

function declaredVoiceLanguages(block) {
  const lang = extractBlock(block.map((l) => l), "language:");
  if (!lang) return 0;
  let n = 0;
  for (const l of lang.lines) {
    const d = l.match(/default_locale:\s*"([^"]+)"/);
    if (d) n += 1;
    const a = l.match(/additional_locales:\s*"([^"]*)"/);
    if (a && a[1].trim()) n += a[1].split(",").filter((s) => s.trim()).length;
  }
  return n;
}

function compile(src) {
  const r = compileSource(src);
  return { diags: r.diagnostics ?? [], voice: r.output?.agent_version?.modality_parameters?.voice ?? null };
}
const dkey = (d) => d.code || d.message;
const fmt = (d) => `${["", "ERROR", "WARN", "INFO", "HINT"][d.severity]} ${d.code ? `[${d.code}] ` : ""}${d.message}`;

function host(voiceLines, langLines) {
  const lang = langLines ? langLines.join("\n") : 'language:\n    default_locale: "en_US"';
  return ['config:\n    agent_name: "VoiceBlockCheck"', lang, 'system:\n    instructions: "Check."',
    voiceLines.join("\n"), 'start_agent main:\n    description: "Check."', ""].join("\n\n");
}

const results = [];
function record(where, status, detail = []) { results.push({ where, status, detail }); }

function checkVoiceBlock(where, text, { allowV1 = false } = {}) {
  const m = markers(text);
  if (m.skip) return record(where, "SKIP");
  const lines = text.split("\n");
  const voice = extractBlock(lines, "modality voice:");
  if (!voice) return;
  const lang = extractBlock(lines.filter((l, i) => i < voice.start || i >= voice.start + voice.lines.length), "language:");
  const { diags, voice: compiled } = compile(host(voice.lines, lang?.lines));
  const problems = [];

  if (m.expect.length) {
    for (const want of m.expect) {
      if (!diags.some((d) => d.code === want || d.message.includes(want))) problems.push(`expected diagnostic not produced: ${want}`);
    }
    return record(where, problems.length ? "FAIL" : "PASS", problems.length ? problems : [`expected: ${m.expect.join(", ")}`]);
  }
  for (const d of diags.filter((d) => d.severity <= 2)) problems.push(fmt(d));

  const keys = childKeys(voice.lines);
  const isV1 = keys.some((k) => V1_KEYS.includes(k));
  const isV2 = !isV1;
  if (isV1 && !(m.legacy || allowV1)) problems.push("live V1 (flat) block: emit V2, or mark `# check: v1-legacy` if it's a read-only legacy example");

  if (isV2 && !problems.length) {
    const v2 = compiled?.voice2_config;
    const body = voice.lines.join("\n");
    if (!v2 || !Object.keys(v2).length) problems.push("V2 block compiled to an empty voice2_config");
    else {
      const out = v2.outbound ?? {};
      if (writesPersonaId(voice.lines) && !out.voice_id) problems.push("persona_id did not reach voice2_config.outbound.voice_id");
      const graphemes = (body.match(/grapheme:/g) ?? []).length;
      const got = (out.pronunciation_dict?.pronunciations?.length ?? 0) +
        (v2.languages ?? []).reduce((n, l) => n + (l.outbound?.pronunciation_dict?.pronunciations?.length ?? 0), 0);
      if (graphemes !== got) problems.push(`pronunciations: ${graphemes} written, ${got} compiled (missing type, grapheme or phoneme?)`);
      const kw = countKeywords(voice.lines);
      const gotKw = (v2.inbound?.keywords?.length ?? 0) +
        (v2.languages ?? []).reduce((n, l) => n + (l.inbound?.keywords?.length ?? 0), 0);
      if (kw && gotKw < kw) problems.push(`keywords: ${kw} written, ${gotKw} compiled`);
      const nl = declaredVoiceLanguages(voice.lines);
      if (nl && (v2.languages ?? []).length !== nl) problems.push(`languages: ${nl} declared, ${(v2.languages ?? []).length} compiled`);
    }
  }
  record(where, problems.length ? "FAIL" : "PASS", problems.length ? problems : [isV1 ? "V1 (legacy, allowed)" : "V2"]);
}

// 1. Fenced blocks in the skill's docs.
function walk(dir) {
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    return statSync(p).isDirectory() ? walk(p) : p.endsWith(".md") ? [p] : [];
  });
}
const docs = [join(ROOT, "SKILL.md"), ...walk(join(ROOT, "references")), ...walk(join(ROOT, "assets"))];
// Templates wrap whole skeletons in a ```markdown fence with ```yaml fences
// inside, so fences nest: inside an open fence, a fence line with a language
// tag opens a child and a bare fence closes the innermost one. Only leaf
// fences are checked (an outer skeleton would re-check its children).
for (const file of docs) {
  const lines = readFileSync(file, "utf8").split("\n");
  const stack = [];
  for (let i = 0; i < lines.length; i++) {
    const f = lines[i].match(/^\s*```(\S*)/);
    if (!f) continue;
    if (!stack.length || f[1]) { stack.push({ open: i, child: false }); continue; }
    const { open, child } = stack.pop();
    if (stack.length) stack[stack.length - 1].child = true;
    if (child) continue;
    const fi = indentOf(lines[open]);
    const body = lines.slice(open + 1, i).map((l) => l.slice(Math.min(fi, indentOf(l)))).join("\n");
    if (/^\s*modality voice:\s*(#.*)?$/m.test(body)) checkVoiceBlock(`${relative(ROOT, file)}:${open + 1}`, body);
  }
}

// 2 + 3. Fixtures.
const FIX = join(ROOT, "tests", "fixtures");
for (const name of existsSync(FIX) ? readdirSync(FIX).sort() : []) {
  const inPath = join(FIX, name, "input.agent");
  const exPath = join(FIX, name, "expected-output.agent");
  if (!existsSync(inPath) || !existsSync(exPath)) continue;
  const input = readFileSync(inPath, "utf8");
  const expected = readFileSync(exPath, "utf8");
  checkVoiceBlock(`tests/fixtures/${name}/input.agent`, input, { allowV1: true });
  checkVoiceBlock(`tests/fixtures/${name}/expected-output.agent`, expected);
  const noise = (d) => NOISE.some((re) => re.test(d.code ?? "") || re.test(d.message));
  const before = new Set(compile(input).diags.filter((d) => !noise(d)).map(dkey));
  const added = compile(expected).diags.filter((d) => !noise(d) && !before.has(dkey(d)));
  record(`tests/fixtures/${name} (delta)`, added.length ? "FAIL" : "PASS",
    added.length ? added.map((d) => `rewrite adds: ${fmt(d)}`) : ["no new diagnostics"]);
}

// Report.
const fails = results.filter((r) => r.status === "FAIL");
for (const r of results) {
  if (r.status === "PASS" && !verbose) continue;
  console.log(`${r.status}  ${r.where}${r.detail.length ? `  — ${r.detail[0]}` : ""}`);
  for (const d of r.detail.slice(1)) console.log(`        ${d}`);
}
const n = (s) => results.filter((r) => r.status === s).length;
console.log(`\nagentscript ${sha}: ${n("PASS")} pass, ${n("FAIL")} fail, ${n("SKIP")} skip (${results.length} checks)`);
process.exit(fails.length ? 1 : 0);
