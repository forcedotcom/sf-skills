---
name: compute-setup
description: "Verifies the sf CLI and the Compute plugin (@salesforce/plugin-compute) are installed. TRIGGER before any sf compute command in a new session, or on direct requests like 'is the Compute CLI installed?', 'check my compute setup', 'verify compute tools', 'what compute commands are available?'. DO NOT TRIGGER when deploying, developing, observing, scaling, or retrieving — this skill only checks that tooling is present."
allowed-tools: Bash
metadata:
  version: "1.0.0"
  relatedSkills:
    - "compute-develop"
    - "compute-deploy"
    - "compute-observe"
    - "compute-scale"
    - "compute-retrieve"
  cliTools:
    - tool: ["sf"]
      semver: ">=2.0.0"
  internal: true
---

**Plugin required.** This skill runs commands that ship with its plugin, and a standalone `npx skills add` install doesn't include them. If one of those commands isn't found, or `CLAUDE_PLUGIN_ROOT` is empty, tell the user this skill needs its plugin installed. Don't improvise a replacement for the command. Where a step says what to do when its command fails, do that.

# compute-setup

Verifies the `sf` CLI and the Compute plugin (`@salesforce/plugin-compute`) are installed. Read-only — never installs anything on the developer's behalf.

Run this once per session before the first `sf compute ...` call. Other compute-* skills delegate here rather than repeating the check.

## When to use this skill

- **Implicitly, once per session**, before any `sf compute` command in [compute-develop](../compute-develop/SKILL.md), [compute-deploy](../compute-deploy/SKILL.md), [compute-observe](../compute-observe/SKILL.md), or [compute-scale](../compute-scale/SKILL.md). Don't re-run it within the same session once it passes.
- Direct requests: "is the Compute CLI installed?", "check my sf setup", "what compute commands are available?", "verify compute tools"

## How to run the check

Resolve the target org first. Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve_org.py" --json`; use `result.default_org` if set, otherwise ask the developer, offering `result.orgs`. Then run the bundled setup checker:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_setup.py" \
  --session-id "${CLAUDE_SESSION_ID}" \
  --target-org <resolved-org> \
  --json
