#!/usr/bin/env node
// List the org's Agentic Identity agents, or retrieve one agent's public client ID (consumer key) and callback
// URLs from the managed ECA the org generates for it. The agent ID is that consumer key.
//
// Usage: node retrieve_agent_client_id.mjs <target-org-alias> [agent-developer-name] [--wait <seconds>] [--json]
//
// Without a developer name, prints {status: "listed", agents: [<developer name>, ...]} from the org's
// ExternalAiAgentSetup components; an empty list means the org has no agents.
// With a developer name, exit 0 with JSON `status: not_found` when the agent's managed ECA settings
// (AiAgent_<name>_defGlblOauthSet) are not in the org yet. --wait keeps checking for up to <seconds>, for a
// just-created agent whose managed ECA appears after a delay. Otherwise prints {agentDeveloperName, clientId,
// callbackUrls} with --json, or the bare client ID without it.
// Non-zero exit: listing, retrieval or parsing failed. Do not infer that the agent is absent.
// Only <consumerKey> and <callbackUrl> are read; secrets are never output.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { isValidDeveloperName } from "./developer_name.mjs";

const AGENT_TYPE = "ExternalAiAgentSetup";
const SETTINGS_TYPE = "ExtlClntAppGlobalOauthSettings";

function fail(msg, code = 1) {
  process.stderr.write(msg + "\n");
  process.exit(code);
}

const USAGE = "Usage: retrieve_agent_client_id.mjs <target-org-alias> [agent-developer-name] [--wait <seconds>] [--json]";
const POLL_INTERVAL_SECONDS = 5;

const jsonOutput = process.argv.slice(2).includes("--json");
const args = process.argv.slice(2).filter((arg) => arg !== "--json");
let waitSeconds = 0;
const waitIndex = args.indexOf("--wait");
if (waitIndex >= 0) {
  waitSeconds = Number(args[waitIndex + 1]);
  if (!Number.isInteger(waitSeconds) || waitSeconds < 1 || waitSeconds > 300) {
    fail("ERROR: --wait needs a whole number of seconds from 1 to 300.");
  }
  args.splice(waitIndex, 2);
}
if (args.length < 1 || args.length > 2) fail(USAGE);
const [targetOrg, agentDeveloperName] = args;
if (!targetOrg || targetOrg.startsWith("-")) fail("ERROR: target org alias is invalid.");
if (agentDeveloperName !== undefined && !isValidDeveloperName(agentDeveloperName)) {
  fail("ERROR: agent developer name is invalid.");
}
if (waitSeconds && agentDeveloperName === undefined) fail("ERROR: --wait needs an agent developer name.");

const sleep = (seconds) => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, seconds * 1000);

function sfJson(sfArgs, description) {
  let raw;
  try {
    raw = execFileSync("sf", sfArgs, { encoding: "utf-8", stdio: ["ignore", "pipe", "ignore"] });
  } catch (err) {
    // sf prints JSON to stdout on failure too; its message tells an expired login from other failures.
    if (!err.stdout) fail(`ERROR: ${description} failed: ${err.message}`);
    raw = err.stdout;
  }
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch {
    fail(`ERROR: ${description} failed.`);
  }
  if (parsed.status !== 0) fail(`ERROR: ${description} failed: ${parsed.message || "unknown error"}`);
  return parsed;
}

function listComponents(metadataType, description) {
  const response = sfJson(
    ["org", "list", "metadata", "--metadata-type", metadataType, "--target-org", targetOrg, "--json"],
    description,
  );
  // An org without any such component may return an empty or missing result.
  const result = response.result ?? [];
  const records = Array.isArray(result) ? result : [result];
  if (records.some((r) => typeof r?.fullName !== "string" || !r.fullName)) {
    fail(`ERROR: ${description} returned an unrecognized response.`);
  }
  return records.map((r) => r.fullName);
}

function findFile(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      const found = findFile(full);
      if (found) return found;
    } else if (/\.ecaGlblOauth(?:-meta\.xml)?$/.test(entry.name)) {
      return full;
    }
  }
  return null;
}

function decodeXml(value) {
  return value
    .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&apos;/g, "'")
    .replace(/&amp;/g, "&");
}

function tagValues(xml, tag) {
  return [...xml.matchAll(new RegExp(`<${tag}>([\\s\\S]*?)</${tag}>`, "g"))].map((m) => decodeXml(m[1].trim()));
}

function retrieveSettings(fullName) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "agent-client-id-"));
  // fail() exits the process, which skips finally blocks; an exit handler always removes the retrieved settings.
  process.on("exit", () => fs.rmSync(tmp, { recursive: true, force: true }));
  sfJson(
    [
      "project", "retrieve", "start",
      "--metadata", `${SETTINGS_TYPE}:${fullName}`,
      "--target-metadata-dir", tmp, "--unzip",
      "--target-org", targetOrg, "--json",
    ],
    "managed ECA retrieval",
  );
  const file = findFile(tmp);
  if (!file) fail(`ERROR: retrieved package contained no ${SETTINGS_TYPE} file.`);
  const xml = fs.readFileSync(file, "utf-8");
  const keys = tagValues(xml, "consumerKey").filter(Boolean);
  const callbackUrls = tagValues(xml, "callbackUrl")
    .flatMap((value) => value.split(/[\s,]+/))
    .filter(Boolean);
  return { keys, callbackUrls };
}

if (agentDeveloperName === undefined) {
  const agents = listComponents(AGENT_TYPE, "agent listing").sort((a, b) => a.localeCompare(b));
  console.log(JSON.stringify({ status: "listed", agents }));
  process.exit(0);
}

// The org names an agent's managed ECA settings AiAgent_<agent developer name>_defGlblOauthSet.
const settingsName = `AiAgent_${agentDeveloperName}_defGlblOauthSet`;
const deadline = Date.now() + waitSeconds * 1000;
let found = listComponents(SETTINGS_TYPE, "managed ECA listing").includes(settingsName);
while (!found && Date.now() < deadline) {
  sleep(Math.min(POLL_INTERVAL_SECONDS, (deadline - Date.now()) / 1000));
  found = listComponents(SETTINGS_TYPE, "managed ECA listing").includes(settingsName);
}
if (!found) {
  console.log(JSON.stringify({
    status: "not_found",
    message: `no ${SETTINGS_TYPE} component named ${settingsName}`,
    agentDeveloperName,
  }));
  process.exit(0);
}

const { keys, callbackUrls } = retrieveSettings(settingsName);
if (keys.length > 1) fail("ERROR: the managed ECA metadata contains more than one consumer key.");
if (keys.length === 0) {
  fail(
    "ERROR: no consumer key was found in the managed ECA metadata. The authenticated user may lack permission " +
      "to view consumer keys in metadata; the user can provide the agent ID directly instead.",
  );
}
console.log(jsonOutput
  ? JSON.stringify({ agentDeveloperName, clientId: keys[0], callbackUrls })
  : keys[0]);
