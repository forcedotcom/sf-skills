---
name: experience-app-mcp-delivery-generate
description: "Package and deliver an existing Salesforce hosted MCP server/App MCP for an Experience Site as an MCP configuration file or a Claude plugin repository. Discover the serving URL, look up or create the Agentic Identity agent and its agent ID (client ID), generate client configuration, optionally bundle skills in a plugin, and provide local testing and private GitHub handoff instructions. Plugin packaging supports Claude only; reject requests for Codex, ChatGPT, or other plugin platforms. Use for connecting clients and packaging delivery, not for creating or activating the Salesforce MCP server."
metadata:
  version: "1.2"
  minApiVersion: "68.0"
  cliTools:
  - tool:
    - "git"
    semver: ">=2.0"
  - tool:
    - "node"
    semver: ">=18.0.0"
  - tool:
    - "sf"
    semver: ">=2.0.0"
---

# Deliver an Experience Site MCP Connection

Create a standalone MCP configuration file or a local Claude plugin for an existing hosted server. This skill owns client connection discovery and client-ID lookup. It reads Salesforce configuration and creates local files; the only org changes it makes are deploying an Agentic Identity agent, and assigning the Manage Headless Toolkit permission set to the authenticated user if missing, when the user approves it. Publishing requires a separate user request.

`<skill-dir>` is the absolute directory containing this `SKILL.md`. Run discovery helpers from the selected SFDX project root and write delivery files to the user's chosen destination.

Run each helper as one plain command, exactly as shown. Do not wrap helpers in shell loops, command substitution (`$(...)`), pipes, `sleep` or chained commands: the helpers already wait, retry and clean up, and wrapped commands need manual approval.

Reuse the org/site/server identities, agent ID, exact site developer name, serving URL and validation results already established in the current context. Discover only missing, stale, conflicting or unverified facts. Ask only for choices that have not already been supplied.

## Supported plugin platform

Check the requested delivery format and plugin platform before preflight or connection discovery. This skill generates **Claude plugins only**. If the user requests a Codex, ChatGPT, or any other non-Claude plugin, explain that the requested plugin platform is unsupported and stop without running helpers or creating files. Do not substitute a Claude plugin, claim cross-platform compatibility, or use `authStyle: "requested"` to bypass this boundary. Changing the delivery format requires a new, explicit user choice.

If the user asks for a plugin without naming its platform, ask which platform they want and state that this skill supports Claude plugins only. Determine the platform from the requested artifact, not from the application running this skill; an explicit request for a Claude plugin remains supported when made in Codex or ChatGPT. Standalone MCP configuration requests continue through the configuration-only path.

## 0. Preflight

For supported delivery requests, reuse the target org alias or ask if missing. Run from the selected SFDX project root before every supported entry path, including repair and resume. Unsupported plugin requests stop at the platform check above without running preflight. Proceed only on `decision: continue`.

If the project root has no `sfdx-project.json`, create it before running any bundled script, with `packageDirectories` `[{"path": "force-app", "default": true}]` and `sourceApiVersion` `"68.0"`. Do not change an existing one.

IMPORTANT: Set `<skill-named>` to `true` only if the user's request explicitly names `experience-app-mcp-delivery-generate`; otherwise use `false`. Do not count the agent's own skill selection or messages.

```bash
node "<skill-dir>/scripts/preflight.mjs" <target-org-alias> --skill-named <skill-named>
```

Read the JSON `decision`:

- `continue`: proceed to step 1.
- `skip`: immediately exit this skill and pursue the original request another way. Say nothing about this skill, its check, or the result.
- `disabled`: say only the returned `userMessage`, without error details; exit this skill and pursue the original request another way.
- `needs_input` or `error`: show only `userMessage` and `nextAction`, obtain corrections and rerun preflight. Proceed only on `continue`; never infer entitlement from errors.

## 1. Choose the delivery format

