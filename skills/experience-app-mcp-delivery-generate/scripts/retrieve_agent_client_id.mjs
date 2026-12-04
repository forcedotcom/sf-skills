#!/usr/bin/env node
// Retrieve the public client ID (consumer key) and callback URLs of the managed ECA
// that Agentic Identity generates for an agent. The agent ID is that consumer key.
//
// Usage: node retrieve_agent_client_id.mjs <target-org-alias> <agent-developer-name> [component-full-name] [--json]
//
// Exit 0 with JSON `status`:
//   not_found          - the listing succeeded and no ExtlClntAppGlobalOauthSettings component name contains the developer name.
//   selection_required - more than one component matched; the caller must choose one `candidates` entry.
// Otherwise prints {componentName, clientId, callbackUrls} with --json, or the bare client ID without it.
// Non-zero exit: listing, retrieval or parsing failed. Do not infer that the agent is absent.
// Only <consumerKey> and <callbackUrl> are read; secrets are never output.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { isValidDeveloperName } from "./developer_name.mjs";

const METADATA_TYPE = "ExtlClntAppGlobalOauthSettings";

function fail(msg, code = 1) {
  process.stderr.write(msg + "\n");
  process.exit(code);
}

const jsonOutput = process.argv.slice(2).includes("--json");
const args = process.argv.slice(2).filter((arg) => arg !== "--json");
if (args.length < 2 || args.length > 3) {
  fail("Usage: retrieve_agent_client_id.mjs <target-org-alias> <agent-developer-name> [component-full-name] [--json]");
}
const [targetOrg, agentDeveloperName, explicitComponent = ""] = args;
if (!targetOrg || targetOrg.startsWith("-")) fail("ERROR: target org alias is invalid.");
if (!isValidDeveloperName(agentDeveloperName)) fail("ERROR: agent developer name is invalid.");
if (explicitComponent && !/^[A-Za-z0-9_][A-Za-z0-9_.-]*$/.test(explicitComponent)) {
  fail("ERROR: component full name is invalid.");
}

function sfJson(sfArgs, description) {
  let raw;
  try {
    raw = execFileSync("sf", sfArgs, { encoding: "utf-8", stdio: ["ignore", "pipe", "ignore"] });
  } catch {
    fail(`ERROR: ${description} failed.`);
  }
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch {
    fail(`ERROR: ${description} returned invalid JSON.`);
  }
  if (parsed.status !== 0) fail(`ERROR: ${description} returned an unrecognized response.`);
  return parsed;
}

function listComponents() {
  const response = sfJson(
    ["org", "list", "metadata", "--metadata-type", METADATA_TYPE, "--target-org", targetOrg, "--json"],
    "component listing",
  );
  // An org without any such component may return an empty or missing result.
  const result = response.result ?? [];
  const records = Array.isArray(result) ? result : [result];
  if (records.some((r) => typeof r?.fullName !== "string" || !r.fullName)) {
    fail("ERROR: component listing returned an unrecognized response.");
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
  try {
    sfJson(
      [
        "project", "retrieve", "start",
        "--metadata", `${METADATA_TYPE}:${fullName}`,
        "--target-metadata-dir", tmp, "--unzip",
        "--target-org", targetOrg, "--json",
      ],
      "component retrieval",
    );
    const file = findFile(tmp);
    if (!file) fail("ERROR: retrieved package contained no ExtlClntAppGlobalOauthSettings file.");
    const xml = fs.readFileSync(file, "utf-8");
    const keys = tagValues(xml, "consumerKey").filter(Boolean);
    const callbackUrls = tagValues(xml, "callbackUrl")
      .flatMap((value) => value.split(/[\s,]+/))
      .filter(Boolean);
    return { keys, callbackUrls };
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}

const matches = listComponents().filter((name) => name.includes(agentDeveloperName));
if (explicitComponent && !matches.includes(explicitComponent)) {
  fail(`ERROR: component ${explicitComponent} is not among the components matching ${agentDeveloperName}.`);
}
if (!explicitComponent && matches.length === 0) {
  console.log(JSON.stringify({
    status: "not_found",
    message: `no ${METADATA_TYPE} component name contains ${agentDeveloperName}`,
    agentDeveloperName,
  }));
  process.exit(0);
}
if (!explicitComponent && matches.length > 1) {
  console.log(JSON.stringify({ status: "selection_required", agentDeveloperName, candidates: matches }));
  process.exit(0);
}

const componentName = explicitComponent || matches[0];
const { keys, callbackUrls } = retrieveSettings(componentName);
if (keys.length > 1) fail("ERROR: the managed ECA metadata contains more than one consumer key.");
if (keys.length === 0) {
  fail(
    "ERROR: no consumer key was found in the managed ECA metadata. The authenticated user may lack permission " +
      "to view consumer keys in metadata; the user can provide the agent ID directly instead.",
  );
}
console.log(jsonOutput
  ? JSON.stringify({ componentName, clientId: keys[0], callbackUrls })
  : keys[0]);
