#!/usr/bin/env bash
# partner-offers-pref.sh - read or apply enableTransactableMarketplaceReceivePartnerOffers.
# Usage:  partner-offers-pref.sh read  <org-alias>
#         partner-offers-pref.sh apply <org-alias> <true|false>
# Run it from the directory the user is working in: an sfdx-project.json there selects project mode.
# Prints one JSON object on stdout; errors go to stderr with a non-zero exit. Details: SKILL.md.

set -euo pipefail

MEMBER="TransactableMarketplacePrivateOffer"
FIELD="enableTransactableMarketplaceReceivePartnerOffers"
API_VERSION="67.0"
SETTINGS_REL="main/default/settings/${MEMBER}.settings-meta.xml"

fail() { echo "$1" >&2; exit 1; }

[ $# -ge 2 ] || fail "usage: partner-offers-pref.sh read <org-alias> | apply <org-alias> <true|false>"
ACTION="$1"
ORG="$2"
case "$ACTION" in
  read) ;;
  apply)
    [ $# -eq 3 ] || fail "apply needs a value: true or false"
    case "$3" in true|false) VALUE="$3" ;; *) fail "value must be true or false" ;; esac ;;
  *) fail "unknown action '$ACTION' (expected read or apply)" ;;
esac
# An alias or username only; anything else could be read as a CLI flag.
printf '%s' "$ORG" | grep -qE '^[A-Za-z0-9][A-Za-z0-9_.@-]*$' || fail "invalid org alias or username"

command -v sf >/dev/null 2>&1 || fail "the sf CLI is not installed or not on PATH"
command -v jq >/dev/null 2>&1 || fail "jq is not installed or not on PATH"

PROJECT_ROOT="$(pwd -P)"
# Every throwaway project lives under one root so a single trap removes them all.
TMP_ROOT="$(mktemp -d)"
trap 'rm -rf "$TMP_ROOT"' EXIT

# Create a throwaway SFDX project and echo its path.
new_temp_project() {
  local dir
  dir="$(mktemp -d "$TMP_ROOT/project.XXXXXX")"
  printf '{"packageDirectories":[{"path":"force-app","default":true}],"sourceApiVersion":"%s"}\n' "$API_VERSION" > "$dir/sfdx-project.json"
  mkdir -p "$dir/force-app/main/default"
  echo "$dir"
}

# Retrieve the settings into a throwaway project (never into the user's project, so
# nothing of theirs is overwritten) and echo true, false or unset.
read_current_value() {
  local dir out file val
  dir="$(new_temp_project)"
  if ! out="$(cd "$dir" && sf project retrieve start --metadata "Settings:${MEMBER}" --target-org "$ORG" --json 2>&1)"; then
    echo "$out" | jq -r '.message // empty' 2>/dev/null >&2 || true
    fail "retrieve of Settings:${MEMBER} failed for org '${ORG}'. The org may be below API ${API_VERSION}, or the alias may not be authenticated."
  fi
  file="$dir/force-app/$SETTINGS_REL"
  if [ ! -f "$file" ]; then echo unset; return; fi
  val="$(grep -oE "<${FIELD}>(true|false)</${FIELD}>" "$file" | head -1 | sed -E "s|</?${FIELD}>||g" || true)"
  echo "${val:-unset}"
}