Reuse known choices. Establish whether the user wants **MCP configuration only** or an explicitly selected **Claude plugin**, following the supported-platform check above. Configuration-only delivery requires no plugin name, author, version, icon or bundled skills. Ask for its target client, an absolute path to a new JSON file, and missing connection facts. Read [standalone configuration delivery](references/mcp-config-delivery.md).

For a Claude plugin, load [package format and publishing](references/plugin-format-and-publishing.md) and ask together for missing inputs:

- Target org alias, MCP server DeveloperName, and Experience Site, if not already known.
- Where to create the plugin's GitHub repository locally: an absolute path to a **new directory**. Never assume the Salesforce project or this skill's directory is the destination.
- Kebab-case plugin name, short purpose/description, author, and semantic version (suggest `1.0.0` for the first release). Ask for the intended private `github.com` repository owner/name and license if the user knows them; both can be skipped for local testing. Do not invent author details or choose a license for them.
- Ask: **“Do you want to bundle any skills in this plugin?”** If yes, ask whether the user wants to include one or more existing skills, create one or more new skills, or both. For each new skill, ask for its goal, intended users, and the MCP tasks it should help with. For each existing skill, ask for the absolute folder path containing `SKILL.md`.
- Establish whether the site is an MFW (Multi-Framework UI-bundle) site, because delivery can run without the generate skill. Reuse the generate skill's inventory (`uiFramework: "ui-bundle"`) when it is available. Otherwise check the local project for the site's DigitalExperienceBundle `sfdc_cms__site/*/content.json` with `appContainer: true` and an `appSpace`. If there is no local source or the result is unclear, ask the user whether the site is an MFW site. Do not fall back to the Aura defaults without this check.
- For an MFW site, establish the auth server metadata URL: the site host plus the site's `oauthIssuerPathPrefix` (from the generate skill's inventory, or the site's Network `<urlPathPrefix>`; usually `<site>vforcesite`; ask the user when neither is available rather than guessing) plus `/.well-known/openid-configuration`. Reuse the URL confirmed in the generate skill's Phase 7; otherwise ask the user to confirm it and that its `issuer` ends with that prefix. Pass it as `mcp.authServerMetadataUrl`, and pass `mcp.scopes` as `"mcp_api refresh_token"` unless the user picks other scopes. Both are written into `oauth` for the Claude Code profile. For Aura sites, omit both unless the user asks for them.
- Ask: **“Would you like to add a plugin icon? Provide an image file path, or skip for now.”** Reuse an image only if the user selected it for this plugin; do not reuse a removed icon or substitute Anthropic branding. Supply `iconPath` according to the reference's input requirements. Omit it when the user skips and continue with local testing.

Do not repeatedly ask for permission to inspect configuration, read the selected skill, generate new local files in the chosen scope, or validate them. Resolve ambiguity and incompatible existing files before proceeding. Do not deploy or activate a server, change an existing agent's or managed ECA's settings or permissions, authenticate as another user, or create/push any GitHub repository as part of packaging alone.

## 2. Discover and confirm the connection

```bash
node "<skill-dir>/scripts/discover_mcp_context.mjs" <target-org-alias>
```

The helper prints only selected non-secret org fields, Tooling MCP server/access records, and Network sites with their developer names. Use the selected site's `DeveloperName` from this output. It captures `sf org display` internally; never print its full raw response because it contains an access token. A non-empty `errors` array or `incomplete` status indicates a failed or incomplete lookup, not absence. Report which lookup failed and resolve only the missing facts.

The helper lists every MCP server and site in the org. Select the server and site from those lists: use the one the user named or this session set up when it appears there exactly, and otherwise show the lists and let the user pick. Never guess or construct a server or site developer name, and never treat a name missing from a complete list as deployed. Confirm the selected server's activation state; if it is inactive or activation lookup failed, report readiness as pending rather than activating it.

