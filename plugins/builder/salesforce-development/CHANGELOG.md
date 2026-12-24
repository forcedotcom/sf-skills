# Changelog

All notable changes to this plugin are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this plugin adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.11.0] — 2026-12-14

### Added

- **Compute is now a recommended companion plugin.** Plugin recommendations can suggest the `compute` plugin, and `/salesforce-development:plugin-install` can install it, when you scaffold, deploy, invoke, observe, scale, retrieve, or tear down Salesforce Compute apps.

### Fixed

- Plugin installs require a named affirmative request or a matching affirmative structured answer; generic replies, negative answers, and stale offers never authorize installation. Source-preview confirmation is single-use on both hosts, and failed confirmation cannot grant consent.
- Removed automatic install approval and narrowed shell grants in locally owned commands and skills. Normal host permissions apply to installs; imported skill permissions are unchanged.
- Removed matched prompt words from telemetry and local proposal storage; legacy buffered matched words are no longer sent. Recommendation/install counts and fixed startup signals remain.

### Changed

- Headless 360 opt-in is now a boolean, off by default. Claude users with legacy string settings must explicitly re-enable it after upgrading; those values otherwise stay off. Codex saved preferences and legacy environment overrides remain supported.
- Updated skills: `platform-data-manage`, `platform-permission-set-generate`.

## [2.10.0] — 2026-12-04

### Changed

