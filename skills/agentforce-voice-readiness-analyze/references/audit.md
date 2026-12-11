# audit.py

Run every scanner on a folder of files, split live-path findings from classes the agent does not
bind, and write the report. Use it directly for a local project or a non-Salesforce agent's prompt;
`org-audit.py` calls it after retrieving an org snapshot.

## Usage

```bash
python3 -I "scripts/audit.py" <path> [<path> ...] [--out DIR] [--name NAME] [--live FILE] [--json]
python3 -I "scripts/audit.py" --prompt <file-or-dir> [--out DIR]
```

## Flags

| Flag             | Meaning                                                                                                                                                                                                                                 |
| ---------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `<path>`         | A project root or any folder: `*.agent`, `*.cls`, `*.flow-meta.xml`, `*.permissionset-meta.xml` are found. A file path audits exactly that file: its sibling `.cls` files are read only to resolve helpers and tests, never reported on |
| `--prompt X`     | A plain-text system prompt or tool spec for a non-Salesforce voice agent                                                                                                                                                                |
| `--out DIR`      | Where the report goes. Default `./voice-readiness-out`                                                                                                                                                                                  |
| `--name NAME`    | Agent name shown in the report title                                                                                                                                                                                                    |
| `--live FILE`    | `live-org-facts.json` from `org-audit.py`; merges confirmed findings and relaxes APEX-02/03 when `VoiceCall` Read is granted                                                                                                            |
| `--expect-bound` | Set by `org-audit.py`. The bound Apex/Flow source was requested from the org, so a binding with no scanned source is a HIGH APEX-09 / FLOW-08 finding, even when nothing was retrieved                                                  |
| `--json`         | Also print findings as JSON                                                                                                                                                                                                             |

## Files-only limits

Static analysis only. It cannot see which version is Active, what the bot user is granted, whether a
TraceFlag is on, or newer `_Vn` classes in the org. The report says so.

## Exit codes

0 when no CRITICAL finding exists, 2 when at least one does.

## Scanners

Each scanner also runs alone with `python3 -I` and `--json`.

| File               | Reads                                                 |
| ------------------ | ----------------------------------------------------- |
| `scan_agent.py`    | Agent Script (`.agent`): bindings, variables, gates   |
| `scan_apex.py`     | Apex classes: SOQL/DML, sharing, `SYSTEM_MODE`, tests |
| `scan_flow.py`     | Flow XML: operators, fault paths, screens, run mode   |
| `scan_permsets.py` | Permission sets: class/flow/object grants             |
| `scan_prompt.py`   | Plain prompts: voice-style, hazard, injection rules   |
