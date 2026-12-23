#!/usr/bin/env bash
set -euo pipefail

SKILL_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
MANIFEST="$SKILL_DIR/scripts/check-manifest-registered.sh"
REACT="$SKILL_DIR/references/react/check-i18n-wired.sh"
ANGULAR="$SKILL_DIR/references/angular/check-i18n-wired.sh"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
SRC="$TMP/bundle src"
BIN="$TMP/bin"
mkdir -p "$SRC" "$BIN"
export REAL_GREP REAL_FIND REAL_SORT
REAL_GREP=$(command -v grep)
REAL_FIND=$(command -v find)
REAL_SORT=$(command -v sort)

cat >"$BIN/grep" <<'STUB'
#!/usr/bin/env bash
match="${2:-}"
case "${FAIL_AT:-}" in
  grep) exit 2 ;;
  react-import)
    if [[ "$1" == "-nE" ]]; then
      # A per-file scan can fail after the recursive scan succeeded.
      "$REAL_GREP" "$@"
      exit 2
    fi ;;
  angular-call)
    if [[ "$match" == *instant* ]]; then
      # Matches from the earlier pipe scan must not let the Angular scan pass.
      "$REAL_GREP" "$@"
      exit 2
    fi ;;
  angular-loader)
    if [[ "$match" == *TranslateLoader* ]]; then
      "$REAL_GREP" "$@"
      exit 2
    fi ;;
esac
exec "$REAL_GREP" "$@"
STUB
cat >"$BIN/find" <<'STUB'
#!/usr/bin/env bash
"$REAL_FIND" "$@"
if [ "${FAIL_AT:-}" = find ]; then exit 3; fi
STUB
cat >"$BIN/sort" <<'STUB'
#!/usr/bin/env bash
"$REAL_SORT" "$@"
if [ "${FAIL_AT:-}" = sort ]; then exit 3; fi
STUB
chmod +x "$BIN/grep" "$BIN/find" "$BIN/sort"

run_check() {
  local expected=$1 fault=$2 script=$3 actual=0
  shift 3
  PATH="$BIN:$PATH" FAIL_AT="$fault" bash "$script" "$@" >"$TMP/out" 2>"$TMP/err" || actual=$?
  if [ "$actual" -ne "$expected" ] ||
     { [ "$expected" -eq 74 ] && { [ -s "$TMP/out" ] || ! grep -q 'inspection failed' "$TMP/err"; }; }; then
    printf 'FAIL %s (%s): expected %s, got %s\n' "$script" "$fault" "$expected" "$actual" >&2
    cat "$TMP/out" "$TMP/err" >&2
    exit 1
  fi
}

printf 'export const regularComponent = true;\n' >"$SRC/entry.tsx"
printf 'export const regularComponent = true;\n' >"$SRC/app.ts"
run_check 0 none "$MANIFEST" "$SRC"
run_check 0 none "$MANIFEST" --framework angular "$SRC"
run_check 1 none "$REACT" "$SRC"
run_check 1 none "$ANGULAR" "$SRC"
for script in "$MANIFEST" "$REACT" "$ANGULAR"; do
  run_check 64 none "$script" "$TMP/missing"
  run_check 74 grep "$script" "$SRC"
done

printf 't("Welcome");\n' >"$SRC/entry.tsx"
printf "%s\n" "{{ 'Welcome' | translate }}" >"$SRC/template.html"
run_check 1 none "$MANIFEST" "$SRC"
run_check 1 none "$MANIFEST" --framework angular "$SRC"
mkdir "$SRC/i18n"
printf '%s\n' '/* "c:Welcome" */' 'export const labelManifest = [];' >"$SRC/i18n/label-manifest.ts"
run_check 1 none "$MANIFEST" "$SRC"
run_check 1 none "$MANIFEST" --framework angular "$SRC"
printf '%s\n' 'export const labelManifest = ["c:Welcome"];' >"$SRC/i18n/label-manifest.ts"
run_check 0 none "$MANIFEST" "$SRC"
run_check 0 none "$MANIFEST" --framework angular "$SRC"
run_check 74 find "$MANIFEST" "$SRC"
run_check 74 sort "$MANIFEST" "$SRC"
run_check 74 angular-call "$MANIFEST" --framework angular "$SRC"

printf '%s\n' 'export function initI18n() {}' >"$SRC/i18n/index.ts"
run_check 2 none "$REACT" "$SRC"
printf '%s\n' 'initI18n();' >>"$SRC/entry.tsx"
run_check 3 none "$REACT" "$SRC"
cat >>"$SRC/i18n/index.ts" <<'FIXTURE'
import { labelManifest } from './label-manifest';
const options = { backendOptions: [{ labelManifest }] };
FIXTURE
run_check 0 none "$REACT" "$SRC"
run_check 74 react-import "$REACT" "$SRC"

printf '%s\n' 'class Loader implements TranslateLoader {}' >"$SRC/i18n/loader.ts"
run_check 2 none "$ANGULAR" "$SRC"
printf '%s\n' 'provideTranslateService();' 'translate.use("en");' >"$SRC/app.ts"
run_check 3 none "$ANGULAR" "$SRC"
cat >>"$SRC/i18n/loader.ts" <<'FIXTURE'
import { labelManifest } from './label-manifest';
const labels = [...labelManifest];
FIXTURE
run_check 0 none "$ANGULAR" "$SRC"
run_check 74 angular-loader "$ANGULAR" "$SRC"

mkdir "$SRC/second"
printf '%s\n' 'export const labelManifest = [];' >"$SRC/second/label-manifest.ts"
run_check 74 none "$MANIFEST" "$SRC"

printf 'Localization inspection tests passed.\n'
