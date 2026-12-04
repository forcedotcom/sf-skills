#!/usr/bin/env bash
# Run a read-only Tooling API SOQL query and print the JSON response.
#
# The org access token is read and used inside this script only. Callers never
# handle it: an agent that fetches the token itself (`TOKEN=$(sf org display ...)`)
# puts a live session credential into its command line and tool output.
#
# Usage: tooling_query.sh <org-alias> "<SOQL>"
# Exit codes: 0 ok, 1 auth/HTTP failure, 2 usage error

set -euo pipefail

ALIAS="${1:-}"
SOQL="${2:-}"
if [[ -z "$ALIAS" || -z "$SOQL" ]]; then
  echo "Usage: tooling_query.sh <org-alias> \"<SOQL>\"" >&2
  exit 2
fi

# No xtrace while the token is in a variable: the trace would print it.
case "$-" in *x*) set +x ;; esac

if ! AUTH_JSON=$(sf org display --target-org "$ALIAS" --json 2>/dev/null); then
  echo "ERROR: could not read org '$ALIAS' (run: sf org login web --alias $ALIAS)" >&2
  exit 1
fi
ACCESS_TOKEN=$(printf '%s' "$AUTH_JSON" | jq -r '.result.accessToken // empty')
INSTANCE_URL=$(printf '%s' "$AUTH_JSON" | jq -r '.result.instanceUrl // empty')
unset AUTH_JSON
INSTANCE_URL="${INSTANCE_URL%/}"
if [[ -z "$ACCESS_TOKEN" || -z "$INSTANCE_URL" ]]; then
  echo "ERROR: no access token or instance URL for org '$ALIAS'" >&2
  exit 1
fi

# The bearer token is sent to this host, so only Salesforce-owned HTTPS hosts.
if ! [[ "$INSTANCE_URL" =~ ^https://[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.(salesforce|force)\.com$ ]]; then
  echo "ERROR: refusing to send credentials to non-Salesforce URL: '$INSTANCE_URL'" >&2
  exit 1
fi

# Auth header goes in a private curl config, not argv (argv is visible via ps).
umask 077
CURL_CFG=$(mktemp -t tooling-curl-cfg.XXXXXX)
trap 'rm -f "$CURL_CFG"' EXIT
printf 'header = "Authorization: Bearer %s"\n' "$ACCESS_TOKEN" > "$CURL_CFG"
unset ACCESS_TOKEN

ENCODED=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$SOQL")
RESPONSE=$(curl -s -w '\n%{http_code}' -X GET \
  "${INSTANCE_URL}/services/data/v67.0/tooling/query?q=${ENCODED}" --config "$CURL_CFG")
HTTP_CODE=$(printf '%s' "$RESPONSE" | tail -n1)
BODY=$(printf '%s' "$RESPONSE" | sed '$d')

if [[ "$HTTP_CODE" -ge 400 ]]; then
  echo "ERROR: Tooling API query failed (HTTP $HTTP_CODE)" >&2
  printf '%s' "$BODY" | jq -r '.[0].message // .message // "Unknown error"' >&2
  exit 1
fi
printf '%s\n' "$BODY"
