<!-- Parent: platform-apex-test-run/SKILL.md -->
# Salesforce CLI Test Commands Reference

## Quick Reference

| Task | Command |
|------|---------|
| Run single test class | `sf apex run test --class-names MyTest` |
| Run all local tests | `sf apex run test --test-level RunLocalTests --wait 30` |
| Run with coverage | `sf apex run test --class-names MyTest --code-coverage` |
| Get JSON output | `sf apex run test --class-names MyTest --result-format json` |
| Run specific methods | `sf apex run test --tests MyTest.method1 --tests MyTest.method2` |

## Test Execution

### Run Single Test Class

```bash
sf apex run test \
  --class-names AccountServiceTest \
  --target-org my-sandbox \
  --code-coverage \
  --result-format human
```

### Run Multiple Test Classes

```bash
sf apex run test \
  --class-names AccountServiceTest \
  --class-names ContactServiceTest \
  --class-names LeadServiceTest \
  --target-org my-sandbox \
  --code-coverage
```

### Run Specific Test Methods

```bash
sf apex run test \
  --tests AccountServiceTest.testCreate \
  --tests AccountServiceTest.testUpdate \
  --target-org my-sandbox
```

### Run All Local Tests

```bash
output_dir=$(mktemp -d)
sf apex run test \
  --test-level RunLocalTests \
  --target-org my-sandbox \
  --code-coverage \
  --result-format json \
  --output-dir "$output_dir" \
  --wait 30
```

### Run Test Suite

```bash
sf apex run test \
  --suite-names RegressionSuite \
  --target-org my-sandbox \
  --code-coverage
```

## Test Levels

| Level | Description |
|-------|-------------|
| `RunSpecifiedTests` | Only specified tests (default when using --class-names) |
| `RunLocalTests` | All tests except managed packages |
| `RunAllTestsInOrg` | All tests including managed packages |

## Output Formats

### Human Readable (Default)

```bash
sf apex run test --class-names MyTest --result-format human
```

### JSON (For Parsing)

```bash
sf apex run test --class-names MyTest --result-format json
```

### JUnit XML (For CI/CD)

```bash
sf apex run test --class-names MyTest --result-format junit
```

### TAP (Test Anything Protocol)

```bash
sf apex run test --class-names MyTest --result-format tap
```

## Code Coverage

### Basic Coverage

```bash
sf apex run test \
  --class-names MyTest \
  --code-coverage \
  --target-org my-sandbox
```

### Detailed Line-by-Line Coverage

```bash
sf apex run test \
  --class-names MyTest \
  --code-coverage \
  --detailed-coverage \
  --target-org my-sandbox
```

### Save Results to Directory

```bash
output_dir=$(mktemp -d)
sf apex run test \
  --class-names MyTest \
  --code-coverage \
  --result-format json \
  --output-dir "$output_dir" \
  --synchronous \
  --target-org my-sandbox
```

Output files:
- `test-run-id.json` - Test results
- `test-run-id-codecoverage.json` - Coverage data

## Async Test Execution

### Run Tests Asynchronously

```bash
sf apex run test \
  --test-level RunLocalTests \
  --target-org my-sandbox \
  --async
```

Returns a test run ID for checking status later.

### Check Async Test Status

```bash
sf apex get test \
  --test-run-id 707xx0000000000AAA \
  --target-org my-sandbox
```

### Wait for Test Completion

```bash
sf apex run test \
  --test-level RunLocalTests \
  --target-org my-sandbox \
  --wait 10  # Wait up to 10 minutes
```

## Debug Logs During Tests

### Enable Debug Logs

```bash
# List current log levels
sf apex list log --target-org my-sandbox

# Tail logs in real-time
sf apex tail log --target-org my-sandbox --color
```

### Get Specific Log

```bash
sf apex get log \
  --log-id 07Lxx0000000000AAA \
  --target-org my-sandbox
```

## Useful Flags

| Flag | Description |
|------|-------------|
| `--code-coverage` | Include coverage in results |
| `--detailed-coverage` | Line-by-line coverage (slower) |
| `--result-format` | Output format (human, json, junit, tap) |
| `--output-dir` | Save results to directory |
| `--synchronous` | Run synchronously and wait for completion (single class/method; not the default — use `--wait N` for larger runs) |
| `--wait` | Max minutes to wait |
| `--async` | Return immediately with run ID |
| `--verbose` | Show additional details |
| `--concise` | Suppress passing test details (show only failures) |
| `--poll-interval <seconds>` | Customize polling interval (v2.116.6+) |

