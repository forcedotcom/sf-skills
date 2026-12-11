#!/usr/bin/env bash
# SF Go "ITSM Coexist" card helper.
#
# Usage:
#   ORG=<admin username> card.sh status [feature]     # feature status (default: service-cloud-itsm-coexist)
#   ORG=<admin username> card.sh progress             # completedSteps/totalSteps + isComplete per step
#                                                     # (FEATURE=... for another SF Go feature)
#   ORG=<admin username> card.sh tick <stepApiName>   # mark a user-set step complete
#   FEATURE=<feature> ORG=... card.sh tick <step>     # same, on another SF Go feature
#                                                     # (e.g. service-cloud-itsm-notification allNotifications)
#   ORG=<admin username> card.sh recalc <stepApiName> # recalculate a system-computed step
#                                                     # (manageServiceNowConnection)
#   ORG=<admin username> card.sh flowdeploy           # coexstFlowDeployStatus from the card configuration

set -euo pipefail

: "${ORG:?Set ORG to the admin username}"
API="${API:-v68.0}"
# The per-step detail route `configuration/steps/progress` is served at v67.0
# in the corpus index; keep it on v67.0 regardless of the global API pin.
STEPS_PROGRESS_API="v67.0"
FEATURE="${FEATURE:-service-cloud-itsm-coexist}"
D="/services/data/${API}/connect/setup/discovery/feature"
STEPS='["enableCoexist","manageServiceNowConnection","buildServiceNowAgent","activateServiceNowAgent","enableServiceCatalogItems","configureNotifications"]'

# sf api request prints a beta warning on stderr; keep it out of jq.
req() { sf api request rest "$@" -o "${ORG}" 2>/dev/null; }

case "${1:-}" in
    status)
        req "${D}/${2:-${FEATURE}}/status" | jq '{status, enableBlockedReasons}'
        ;;
    progress)
        req "${D}/${FEATURE}/configuration/progress" | jq -c '{completedSteps, totalSteps}'
        if [[ "${FEATURE}" == "service-cloud-itsm-coexist" ]]; then
            D_STEPS="/services/data/${STEPS_PROGRESS_API}/connect/setup/discovery/feature"
            req "${D_STEPS}/${FEATURE}/configuration/steps/progress" --method POST \
                --body "{\"stepApiNames\":${STEPS}}" | jq -c '.. | objects | select(has("stepApiName")) | {stepApiName, isComplete}'
        else
            req "${D}/${FEATURE}/configuration" | jq -c '.. | objects | select(has("stepApiName")) | {stepApiName, isComplete}'
        fi
        ;;
    tick)
        step="${2:?step api name}"
        req "${D}/${FEATURE}/configuration/step/${step}/progress" --method PUT --body '{"isComplete":true}' >/dev/null
        echo "Ticked ${step} on ${FEATURE}"
        "$0" progress
        ;;
    recalc)
        step="${2:?step api name}"
        req "${D}/${FEATURE}/configuration/step/${step}/progress/actions/calculation" --method POST --body '{}' \
            | jq -c '{isComplete, systemStatusMessage}'
        ;;
    flowdeploy)
        req "${D}/${FEATURE}/configuration" \
            | jq -c '.. | objects | select(has("coexstFlowDeployStatus")) | {coexstFlowDeployStatus, coexstDeployedConnectorApiName}'
        ;;
    *)
        sed -n '2,15p' "$0"
        exit 1
        ;;
esac