- Skills-first enforcement now blocks writes instead of reads. A raw `sf data create`, `update`, `delete`, `upsert` or `import` call (including `sf data import tree`) is blocked until `platform-data-manage` is dispatched, and raw anonymous Apex (`sf apex run`, not `sf apex run test`) is blocked until `platform-apex-anonymous-run` or `platform-data-manage` is dispatched. A read-only `sf data query` now gets only an advisory and runs. Every `sf` call in a compound command is checked, so running one owning skill no longer lets a different blocked call in the same command through, and the legacy `sfdx force:...` and `sf force:...` spellings are checked too. The check also covers the PowerShell tool, not only Bash. PowerShell commands are read on a best-effort basis: `Invoke-Expression`, `Start-Process`, `pwsh -c`, a command name held in a variable, and sub-commands held in a variable or splatted (`sf @args`) are not checked. The block message says every matching call stays blocked, on every prompt, until the owning skill is dispatched. ([sf-skills#379](https://github.com/forcedotcom/sf-skills/issues/379), reported by [@camclarkson-efex](https://github.com/camclarkson-efex))
- Updated skills: `automation-flow-generate`, `platform-apex-generate`, `platform-custom-field-generate`, `platform-custom-metadata-type-generate`, `platform-custom-object-generate`, `platform-custom-setting-generate`, `platform-lightning-app-coordinate`, `platform-metadata-discovery-get`, `platform-metadata-grounding-get`, `platform-sharing-rules-generate`, `platform-value-set-generate`.

### Added

- On Codex, when an `sf` command the agent runs fails with a permission error on `~/.sf` or `~/.sfdx`, or with a DNS error (`ENOTFOUND`, `EAI_AGAIN`, `getaddrinfo`) while your Codex config does not enable network, the agent gets a note naming the sandbox as the cause instead of reporting the CLI as missing (once the plugin's Codex hooks are trusted). `status` and the startup banner show one row when your Codex config does not appear to allow `sf` writes and network (a heuristic read of `config.toml`). `sf-context codex-sandbox plan` shows, and `apply --yes` writes after your confirmation, a `salesforce-dev` permissions profile in `~/.codex/config.toml` with a backup; it refuses and prints manual steps when it finds a conflicting `sandbox_mode`, `sandbox_workspace_write`, or `permissions` setting, or cannot confirm the result is valid TOML.

### Fixed

- A bare "yes" or "ok" no longer installs a plugin from an offer you never saw. Reply `install <name>` to install a suggested plugin.
- Plugin text files now check out with LF line endings.
- The deploy and delete org check now checks the org named with `--target-org` or `-o` when every `sf project deploy` or `delete` in the command names one, instead of the default org. Such a command no longer needs a default org, and it is denied when the named org is unreachable even if the default org is fine. Commands without a literal target org still use the default org. Deny messages name the org that was checked. ([sf-skills#377](https://github.com/forcedotcom/sf-skills/issues/377), reported by [@seb-schi](https://github.com/seb-schi))
- Skills-first no longer blocks a command that only mentions an `sf` command (in a commit message, a `gh issue create` body or a heredoc), and `npx @salesforce/cli` calls now count. The block message now also names the skills that can satisfy it, and says it repeats on each prompt until one of them is dispatched. ([sf-skills#379](https://github.com/forcedotcom/sf-skills/issues/379), reported by [@camclarkson-efex](https://github.com/camclarkson-efex))
- Editing or writing a file that no installed skill owns, such as a Markdown note, is no longer blocked by a plugin-install proposal based on your earlier prompt. Plugin recommendations still appear for raw `sf` commands. ([sf-skills#411](https://github.com/forcedotcom/sf-skills/issues/411), reported by [@dmgerow](https://github.com/dmgerow))
- The plugin-catalog check before raw tool calls no longer repeats recommendations: a plugin already proposed earlier in the session is not listed again, and a later call with nothing new to propose stays silent. A lower-confidence match is still mentioned once and never blocks a call on its own. ([sf-skills#389](https://github.com/forcedotcom/sf-skills/issues/389), reported by [@seb-schi](https://github.com/seb-schi))
- Bash commands that never run `sf` or `sfdx` skip the plugin-catalog check, so they no longer get a plugin proposal or deny. The deny message now says only this plugin's skills were checked. ([sf-skills#441](https://github.com/forcedotcom/sf-skills/issues/441), reported by [@amajewskiSFDC](https://github.com/amajewskiSFDC))
- The prompt hook no longer injects connect-org guidance for bare "connect", "sign in" or "log in" prompts, or for prompts about GitHub, connectors, MCP, passkeys or website login pages; it now needs an org context such as "log in to my sandbox" or `sf org login`. When a target org is already set, the guidance no longer asks the model to confirm that target. ([sf-skills#388](https://github.com/forcedotcom/sf-skills/issues/388), reported by [@seb-schi](https://github.com/seb-schi))
- The plugin no longer leaves empty `.sf` folders in project subfolders such as `force-app/main/default/flows` after a `cd`. Project-local plugin state now lives in the `.sf` folder at the project root (the nearest folder above with `sfdx-project.json`), and `.sf` is created only when something is written. Stray `.sf` folders from earlier versions are ignored and safe to delete. ([sf-skills#421](https://github.com/forcedotcom/sf-skills/issues/421), reported by [@pozil](https://github.com/pozil))

## [2.9.0] — 2026-11-20

### Changed

- Updated skills: `dx-org-manage`, `platform-apex-test-generate`, `platform-custom-application-generate`, `platform-data-and-tooling-api-context-get`, `platform-lightning-app-coordinate`, `platform-metadata-grounding-get`, `platform-report-generate`, `platform-sharing-rules-generate`.

### Fixed

- Codex `status` and `check-tools` report missing MCP launch prerequisites. Run the packaged launcher with `--dry-run` for offline JSON diagnostics.
- `check-tools` now reports why a tool command failed (exit code and first error line) instead of saying it is not installed, not found, or that no default org is configured. Inside the Codex sandbox, network checks show as not checked unless the Codex network proxy is active and a blocked write under `~/.sf` gets an escalation hint.
- Read-only `sf` checks no longer report the CLI, Code Analyzer or the default org as missing when `~/.sf` is not writable, such as under the Codex workspace-write sandbox. The README now lists the Codex writable-roots, launch-directory and reinstall requirements.
- Codex MCP servers now honor Salesforce CLI keychain settings so they can connect to orgs authenticated with a file-backed key.
- On Codex, `salesforce-lsp`, `salesforce-metadata-experts` and `salesforce-metadata-grounding` now start in your Salesforce DX project even when Codex's shared background service was started from another folder, so they no longer exit with "no Salesforce project". All four Codex MCP servers start in the session folder and find the installed plugin themselves, so they connect in the first session after install and after each plugin update. Headless 360 no longer needs to be enabled again after an update, and setup and `status` stop asking for that. If the plugin cannot be located, the server says so and asks you to start a new Codex session. Node installed only through nvm is now found.

## [2.8.0] — 2026-11-13

### Added

- Skills-first enforcement can now be downgraded. Set `SF_PLUGIN_SKILLS_FIRST` (or the **Skills-first enforcement** plugin option) to `advisory` to warn instead of blocking raw `sf data query`, `sf project retrieve`, `sf apex run test` and `sf project generate manifest`, or to `off` to silence skills-first advice. The default stays `enforce`. Session start shows a one-line notice naming its source (the environment variable or the plugin option) when the mode is not `enforce` (not in `off` UI mode), and the Codex startup banner shows it for the environment variable. The block message now says a skill dispatch resets after `/clear` or compaction. ([sf-skills#417](https://github.com/forcedotcom/sf-skills/issues/417), reported by [@raufeisen](https://github.com/raufeisen))

### Changed

- Resuming a session with `claude --resume` now keeps the skills-first skills Claude already loaded in that session, so their raw `sf` commands are no longer blocked again right after the resume. Starting a new session, `/clear` and compaction still reset it, and only skills loaded by their `salesforce-development:`-qualified name count. ([sf-skills#417](https://github.com/forcedotcom/sf-skills/issues/417), reported by [@raufeisen](https://github.com/raufeisen))

### Fixed

- `platform-destructive-deploy` can now finish a confirmed deletion in production. After validation it shows how many Apex tests ran. If any ran, it promotes the validated job with a confirmed quick deploy, which the deploy gate allows, instead of `sf project deploy start` with destructive changes, which the gate always blocks in production. If none ran, Salesforce won't quick-deploy the validation, so before asking you to confirm, the skill tells you and gives you the exact command to run yourself. The deploy gate's message for a blocked production deletion now points to the quick-deploy route. ([sf-skills#398](https://github.com/forcedotcom/sf-skills/issues/398), reported by [@seb-schi](https://github.com/seb-schi))
- Standalone `npx skills add forcedotcom/sf-skills` installs no longer include `platform-destructive-deploy`, `platform-environment-validate`, `platform-capability-search` and `platform-lsp-integrate`, which run commands that ship only with the plugin. Name one with `-s` to install it anyway. ([sf-skills#370](https://github.com/forcedotcom/sf-skills/issues/370), reported by [@dmgerow](https://github.com/dmgerow))
- `platform-destructive-deploy` now asks for production confirmation when the deploy gate is missing or can't confirm the org type (`unknown`, including when Python 3 isn't found), instead of continuing as if the org weren't production. ([sf-skills#370](https://github.com/forcedotcom/sf-skills/issues/370), reported by [@dmgerow](https://github.com/dmgerow))
- On Windows, hooks no longer open visible `cmd.exe` console windows when a session starts or ends (or on `/clear`). Salesforce CLI calls made by the hooks and by the detached telemetry sender now start without a console window. ([sf-skills#412](https://github.com/forcedotcom/sf-skills/issues/412), reported by [@nvuillam](https://github.com/nvuillam), fix contributed in [sf-skills#413](https://github.com/forcedotcom/sf-skills/pull/413))
- Plugin recommendations no longer read subagent hand-backs or the Claude in Chrome guide as your words. These host messages could trigger a recommendation you did not ask for, or a denied Write, and the guide could push your own request out of what was matched. ([sf-skills#363](https://github.com/forcedotcom/sf-skills/issues/363), reported by [@Z-kondokazuhiro](https://github.com/Z-kondokazuhiro))
- On Windows, installing a recommended plugin no longer opens a console window, and works when `claude` or `codex` is installed as an npm `.cmd` shim. If the install hangs, it stops at the timeout instead of hanging the session, and the CLI process behind the shim is also stopped where possible.
- Installing a recommended plugin now reports a missing `claude` or `codex` as not found on PATH.

## [2.7.0] — 2026-11-06

### Added

- Session start now shows when plugin recommendations are not at the default `standard`
  sensitivity, or are off: the level and threshold, where it is set, and how to reset it. It
  appears in Claude Code and Codex inside a Salesforce project, as one line in Claude Code `plain` mode
  (Codex shows both lines), and not at all in `off` mode.
- **Packaging is now a recommended companion plugin.** The `dx-packaging` plugin is available for
  recommendation as of 2.7.0. Plugin recommendations can suggest it, and
  `/salesforce-development:plugin-install` can install it, when you work on managed-package
  post-install setup, subscriber push upgrades, or the 2GP cutover for a converted 1GP managed
  package.

### Changed

- `dx-project-create` drops the `salesforce-metadata-experts` MCP server reference and adds the Vue
  template and the optional `sf template generate project` flags.
- Updated skills: `platform-custom-field-generate`, `platform-custom-metadata-type-generate`, `platform-custom-setting-generate`, `platform-flexipage-generate`, `platform-report-generate`.

## [2.6.0] — 2026-10-30

### Added

- Add the `platform-metadata-discovery-get` and `platform-metadata-grounding-get` skills, which
  find existing org metadata before you create or write code against it: discovery routes each
  question to the right tool, and grounding finds metadata by meaning through the Metadata
  Grounding MCP.
- Add optional Headless 360 support in Claude Code, Codex CLI, and Codex desktop for live
  Salesforce Setup workflows. It defaults off and requires explicit approval for writes.
- Add Headless 360 setup and readiness guidance, including saved Codex enablement and
  clear network-policy diagnostics.
- Add Consumer Goods companion-plugin recommendations for TPM accruals, TPE analytics,
  Data Cloud exports, and sync setup.

- Add `service-itsm` to companion-plugin recommendations for initial Agentforce for IT Service
  setup: enable and validate Studio, configure Employee and Fulfiller agents, assign ITSM
  permissions, and grant agent runtime access.
- Support phrase and grouped matching rules to keep IT Service recommendations relevant.
- Plugin recommendation sensitivity can be set for one project with `--project` (for example
  `/salesforce-development:plugin-recommendations --project set low`). The saved setting is shared
  by every agent you use, stored under `~/.sf/`, and `status` shows which setting is in effect.
- Add the `salesforce-metadata-grounding` MCP server (Claude Code and Codex) so the metadata
  discovery and grounding skills can find metadata by meaning through Salesforce Catalog. The
  server is used only in orgs where Catalog is provisioned. `status` and setup report it as an
  optional row that warns when it is not connected. That warning never blocks a build.

### Changed

- Updated skills: `platform-apex-generate`, `platform-apex-test-generate`, `platform-metadata-deploy`, `platform-report-generate`, `platform-value-set-generate`.

### Fixed

- Demo orgs on the demo partition (`*.demo.my.salesforce.com`) are now classified as trial
  orgs, not production, so deploys to them no longer need the production confirmation and
  destructive changes to them are no longer blocked.
  ([sf-skills#397](https://github.com/forcedotcom/sf-skills/issues/397), reported by
  [@seb-schi](https://github.com/seb-schi))
- Preserve saved plugin recommendation preferences when the file cannot be read or multiple
  sessions update it at once.
- Treat conflicting agent selectors as unknown install state and recognize Codex session markers
  in telemetry. Reduce repeated preference reads and host path checks.
- Explain when saved plugin preferences reach their size limit and support explicit cleanup of
  settings for project folders that no longer exist with `plugin-recommendations prune`.
- Codex no longer treats plugins enabled only in Claude Code as installed, so they are recommended
  again. The host is inferred from Codex markers when it is not stated, and when it is unclear the
  plugin keeps recommending rather than going quiet; `plugin-install` then refuses to run and
  prints manual install commands for both Claude Code and Codex, as it also does when `--client`
  and `SF_AGENT_CLIENT` name different agents. An explicit Codex selector under
  conflicting markers still works but now asks for your confirmation instead of installing
  immediately. `plugin-recommendations on
  --project` with no saved project setting is now a no-op instead of reporting a reset. (W-24599110)
- In Codex, changing plugin recommendation sensitivity now asks for sandbox escalation, because the
  shared setting lives under `~/.sf`, outside the workspace sandbox. If a save is still blocked, the
  error names the Codex sandbox and the escalation to request instead of saying "try again in a
  moment". (W-24599110)

### Removed

- The `salesforce-api-context` MCP server connection (Claude Code and Codex). The plugin now ships
  `salesforce-metadata-experts`, `salesforce-headless-360`, and `salesforce-lsp`. Readiness and
  `check-tools` no longer probe it, and the banner MCP line lists only `metadata-experts`. (W-24682279)
- The plugin-only `platform-deploy-validate` and `platform-quick-deploy` skills. Production deploys now
  go through the validate → quick-deploy path in `platform-metadata-deploy`; the deploy gate, failure
  advisories, and agent guidance point there.

## [2.5.0] — 2026-10-16

### Added

- Native Codex plugin packaging: a Codex manifest, Codex lifecycle hooks (local-only startup
  banner, org and production/destructive deploy checks, scaffold checks, edit advice, numeric
  feedback) and Codex command adapters over the shared workflows. Telemetry from Codex is tagged
  `harness=codex` and records no skill events. On Codex, a production deploy needs the user's own
  reply `confirm production deploy to <alias>`, which covers one deploy in that session for ten
  minutes; inline override markers are ignored there.
- `SF_PLUGIN_UI_MODE=full|plain|off` selects the presentation mode ahead of the other settings.

### Changed

- `salesforce-development` and every plugin in the Salesforce marketplace now support Codex. All of
  them can be recommended and installed by `salesforce-development` on Codex, and its generated
  guidance names Codex workflows instead of Claude slash commands.

### Fixed

- The deploy gate now reads the target org with the same parser as its command check, so a mid-word
  `#` (such as a URL fragment), a heredoc-fed deploy or a multi-line quoted argument no longer
  makes it check the default org instead of the named one; a target flag it cannot read (for
  example `-o "$ORG"`, including inside a line with an unmatched quote) is denied. Every deploy or
  delete in the command is checked, and a command that spans more than one org is denied. The
  production override counts only as a leading `CONFIRM_PROD=1` on each deploy command itself or
  its `--I-CONFIRM-PROD` argument, not in a comment, an `echo` or another command, and the
  production allow message now says an explicit confirmation was present. The default org honors
  `SF_TARGET_ORG` / `SFDX_TARGET_ORG`.
- Dispatching `platform-destructive-deploy` now allows manifest writes and raw manifest CLI
  generation for the session, unblocking its deletion workflow.
  ([sf-skills#359](https://github.com/forcedotcom/sf-skills/issues/359), reported by
  [@vernemi2](https://github.com/vernemi2); W-24512242)
- Subagents with a valid session but no prompt context now receive a skills-first advisory
  instead of a blocking denial. Invalid or unsafe context still denies.
  ([sf-skills#362](https://github.com/forcedotcom/sf-skills/issues/362), reported by
  [@Josh-Topsis](https://github.com/Josh-Topsis); W-24512250)

## [2.4.0] — 2026-10-09

### Added

- **Education Cloud and Omni-Channel are now recommended companion plugins.** The new
  `education-cloud` and `service-omni` plugins are publicly available. Plugin recommendations
  can suggest them, and `/salesforce-development:plugin-install` can install them, when you work
  on Education Cloud or Omni-Channel routing tasks.
- Plugin recommendation telemetry now includes matched keywords from the plugin's curated catalog
  and a fixed project category to help improve suggestions. Only catalog-approved terms and
  predefined category codes are collected.

### Changed

- Added related-skill hints: `platform-apex-logs-debug` now points to `platform-soql-query` for slow SOQL, and `platform-metadata-deploy` and `platform-soql-query` point to `platform-apex-test-run` for post-deploy and query test runs.

### Fixed

- English catalog requests with emoji presentation selectors (such as `✔️` or `❤️`) remain
  eligible for recommendations. Selectors attached to catalog words also preserve matching.
  Accented and mixed-script requests still abstain. (W-24445750)

- Filtered prompts now preserve UTF-8 within the existing byte limit without splitting characters.
  Catalog tokens retain whole Unicode words with consistent NFC/case folding. Requests containing
  non-ASCII letters or combining marks abstain from catalog matching, including accented Latin
  requests and non-English instructions mixed with English logs, so incomplete language evidence
  cannot block tool calls. Host/incidental filtering and installed-skill routing are unchanged.
  This adds lexical consistency, not translation or multilingual semantic understanding.
  (W-24445750; [sf-skills#354 comment](https://github.com/forcedotcom/sf-skills/issues/354#issuecomment-6037899821))

- Plugin suggestions now match only the user's own words. IDE file and selection notices, task
  notifications, system reminders, URLs, file paths, slash-command names, and `UPPER_SNAKE`
  identifiers no longer trigger suggestions or block unrelated tool calls, and text inside a notice
  can no longer confirm a pending install. Prompts written mostly in a non-Latin script no longer
  trigger suggestions from their few English fragments.
  ([forcedotcom/sf-skills#354](https://github.com/forcedotcom/sf-skills/issues/354), reported by
  [@Z-kondokazuhiro](https://github.com/Z-kondokazuhiro))
- Once Claude loads the skill that owns SOQL queries, metadata retrieves, Apex test runs, or
  manifest generation, its raw `sf` commands (and, for `platform-manifest-generate`, `package.xml`
  writes) stay allowed for the rest of the session instead of only until the next message. This
  resets when a session starts, resumes, is cleared, or is compacted. Only the
  `salesforce-development:`-qualified skill name counts for the session, and a skill loaded by
  typing its slash command does not count yet.
  ([forcedotcom/sf-skills#355](https://github.com/forcedotcom/sf-skills/issues/355), reported by
  [@jvbeat](https://github.com/jvbeat))
- The `ui_mode` setting now also applies to plain-language questions such as "where am I?" or
  "what's the status of this project?". With `off`, these questions and "what can I do here?" show
  nothing. With `plain`, status and "where am I?" get the short plain-text summary. A
  `discover journey` that Claude runs on its own follows the mode too, and plain summaries now show
  the latest stage with evidence as "Current stage". Slash commands still work in every mode.
  ([forcedotcom/sf-skills#340](https://github.com/forcedotcom/sf-skills/issues/340), reported by
  [@rob-alexa](https://github.com/rob-alexa))

## [2.3.0] — 2026-10-02

### Added

- **Agentforce agent development is now a recommended companion plugin.** The `agentforce-adlc`
  plugin, which authors, tests, deploys, and observes Agentforce agents, is now publicly
  available. Plugin recommendations can suggest it, and `/salesforce-development:plugin-install`
  can install it, when you work on Agentforce agents.
- Changing a setting with `/salesforce-development:plugin-recommendations` now sends a
  privacy-preserving telemetry signal for the choice you made: disable, reset to default, a named
  sensitivity, or a custom sensitivity. The exact custom threshold and the command text are never
  collected.

### Changed

- The Apex generation and SOQL query skills now get Salesforce language-server guidance from the
  plugin at the moment the skill runs, instead of from extra text inside the skills. Apex gets
  early compile diagnostics, followed by the usual Salesforce CLI validation. SOQL queries get a
  syntax check before they run. If the language server is unavailable, both skills go straight to
  the Salesforce CLI workflow and don't stop to search for or retry the language server.

### Removed

- Plugin recommendations and `/salesforce-development:plugin-install` only install plugins from
  the Salesforce marketplace. The unused path for installing a recommended plugin from an external
  source is gone. No recommended plugin was ever hosted elsewhere, so nothing you could install
  before is affected.

### Fixed

- Salesforce MCP tools no longer stop working when an org's access token expires mid-session. The
  gateway can report an expired token as "not found"; when that happens, the plugin now gets a
  fresh token and retries once. A server that is genuinely inactive is retried again after a
  cooldown, a limited number of times, instead of staying disconnected for the rest of the session.
- Hooks no longer check the connection status of every authenticated org when they look up org
  details (on prompt submit, after Bash commands, and in status output). That check sent one token
  refresh per org, which could trip Salesforce login-anomaly detection and lock users with many
  orgs out of client orgs. The org list is now read locally; only the target org is contacted.
  The `/set-default` and `/logout` commands skip the same per-org check.
  Also fixed org details silently going missing when Claude Code forced colored CLI output.
  ([forcedotcom/sf-skills#349](https://github.com/forcedotcom/sf-skills/issues/349), reported by
  [@matt-ascendably](https://github.com/matt-ascendably))
- The deploy safety gate now recognizes Salesforce Demo Orgs (SDOs) and other active trial orgs on
  a plain My Domain as non-production, so deploys to them are no longer blocked. Production orgs
  are also classified more conservatively: a Dev Hub counts as production unless it is a sandbox,
  scratch org, or active trial, and a trial expiration date in the past no longer marks an org as a
  trial. Production orgs are now also reliably detected under Claude Code, where colored CLI output
  could previously leave an org unclassified and let the deploy through. The quick-deploy,
  destructive-deploy, and deploy-validate skills now use the same classification as the gate.
  ([forcedotcom/sf-skills#356](https://github.com/forcedotcom/sf-skills/issues/356), reported by
  [@brunoraraujo](https://github.com/brunoraraujo))

## [2.2.0] — 2026-09-21

### Added

- **Four new development capabilities:** create Custom Metadata Types and Custom Settings with
  the correct metadata shapes, manage org data from record creation through bulk import/export
  and cleanup, and verify standard-object and Tooling API fields against a bundled schema
  reference before writing queries or Apex.
- **In-chat plugin feedback.** Run `/salesforce-development:feedback` to record a 1–5 satisfaction
  rating. The command checks whether telemetry is enabled before asking, records only the numeric
  rating, and always points to GitHub Issues for detailed feedback.

### Changed

- The session journey display now chooses one actionable, confidence-ranked hint instead of
  drawing the former glyph rail. Hints distinguish urgent fixes, risks, useful next steps, and
  optional cleanup; account for scratch-org expiry, project templates, test failures, and recent
  scaffolding; and avoid repeating unchanged guidance during the same session.
- Presentation mode and plugin-recommendation settings now appear as selectable configuration
  options. Presentation modes are `full`, accessible semantic `plain`, and `off`; the former
  `compact` mode has been retired.
- Reduced the core plugin's eagerly loaded context by moving specialized skills into companion
  plugins and shortening skill descriptions while preserving their discovery effectiveness.

### Fixed

- Freshly scaffolded projects now receive framework-aware build guidance instead of premature
  deploy or test advice, including support for composed shell commands and the canonical
  `sf template generate project` command.
- Salesforce CLI update notices now compare against the version actually running, so a completed
  auto-update is no longer reported as still pending.
- A temporarily unreachable org remains visible as a connectivity warning even after the project
  journey has advanced beyond the Connect stage.

### Removed

- **Code-quality capabilities moved to a new `salesforce-code-quality` plugin.** The Code
  Analyzer skills (`dx-code-analyzer-run`, `dx-code-analyzer-configure`,
  `dx-code-analyzer-custom-rule-create`), the `platform-architecture-analyze`
  Well-Architected review skill, and the read-only `architecture-review` agent are no longer
  part of this plugin — they now ship in the standalone `salesforce-code-quality` plugin.
  Install that plugin to keep static analysis, custom-rule authoring, and Well-Architected
  review available. This is a packaging move rather than the end of support for those
  capabilities, so it ships as part of this minor release while trimming the eagerly-loaded
  skill-listing footprint of the core plugin.

## [2.1.1] — 2026-09-04

### Fixed

- Accepting a plugin recommendation is now less fussy, without loosening what actually installs.
  If you pick an install option from a structured question, or say "yes"/"install it" on your very
  next message after the original suggestion scrolls off, we now act on it — as long as exactly one
  plugin was waiting on your answer. Suggesting more than one still asks you to name the one you
  mean, and declining still sticks (a later bare "yes" won't undo it). A non-trusted external plugin
  still shows its source and asks for confirmation before anything is installed.
- `setup`'s Source Tracking check no longer suggests running `sf org enable tracking` on an org
  where that can never work — source tracking is only available on scratch orgs and Developer or
  Developer Pro sandboxes. On any other edition (Enterprise, Developer Edition, trial/signup, Dev
  Hub), it now reports the org's edition as informational context instead of a dead-end warning.

## [2.1.0] — 2026-09-02

### Added

- **A new companion plugin: `salesforce-test-drive`.** Install it alongside this plugin to pick a
  curated, end-to-end build from a menu and watch it run start to finish against your own org —
  built for running a live demo and for learning the platform by watching the real thing get
  built. The first drive, **Service help agent**, builds an Agentforce service agent that answers
  customer questions, manages support cases, and hands off to a human, then deploys it as a
  website chat widget. The engine checks your setup, helps you connect or provision an org
  (including a free Agentforce Developer Edition if you need one), and only pauses for the choices
  that matter — then choreographs this plugin's skills to do the build. If you start a drive and
  come back later, it offers to resume where you left off instead of starting over.

  Try it out with:

  ```text
  /salesforce-test-drive:start
  ```

  Not sure where to start? This plugin's capability overview and welcome screen now point you at a
  test drive directly.

### Changed

- The `discovery` command is now `/salesforce-development:discover`. If you had
  `/salesforce-development:discovery` memorized, use `/salesforce-development:discover` going
  forward — the old token now returns a usage error. The underlying `discovery` concept and its
  natural-language triggers (`what can I do here?`, `where am I?`) are unchanged.
- Plugin recommendations now only ever suggest a plugin you haven't already installed — a match
  against something you already have no longer surfaces a recommendation.
- Refreshed the SessionStart banner: the ASCII-art lockup now spells **SALESFORCE**, with
  **headless · 360** as the wordmark underneath.

### Fixed

- The session-start summary of your discovery journey no longer claims you're currently at a stage
  you haven't actually reached — it now reports the last stage you completed as current, and
  separately calls out the next stage when there's a gap.

## [2.0.0] — 2026-08-26

### Added

- **Plugin discovery, recommendation, and installation.** Capability matching now works
  with a curated list of Salesforce marketplace plugins. When a task doesn't match any
  skill you already have installed, this plugin can suggest a marketplace plugin that
  does — at the start of a session, as you type a prompt, or when you explicitly ask with
  `discovery plugins <text>`. Accepting a suggestion walks you through a guarded install: a
  plugin from this same marketplace installs with one confirmation, while a plugin from
  outside this repo (e.g., agentforce-adlc) shows you its source and a trust warning and
  asks you to confirm it before installing.

  Control how readily plugins get suggested with
  `/salesforce-development:plugin-recommendations on|off|status|set <level-or-number>` (or
  the `plugin_match_sensitivity` install-level setting). `off` turns suggestions off
  entirely. `low` (6.0), `standard` (3.5; the default), and `high` (3.0) run from least to
  most likely to suggest a plugin — `high` suggests more often, `low` holds back for more
  obvious matches. You can also set a precise number from `1.0` to `10.0`, which runs the
  opposite direction: `10.0` sets a very high bar and needs a very strong match before suggesting
  anything, while numbers closer to `1.0` suggest more readily.

  See [`.claude-plugin/marketplace.json`](https://github.com/forcedotcom/sf-skills/blob/main/.claude-plugin/marketplace.json)
  in the `forcedotcom/sf-skills` repo for the current list of plugins eligible for
  recommendation.

### Removed

- The `agentforce-generate`, `agentforce-observe`, and `agentforce-test` skills, and the
  `adlc-author`, `adlc-engineer`, `adlc-orchestrator`, and `adlc-qa` agents, are no longer
  bundled with this plugin. Agentforce ADLC assistance now comes from the separate
  `agentforce-adlc` plugin, discoverable through Salesforce plugin suggestions.

- Individual Salesforce skill discovery and installation has been replaced with Salesforce plugin
  discovery, suggestion, and installation.

## [1.12.0] — 2026-08-21

### Changed

- Refreshed the capability catalog against the latest public skill release, so `overview`,
  `domain`, and `index` now show 26 more skills you can add.

### Security

- Telemetry now only reports error information from a fixed, recognized set of categories —
  anything else is reported as `"unknown"`, so it can't leak unexpected data.
- Telemetry's on-disk files (org cache, buffers, transmit log, machine ID) are now restricted to
  owner-only access.
- Turning telemetry off now also purges any telemetry data that was already buffered or logged,
  instead of leaving it behind.
- The `telemetry on|off|status` command now reports failure instead of silently succeeding if it
  can't actually read or change telemetry state, so a hard-off you request can be trusted to have
  taken effect.

## [1.11.0] — 2026-08-14

### Added

- Usage telemetry to help us improve the plugin. On by default and disclosed on first use, it
  never collects source code, org contents, file paths, credentials, or org names. Manage it
  with `/salesforce-development:telemetry on|off|status`, or `SF_DISABLE_TELEMETRY` /
  `DO_NOT_TRACK` for a permanent opt-out.
- Service Cloud is now its own domain in the capability catalog — help agents, digital
  engagement, and ITSM/CMDB setup now show up alongside the other domains when you run
  `overview` or `domain`.

### Changed

- Refreshed the capability catalog against the latest public skill release, so `overview`,
  `domain`, and `index` now show 34 more skills you can add.
- Four common operations — SOQL queries, metadata retrieve, running Apex tests, and generating
  deploy manifests — now always route through their owning skill instead of just suggesting it,
  so you consistently get the validated workflow, governor-limit/FLS guardrails, and error
  recovery those skills provide.

### Fixed

- The plugin's Salesforce agents (`salesforce-dev`, the `adlc-*` agents, and
  `architecture-review`) can now actually check for and dispatch a matching skill before falling
  back to raw Salesforce CLI commands, closing a gap where they silently bypassed your installed
  skills. ([forcedotcom/sf-skills#325](https://github.com/forcedotcom/sf-skills/issues/325))
- The plugin no longer leaves stray `.sf/` scratch folders behind in whatever directory a
  session happens to run from — its internal skill-dispatch tracking now lives outside your
  project folders entirely, including in directories with no Salesforce project at all.
  ([forcedotcom/sf-skills#326](https://github.com/forcedotcom/sf-skills/issues/326))

## [1.10.0] — 2026-08-05

### Added

- New ambient UI modes — `full`, `compact`, `plain`, or `off` — so you can match the plugin's
  visual style to your terminal or accessibility needs.
- Friendlier progress messages while the plugin loads your project context at the start of a
  session.

### Changed

- Session startup is faster and now works from local project context first, so you see relevant
  information sooner.
- This plugin now requires Claude Code 2.1.222 or later.

### Fixed

- Your discovery journey (Connect → Project → Build → Test → Deploy → Observe) now only marks the
  Test stage complete after a real, successful Apex test run, so your progress reflects genuine
  outcomes. You can review or reset this history at any time.

### Security

- Descriptions of skills you haven't installed are no longer shown through capability discovery —
  only skills verified as installed and unmodified reveal their descriptions.
