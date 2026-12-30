# Configuration Reference

Advanced configuration for the `salesforce-development` plugin: ambient UI modes and
deploy/delete guard rails. Everyday usage only needs the [Quick
Start](../README.md#quick-start) — start here if you want to customize the experience or
understand a safety prompt.

## Ambient UI Modes

Ambient output is configured by plugin `userConfig.ui_mode` (transported to hooks as
`CLAUDE_PLUGIN_OPTION_UI_MODE`). It covers the SessionStart banner, wayfinding, and the answers the
plugin paints when you ask a natural-language status, orientation, or capability question ("what's
the status of this project?", "where am I?", "what can I do here?"):

| Mode | Ambient SessionStart and wayfinding | Natural-language status / orientation / capability questions |
|---|---|---|
| `full` (default) | signature banner and graded nudge | full status surface, welcome, or capability overview |
| `plain` | accessible semantic text, without ANSI color or journey glyphs | the same plain project / stage / next-step text (capability overview unchanged) |
| `off` | hidden | nothing painted and no guidance added to Claude's reply; Claude answers on its own |

The retired `compact` mode maps to `plain` (the nearest surviving reduced-chrome surface), so a
saved `compact` preference keeps reduced output rather than reverting to the full banner.

`NO_COLOR` removes ANSI without changing mode. Explicit status, setup, and discovery slash
commands (such as `/salesforce-development:status` and `/salesforce-development:discover`), safety
advisories/gates, failures, and install guidance remain available in every mode.

## Headless 360 opt-in

`userConfig.headless_360_enabled` is a boolean: `false` (default) disables the optional
server and `true` enables it. Configure it through Claude Code's plugin settings, only
after Headless 360 is activated in the target org. Disabled startup performs no auth or
network request. Claude's launcher enables only the boolean option interpolated as `true`.
Legacy string settings such as `enabled` are ignored (off), matching the boolean editor:
after upgrading, explicitly toggle the control to `true` and save to re-enable H360.
The plugin does not rewrite host settings automatically. Codex retains its legacy
`enabled|disabled` environment overrides and supports its saved
local opt-in described in the [README](../README.md).

## Plugin install consent and permissions

Reply `install <name>` to explicitly accept a proposal. A generic `yes`, `ok`, `install it`,
or bare plugin name never authorizes installation, even after a single banner offer.
A structured answer must affirmatively request installation of the named plugin in one
single-select question asking about that exact install. Negative or ambiguous answers
authorize nothing. External-source previews require another named install request.

Consent and shell permission are separate: plugin-install grants no automatic Bash
permission and the hook never returns `allow` for it. Claude Code applies the user's
normal permission settings. Other plugin-owned commands and skills grant only scoped
shell commands where needed; unlisted commands require normal host approval.

## Skills-first enforcement

These raw `sf` operations are blocked until a skill that owns them runs:

| Raw command | Satisfied by dispatching |
|---|---|
| `sf data create`, `update`, `delete`, `upsert`, `import` (including `sf data import tree`) | `platform-data-manage`, `platform-apex-logs-debug` or `platform-custom-setting-generate`; `sf data import tree` alone is also satisfied by `platform-metadata-deploy` |
| `sf apex run` (anonymous Apex; not `sf apex run test`) | `platform-apex-anonymous-run` or `platform-data-manage` |
| `sf apex run test` | `platform-apex-test-run` |
| `sf project retrieve` | `platform-metadata-retrieve` |
| `sf project generate manifest` | `platform-manifest-generate` or `platform-destructive-deploy` |

The set gates org writes and arbitrary code, not reads. Anonymous Apex is included because it
can run any DML. A read-only `sf data query` gets an advisory naming `platform-soql-query` and
runs. Legacy spellings (`sfdx force:data:record:delete`, `force:data:tree:import`,
`force:apex:execute`, also run as `sf force:...`) count. A `resume` sub-command (`sf data import
resume`) only reports on a job already started and is not checked.

Only the command being run counts: the same text in quotes, a commit message, a heredoc or
`echo` does not. A call inside `$(...)`, `<(...)` or backticks counts, because the shell runs it,
unless it is single-quoted or escaped. Commands passed to `bash -c`, `eval` or an interpreter are
not checked. Each `sf` call in a compound command (`a; b`, `a && b`, a pipeline) is checked on its
own, so a dispatch that satisfies one call does not let another call in the same command through.
The block message names the skills that satisfy it and says every matching call stays blocked, on
every prompt, until one is dispatched.
Once the `salesforce-development:` skill is dispatched in the main session, raw calls run for
the rest of the session; a dispatch by a bare name or in a subagent covers only that prompt. Set
`SF_PLUGIN_SKILLS_FIRST` or the **Skills-first enforcement** plugin option to change that.

The same check runs for Claude Code's PowerShell tool. PowerShell commands are read on a
best-effort basis: statements split on `;`, `|`, `&&`, `||`, newlines and braces, the call
operator `&` (also with a quoted path such as `& "C:\...\sf.cmd"`) and `$x = ` assignments are
followed, and `$(...)` runs, including inside double quotes. Single-quoted text, double-quoted
text outside `$(...)`, here-string bodies (`@'...'@`; a `$(...)` inside `@"..."@` still counts),
comments and backtick-escaped characters (including an escaped `` `$( ``) are data. After the
stop-parsing token (`sf --% data delete ...`), the rest of the line up to a newline or `|` is
read as plain arguments, as PowerShell does; a `;` there does not end the call. Not checked:
`Invoke-Expression`/`iex`, `Start-Process`, `pwsh -c` or `powershell -Command`, a command name
held in a variable (`& $cmd data delete`), sub-commands held in a variable or splatted
(`sf @args`), and aliases or functions that wrap the CLI.

| Mode | Effect |
|---|---|
| `enforce` (default) | Blocks the operations above until an owning skill is dispatched; other raw calls and edits, including `sf data query`, get an advisory. |
| `advisory` | Warns instead of blocking; the raw call runs. Other advisories are unchanged. |
| `off` | Silent: no block and no advisory for installed-skill matches. |

Precedence: the environment variable, then the plugin option, then `enforce`. An invalid
value resolves to `enforce`, and an invalid environment value does not fall through to the
option. A skill dispatch is forgotten at session start, including `/clear` and compaction but not
resume, which keeps it, so the next raw call is checked again. `advisory` is the recommended downgrade.
`off` gives up the nudges. The standalone plugin install guard, the tier-2 catalog deny and the
deploy/delete gates are unchanged in every mode.
When the mode is not `enforce`, session start shows a one-line notice naming what set it
(`set by SF_PLUGIN_SKILLS_FIRST` or `set by plugin option`; hidden when the presentation
mode is `off`).

<a id="codex-configuration-and-activation"></a>

## Codex configuration and activation (beta)

> **Beta:** Codex support is in beta.

Codex uses the packaged `hooks/codex-hooks.json` and fourteen command projections.
Review installed hooks through `/hooks`; an installed package alone does not establish
trusted hooks or active skills. Restart in a fresh session after installation or updates,
resubmit the request, and verify the refreshed skill inventory before continuing.

Set `SF_PLUGIN_UI_MODE=full|plain|off` in the Codex launch environment. This takes precedence
over the existing Claude UI option; Codex does not require Claude `userConfig` transport.
Turning presentation off does not disable primary-session routing instructions or safety
gates. Existing runtime environment controls, including `SFDX_LSP_DEPLOY_GATE` and telemetry
opt-outs (`DO_NOT_TRACK=true` or `SF_DISABLE_TELEMETRY=true`), remain available. Do not assume
that a setting accepted by Claude’s configuration UI is transported by Codex.
Codex never blocks on skills-first; `SF_PLUGIN_SKILLS_FIRST=off` in the launch environment
silences its skills-first advice, including the unverifiable-patch-path advisory, and the
Codex startup banner shows the same notice. Codex does not read the Claude `skills_first` option.
Codex runs plugin hooks in its app-server daemon, which keeps the environment it started with:
after changing `SF_PLUGIN_SKILLS_FIRST`, quit every Codex session so the daemon restarts.

### Plugin recommendation sensitivity in Codex

Codex has no install-time plugin options, so the Claude "Plugin recommendation" install choice has
no Codex equivalent. Choose one of these instead:

- Set `SF_PLUGIN_MATCH_SENSITIVITY=off|low|standard|high|<1.0-10.0>` in the environment you
  launch the Codex CLI from. Codex passes its process environment to plugin hooks, so the setting
  applies to recommendations. This variable takes precedence over saved preferences. An invalid
  value is silently ignored: the plugin falls back to the next source, with no warning.
- Or save a preference with the plugin-recommendations command, for example
  `plugin-recommendations --project set high`. Saved preferences live under `~/.sf/` and apply in
  Claude Code and Codex alike.

In Codex, `plugin-recommendations` `set`, `on`, `off`, and `prune` write `~/.sf` outside the
workspace sandbox, so the Codex sandbox may block the write. If it does, the command asks you to
re-run it with escalation, and Codex asks you to approve that run. `status` only reads.

When the setting is not `standard`, session start shows it with its source and how to reset
it. A resumed Codex session shows the notice as it was when the session started; start a new
session to see a change.

For the `plugin default (userConfig)` source, the hint
`/salesforce-development:plugin-recommendations set standard` saves an all-projects preference. That
saved preference then takes precedence over later changes to the userConfig default, and the banner
reports it as "your saved preference for all projects".

The plugin treats a session as Codex when `SF_AGENT_CLIENT=codex` is set. Otherwise it infers the
host: Codex session markers (`CODEX_THREAD_ID`, `CODEX_SESSION_ID`, or the plugin installed under
Codex's plugin cache) mean Codex, unless Claude markers are also present (then the host is
unclear). With no Codex or Claude marker, a set `CODEX_HOME` means Codex. `SF_AGENT_CLIENT=claude`
together with a Codex marker also leaves the host unclear. With no Codex or Claude signal at
all, the host defaults to Claude.

Packaged canonical skills remain authoritative. Resolve their package-relative commands
against the owning installed plugin and supply `SF_AGENT_CLIENT=codex` on Salesforce
Development runtime calls; a hook cannot export that environment into later shell tools.
If a required child skill is missing, use supported discovery/install with consent, then
stop for fresh-session activation and verify it. Do not replace the missing workflow with
an invented implementation.

## Guard Rails vs. Claude Code's Auto-Mode Classifier

This plugin's gates fire **only** on `sf project deploy`, `sf project delete`, and
destructive-changes deploys — they **never block read-only commands** (`sf org list/display`, `sf
data query`, `sf project retrieve`, source-tracking probes). Every gate emission is prefixed
`[salesforce-development · deploy-gate]`. A denial on a *read-only* command with **no such prefix**
is Claude Code's auto-mode classifier, not this plugin — a separate layer the plugin cannot
rewrite. If reads get gated, the fix is to retarget a **sandbox** (the classifier reclassifies
`production` → `sandbox` and the reads pass) or to allowlist them via `/permissions`. Routing
around a denial by re-shaping the command defeats the control while technically satisfying it —
don't.

## Opt-In Auto-Deploy

This option applies to Claude hooks. Codex automatic deployment after file edits stays
disabled, including when `SFDX_AUTO_DEPLOY=1` is present. Deploy through an explicit user
request and the normal safety gates.

Set `SFDX_AUTO_DEPLOY=1` to have `sf-deploy-gate auto-deploy` push a saved `force-app/**` edit
(`Write`/`Edit`/`MultiEdit`) to your default org automatically after each save. Off by default. It
refuses to run against orgs classified `production` or `unknown` regardless of the flag — the same
production guard rail above still applies.

## LSP Scope

This plugin vendors the Apex + SOQL language servers only. The LWC language server is
intentionally not bundled.
