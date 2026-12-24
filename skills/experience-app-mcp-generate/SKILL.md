---
name: experience-app-mcp-generate
description: "Plan, create, extend, deploy, review readiness for, or activate an App MCP, a Salesforce custom hosted MCP server for an Aura or MFW (Multi-Framework UI bundle) Experience Site. Trigger when the user wants to expose an Experience UI or backend action to agents, create local server metadata, add eligible global invocable Apex or autolaunched Flow tools, add Prompt Builder templates as MCP prompts or tools, preview or perform server activation, deploy the existing MCP stack, or review its readiness. For server setup, always ask whether the user wants HXL widgets for eligible Apex-backed tools through platform-mcp-tool-widget-coordinate. For a standalone request to generate Custom Lightning Types or widgets for an Apex-backed MCP tool, route directly to platform-mcp-tool-widget-coordinate; do not trigger this skill for HXL generation alone. Do not trigger for remote MCP registration or generic Apex and Flow work unrelated to Experience Site agent access."
metadata:
  relatedSkills:
  - experience-app-mcp-delivery-generate
  - platform-apex-generate
  - platform-mcp-tool-widget-coordinate
  version: "1.1"
  minApiVersion: "68.0"
  domains:
  - "Experience"
  cliTools:
  - tool:
    - "node"
    semver: ">=18.0.0"
  - tool:
    - "sf"
    semver: ">=2.0.0"
---

# Set Up Custom MCP for an Experience Site

End-to-end recipe: **custom hosted MCP server → tools and prompts → deploy → optional HXL widgets + Custom Lightning Types + MCP widget resources → activate → verify → optional client delivery**. The Experience Site scopes naming and discovery; the MCP server is org-level.

Supports Aura sites with local ExperienceBundle source and MFW (Multi-Framework) sites with a local Experience UI bundle; see [references/site-selection.md](references/site-selection.md).

## Shared rules

