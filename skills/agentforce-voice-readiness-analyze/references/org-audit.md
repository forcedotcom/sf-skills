# org-audit.py

Audit a voice agent straight from a Salesforce org. Read-only: nothing is deployed, edited,
activated or deleted, and no credential is read or printed.

## Usage

```bash
python3 -I "scripts/org-audit.py" --org ALIAS --list
python3 -I "scripts/org-audit.py" --org ALIAS --agent "Name" [options]
```

## Flags

| Flag           | Meaning                                                                              |
| -------------- | ------------------------------------------------------------------------------------ |
| `--org X`      | Required. Alias, username or instance URL of an org the CLI is logged in to          |
| `--agent NAME` | Agent API name, label or Id. Without it (or with `--list`) the agents are listed     |
| `--list`       | List the agents in the org and exit 0                                                |
| `--version N`  | Audit bundle number N instead of the Active version                                  |
| `--latest`     | Audit the newest bundle, even if it is an unsaved draft                              |
| `--out DIR`    | Report directory. Default `./voice-readiness-out/<agent DeveloperName>`              |
| `--work DIR`   | Snapshot directory. Default `/tmp/vrs-org/<org>-<agent>-<timestamp>`; must not exist |
| `--no-live`    | Skip the org queries (permissions, logging, versions); static audit of the snapshot  |

## Output files (in `--out`)

| File                        | Content                                                                           |
| --------------------------- | --------------------------------------------------------------------------------- |
| `voice-readiness-report.md` | The ranked report, a "Live org facts" table, and the manual/live checklist        |
| `findings.json`             | Every finding with check id, severity, file, line, evidence, fix and a live block |
| `live-org-facts.json`       | The raw live facts, annotations, and the bundle md5 as retrieved                  |

## Exit codes

| Code | Meaning                                                                                                   |
| ---- | --------------------------------------------------------------------------------------------------------- |
| 0    | Audit ran, no CRITICAL finding                                                                            |
| 2    | Audit ran, at least one CRITICAL finding                                                                  |
| 3    | Org or agent could not be resolved (candidates are printed)                                               |
| 4    | The agent has no AiAuthoringBundle (not an Agent Script agent), or the retrieve returned no `.agent` file |

A bound class or flow whose source could not be retrieved does not change the exit code. The script
prints which ones were not retrieved (and the CLI's message), and the report carries one HIGH
`APEX-09` / `FLOW-08` finding per binding ("the org run could not retrieve this ..., so its source was
NOT audited"). Read those before calling the audit clean.

## Modules

| File            | Role                                                                                    |
| --------------- | --------------------------------------------------------------------------------------- |
| `org_client.py` | `sf` wrappers: org/agent/version resolution, retrieve, Apex class closure, test classes |
| `org_live.py`   | The live probes listed in `references/overview.md`                                      |
| `audit.py`      | Runs the scanners on the snapshot and writes the report                                 |

These helper modules keep snake_case names because Python imports them by name.

## Not logged in

```bash
sf org login web --alias NAME
```

Sign in in the browser. Do not share a password or token with the skill.