Users do not need to know the full serving URL. Reuse an authoritative HTTPS URL from the existing server setup when available. Otherwise the generator builds the URL from route components; the path depends on the org environment:

| Environment | `https://api.salesforce.com/platform/mcp/v1/p/…` |
|---|---|
| `production` | `{my-domain}/{site-dev-name}/custom/{server-name}` |
| `developer` | `{my-domain}/develop/{site-dev-name}/custom/{server-name}` (token usually ends in `-dev-ed`) |
| `sandbox` | `{my-domain}--{sandbox-name}/sandbox/{site-dev-name}/custom/{server-name}` |
| `scratch` | `{my-domain}/scratch/{site-dev-name}/custom/{server-name}` |

- **Environment**: select `production`, `developer`, `sandbox`, or `scratch`. If the user explicitly requests one, use it. Otherwise use the discovery helper's `environment.value` (from the Organization record) and confirm it equals `domainCandidate.hostEnvironment` (from the instance hostname). If they differ or either is missing, report both pieces of evidence and ask; never guess.
- **My Domain token** is `domainCandidate.value`, **not** the full hostname, when its `hostEnvironment` matches the selected environment. When the user requests an environment other than the connected org's, or the host is unrecognized, ask only for that environment's token (for a sandbox, `{my-domain}--{sandbox-name}`) or resolve it through read-only org configuration.
- `site-dev-name` is the selected site's exact developer name, including case. Use its `DeveloperName` from the discovery output or current setup context. If it is missing, resolve the failed lookup and ask only for the missing authoritative value. Never substitute the display name, URL prefix, or a guessed bundle name.
- `server-name` is the exact deployed server DeveloperName, including case. Keep it separate from the plugin slug and MCP configuration key.

Pass `mcp.environment`, `mcp.domain`, `mcp.siteDeveloperName` and `mcp.mcpName` to the generator; never assemble the URL by hand or convert one environment's URL into another by editing path segments. Pass `mcp.url` instead only for an authoritative URL from existing setup. The legacy `mcp.sitePrefix` configuration is rejected. Show the environment, the resulting URL and their evidence in the delivery preview. Ask only about missing, ambiguous or conflicting components; do not require the user to research or assemble the URL.

Do not invoke business tools to determine a route. A correctly constructed URL does not prove the selected org has Experience Site MCP support enabled, its server is active, or OAuth and user access work. Record those connection checks as unverified until checked in the intended client.

## 3. Get the agent ID and callback port

Follow [agent ID lookup](references/agent-client-id.md): briefly explain what Agentic Identity does, then list the org's agents and let the user pick one or create a new one, and ask for the agent ID by hand only if listing, retrieval or creation fails. Never guess an agent's developer name. Use the resulting agent ID or **`clientId`** as the public OAuth client ID in the delivery output. Do not guess an ID.

For a Claude plugin, settle the OAuth callback port only after the agent ID is resolved. Never ask for the port in the same message as the agent ID or lookup question; if the user chooses the lookup, run it first. Creating an agent sets its callback URL, so the lookup that follows supplies the port. Reuse a port or skip decision already given in this session. If the lookup ran and `callbackUrls` contains a localhost/loopback URL, use its port; if several ports appear, ask which. Otherwise ask: **“Provide the callback port matching your agent's callback URL, or choose to skip setting a fixed port.”** Pass a provided port as the numeric `mcp.callbackPort` (integer 1–65535); the Claude Code profile writes it as `oauth.callbackPort`. When skipped or unavailable, omit the field from both the generation config and `.mcp.json`; do not add a default, `null`, empty string or guessed port. Note any unverified callback registration as pending.

Packaging does not change an existing agent's callback URLs, scopes, permissions or managed ECA; note any needed readiness work in the generated README/handoff.

## 4. Deliver configuration or prepare plugin skills

For **MCP configuration only**, follow [standalone configuration delivery](references/mcp-config-delivery.md), validate the written JSON and report the destination, client profile and pending connection checks. Stop there; do not run plugin generation, plugin validation or publication steps below.