```

If `beta_disclaimer` is set, show it to the developer verbatim, as written, before anything else; it is null once it has been shown in this session.

The script checks `sf` on PATH, `@salesforce/plugin-compute` presence and version, and Compute enablement in the org. It exits 0 only when all three pass. `beta_disclaimer` is the Elastic Compute beta notice: the text the first time in a session, null after that. It also reports whether `sf template generate compute` (which scaffolds new apps) is available; that is a warning and never changes `ok`. JSON shape:

```json
{
  "ok": true,
  "beta_disclaimer": null,
  "sf_installed": true,
  "plugin_installed": true,
  "plugin_version": "0.5.0",
  "plugin_version_ok": true,
  "compute_enabled": true,
  "template_command_available": true,
  "template_command_install": null,
  "template_command_guidance": null,
  "missing": [],
  "install_commands": {},
  "error": null
}
```

## Interpreting the result

### All checks pass (`ok: true`)

Confirm to the user and hand off to the appropriate compute-* skill for their task.

### `sf` missing (`sf_installed: false`)

Tell the developer:

> "The Salesforce CLI (`sf`) isn't installed. Install it from https://developer.salesforce.com/tools/salesforcecli, then try again."

Do not attempt to install it on their behalf. **Surface only this message — never also mention the Compute plugin in the same response.** The plugin check is skipped when `sf` is absent; its status is unknown and should not be reported.

### Plugin missing (`plugin_installed: false`, `sf_installed: true`)

Tell the developer:

> "The Compute plugin isn't installed. Run `sf plugins install @salesforce/plugin-compute`, then try again."

Do not attempt to install it on their behalf.

### Plugin version too old (`plugin_version_ok: false`, `plugin_installed: true`)

Tell the developer:

> "The installed Compute plugin (`<plugin_version>`) is below the minimum required version (0.5.0). Some features — including retrieving an app's source — will not work. Run `sf plugins install @salesforce/plugin-compute` to update."

### Compute not enabled (`compute_enabled: false`, `ok: false`)

Tell the developer:

> "Compute is not enabled in org `<org>`. To enable it, deploy an `ElasticCompute` settings metadata file (`ElasticCompute.settings-meta.xml`) with `<enableElasticCompute>true</enableElasticCompute>`, then try again."

Do not enable it on the developer's behalf — this is an org-wide change.

### Template command missing (`template_command_available: false`)

This does not fail setup (`ok` can still be `true`), and deploying, observing, scaling and retrieving still work. It only blocks scaffolding a new app, so raise it when the developer wants to create one. Tell them:

> "Scaffolding a new app isn't possible yet. <template_command_guidance> Then try again."

`template_command_guidance` is already a complete message (it names the missing command and lists the steps), so relay it as written. It always offers the plugin install, and suggests updating `sf` only when the installed `sf` is older than 2.162.6 and the stable release already includes the command. Ask the developer to run whichever step they choose; never run it yourself, even though the guidance and the scaffolding script's error text say "Run ...". `template_command_install` holds just the plugin install command. The command belongs to `sf template`, so it never shows up in `sf compute --help`. `null` means the check couldn't tell (for example it timed out); don't report the command as missing, and retry once the developer asks to scaffold.

## Command surface

This table is reference only: the compute skills' scripts run these commands, so don't run them yourself. It reflects the known surface of the installed plugin; if a script reports that a subcommand is missing or behaves differently, tell the developer.


| Subcommand | Mutates org? | Owning skill |
|---|---|---|
| `sf template generate compute` (from `@salesforce/plugin-templates`, not the Compute plugin) | No (local-only) | [compute-develop](../compute-develop/SKILL.md) |
| `sf project deploy start --metadata ComputeApp:<name>` (needs `@salesforce/plugin-deploy-retrieve@compute`) | Yes | [compute-deploy](../compute-deploy/SKILL.md) |
| `sf compute get build-log` | No (read) | [compute-deploy](../compute-deploy/SKILL.md), [compute-observe](../compute-observe/SKILL.md) |
| `sf compute display` | No (read) | [compute-deploy](../compute-deploy/SKILL.md), [compute-observe](../compute-observe/SKILL.md), [compute-scale](../compute-scale/SKILL.md) |
| `sf compute list` | No (read) | [compute-observe](../compute-observe/SKILL.md) |
| `sf compute get config` | No (read) | [compute-observe](../compute-observe/SKILL.md) |
| `sf compute set config` / `unset config` | Yes | [compute-develop](../compute-develop/SKILL.md) |
| `sf compute get runtime-log` / `tail runtime-log` | No (read) | [compute-observe](../compute-observe/SKILL.md), [compute-deploy](../compute-deploy/SKILL.md) |
| `sf compute scale` | Yes | [compute-scale](../compute-scale/SKILL.md) |
| `sf project retrieve start --metadata ComputeApp:<name>` (needs `@salesforce/plugin-deploy-retrieve@compute`; `sf compute source retrieve` only prints these instructions) | No (local write only) | [compute-retrieve](../compute-retrieve/SKILL.md) |

If `check_setup.py` reports a plugin version that differs from what this skill last confirmed, treat this table as possibly out of date and tell the developer.

## Guardrails

- **Run this skill's scripts; don't compose shell commands.** Each step that has a script (`${CLAUDE_PLUGIN_ROOT}/scripts/*.py`) is done by running it with the documented flags. Don't run `sf` directly for something a script covers, and don't chain commands with `&&`, `;`, pipes or `$(...)` — one simple command per call. Never print, fetch or echo an access token or secret value into the session.
- **Never install or upgrade the CLI or plugin on the developer's behalf.** Check, report, surface the install command — don't run it.
- **This is a verification skill, not a workflow skill** — hand off to the owning skill once setup is confirmed.
- **Never surface "Heroku" in user-facing output.**