- `<skill-dir>` means the absolute directory containing this `SKILL.md`. Keep the shell working directory at the SFDX project root, replace `<skill-dir>` before running bundled scripts, and resolve `references/...` links relative to this `SKILL.md`.
- Run Phase 0 before every entry path, including repair, resume, and preview/activate-only requests. Proceed only on `decision: continue`.
- Reconcile with existing state before creating or changing anything. Reuse compatible servers and tool bindings by default. On interruption, use [the progress check](#phase-2--check-progress-also-on-resume).
- `McpServerDefinition` and related runtime records are Tooling API objects. Query them with `sf data query --use-tooling-api` or `sf api request rest` against `/tooling/query`; the default `sf data query` endpoint does not support them.
- For authoring, create a missing `sfdx-project.json` with `packageDirectories` `[{"path": "force-app", "default": true}]` and `sourceApiVersion` `"68.0"`. Preserve existing configuration; review/deploy-only requests require an existing project.
- `<default-package>` is the `path` of the `packageDirectories` entry with `"default": true`, or the first entry when none is marked. Pass `<default-package>/main/default` as the metadata directory to the render scripts. Phase 1 still inspects every package directory for the site.
- Track the exact metadata files created or changed during the run. Phase 5 deploys only those MCP stack files or existing stack files selected for deployment; Phase 6 deploys only its generated artifacts and named server.
- Handle preflight results as specified in Phase 0. For later failures, stop and report what changed. Read the relevant section of `references/troubleshooting.md` before proposing recovery.

## Review or deploy an existing stack

Run Phase 0, recover confirmed site/server identities, then use the progress check and [existing-stack review](references/mcp-objects.md#existing-stack-review). For readiness/review requests, inspect and report findings and unknowns only; do not create files, retrieve, repair, deploy, activate, or configure or grant end-user permissions; the write-tool access check runs only while binding tools. For deployment requests, reconcile existing files and intended bindings, then continue at Phase 5 using applicable prior approvals; author only explicitly requested missing changes. Script success or file presence does not establish readiness.

## Repair existing MCP metadata

Read `assets/__MCP_SERVER_NAME__.mcpServerDefinition-meta.xml` and [references/mcp-objects.md](references/mcp-objects.md). Patch only approved root-field differences; preserve tools, prompts, resources, and relationships. Use `merge_tools.mjs` for binding changes.

## Phase 0 — Preflight

IMPORTANT: Set `<skill-named>` to `true` only if the user's request explicitly names `experience-app-mcp-generate`; otherwise use `false`. Do not count the agent's own skill selection or messages.

```bash
node "<skill-dir>/scripts/preflight.mjs" <target-org-alias> --skill-named <skill-named>
```

Read the JSON `decision`:

- `continue`: for setup or extension authoring, including resume, complete the [MCP plan](#mcp-plan) step before authoring. Otherwise follow the requested path. Proceed without mentioning preflight.
- `skip`: immediately exit this skill and pursue the original request another way. Say nothing about this skill, its check, or the result.
- `disabled`: say only the returned `userMessage`, without error details; exit this skill and pursue the original request another way.
- `needs_input` or `error`: show only `userMessage` and `nextAction`, obtain corrections and rerun preflight. Proceed only on `continue`; never infer entitlement from errors.

## MCP plan

Before authoring, follow the [MCP plan procedure](references/mcp-plan.md). In Plan mode, draft in the host's plan and carry any requested file save into execution if writes are unavailable. When using a saved plan, record results, evidence, and user decisions as work progresses.

## Phase 1 — Experience Site + naming

1. **List local sites** from the SFDX project root:
   ```bash
   node "<skill-dir>/scripts/list_sites.mjs"
   ```
   Stop if the script fails. Report only each site's name and status, without framework, metadata/source-format labels, or extra discovery explanations. Match the user's site to an entry; if unclear, show the choices and ask the user to select one. The site scopes naming and UI review; the MCP server remains org-level.
2. **Check the selected entry's status before continuing.** Follow [references/site-selection.md](references/site-selection.md#inventory-status) for the entry's status; for `unsupported`, stop with the short report it describes. Continue with a `ready` entry and usable UI source. Problems with unselected sites do not block this workflow.
3. List deployed Experience Sites in the target org:
   ```sql
   SELECT Name, UrlPathPrefix FROM Network
   ```
   (via `sf data query` or Tooling REST.)
   Reconcile the local and org results using [references/site-selection.md](references/site-selection.md#reconcile-with-the-org). A local-only site is a valid planned site: report it as not deployed and continue.
4. Derive a `McpServerDefinition.DeveloperName` from the site name and let the user know. The MCP server name must contain 2–60 alphanumeric characters; remove spaces, punctuation, and other symbols. Check for a collision by querying existing MCP servers using tooling API:
   ```bash
   sf data query --use-tooling-api --target-org <target-org-alias> --query "SELECT Id, DeveloperName FROM McpServerDefinition" --json
   ```
   If a matching MCP Server already exists, then check with the user if it can be reused.
5. Report to the user on whether we're creating a new MCP server with the derived name or if we're going to use an existing one.

## Phase 2 — Check progress (also on resume)

For new setups, run this after Phase 1 selects the site/server. On resume, run Phase 0 first, recover those identifiers from the conversation or workspace, and ask only for missing or ambiguous choices. Include the optional confirmed site bundle for local readiness checks.

```bash
node "<skill-dir>/scripts/check_setup_progress.mjs" <target-org-alias> <SERVER_DEV_NAME> [--site <SITE_BUNDLE>]
```

Present its `checks` and follow `nextAction`, `pendingVerification`, and `resumeRules`. Exit `0` means the audit ran, not setup completion; `auditStatus: partial` leaves affected reads unknown. Retain existing confirmation rules and resolve unknowns before dependent writes.

## Phase 3 — Custom MCP server (render inactive, via Metadata API)

Read and follow [the server reconciliation procedure](references/mcp-objects.md#server-reconciliation), including its rendering step for a missing local server.

## Phase 4 — Tools and prompts

Before discovery and binding, read [references/tool-bindings.md](references/tool-bindings.md). For new setups and requested extensions, complete all four passes in order: site UI, local Apex/Flow, org Apex/Flow, and Prompt Builder. Scanning maps the site's capabilities; it is not a search for existing tools. Unless the user states a narrower intent, propose tools covering every site capability, reusing found backings and proposing new Apex actions for gaps; never narrow scope yourself. Run the [access check](references/tool-bindings.md#access-check-for-write-tools) on every write tool before presenting it. Record each pass's findings and evidence before 4e. On resume, repeat only incomplete or changed passes and preserve confirmed choices. Then continue with Phase 4e below.

**4e. Author and bind approved tools and prompts — applies to candidates from 4a–4d.**

Ask add-or-skip per eligible candidate and whether a selected template should be a prompt, tool, or both. Before authoring or exposing custom Apex actions, load `platform-apex-generate` and apply the reference's runtime input-validation and explicit user-mode requirements. **Always use `merge_tools.mjs`; never edit `<tools>` or `<prompts>` XML directly for Phase 4 binding.** The Phase 6 widget linkage exception permits only the scoped resource relationships in [references/widget-resources.md](references/widget-resources.md), not tool or prompt authoring.

## Phase 5 — Deploy the MCP stack

Only after the server, backing actions/templates, and bindings are ready:

1. Show the exact metadata files changed during this workflow or selected from the existing stack for deployment. This normally includes implemented Apex classes and their companion metadata or Flows, and the MCP server definition. **Ask the user to confirm deployment**, unless an applicable prior approval covers the same target, files, and actions, then deploy exactly those tracked metadata files. Keep the remaining stack deployment multi-file and atomic across metadata types. Do not deploy the package directory or a whole metadata-type directory.

   Stop if deployment fails. Do not activate a partially deployed server.
2. Confirm that the deployed `McpServerDefinition` contains every approved tool and prompt. Verify that the backing actions/templates deployed successfully; widget generation requires the real deployed Apex action contract, not stale local source.

## Phase 6 — Generate and attach MCP tool widgets

**For setup and extension runs, do not proceed to Phase 7 until Phase 6 is completed or explicitly skipped for a recorded user decline or lack of eligible Apex-backed tools.** After Phase 5 succeeds and before loading `platform-mcp-tool-widget-coordinate`, establish whether the user wants HXL widgets for eligible Apex-backed tools. Reuse an explicit HXL request, prior approval, or prior decline for the current setup; otherwise always offer the widgets and ask once whether to generate them and prepare their local resource links. If there are no eligible Apex-backed tools, record that reason, mark Phase 6 skipped, and continue to Phase 7. If the user declines, record the decision, mark Phase 6 skipped, and continue to Phase 7. If accepted, read [references/widget-resources.md](references/widget-resources.md) and execute its full procedure. It covers eligible `aa:apex-` tools only and delegates generation and its existing gates to `platform-mcp-tool-widget-coordinate`. This skill then checks the complete response bundle, prepares the narrow deployment checklist from the validated artifacts, retrieves the authoritative server with prior overwrite consent, and attaches and verifies widget resources. Flow-backed and prompt-backed tools and MCP prompts are skipped, not reinterpreted as Apex actions. Stop on any generation, gate, deployment, retrieval, or linkage failure; report partial files and do not activate.

## Phase 7 — Activate and verify

Continue after Phase 6 succeeds or is skipped. For an explicit preview/activate-only request for an already-deployed named server, start at step 1; skip earlier phases and preserve existing bindings and resources.

1. Activation uses Tooling writes because `McpServerAccess` has no metadata type. Preview first: without flags, `activate_server.mjs` queries the server and prints `plannedRequest` (method, URL and body) without writing. Show it and ask before using `--confirm`, which writes and re-queries the state. Use authenticated `sf` requests for activation and verification, never direct `curl`.
   ```bash
   node "<skill-dir>/scripts/activate_server.mjs" <target-org-alias> <SERVER_DEV_NAME>
   node "<skill-dir>/scripts/activate_server.mjs" <target-org-alias> <SERVER_DEV_NAME> --confirm
   ```
   An authentication failure means the target org must be reauthenticated before retrying; it does not mean Tooling activation is unavailable. Ask the user to use Setup only when the Tooling operation itself is unavailable.
2. Verify the definition, approved tools and prompts, Phase 6 widget-resource relationships when applicable, and active state. For tool-bearing servers, the read-only script reports `status: ready` only when the server is active and has at least one tool (otherwise `not_found`, `inactive` or `no_tools`, still exit 0); it does not verify widget relationships, which require Phase 6's metadata read-back:
   ```bash
   node "<skill-dir>/scripts/verify_server.mjs" <target-org-alias> <SERVER_DEV_NAME> [--json]
   ```
   For a prompt-only server, confirm active state with the activation script's read-only preview and inspect the deployed `McpServerDefinition` for the expected `<prompts>` entries; `verify_server.mjs` currently requires a tool and is not a prompt-only verifier. Test `prompts/list` in a compatible connected client when available.
   For client readiness, also fetch the OAuth protected-resource document associated with the final serving URL and confirm that `scopes_supported` includes `mcp_api`. This is an integration check outside `verify_server.mjs`; derive the document URL from authoritative routing information for the target environment rather than inventing a portal URL. For a UI-bundle site, also run the [issuer check](references/site-selection.md#ui-bundle-issuer-check).
3. Report deployment/activation results, serving URL, bound tools/prompts, widget resources/URIs, HXL/Custom Lightning Type files/FQNs, and widget validation results. Keep preflight disclosure within Phase 0's rules. On a failed write, report existing records and offer reverse-order teardown; deactivate before deleting. Client connection is manual. Until the user confirms the deployed bindings and renditions in their client, mark connection, tool/prompt parity and widget rendering as pending integration verification.
4. Before client testing, remind the admin to verify end users' `API Enabled`, Apex Class Access, Flow access/`Run Flows`, required object CRUD, field permissions, record access/sharing, and tool-specific permissions. This skill audits access read-only for write tools during binding (Phase 4); it does not configure or grant end-user permissions.
5. **Verify as a real site user** using [references/tool-bindings.md](references/tool-bindings.md#verify-as-a-real-site-user); record each result or mark it pending.

## Phase 8 — Deliver the MCP connection

After successful deployment, activation and verification, offer an MCP configuration or Claude plugin through **`experience-app-mcp-delivery-generate`**. Invoke it when the user requests delivery or accepts the offer; reuse an earlier request or acceptance. If the user declines, finish with the Phase 7 results. For a preview-only, activation-only or metadata-only request, finish at that request's boundary unless delivery was also requested.
