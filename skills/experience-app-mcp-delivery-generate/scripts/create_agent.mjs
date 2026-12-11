#!/usr/bin/env node
// Create an Agentic Identity agent (ExternalAiAgentSetup) in the org. The agent is a public OAuth client (PKCE,
// no secret) with one callback URL. The org then generates a managed External Client App named AiAgent_<name>
// whose consumer key is the agent ID; read it with retrieve_agent_client_id.mjs.
//
// Usage: node create_agent.mjs <agent-developer-name> <callback-url> (<target-org-alias> | --out-dir <dir>)
//        [--label <label>]
//
// Run from the SFDX project root. sf has no source-format entry for ExternalAiAgentSetup, so the metadata is
// written in metadata format, using the project's sourceApiVersion, to a temporary directory that is removed on
// exit. --out-dir only writes the package to <dir> and does not touch the org. Deploying requires the org
// permissions EnterpriseAgenticHarnessApp and EnterpriseAiHarness, assigns the Manage Headless Toolkit permission
// set (HeadlessToolkitManage) to the running user if missing, and refuses to touch an agent that already exists.
// Prints JSON; non-zero exit on failure.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { isValidDeveloperName } from "./developer_name.mjs";

const PERMISSION_SET = "HeadlessToolkitManage";
const USAGE =
  "Usage: create_agent.mjs <agent-developer-name> <callback-url> (<target-org-alias> | --out-dir <dir>) " +
  "[--label <label>]";

function fail(msg) {
  process.stderr.write(msg + "\n");
  process.exit(1);
}

// Removes `--flag <value>` from args and returns the value, or undefined when the flag is absent.
function takeOption(args, flag) {
  const index = args.indexOf(flag);
  if (index < 0) return undefined;
  const value = args[index + 1];
  if (!value || value.startsWith("-")) fail(`ERROR: ${flag} needs a value.`);
  args.splice(index, 2);
  return value;
}

const args = process.argv.slice(2);
const label = takeOption(args, "--label");
const outDir = takeOption(args, "--out-dir");
if (args.length !== (outDir ? 2 : 3)) fail(USAGE);
const [agentName, callbackUrl, targetOrg] = args;
if (!isValidDeveloperName(agentName) || agentName.includes("__")) fail("ERROR: agent developer name is invalid.");
if (targetOrg?.startsWith("-")) fail("ERROR: target org alias is invalid.");
let callback;
try {
  callback = new URL(callbackUrl);
} catch {
  fail("ERROR: callback URL is invalid.");
}
if (!["http:", "https:"].includes(callback.protocol) || callback.username || callback.password) {
  fail("ERROR: callback URL must be an http(s) URL without credentials.");
}

let project;
try {
  project = JSON.parse(fs.readFileSync("sfdx-project.json", "utf-8"));
} catch {
  fail("ERROR: run from an SFDX project root with a valid sfdx-project.json.");
}
const apiVersion = project.sourceApiVersion;
if (!/^\d{2,3}\.0$/.test(apiVersion ?? "")) fail("ERROR: sfdx-project.json needs a sourceApiVersion such as 66.0.");

const xmlEscape = (value) =>
  value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// Writes the agent as a metadata-format package (package.xml plus the ExternalAiAgentSetup file) into dir.
function writePackage(dir) {
  fs.mkdirSync(path.join(dir, "externalAiAgentSetups"), { recursive: true });
  fs.writeFileSync(
    path.join(dir, "package.xml"),
    `<?xml version="1.0" encoding="UTF-8"?>
<Package xmlns="http://soap.sforce.com/2006/04/metadata">
    <types><members>${agentName}</members><name>ExternalAiAgentSetup</name></types>
    <version>${apiVersion}</version>
</Package>
`,
  );
  fs.writeFileSync(
    path.join(dir, "externalAiAgentSetups", `${agentName}.externalAiAgentSetup`),
    `<?xml version="1.0" encoding="UTF-8"?>
<ExternalAiAgentSetup xmlns="http://soap.sforce.com/2006/04/metadata">
    <callbackUrl>${xmlEscape(callbackUrl)}</callbackUrl>
    <clientType>PublicClient</clientType>
    <isEnabled>true</isEnabled>
    <masterLabel>${xmlEscape(label ?? agentName)}</masterLabel>
    <setupType>OAuth</setupType>
</ExternalAiAgentSetup>
`,
  );
}

