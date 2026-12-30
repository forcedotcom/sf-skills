#!/usr/bin/env bash
# Deploy-target picker data. Wraps resolve-environment.sh and splits the DX Inspector environments into
#   configured    : this user can deploy to them now (state selectable AND this user's sign-in is Configured)
#   notConfigured : listed in DX Inspector but NOT usable by this user (sign-in unfinished, connected only by
#                   another user, or the sign-in could not be verified). Never offered as a deploy target.
#   retired       : replaced or retired environments (names only)
# The source org, the Lifecycle Center hub, and (by the resolver) retired rows never appear in "configured".
# Read-only. One JSON document on stdout. Extra arguments go to resolve-environment.sh (tests: --rows-file,
# --user-auth-file).
#
# Usage: deploy-targets.sh <source-org-alias> [resolver options]
# Exit: 0 ok, 1 resolver failure (its stderr message is passed through).
set -uo pipefail
command -v jq >/dev/null || { echo "jq required" >&2; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)
[ -n "${1:-}" ] || { echo "usage: deploy-targets.sh <source-org-alias> [resolver options]" >&2; exit 1; }

out=$(bash "$here/resolve-environment.sh" "$@") || exit 1
# A sign-in check that failed is "unknown". Ask once more before treating it as unverified.
if printf '%s' "$out" | jq -e '[.environments[] | select(.state == "selectable" and .userAuth == "unknown")] | length > 0' >/dev/null 2>&1; then
  sleep 2
  again=$(bash "$here/resolve-environment.sh" "$@") && out="$again"
fi

printf '%s' "$out" | jq '
  def tlabel: (.orgType // "" | ascii_upcase) as $t
    | if $t == "PRODUCTION" then "Production" elif $t == "SANDBOX" then "Sandbox" elif $t == "ORGFARM" then "Sandbox"
      elif $t == "" then "—" else ($t | ascii_downcase | .[0:1] | ascii_upcase) + ($t | ascii_downcase | .[1:]) end;
  def host: (.orgUrl // "") | sub("^https?://"; "") | sub("[/?].*$"; "");
  def row: { name: .name, type: tlabel, url: (host | if . == "" then "—" else . end),
             orgId: ((.orgId // "")[0:15] | if . == "" then "—" else . end), id: .id, namedCredential: .namedCredential };
  ( .source.instanceUrl // "" | sub("^https?://"; "") | sub("[/?].*$"; "") ) as $sh
  | [ .environments[] | select(.isSource | not) ] as $envs
  | { source: (.source + {host: $sh, orgId15: ((.source.orgId // "")[0:15])}),
      configured: [ $envs[] | select(.state == "selectable" and .userAuth == "configured") | row ] | sort_by(.name | ascii_downcase),
      notConfigured: [ $envs[] | select(.state != "expired" and (.state == "unauthenticated" or .userAuth != "configured"))
                       | row + { reason: ( if .state == "unauthenticated" then "sign-in not finished"
                                           elif .userAuth == "notConfigured" then "set up by another user, you have not signed in"
                                           else "sign-in could not be verified" end ),
                                  canConfigure: (.userAuth != "unknown" or .state == "unauthenticated") } ] | sort_by(.name | ascii_downcase),
      retired: [ $envs[] | select(.state == "expired") | .name ] | sort }'
