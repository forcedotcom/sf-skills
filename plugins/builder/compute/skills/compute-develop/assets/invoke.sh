#!/usr/bin/env bash
# Simulate an AppLink invocation against a locally running compute app.
#
# Builds the base64 `x-client-context` header from a real, already-authenticated org and POSTs
# a JSON payload to the app. This bypasses the Service Mesh Proxy, so it exercises the app's
# own header decoding and business logic only.
#
# Usage: bin/invoke.sh <org-alias> <api-url> <payload-json>
#   e.g. bin/invoke.sh my-org http://localhost:3000/api/score '{"accountId":"001..."}'
#
# The access token is read inside this script and never appears in a process listing: it is
# passed through the environment and to curl as a header file, not as a command-line argument.
# It is only ever sent to a locally running app: <api-url> must be http://localhost,
# http://127.0.0.1 or http://[::1].
set -euo pipefail

if [ "$#" -ne 3 ]; then
  echo "Usage: $0 <org-alias> <api-url> <payload-json>" >&2
  exit 2
fi
ORG="$1"
URL="$2"
PAYLOAD="$3"

if ! [[ "$URL" =~ ^http://(localhost|127\.0\.0\.1|\[::1\])(:[0-9]+)?(/|$) ]]; then
  echo "Refusing to send an access token to '$URL': <api-url> must be a local address (http://localhost, http://127.0.0.1 or http://[::1])." >&2
  exit 2
fi

for tool in sf jq curl base64; do
  command -v "$tool" >/dev/null 2>&1 || { echo "Missing required tool: $tool" >&2; exit 1; }
done

# Everything except the token comes from `sf org display`. Newer sf versions redact the token
# there ([REDACTED]), so the token has to come from `sf org auth show-access-token`.
INFO="$(sf org display --target-org "$ORG" --json)"
if ! printf '%s' "$INFO" | jq -e '.result.id and .result.instanceUrl' >/dev/null 2>&1; then
  echo "Could not read org details for '$ORG'. Run: sf org login web --alias $ORG" >&2
  exit 1
fi
ACCESS_TOKEN="$(sf org auth show-access-token --target-org "$ORG" --json | jq -r '.result.accessToken // empty')"
if [ -z "$ACCESS_TOKEN" ]; then
  echo "Could not get an access token for '$ORG'. Run: sf org login web --alias $ORG" >&2
  exit 1
fi
export ACCESS_TOKEN

CONTEXT="$(printf '%s' "$INFO" | jq -c '{
  requestId: "local-invoke",
  accessToken: env.ACCESS_TOKEN,
  apiVersion: .result.apiVersion,
  namespace: "",
  orgId: .result.id,
  orgDomainUrl: .result.instanceUrl,
  userContext: {userId: "", username: .result.username},
  version: "1.0"
}' | base64 | tr -d '\n')"

# `-H @-` reads the header from stdin so the token-bearing value never reaches curl's argv.
# `--data-raw` sends the payload as given; plain `-d` would read a file named by a leading `@`.
# `--noproxy '*'` stops curl from sending the token to a proxy set in http_proxy/ALL_PROXY.
printf 'x-client-context: %s\n' "$CONTEXT" | curl --silent --show-error --fail-with-body --noproxy '*' \
  -X POST "$URL" \
  -H "Content-Type: application/json" \
  -H @- \
  --data-raw "$PAYLOAD"
echo
