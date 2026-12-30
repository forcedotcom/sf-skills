# salesforce-development

**Salesforce platform development for agents**

Build apps and agents on the Salesforce Platform with shared skills, Salesforce CLI, and configured MCP tools. The plugin uses your Salesforce DX project and selected org to guide development. Describe your task in natural language.

Choose your coding agent: [Claude Code quick start](#quick-start) or [Use with Codex (beta)](#use-with-codex). Each coding agent loads its supported commands and hooks; see the setup and behavior below.

## Quick Start

This quick start covers Claude Code. Codex support is in beta. For Codex CLI 0.145.0 or later on a POSIX host with Bash and Python 3.8 or later, see [Use with Codex (beta)](#use-with-codex).

1. **Install prerequisites:**
   - [Claude Code](https://claude.ai/code) — requires Claude Code 2.1.222 or later
   - [Node.js LTS](https://nodejs.org). The bundled language servers run under `node`.
   - [Salesforce CLI](https://developer.salesforce.com/tools/salesforcecli). The MCP host and deploy hooks shell out to `sf`.
   - Python 3.8+. The org-detection, deploy-safety, and agent-validation hooks use Python under the hood.

2. Authorize your Salesforce org. From a terminal or command window, use the `org login web` Salesforce CLI command which opens a browser where you log into your org with your authentication credentials:
   ```bash
   sf org login web --alias my-org --set-default
   ```

3. In Claude Code, install the plugin from the official `claude-plugins-official` marketplace (pre-registered, no `marketplace add` needed):
   ```text
   /plugin install salesforce-development@claude-plugins-official
   ```
   Marketplace versions can differ. Check the installed version in `/plugin`. To use the latest
   release published by Salesforce, install from the Salesforce-hosted marketplace:
   ```text
   /plugin marketplace add forcedotcom/sf-skills
   /plugin install salesforce-development@salesforce
   ```
   If switching marketplaces, use `/plugin` to disable the previous copy so only one copy is enabled.

4. (Optional) Validate your environment:
   ```text
   /salesforce-development:setup
   ```

You're all set. Open a Salesforce DX project and start describing what you need.

## Example Prompts

Once you're all set up, use natural language to describe what you want to do; there's no need to memorize any slash commands:

- "Create an Apex service class to handle Account territory assignments."
- "Generate a custom object `Project__c` with fields for Name, Status, Due Date, and Owner."
- "Deploy the current changes to my sandbox."
- "Write test class for AccountTerritoryService and run it."
- "Validate a deployment to production."
- "Build a permission set that grants read access to Accounts and Contacts."
- “What can I do here?”

## Verify, Update, and Uninstall in Claude Code

- **Verify:** `/plugin` lists `salesforce-development`. `/salesforce-development:status` shows the org/project banner. `"${CLAUDE_PLUGIN_ROOT}"/bin/lsp-doctor` checks the bundled language-server host.
- **Update:** if you installed from `claude-plugins-official`, updates happen automatically; to update manually run `/plugin update salesforce-development@claude-plugins-official`. If you installed from the `salesforce` marketplace, run `/plugin marketplace update salesforce` then `/plugin update salesforce-development@salesforce`.
- **Uninstall:** `/plugin uninstall salesforce-development@claude-plugins-official` (or `@salesforce`, matching however you installed it). If you added the `salesforce` marketplace, also run `/plugin marketplace remove salesforce`.

## What's Included

### Skills

`platform-capability-search`, `platform-environment-validate`, `platform-lsp-integrate` and `platform-destructive-deploy` run commands that ship only with the plugin, so a standalone `npx skills add forcedotcom/sf-skills` install leaves them out. Install the plugin to use them.

| Area | Skills |
|------|--------|
| **Discovery** | `platform-capability-search` — Generated public-channel capability overview, domain drilldown, installed-versus-available guidance, and on-demand org-feature detection |
| **Environment** | `platform-environment-validate` — Prerequisite scan (Salesforce CLI, Code Analyzer, Node, NPM, Git, MCP, source tracking) with guided installation and update |
| **Project and org lifecycle** | `dx-project-create` — Scaffold a new Salesforce DX project from scratch (template → generate → relocate → auth → default → source tracking); `dx-org-manage` — Create scratch orgs, take org snapshots, open orgs in the browser |
| **Apex** | `platform-apex-generate`, `platform-apex-anonymous-run` (anonymous Apex + debug-log capture), `platform-apex-test-generate`, `platform-apex-test-run`, `platform-apex-logs-debug` |
| **Automation** | `automation-flow-generate` — Screen, Autolaunched, Record-Triggered, and Scheduled Flows |
| **Declarative metadata** | `platform-custom-object-generate`, `platform-custom-field-generate`, `platform-custom-metadata-type-generate`, `platform-custom-setting-generate`, `platform-custom-application-generate`, `platform-custom-tab-generate`, `platform-custom-report-type-generate`, `platform-list-view-generate`, `platform-value-set-generate`, `platform-validation-rule-generate`, `platform-flexipage-generate`, `platform-lightning-app-coordinate` |
| **Data and API context** | `platform-data-manage` — Create, update, delete, import, export, seed, and clean up org records; `platform-soql-query` — SOQL/SOSL authoring, optimization, and query-plan analysis; `platform-data-and-tooling-api-context-get` — Standard-object and Tooling API field/schema reference |
| **Metadata discovery** | `platform-metadata-discovery-get` — Find what already exists in the org and pick the right tool (metadata grounding, scoped SOQL, `sf sobject`, `sf org list metadata`, source retrieval); `platform-metadata-grounding-get` — Find metadata by meaning when the API name is unknown, via the Metadata Grounding MCP (requires Salesforce Catalog in the org) |
| **Deploy and retrieve** | `platform-metadata-deploy` (incl. the production validate → quick-deploy path), `platform-metadata-retrieve`, `platform-manifest-generate` (build `package.xml` / `destructiveChanges.xml`), `platform-metadata-api-context-get`, `platform-destructive-deploy` |
| **Security** | `platform-permission-set-generate`, `platform-sharing-owd-configure`, `platform-sharing-rules-generate` |
| **Reporting** | `platform-report-generate` |
| **LSP** | `platform-lsp-integrate` — Contract and fallbacks for the bundled language-server tools |
| **Headless 360 MCP** | `platform-headless-360-integrate` — Setup, call contract, and errors for the Salesforce-hosted Headless 360 MCP server (`discover`, `describe`, `dispatch`), with confirm-before-write. Task-specific Setup workflows, including Field History Tracking, are discovered and described from H360 at runtime. |

### What Else Is in the Box

- **Claude Code agents** — `salesforce-dev`, the primary Salesforce development agent (activates automatically in Salesforce projects — `sfdx-project.json` present — and routes requests skills-first, then SF CLI, then direct API as a last resort). Code-analysis and Well-Architected review — the `dx-code-analyzer-*` skills, `platform-architecture-analyze`, and the read-only `architecture-review` agent — now live in the separate **salesforce-code-quality** plugin.
- **Claude Code slash commands** — `/salesforce-development:discover` (computed public-channel capability overview/drilldown, `plugins <text>` for on-demand uninstalled-plugin matching, and optional on-demand `features [--target-org <alias>] [--refresh] [--json]`), `:plugin-install` (one-confirmation install for a trusted same-session marketplace recommendation; source confirmation for anything else), `:plugin-recommendations` (view or change how readily uninstalled plugins get proposed; add `--project` to change it for the current project only), `:telemetry`, `:setup`, `:status`, `:org`, `:login`, `:logout`, `:set-default`, `:project`, `:reset-source-tracking`, `:welcome`, `:feedback` (manual-only — see [Feedback](#-feedback) below).
- **Headless 360 opt-in** — H360 defaults off. In disabled mode its launcher completes an empty MCP handshake without starting the proxy, minting auth, or making network requests. Claude Code users set the **Headless 360 MCP server** boolean plugin setting (`headless_360_enabled`) to `true` to enable it or `false` to disable it; the default is `false`. In Codex (beta), CLI and desktop users ask **“Enable Headless 360 in Codex”** to save a local preference, then start a new session normally. No special environment variable or terminal launch is required for that saved opt-in. Enable it only after H360 has been activated in the target org. See `platform-headless-360-integrate` for setup and validation scope, and the [integration design](docs/design/headless-360-mcp-server.md) for startup, authentication, and agent flows.

  Codex saves this user-wide preference in `~/.sf/salesforce-development/headless-360.json`, outside the plugin cache, so it survives plugin updates and applies to both CLI and desktop. All four Codex MCP servers start in the selected chat's project directory, rather than the plugin cache or the desktop app's launch directory. The installed plugin's location is found from the active Codex plugin cache, with a copy recorded in `~/.sf/salesforce-development/codex-plugin-root.json` as a fallback, so a plugin update needs no setup again. If the plugin cannot be located, start a new Codex session in your project; if that repeats, reinstall the plugin. Ask to disable H360 to save `false`; neither action changes an org. Advanced users can still override the opt-in with `SF_HEADLESS_360_ENABLED=enabled|disabled`, which takes precedence over the saved setting. The launcher filters empty and relative PATH entries before locating Node and starting child processes. It honors Node on the remaining PATH first. On Windows it then checks `%NVM_SYMLINK%`, `%LOCALAPPDATA%\Volta\bin`, and `%ProgramFiles%\nodejs` when the corresponding environment variable is an absolute path. On Unix it then checks `~/.local/bin`, `~/.volta/bin`, `~/.asdf/shims`, `~/.local/share/mise/shims`, nvm (`$NVM_BIN`, else the highest `~/.nvm/versions/node/*/bin` that contains a `node` executable), `/opt/homebrew/bin`, and `/usr/local/bin`. Node must be installed; it does not download a runtime or source shell profiles. Other version-manager locations may still require PATH configuration.
- **MCP servers** — `salesforce-metadata-experts` (metadata guidance), `salesforce-metadata-grounding` (finds metadata by meaning through Salesforce Catalog; available in orgs where Catalog is provisioned. `status` and setup report it as an optional row that warns when it is not connected, without blocking), `salesforce-headless-360` (the optional Salesforce-hosted Headless 360 server: org state, Setup settings, and feature access that no CLI command reads; disabled by default. `status` and setup report H360 separately, recommend enabling it for live Setup answers, and probe only when local opt-in is known enabled. Cached health is labeled; endpoint reachability does not prove host tool exposure. See `platform-headless-360-integrate`), and `salesforce-lsp`, a local host that lazily spawns the **Apex** and **SOQL** language servers and exposes their semantic capabilities as MCP tools. See the `platform-lsp-integrate` skill for the tool contract.
- **Hooks** — org-context detection on session start; a production deploy-safety gate and an Apex pre-deploy diagnostics gate on `sf project deploy`; and skills-first checks, in the Bash and PowerShell tools, that block raw `sf` data writes, anonymous Apex, Apex test runs, metadata retrieves and manifest generation until their owning skill runs (downgrade with `SF_PLUGIN_SKILLS_FIRST` or the Skills-first enforcement plugin option) and advise on other raw edits; when no installed skill matches, they also propose an uninstalled plugin whose curated description does.

In Claude Code, your progress through **Connect → Project → Build → Test → Deploy → Observe** is tracked from real, successful actions in your project — never assumed. Run `/salesforce-development:discover journey inspect` to review it, or `journey reset` to clear it.

## 💬 Feedback

In Claude Code, run `/salesforce-development:feedback` to submit a rating. It's a manual-only
command (it never shows up in the model's own suggestions) that asks a single 1-5 satisfaction
question right in chat and records it as a local telemetry event — the only thing that leaves your
machine is that numeric rating, tagged the same coarse way as every other telemetry event.

The manual feedback command doesn't collect ratings in Codex (beta). Its optional end-of-turn numeric prompt requires `SFDX_FEEDBACK=1`, enabled telemetry, and eligible activity.

## More Information

- **[Developer guide](https://developer.salesforce.com/docs/platform/salesforce-skills-plugins/guide/salesforce-development-overview.html)** — installation, project and org setup, examples, and troubleshooting.
- **[Configuration reference](./docs/configuration.md)** — ambient UI modes and deploy/delete guard rails.
- **[Changelog](https://github.com/forcedotcom/sf-skills/blob/main/plugins/builder/salesforce-development/CHANGELOG.md)** — what's new in each release.
- To skip Claude Code's permission prompts for the CLI commands this plugin runs (`sf`, `node`, `npm`, read-only `git`), add the equivalent allow-rules to your DX project's `.claude/settings.json`. See [Settings](https://code.claude.com/docs/en/settings#permission-settings) in the Claude Code docs. This plugin doesn't ship a `settings.json` of its own.
- Third-party code bundled with this plugin (such as the vendored Apex language server and a few esbuild-bundled MCP dependencies) is attributed in [`NOTICE`](./NOTICE).

<a id="codex-lifecycle-support"></a>
<a id="use-with-codex"></a>

## Use with Codex (beta)

> **Beta:** Codex support is in beta.

### Install, enable and uninstall

Use Codex CLI 0.145.0 or later, Bash, and Python 3.8 or later on a POSIX host.
Add the Salesforce marketplace directly from GitHub:

```bash
codex plugin marketplace add forcedotcom/sf-skills --json
codex plugin add salesforce-development@salesforce --json
```

You can also use `https://github.com/forcedotcom/sf-skills.git` as the marketplace source.
You do not need to clone the repository. The shared marketplace catalog is `.claude-plugin/marketplace.json`.
Repeat the plugin add command to refresh the installed files. Enable or disable the plugin through the Codex setting
`plugins."salesforce-development@salesforce".enabled`, and uninstall with
`codex plugin remove salesforce-development@salesforce --json`. Start a new Codex session after
any of these changes. The package declares its Codex hooks separately from the Claude manifest;
review and trust them through Codex `/hooks` before relying on their safety checks.

Every public builder plugin carries a `.codex-plugin/plugin.json`, so Codex can recommend it and install
it through the guarded Salesforce Development flow (never a raw
`codex plugin add`: the guarded flow keeps the source/trust check, installs one named plugin at a
time, and requires a new Codex session). This includes `salesforce-test-drive`, whose native
Codex adapter supports recommendation and guarded installation. Claude-only hooks and agents in
those plugins (for example the `agentforce-adlc` guardrails and validator hooks) are not carried
over to Codex. See [Test Drive's Codex setup](../salesforce-test-drive/README.md#use-with-codex) for its start workflow and plugin-management instructions.

### Invoking commands on Codex

Codex does not support `/plugin:command` slash commands. With Codex CLI 0.145.0 or later, plugin
commands are migrated to skills when the plugin is installed or updated. Ask for the workflow in
plain language (for example, "run the Salesforce Development status workflow") or choose it from
the `$` skill list. Messages generated on Codex use this wording instead of
`/salesforce-development:<name>`.

### Codex sandbox and launch requirements

- Read-only `sf` probes (version, plugin list, org list and display, target-org lookup) run with
  `SF_DISABLE_LOG_FILE=true`, so a sandbox that blocks writes to `~/.sf` no longer makes the CLI,
  Code Analyzer or the default org look missing.
- Codex's default sandbox (read-only, or workspace-write once a project is trusted) blocks writes
  outside the workspace and turns the network off, for every Codex user. Any `sf` command the agent
  runs then fails with `EPERM: operation not permitted ... ~/.sf/sf-<date>.log` (or `.sfdx`), or with
  a network error such as `ENOTFOUND` or `getaddrinfo`. Search for those strings if you see them.
  The plugin cannot request permissions itself, so add a permissions profile to
  `~/.codex/config.toml` (Codex accepts `~/` paths, so nothing to edit):

  ```toml
  default_permissions = "salesforce-dev"   # top-level key: keep it above any [table]

  [permissions.salesforce-dev]
  extends = ":workspace"

  [permissions.salesforce-dev.network]
  enabled = true

  [permissions.salesforce-dev.filesystem]
  "~/.sf" = "write"
  "~/.sfdx" = "write"
  ```

  Restart Codex, then check with `codex sandbox -P salesforce-dev -- sf org display`.
  Codex ignores `sandbox_workspace_write` once a permissions profile is the default, so any
  old `writable_roots` or `network_access` settings stop applying; move them into the profile
  instead, and do not set `sandbox_mode` alongside it. A profile managed by your administrator
  (`requirements.toml`) can override or forbid custom profiles; ask your admin in that case.
  Alternatively, run `sf-context codex-sandbox plan` (through the setup workflow) to preview the
  change, and `apply --yes` to write it after you confirm. It backs up the file and refuses when a
  conflicting setting exists.
- The in-session hint that names the sandbox when an `sf` command is blocked comes from the plugin's Codex hooks, which run only after you trust them (review and trust them through Codex `/hooks`). Without hook trust the agent sees only the raw error, such as `EPERM`.
- Start `codex` inside the Salesforce DX project (the directory with `sfdx-project.json`), with a
  local `target-org` set for that project.
- If the `source-command-*` skills are missing, the plugin cache is stale or Codex is older than
  0.145. Upgrade to Codex 0.145 or later and reinstall the plugin
  (`codex plugin add salesforce-development@salesforce --json`), then start a new session.

### Offline Codex MCP diagnostics

From the selected Salesforce DX session folder, run the installed package's
`python3 -I /path/to/salesforce-development/scripts/codex_mcp_launcher.py salesforce-metadata-experts --dry-run`.
Replace the server with `salesforce-metadata-grounding`, `salesforce-lsp`, or
`salesforce-headless-360` to check the other entries. Use the packaged launcher for this probe. Running the native manifest command starts
the server, even if you append `--dry-run`. The packaged launcher resolves the same
selected install as native startup.

The single JSON result has `schema_version: 1`, a `status` of `ready`, `off`, or
`error`, a fixed `reason`, actionable `guidance`, sanitized/bounded cwd, `PWD` and
`INIT_CWD` context, and selected/invoking roots. Org configuration **source**, not
org values or credentials, is reported. Exit 0 means local prerequisites ready or
H360 off; exit 2 means a diagnostic failure. The invoking package verifies the selected launcher's SHA-256 after normalizing
line endings. A different launcher revision returns `diagnostics_unavailable`.
For mixed developer and marketplace installs, use matching reviewed builds for
diagnostics. The JSON identifies the invoking and selected package paths.
No Node/proxy execution, auth, network, cwd/environment changes, or preference/root
registration writes occur. Disabled H360 returns Off/no tools before installation,
project, org, or Node checks and does not enter its handshake loop.

Codex `check-tools` and explicit `status` label these as **Current shell/local launch
preflight**. They do not prove that the host launched a native MCP process or exposed
tools, even if endpoint health is green. Confirm those separately in the host MCP UI.
Missing project: select the DX session folder. Missing org: set local
`sf config set target-org <alias>`. Conflicting `SF_TARGET_ORG`/`SFDX_TARGET_ORG`:
align or remove the variables; local config cannot override that conflict. Unresolved
installation: start a new session, then reinstall if it persists. `PWD`/`INIT_CWD`
are context facts, not evidence that the background service caused the failure.
No default `--no-daemon` workaround or H360 re-enable is needed after an update.

### Environment variables

| Variable | Effect |
|---|---|
| `SF_TARGET_ORG` / `SFDX_TARGET_ORG` | The org the MCP servers and the deploy gate use. When both are set they must agree. Unset, the MCP launcher uses the project's own `.sf/config.json` `target-org` (or `.sfdx/sfdx-config.json` `defaultusername`) (`.sf/config.json` wins when both name an org) and refuses to start when there is none; run `sf config set target-org <alias>` in the project or set the variable in the MCP server's environment. |
| `SF_PLUGIN_UI_MODE` | `full`, `plain` or `off`; selects the presentation mode ahead of the other settings. Safety and routing guidance stay active when it is `off`. |
| `SF_PLUGIN_SKILLS_FIRST` | `enforce` (default), `advisory` or `off`. Overrides the Skills-first enforcement plugin option. `advisory` warns instead of blocking a raw `sf data create`/`update`/`delete`/`upsert`/`import`, `sf apex run`, `sf apex run test`, `sf project retrieve` or `sf project generate manifest` (a raw `sf data query` only ever gets the advisory); `off` also silences the other skills-first advisories. Deploy safety gates are unchanged. |
| `SF_AGENT_CLIENT` | Set to `codex` on plugin runtime commands run from the shell (for example `scripts/sf-context feedback-record <1-5>`) so they use the Codex session identity. |
| `SF_DISABLE_TELEMETRY` | Set to `true` to disable telemetry for both the plugin and Salesforce CLI. |
| `DO_NOT_TRACK` | Set to `true` to disable plugin telemetry only. This variable does not control Salesforce CLI telemetry. |
| `SFDX_FEEDBACK` | `1` enables the end-of-turn numeric feedback nudge; it never asks for typed comments. |

### Behavior and known limits

- SessionStart shows a local-only banner (project facts and the configured org alias, no org, git
  or MCP probe) and skills-first instructions: matching installed skills, then Salesforce CLI,
  then APIs. Ask for Salesforce status for live details. A resumed session reuses its banner.
- The shell hook verifies the target org and applies the production and destructive-deployment
  checks. Run one literal deploy/delete per shell call, from the session's working directory,
  without inline `cd`, `export`, `env`, variable assignments or `sf config set`. A deploy or
  delete run through `eval`, `source`, a nested shell, command or process substitution, a
  here-string, `xargs`, `find -exec`, `env -S`, an interpreter's `-c`/`-e` code or a variable
  in command position is denied; `npx sf` and one-shot wrappers such as `stdbuf` are read through to the
  CLI call. Any other command that looks like a deploy or delete but has no literal `sf` call
  (an unlisted wrapper, or an `echo`/`grep`/heredoc that only mentions one) is denied too, as is a
  deploy or delete inside a loop, function body or `watch`. A script
  written earlier and then run is not inspected. Non-production destructive
  deploys are advised, not blocked.
- A production deploy proceeds only after your whole reply is
  `confirm production deploy to <alias>` (optionally starting with `yes,`). The confirmation covers one deploy to that org in the
  current session and expires after ten minutes. It names the org (matched exactly, including case), not the command, and a deploy
  to another org (including a sandbox alias you confirmed) or one denied by a later check does not
  use it up. A `--dry-run` deploy to
  production counts as a production deploy. Inline override markers in the command are ignored.
- Shell post-hooks carry no exit status, so the adapter records no shell success, deploy/test
  journey evidence or skill invocation. Telemetry records no skill events. SessionEnd hands
  buffers to the detached sender; an interrupted shutdown can leave a buffer for a later session
  to recover.
- Hook callbacks run `python3` and the bash deploy gate, so they need a POSIX host. If the hook itself fails, a shell command that could deploy or delete is denied and other tool
  calls proceed with a warning. Callback startup failures and host timeouts are outside the adapter's
  fail-closed guarantee. The remote metadata MCP server needs
  credential access inside the host sandbox; CLI and packaged context-file fallbacks remain.
- Codex command adapters reference the packaged shared workflows. The feedback command surface
  does not collect a rating. Login checks installed CLI support before offering device-code
  login. Login, logout, defaults and source-tracking reset keep their confirmation and
  cancellation steps.

### Changes visible in Claude Code

- `/salesforce-development:discover` and the `platform-capability-search` skill name the
  `--client codex` form of the discovery command.
- The deploy gate reads the target org with the same parser as its command check (a mid-word `#`
  is not a comment, heredoc bodies are read, and an unreadable target flag is denied). It checks
  every deploy or delete in the command, and denies one that spans more than one org. The
  production override counts only as a leading `CONFIRM_PROD=1` on each deploy command itself or
  its `--I-CONFIRM-PROD` argument. The default org honors `SF_TARGET_ORG` / `SFDX_TARGET_ORG`.
- `SF_PLUGIN_UI_MODE` selects the presentation mode ahead of the other settings.
- `SF_PLUGIN_SKILLS_FIRST` (or the Skills-first enforcement option) sets skills-first enforcement to `enforce`, `advisory` or `off`.
