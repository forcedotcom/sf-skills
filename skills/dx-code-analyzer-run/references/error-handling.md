# Error Handling Guide

Common Code Analyzer errors and their resolutions.

## Common Errors and Resolutions

| Error Pattern | Likely Cause | Resolution |
|---|---|---|
| `command not found: sf` | SF CLI not installed | "Install Salesforce CLI: `npm install -g @salesforce/cli@latest`" |
| `plugin-code-analyzer` not found | Plugin not installed | "Install: `sf plugins install @salesforce/plugin-code-analyzer@latest`" |
| `Java not found` / `JAVA_HOME not set` | Java missing/misconfigured | "Install Java 11+. Set JAVA_HOME or add `engines.pmd.java_command` to config" |
| `Node.js` version error | Old Node version | "Upgrade Node.js to v18+" |
| `Python` not found / "below minimum supported version v3.10.0" (Flow engine) | Python missing or older than 3.10 | "Install Python 3.10+. Or set `engines.flow.python_command` in config" |
| `Config file error` / YAML parse error | Invalid code-analyzer.yml | "Your config file has a syntax error. Run `sf code-analyzer config` to validate" |
| "Found 0 violation(s)" with a selector the user named | Selector matched no rules (the CLI exits 0, no error) | Verify with `sf code-analyzer rules --rule-selector <selector>`; check spelling/engine prefix |
| `UninstantiableEngineError` / `UnexpectedEngineError` (reported as exit-0 "violations", `engineErrors` in parse-results) | An engine could not start: Java 11+ missing, Python below 3.10 for Flow, bad `engines.<name>` config | Not code findings. Name the engine and cause, hand off to `dx-code-analyzer-configure`, then re-scan |
| `Target file does not exist` | File path typo or deleted | Verify file path exists |
| `Org not authenticated` (ApexGuru) | No default org | "Authenticate: `sf org login web --alias myorg`" |
| Timeout / heap space | Large project + SFGE | "Increase heap: add `engines.sfge.java_max_heap_size: '4g'` to code-analyzer.yml" |

## Diagnosis Steps

If the scan command fails:

1. Check the error message for hints
2. Run `sf --version` to verify CLI
3. Run `sf plugins --core | grep code-analyzer` to verify plugin
4. Run `java -version` to verify Java
5. Run `sf code-analyzer rules --rule-selector <selector>` to verify the selector matches rules
6. If config error: run `sf code-analyzer config` to validate
