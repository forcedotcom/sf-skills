#!/bin/bash
# validate-config.sh
# Validates a code-analyzer.yml configuration file.
# Usage: bash <skill_dir>/scripts/validate-config.sh [config-file]
#
# If no config file is specified, looks for code-analyzer.yml in current directory.
#
# Exit codes:
#   0 = Config is valid and all validation checks ran
#   1 = Config has errors
#   2 = Validation incomplete (python3, sf CLI, or the Code Analyzer plugin is unavailable)

set -euo pipefail

CONFIG_FILE="${1:-code-analyzer.yml}"
VALIDATION_INCOMPLETE=0
HAVE_YAML=1

echo "Validating: ${CONFIG_FILE}"
echo ""

# Check file exists
if [ ! -f "$CONFIG_FILE" ]; then
    echo "ERROR: Config file not found: ${CONFIG_FILE}"
    echo ""
    echo "Expected locations:"
    echo "  - ./code-analyzer.yml"
    echo "  - ./code-analyzer.yaml"
    echo ""
    echo "Generate one with: sf code-analyzer config --output-file code-analyzer.yml"
    exit 1
fi

# Check file is not empty
if [ ! -s "$CONFIG_FILE" ]; then
    echo "ERROR: Config file is empty: ${CONFIG_FILE}"
    exit 1
fi

# Basic YAML syntax check (if python3 available)
if command -v python3 &> /dev/null; then
    echo "Checking YAML syntax..."
    if python3 - "$CONFIG_FILE" 2>&1 <<'PYEOF'; then
import sys
try:
    import yaml
except ImportError:
    print('ERROR: PyYAML is not installed - YAML checks could not run; install the PyYAML package')
    sys.exit(3)
config_file = sys.argv[1]
try:
    class _Loader(yaml.SafeLoader):
        pass
    def _no_dupes(loader, node, deep=False):
        seen = set()
        for k, _v in node.value:
            if k.tag == 'tag:yaml.org,2002:merge':
                continue  # "<<: *anchor" merge keys; explicit keys may override merged ones
            key = loader.construct_object(k, deep=deep)
            if key in seen:
                raise yaml.YAMLError(f'duplicate key "{key}" (line {k.start_mark.line + 1}); merge into the existing block instead of adding a second one')
            seen.add(key)
        return yaml.SafeLoader.construct_mapping(loader, node, deep)
    _Loader.add_constructor('tag:yaml.org,2002:map', _no_dupes)
    with open(config_file, 'r') as f:
        config = yaml.load(f, Loader=_Loader)
    if config is None:
        print('WARNING: Config file is empty or contains only comments')
        sys.exit(0)
    if not isinstance(config, dict):
        print('ERROR: Config must be a YAML mapping (dictionary)')
        sys.exit(1)
    print('YAML syntax: OK')
except yaml.YAMLError as e:
    print('ERROR: Invalid YAML syntax')
    print(f'  {e}')
    sys.exit(1)
PYEOF
        echo ""
    else
        YAML_RC=$?
        echo ""
        if [ "$YAML_RC" -eq 3 ]; then
            HAVE_YAML=0
            VALIDATION_INCOMPLETE=1
        else
            echo "Fix YAML syntax errors before proceeding."
            exit 1
        fi
    fi
else
    echo "ERROR: python3 not found — YAML syntax validation could not run (install python3 for full checks)"
    VALIDATION_INCOMPLETE=1
fi

# Validate known field names
[ "$HAVE_YAML" -eq 1 ] && echo "Checking known fields..."
VALID_TOP_LEVEL="config_root log_folder log_level rules engines ignores suppressions"

if [ "$HAVE_YAML" -eq 1 ] && command -v python3 &> /dev/null; then
    python3 - "$CONFIG_FILE" "$VALID_TOP_LEVEL" 2>&1 <<'PYEOF'
import yaml, sys

config_file = sys.argv[1]
valid_top_level = sys.argv[2]

with open(config_file, 'r') as f:
    config = yaml.safe_load(f)

if config is None:
    sys.exit(0)

valid_fields = set(valid_top_level.split())
unknown = set(config.keys()) - valid_fields
if unknown:
    print(f'WARNING: Unknown top-level fields: {sorted(unknown)}')
    print('  Valid fields: config_root, log_folder, log_level, rules, engines, ignores, suppressions')
else:
    print('Known fields: OK')

# Check engines section
if 'engines' in config and config['engines']:
    valid_engines = {'pmd', 'cpd', 'eslint', 'regex', 'retire-js', 'flow', 'sfge', 'apexguru', 'uibundle'}
    configured_engines = set(config['engines'].keys())
    unknown_engines = configured_engines - valid_engines
    if unknown_engines:
        print(f'ERROR: Unknown engine names: {sorted(unknown_engines)}')
        print(f'  Valid engines: {sorted(valid_engines)}')
        sys.exit(1)
    else:
        print(f'Engines configured: {sorted(configured_engines)}')