## Common Patterns

### Full Test Run with Coverage Report

```bash
output_dir=$(mktemp -d)
sf apex run test \
  --test-level RunLocalTests \
  --code-coverage \
  --result-format json \
  --output-dir "$output_dir" \
  --target-org my-sandbox \
  --wait 30
```

### Quick Validation (Single Test)

```bash
sf apex run test \
  --tests AccountServiceTest.testCreate \
  --target-org my-sandbox
```

### CI/CD Pipeline Pattern

```bash
# Run tests with JUnit output for CI tools. Use a fresh directory so CI
# does not publish stale reports from an earlier run.
output_dir=$(mktemp -d)
sf apex run test \
  --test-level RunLocalTests \
  --result-format junit \
  --output-dir "$output_dir" \
  --code-coverage \
  --target-org ci-sandbox \
  --wait 60
status=$?

# Check exit code before using any report files
if [ "$status" -ne 0 ]; then
  echo "Tests failed!"
  exit 1
fi
echo "Reports: $output_dir"
```

### Coverage Validation

```bash
# Run tests and check minimum coverage.
# --wait is required: without it the run is asynchronous, no JSON is
# written, and the gate below would have nothing to check.
# Only RunLocalTests reports a real orgWideCoverage; a single-class
# (RunSpecifiedTests) run reports "0%", so do not gate narrow runs on it.
# Use a fresh directory so a timeout or failed run cannot leave the gate
# reading stale JSON from an earlier run.
output_dir=$(mktemp -d)
trap 'rm -rf "$output_dir"' EXIT

sf apex run test \
  --test-level RunLocalTests \
  --code-coverage \
  --result-format json \
  --output-dir "$output_dir" \
  --wait 30 \
  --target-org my-sandbox
status=$?
if [ "$status" -ne 0 ]; then
  echo "GATE FAILED: test command exited with status $status"
  exit 2
fi

# The output directory also contains a *-codecoverage.json file. Require
# exactly one result JSON file; missing or extra files mean this run did
# not produce one clear result to check.
result_file=
result_count=0
for file in "$output_dir"/*.json; do
  [ -f "$file" ] || continue
  case "$file" in
    *-codecoverage.json) continue ;;
  esac
  result_file=$file
  result_count=$((result_count + 1))
done
if [ "$result_count" -ne 1 ]; then
  echo "GATE FAILED: expected one result JSON file, found $result_count"
  exit 2
fi

# Result files have no .result wrapper; the value is at
# .summary.orgWideCoverage, e.g. "82%" or "82.5%". Also require a passed
# run with tests actually run, in case the JSON does not match the exit code.
if ! jq -e '
  .summary.outcome == "Passed"
  and (.summary.testsRan | type) == "number" and .summary.testsRan > 0
  and (.summary.failing | type) == "number" and .summary.failing == 0
' "$result_file" >/dev/null 2>&1; then
  echo "GATE FAILED: test summary is missing, failed, or ran no tests"
  exit 2
fi
coverage=$(jq -er '
  .summary.orgWideCoverage
  | select(type == "string" or type == "number")
  | tostring
' "$result_file" 2>/dev/null)
if ! printf '%s' "$coverage" | grep -Eq '^[0-9]+([.][0-9]+)?%?$'; then
  echo "GATE FAILED: coverage missing or not numeric"
  exit 2
fi
coverage=${coverage%\%}
if awk -v c="$coverage" 'BEGIN { exit !(c < 0 || c > 100) }'; then
  echo "GATE FAILED: coverage $coverage% is outside 0-100"
  exit 2
fi
if awk -v c="$coverage" 'BEGIN { exit !(c < 75) }'; then
  echo "GATE FAILED: coverage $coverage% is below 75% threshold!"
  exit 1
fi
echo "GATE PASSED: coverage $coverage%"
```

## Troubleshooting

### Test Timeout

```bash
# Increase wait time for long-running tests
sf apex run test \
  --test-level RunAllTestsInOrg \
  --wait 120 \
  --target-org my-sandbox
```

### No Test Results

Check if tests exist:
```bash
sf data query --query "SELECT Id, Name FROM ApexClass WHERE Name LIKE '%Test%'" --target-org my-sandbox
```

### Permission Errors

Ensure user has "Author Apex" permission and API access.

### Async Test Not Completing

Check system status:
```bash
sf apex get test \
  --test-run-id 707xx0000000000AAA \
  --target-org my-sandbox
```
