#!/usr/bin/env node
// Offline Agent Script validator (Phase 7) built on the open-source
// salesforce/agentscript compiler. See references/offline-validator-setup.md.
//
// Usage:
//   node scripts/validate-agent.mjs <file.agent>               # diagnostics
//   node scripts/validate-agent.mjs --dump-voice <file.agent>  # + compiled voice config
//
// AGENTSCRIPT_HOME must point at your own local build of the open-source
// salesforce/agentscript compiler (a clone or worktree; default:
// ~/dev/agentscript). This script imports that build's entry point and nothing
// else. Build and run under Node 22: the native tree-sitter binding does not
// compile against Node 24 headers.
//
// Exit codes: 0 = no errors, 1 = errors (or, with --dump-voice, a publish
// blocker), 2 = usage or validator not found.

import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const args = process.argv.slice(2);
const dumpVoice = args.includes("--dump-voice");
const file = args.find((a) => !a.startsWith("--"));
if (!file) {
  console.error("Usage: node validate-agent.mjs [--dump-voice] <file.agent>");
  process.exit(2);
}

const home = resolve(process.env.AGENTSCRIPT_HOME || join(homedir(), "dev", "agentscript"));
const entry = join(home, "packages", "agentforce", "dist", "index.js");
if (!existsSync(entry)) {
  console.error(`Validator not found at ${entry}.`);
  console.error("Build it (references/offline-validator-setup.md) or set AGENTSCRIPT_HOME.");
  process.exit(2);
}
const { compileSource } = await import(pathToFileURL(entry).href);

const path = resolve(file);
const source = readFileSync(path, "utf8");
console.log(`Validating: ${path}`);
console.log(`(${source.split("\n").length} lines, ${source.length} chars)\n`);

const result = compileSource(source);
const diags = result.diagnostics ?? [];
const errors = diags.filter((d) => d.severity === 1);
const warnings = diags.filter((d) => d.severity === 2);
const info = diags.filter((d) => d.severity === 3 || d.severity === 4);

const fmt = (d) => {
  const r = d.range?.start ?? { line: 0, character: 0 };
  const sev = ["", "ERROR", "WARN ", "INFO ", "HINT "][d.severity] ?? "??";
  const code = d.code ? ` [${d.code}]` : "";
  return `  ${sev} ${r.line + 1}:${r.character + 1}${code}  ${d.message}`;
};
for (const [label, list] of [["ERRORS", errors], ["WARNINGS", warnings], ["INFO", info]]) {
  if (!list.length) continue;
  console.log(`${label} (${list.length}):`);
  list.forEach((d) => console.log(fmt(d)));
  console.log("");
}
if (!diags.length) console.log("Clean — no diagnostics.");

// A publish blocker compiles fine but must not ship (see --dump-voice below).
const blockers = [];

if (dumpVoice) {
  // What actually reaches the org. V2 compiles to voice.voice2_config
  // (persona_id → voice_id, parameters → params, pronunciations →
  // pronunciation_dict.pronunciations). V1 compiles to flat keys on voice.
  // An empty or missing voice object here means the settings were dropped.
  const modality = result.output?.agent_version?.modality_parameters ?? null;
  console.log("Compiled modality_parameters:");
  console.log(JSON.stringify(modality, null, 2));
  const voice = modality?.voice;
  const v2 = voice?.voice2_config;
  if (!voice || !Object.keys(voice).length) {
    console.log("\nVOICE: none compiled (no modality voice block, or it was dropped).");
  } else if (v2) {
    const out = v2.outbound ?? {};
    console.log("\nVOICE: V2 (voice2_config)");
    console.log(`  voice_id (from persona_id): ${out.voice_id ?? "— (locale default voice)"}`);
    console.log(`  model.id: ${out.model?.id ?? "— (language default model)"}`);
    console.log(`  model.params: ${JSON.stringify(out.model?.params ?? {})}`);
    console.log(`  pronunciations: ${out.pronunciation_dict?.pronunciations?.length ?? 0}`);
    console.log(`  keywords: ${v2.inbound?.keywords?.length ?? 0}`);
    console.log(`  filler_sentences: ${out.filler_sentences?.length ?? 0}`);
    console.log(`  languages: ${(v2.languages ?? []).map((l) => l.language_code).join(", ") || "—"}`);
    console.log(`  additional_configs: ${Object.keys(v2.additional_configs ?? {}).join(", ") || "—"}`);
    // persona_id must be a catalog hash for the chosen model (H09). A
    // placeholder or an ElevenLabs voice ID compiles fine and still can't ship.
    const ids = [["outbound", out.voice_id],
      ...(v2.languages ?? []).map((l) => [`languages.${l.language_code}`, l.outbound?.voice_id])];
    for (const [where, id] of ids) {
      if (typeof id !== "string") continue;
      if (id.startsWith("<")) {
        blockers.push(where);
        console.log(`  PUBLISH BLOCKER (${where}): persona_id is a placeholder. Look it up in the Voice Catalog for this model (H09).`);
      }
      else if (/^[A-Za-z0-9]{20}$/.test(id)) console.log(`  CHECK (${where}): "${id}" looks like an ElevenLabs voice_id, not a catalog persona_id [review needed] (H03, E008).`);
    }
  } else {
    console.log("\nVOICE: V1 (flat, legacy). Migrate to V2 when you next change voice settings (H03).");
  }
}

const blocked = blockers.length ? `, ${blockers.length} publish blocker(s)` : "";
console.log(`\nSummary: ${errors.length} error(s), ${warnings.length} warning(s), ${info.length} info${blocked}`);
if (blockers.length) {
  const state = errors.length ? "Fix the errors above first, then" : "The file compiles:";
  console.log(`Not publish-ready. ${state} keep the placeholder flagged [review needed] and hand back.`);
  console.log("Don't invent an ID. Publish only once the catalog persona_id for this model is in (H09).");
}
process.exit(errors.length || blockers.length ? 1 : 0);