# Check ignores section
if 'ignores' in config and config['ignores']:
    if 'files' not in config['ignores']:
        print('WARNING: ignores section should contain a "files" list')
    elif not isinstance(config['ignores']['files'], list):
        print('ERROR: ignores.files must be a list of glob patterns')
        sys.exit(1)
    else:
        print(f'Ignore patterns: {len(config["ignores"]["files"])} patterns configured')
        if any(str(p).strip() in ('*', '**', '**/*', '/**') for p in config['ignores']['files']):
            print('ERROR: ignores.files contains a match-everything pattern; every file would be skipped (0 violations)')
            sys.exit(1)

# Paths that leave the project (a ruleset or jar from elsewhere can run arbitrary code)
def _outside(v):
    return isinstance(v, str) and (v.startswith('/') or v.startswith('~') or '..' in v.replace('\\', '/').split('/'))
def _walk(o, trail=''):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from _walk(v, trail + '.' + str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _walk(v, trail)
    elif trail.rsplit('.', 1)[-1] in ('custom_rulesets', 'java_classpath_entries', 'eslint_config_file', 'eslint_ignore_file') and _outside(o):
        yield trail, o
for _t, _v in _walk(config.get('engines') or {}):
    print(f'WARNING: engines{_t} points outside the project ({_v}); review it and get the user to confirm')

# Check rules section
if 'rules' in config and config['rules']:
    for engine, rules in config['rules'].items():
        if rules and isinstance(rules, dict):
            for rule_name, overrides in rules.items():
                if overrides and isinstance(overrides, dict):
                    if 'severity' in overrides:
                        sev = overrides['severity']
                        valid_sevs = [1, 2, 3, 4, 5, 'Critical', 'High', 'Moderate', 'Low', 'Info']
                        if sev not in valid_sevs:
                            print(f'WARNING: rules.{engine}.{rule_name}.severity = {sev} (expected 1-5 or Critical/High/Moderate/Low/Info)')

print('')
PYEOF
fi

# Run sf code-analyzer config validation (if sf CLI available)
echo ""
echo "Running Code Analyzer validation..."
if command -v sf &> /dev/null; then
    # Capture first, then grep: `sf ... | grep -q` under `set -o pipefail` reports failure
    # (SIGPIPE) when grep exits early, which would wrongly mark an installed plugin as missing.
    SF_PLUGINS_OUTPUT=$(sf plugins --core 2>&1 || true)
    if grep -qi "code-analyzer" <<< "$SF_PLUGINS_OUTPUT"; then
        # The CLI exits 0 even when an engine cannot be created (invalid engine settings,
        # missing Java/Python), so inspect the output as well as the exit code.
        CLI_RC=0
        CLI_OUT=$(sf code-analyzer config --config-file "$CONFIG_FILE" 2>&1) || CLI_RC=$?
        if [ "$CLI_RC" -eq 0 ] && grep -q "Failed to create engine" <<< "$CLI_OUT"; then
            BAD_ENGINES=$(grep -o "Failed to create engine with name '[^']*'" <<< "$CLI_OUT" | sed "s/.*name '//; s/'$//" | sort -u)
            CONFIGURED_BAD=""
            for e in $BAD_ENGINES; do
                if grep -qE "^[[:space:]]+${e}:" "$CONFIG_FILE"; then CONFIGURED_BAD="$CONFIGURED_BAD $e"; fi
            done
            if [ -n "$CONFIGURED_BAD" ]; then
                echo "Code Analyzer validation: FAILED - engine(s) configured in this file could not be created:$CONFIGURED_BAD"
                echo ""
                echo "$CLI_OUT"
                exit 1
            fi
            echo "Code Analyzer validation: INCOMPLETE - these engines could not start, so they were not validated: $(echo $BAD_ENGINES)"
            echo "  (usually Java 11+ or Python 3.10+ is missing or not configured)"
            VALIDATION_INCOMPLETE=1
        elif [ "$CLI_RC" -eq 0 ]; then
            echo "Code Analyzer validation: PASSED"
            CLI_VALIDATION_PASSED=1
        else
            echo "Code Analyzer validation: FAILED"
            echo ""
            echo "Running with verbose output:"
            sf code-analyzer config --config-file "$CONFIG_FILE" 2>&1 || true
            exit 1
        fi
    else
        echo "ERROR: Code Analyzer plugin not installed (cannot run full validation)"
        echo "Install: sf plugins install @salesforce/plugin-code-analyzer"
        VALIDATION_INCOMPLETE=1
    fi
else
    echo "ERROR: sf CLI not available (cannot run full validation)"
    VALIDATION_INCOMPLETE=1
fi

echo ""
if [ "$VALIDATION_INCOMPLETE" -ne 0 ]; then
    echo "ERROR: Validation incomplete — required tooling is missing, so the config was NOT fully validated."
    echo "Install the missing tools (python3, sf CLI, Code Analyzer plugin) and re-run."
    exit 2
fi
if [ "${CLI_VALIDATION_PASSED:-0}" -eq 1 ]; then
    echo "Configuration is valid and ready to use."
else
    echo "Basic validation passed."
fi
exit 0