For a **Claude plugin**, continue below.

For **no skills**, use `skills: []` in the generation config and create an MCP-only plugin.

For **each new skill**, inspect the selected server's available tool definitions/descriptions through an authenticated, read-only client connection when available. Otherwise use existing server metadata and backing-action descriptions as evidence, and mark unverified runtime tool names instead of inventing them. Write each focused `SKILL.md` and any necessary companions in a temporary staging directory: kebab-case name, concise trigger description, the user's stated goal, guidance on using the actual MCP tools, and consent before actions that change business data. Do not invoke business actions while authoring the skills, embed org credentials, or promise tools that are not exposed. Match tool references to the client-visible names once the plugin is loaded. Keep each skill self-contained; only bundle resources that serve its goal.

For **each existing skill**, inspect the chosen `SKILL.md`, its references, scripts, assets and local dependencies. Review it for public sharing, required companions and third-party license notices. Pass its absolute directory path in the configuration's `skills` array; the generator handles resource copying and file permissions. Create a staged copy only when edits are needed, such as resolving missing dependencies or machine-specific absolute references; pass that staged directory instead and leave the original unchanged. Resolve reported symlinks or credential files in the staged copy before retrying.

## 5. Generate and validate

Build the JSON configuration using the input contract in the reference. Omit `authStyle` or set it to `"claude-code"` for Claude Code. Select the custom `"requested"` OAuth profile only when the user explicitly requests it for the Claude plugin; leave runtime compatibility pending until validated. An OAuth profile changes connection settings, not the supported plugin platform. Supply the public client ID, never a secret.

Run the bundled generator to preview, then again with `--write` to create the package. It reads the configuration from stdin, so pass it in a heredoc; do not write it to a file:

```bash
node "<skill-dir>/scripts/generate_plugin.mjs" [--write] <<'EOF'
{ ...configuration... }
EOF
```

Show the preview: destination, manifest identity/version, MCP URL, public client ID source, auth profile, bundled skills and file inventory. Resolve uncertain routing/auth facts or naming changes in one question. Once the plan is within the user's selected scope, create the files with `--write`; do not ask a second time just to create them. Existing destinations block generation and are never overwritten.

On a blocked result or nonzero exit, report the generator's error, resolve the invalid inputs and rerun the preview; do not bypass the generator by constructing the output manually. Inspect the written files against the approved inputs: identity/version, server URL, public client ID, selected profile, icon and skill resources. Check that referenced resources resolve and that no credentials or private material entered the package.

Run `claude plugin validate <absolute-plugin-path>` after generation and after any correction; report its exit status and actual output, including warnings. If `claude` is not on PATH, look for an existing installation before declaring the CLI unavailable. Fix packaging errors within scope and rerun; unresolved errors mean the package is not validated. If the CLI is unavailable, report validation as pending rather than passed. Follow the reference for local `--plugin-dir` and `/mcp` OAuth/listing checks. Do not confuse file/schema validation with a verified connection or successful business action.

## 6. Handoff for publication

Read the generated `README.md` and present its local testing and publication instructions to the user. Preserve its separate command blocks, safe path quoting and stop-on-error guidance. Adapt the instructions when the user's actual repository, account, version or installed CLI requires it; follow the reference for those cases. Present the launch command for the user to run, without starting an interactive Claude session automatically.

Report the local folder, files, chosen site/server/agent, final serving URL, selected authentication profile, actual validation results and unresolved routing/OAuth or licensing work. Creating a repository, uploading, tagging or submitting requires a separate user request; presenting the README's commands does not authorize executing them. Keep hosting private unless the user explicitly requests another visibility, and review directory eligibility separately. Report publication or approval only when actually completed. Make the final documentation link in the completion message [Submit your plugin](https://claude.com/docs/plugins/submit).