const ecaName = `AiAgent_${agentName}`;
if (outDir) {
  const packageDir = path.resolve(outDir);
  if (fs.existsSync(packageDir) && fs.readdirSync(packageDir).length > 0) {
    fail(`ERROR: ${packageDir} is not empty; choose a new directory.`);
  }
  writePackage(packageDir);
  console.log(
    JSON.stringify({
      status: "written",
      agentDeveloperName: agentName,
      ecaDeveloperName: ecaName,
      callbackUrl,
      packageDir,
    }),
  );
  process.exit(0);
}

// Runs sf and returns parsed JSON. sf prints JSON to stdout on failure too; surface its message.
function sf(sfArgs, description) {
  let raw;
  try {
    raw = execFileSync("sf", [...sfArgs, "--target-org", targetOrg, "--json"], {
      encoding: "utf-8",
      stdio: ["ignore", "pipe", "ignore"],
    });
  } catch (err) {
    if (!err.stdout) fail(`ERROR: ${description} failed: ${err.message}`);
    raw = err.stdout;
  }
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch {
    fail(`ERROR: ${description} returned invalid JSON.`);
  }
  if (parsed.status !== 0) {
    const failures = [parsed.result?.details?.componentFailures ?? []].flat().map((f) => f?.problem).filter(Boolean);
    fail(`ERROR: ${description} failed: ${failures.join("; ") || parsed.message || "unknown error"}`);
  }
  return parsed.result;
}

const soqlString = (value) => value.replace(/\\/g, "\\\\").replace(/'/g, "\\'");
const count = (soql, description) => sf(["data", "query", "--query", soql], description).totalSize;

// sf org display includes an access token; read only the username.
const { username } = sf(["org", "display"], "org lookup");
if (!username) fail("ERROR: org lookup returned an unrecognized response.");

// Deploying is an upsert, so check the agent itself; its managed ECA can lag behind it.
const agents = [sf(["org", "list", "metadata", "--metadata-type", "ExternalAiAgentSetup"], "agent lookup") ?? []].flat();
if (agents.some((agent) => agent?.fullName === agentName)) {
  fail(`ERROR: agent ${agentName} already exists; look up its agent ID instead, or choose another name.`);
}

if (count(`SELECT Id FROM PermissionSet WHERE Name = '${PERMISSION_SET}'`, "permission set lookup") === 0) {
  fail(
    `ERROR: permission set ${PERMISSION_SET} not found. Agentic Identity is not enabled in this org ` +
      "(org permissions EnterpriseAgenticHarnessApp and EnterpriseAiHarness).",
  );
}
const assignedSoql =
  `SELECT Id FROM PermissionSetAssignment WHERE PermissionSet.Name = '${PERMISSION_SET}' ` +
  `AND Assignee.Username = '${soqlString(username)}'`;
const permissionSetAssigned = count(assignedSoql, "permission set assignment lookup") === 0;
if (permissionSetAssigned) sf(["org", "assign", "permset", "--name", PERMISSION_SET], "permission set assignment");

const packageDir = fs.mkdtempSync(path.join(os.tmpdir(), "agentic-identity-"));
process.on("exit", () => fs.rmSync(packageDir, { recursive: true, force: true }));
writePackage(packageDir);

// The assignment stays if the deploy fails, so the failure message says so.
const deployDescription = permissionSetAssigned
  ? `agent deployment (${PERMISSION_SET} was assigned to the authenticated user and remains assigned)`
  : "agent deployment";
sf(["project", "deploy", "start", "--metadata-dir", packageDir, "--wait", "10"], deployDescription);

console.log(
  JSON.stringify({
    status: "created",
    agentDeveloperName: agentName,
    ecaDeveloperName: ecaName,
    callbackUrl,
    permissionSetAssigned,
  }),
);