# Project mode: sfdx-project.json in the current directory. Echo the package directory
# only if it resolves inside the project root.
resolve_project_package_dir() {
  local pkg target
  pkg="$(jq -r '.packageDirectories[0].path // empty' sfdx-project.json 2>/dev/null)" \
    || fail "sfdx-project.json could not be read"
  [ -n "$pkg" ] || fail "sfdx-project.json has no packageDirectories path; ask the user for the package directory"
  case "$pkg" in /*|*..*) fail "packageDirectories path '$pkg' is absolute or contains '..': resolves outside project root" ;; esac
  target="$(cd -P -- "$pkg" 2>/dev/null && pwd -P)" || fail "packageDirectories path '$pkg' does not exist or cannot be resolved"
  case "$target" in "$PROJECT_ROOT"/*) ;; *) fail "packageDirectories path '$pkg' resolves outside project root" ;; esac
  echo "$pkg"
}

if [ -f sfdx-project.json ]; then MODE="project"; else MODE="direct"; fi

if [ "$ACTION" = "read" ]; then
  CURRENT="$(read_current_value)"
  if [ "$MODE" = "project" ]; then
    PKG="$(resolve_project_package_dir)"   # validate now so a bad path is reported before any write
    jq -n --arg mode "$MODE" --arg current "$CURRENT" --arg file "$PKG/$SETTINGS_REL" \
      '{mode:$mode, current:$current, file:$file}'
  else
    jq -n --arg mode "$MODE" --arg current "$CURRENT" '{mode:$mode, current:$current, file:null}'
  fi
  exit 0
fi

# apply
if [ "$MODE" = "project" ]; then
  PKG="$(resolve_project_package_dir)"
  WORK="$PROJECT_ROOT"
  FILE_REL="$PKG/$SETTINGS_REL"
else
  WORK="$(new_temp_project)"
  FILE_REL="force-app/$SETTINGS_REL"
fi

# Project mode: the whole destination, not just the package directory, must stay inside the
# project root. A symlink at any component below the package directory (or at the file itself)
# could redirect the write elsewhere, so none are accepted, and the file is replaced with mv
# (which swaps the directory entry) rather than written through whatever it points at.
if [ "$MODE" = "project" ]; then
  walk="$PROJECT_ROOT/$PKG"
  for part in main default settings "${MEMBER}.settings-meta.xml"; do
    walk="$walk/$part"
    [ ! -L "$walk" ] || fail "'$walk' is a symlink; refusing to write outside project root through it"
  done
fi

DEST_DIR="$WORK/$(dirname "$FILE_REL")"
mkdir -p "$DEST_DIR"
if [ "$MODE" = "project" ]; then
  RESOLVED_DIR="$(cd -P -- "$DEST_DIR" 2>/dev/null && pwd -P)" || fail "settings directory cannot be resolved"
  case "$RESOLVED_DIR" in "$PROJECT_ROOT"/*) ;; *) fail "settings directory resolves outside project root" ;; esac
fi

STAGED="$(mktemp "$DEST_DIR/.pref.XXXXXX")"
cat > "$STAGED" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<TransactableMarketplacePrivateOfferSettings xmlns="http://soap.sforce.com/2006/04/metadata">
    <${FIELD}>${VALUE}</${FIELD}>
</TransactableMarketplacePrivateOfferSettings>
EOF
chmod 644 "$STAGED"
mv -f "$STAGED" "$WORK/$FILE_REL"

if ! DEPLOY_OUT="$(cd "$WORK" && sf project deploy start --source-dir "$FILE_REL" --target-org "$ORG" --json 2>&1)"; then
  echo "$DEPLOY_OUT" | jq -r '.message // empty' 2>/dev/null >&2 || true
  fail "deploy of ${MEMBER}.settings-meta.xml failed for org '${ORG}'"
fi
STATUS="$(echo "$DEPLOY_OUT" | jq -r '.result.status // "unknown"' 2>/dev/null || echo unknown)"
[ "$STATUS" = "Succeeded" ] || fail "deploy did not succeed (status: $STATUS)"

VERIFIED="$(read_current_value)"
if [ "$MODE" = "project" ]; then SAVED="$FILE_REL"; else SAVED=""; fi
jq -n --arg mode "$MODE" --arg requested "$VALUE" --arg verified "$VERIFIED" --arg file "$SAVED" \
  '{mode:$mode, deployed:true, requested:$requested, verified:$verified, matches:($requested == $verified), file:(if $file == "" then null else $file end)}'
