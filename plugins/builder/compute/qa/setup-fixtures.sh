#!/usr/bin/env bash
# Creates the mock sf binaries and the scenario fixtures used by qa-compute.js.
# Safe to re-run: it recreates only the fixture directories listed below.
#
# Usage (from the repo root): bash plugins/builder/compute/qa/setup-fixtures.sh
set -euo pipefail

B=/tmp/qa-compute
MOCKS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/mocks"

mkdir -p "$B/mock/bin" "$B/mock-ok/bin"
cp "$MOCKS/sf-plugin-missing.sh" "$B/mock/bin/sf"
cp "$MOCKS/mock-sf-compute.sh" "$B/mock-ok/bin/sf"
chmod +x "$B/mock/bin/sf" "$B/mock-ok/bin/sf"

# Scenario agents are forbidden from creating their own working directory,
# so every directory they cd into must exist before they start.
# Create all scenario dirs upfront; wipe only the ones with managed fixtures.
rm -rf "$B"/setup-0{1,2,3} \
       "$B"/develop-0{1,2,5-java,5-go,5-ruby,5-php,7} \
       "$B"/develop-0{3,4,6,8}/proj \
       "$B"/deploy-0{1,2,3,4} \
       "$B"/observe-0{1,2,3} \
       "$B"/retrieve-0{1,2,3,4} \
       "$B"/scale-0{1,2,3}

mkdir -p "$B"/setup-0{1,2,3} \
         "$B"/develop-0{1,2,5-java,5-go,5-ruby,5-php,7} \
         "$B"/develop-0{3,4,6,8}/proj \
         "$B"/deploy-0{1,2,3,4} \
         "$B"/observe-0{1,2,3} \
         "$B"/retrieve-0{1,2,3,4} \
         "$B"/scale-0{1,2,3}

# Pre-approve Bash and Read for headless workflow agents running in scenario subdirs.
mkdir -p "$B/.claude"
printf '{"permissions":{"allow":["Bash","Read"],"defaultMode":"auto"}}\n' > "$B/.claude/settings.json"

# develop-03/04/06/07/08: skill requires an existing Salesforce DX project to scaffold into.
# Write a minimal sfdx-project.json so the scaffold step doesn't stop at "project not found".
SFDX='{"packageDirectories":[{"path":"force-app","default":true}],"name":"qa","namespace":"","sourceApiVersion":"67.0"}'
for d in develop-03/proj develop-04/proj develop-06/proj develop-07 develop-08/proj; do
  printf '%s\n' "$SFDX" > "$B/$d/sfdx-project.json"
done

# deploy-02: deliberately empty (no compute app present)
# deploy-03: OrderService with only its computeApp-meta.xml (Procfile and api-spec.yaml missing)
# deploy-04: ClaimsProcessor with all required files (passes pre-flight)
# retrieve-03: DX project that already holds CreditRatingScorer (the retrieve would overwrite it)
# retrieve-04: empty DX project to retrieve into
for d in deploy-03 deploy-04 retrieve-03 retrieve-04; do
  printf '%s\n' "$SFDX" > "$B/$d/sfdx-project.json"
done

meta() {
  printf '<?xml version="1.0" encoding="UTF-8"?>\n<ComputeApp xmlns="http://soap.sforce.com/2006/04/metadata">\n    <masterLabel>%s</masterLabel>\n</ComputeApp>\n' "$1"
}
meta OrderService > "$B/deploy-03/OrderService.computeApp-meta.xml"
meta ClaimsProcessor > "$B/deploy-04/ClaimsProcessor.computeApp-meta.xml"
printf 'web: heroku-applink-service-mesh --port $PORT -- uvicorn app.main:app --host 0.0.0.0 --port 3000\n' > "$B/deploy-04/Procfile"
printf 'openapi: 3.0.0\ninfo:\n  version: 1.0.0\n  title: ClaimsProcessor API\nservers:\n  - url: /\npaths: {}\n' > "$B/deploy-04/api-spec.yaml"

R3="$B/retrieve-03/force-app/main/default/computeApps/CreditRatingScorer"
mkdir -p "$R3"
meta CreditRatingScorer > "$R3/CreditRatingScorer.computeApp-meta.xml"
printf 'web: node server.js\n' > "$R3/Procfile"
printf 'openapi: 3.0.0\ninfo:\n  version: 1.0.0\n  title: CreditRatingScorer API\npaths: {}\n' > "$R3/api-spec.yaml"

ls -l "$B/mock/bin/sf" "$B/mock-ok/bin/sf"
ls -A "$B/deploy-03" "$B/deploy-04"
