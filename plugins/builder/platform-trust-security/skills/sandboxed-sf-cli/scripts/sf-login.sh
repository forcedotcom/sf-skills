#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0

# Run inside the sandbox. Logs the sf CLI in with the OpenShell placeholder.
# sf accepts only tokens shaped like 00D...! or a JWT whose header has
# "typ": "JWT", so wrap the issued placeholder in a JWT-shaped alias. The
# proxy swaps the alias for the gateway's token at the pinned host only.
set -euo pipefail
: "${SF_INSTANCE_URL:?set SF_INSTANCE_URL to https://<your My Domain>}"
case "${SF_ACCESS_TOKEN:-}" in
  openshell:resolve:env:*) ;;
  *) echo "SF_ACCESS_TOKEN is not an OpenShell placeholder; attach the salesforce provider" >&2; exit 2 ;;
esac
header=$(printf '{"alg":"none","typ":"JWT"}' | base64 -w0 | tr '+/' '-_' | tr -d '=')
SF_ACCESS_TOKEN="${header}.e30.OPENSHELL-RESOLVE-ENV-${SF_ACCESS_TOKEN#openshell:resolve:env:}" \
  sf org login access-token --instance-url "$SF_INSTANCE_URL" --no-prompt --alias "${SF_ALIAS:-org}" --set-default
