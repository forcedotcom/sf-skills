#!/usr/bin/env bash
# Builds the deploy preview text (source org, target org, change table) so the layout is identical every time.
# Read-only. Prints the preview to stdout; the agent writes it, unchanged, as chat text before the Deploy / Cancel question. Use --title for the question label.
#
# Usage: build-preview.sh <source-org-alias> <target> <components.json | --validation-id <0Af...>> [options]
#   <target>         the DevopsEnvironment `id` from deploy-targets.sh (preferred), or an exact environment name.
#                    The row is picked by id or exact name from the environment list. Aliases, URLs and org ids are
#                    NOT matched here, so the preview always describes the row whose credential the deploy sends.
#   components.json  JSON array of {name, type, operation}; operation is DEPLOY|DELETE (merged manifest) or
#                    add|modify|delete (chat). Written to a file that lives for the whole deploy (see deploy.md).
#   --validation-id  quick deploy: print a "Validation id" line instead of the change table (no components file)
#   --tests <level>  print a "Tests: <level>" line; without it the line reads "Tests: Default"
#   --note <text>    print one "Note: <text>" line under the title (for example an earlier deploy failure)
#   --title          print only the one-line question ("Deploy N changes to <name> (<Type>)?") for the Deploy / Cancel label
#   --no-enrich      do not read the source org type (tests, or offline)
#   --rows-file f, --user-auth-file f   passed to resolve-environment.sh (tests)
# Output is markdown for the chat message: bold section titles, bullets, and a two-column table (File Name, Metadata Type;
# a delete row gets " (delete)" after its name). Rows are ordered by Metadata Type, then File Name. When any row is a
# delete, a "Removes: N" line is added.
#
# Exit: 0 ok, 1 usage or call error, 2 target not found / not unique / is the source org / not configured for this
# user, 3 no components.
set -uo pipefail
command -v jq >/dev/null || { echo "jq required" >&2; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)
SRC="${1:-}"; TGT="${2:-}"; THIRD="${3:-}"
[ -n "$SRC" ] && [ -n "$TGT" ] && [ -n "$THIRD" ] || { echo "usage: build-preview.sh <source-alias> <target-id-or-name> <components.json | --validation-id 0Af...> [options]" >&2; exit 1; }
shift 2
COMP=""; VID=""
if [ "$THIRD" = "--validation-id" ]; then
  [ $# -ge 2 ] || { echo "--validation-id needs a value" >&2; exit 1; }
  VID="$2"; shift 2
  printf '%s' "$VID" | grep -Eq '^0Af[A-Za-z0-9]{12,15}$' || { echo "validation id must start with 0Af" >&2; exit 1; }
else
  COMP="$THIRD"; shift
  [ -f "$COMP" ] || { echo "components file not found: $COMP" >&2; exit 1; }
fi
TITLE=0; ENRICH=1; TESTS=""; NOTE=""; pass=()
while [ $# -gt 0 ]; do
  case "$1" in
    --no-enrich) ENRICH=0; shift ;;
    --title) TITLE=1; shift ;;
    --tests) [ $# -ge 2 ] || { echo "--tests needs a value" >&2; exit 1; }; TESTS="$2"; shift 2 ;;
    --note) [ $# -ge 2 ] || { echo "--note needs a value" >&2; exit 1; }; NOTE="$2"; shift 2 ;;
    --rows-file|--user-auth-file) [ $# -ge 2 ] || { echo "$1 needs a value" >&2; exit 1; }; pass+=("$1" "$2"); shift 2 ;;
    *) echo "unknown option $1" >&2; exit 1 ;;
  esac
done

if [ -n "$COMP" ]; then
  jq -e 'type == "array"' "$COMP" >/dev/null 2>&1 || { echo "components.json must be a JSON array" >&2; exit 1; }
  [ "$(jq 'length' "$COMP")" -gt 0 ] || { echo "no components" >&2; exit 3; }
  jq -e 'all(.[]; (.name // "") != "" and (.type // "") != "")' "$COMP" >/dev/null 2>&1 || { echo "every component needs a name and a type" >&2; exit 1; }
else
  COMP=$(mktemp); trap 'rm -f "$COMP"' EXIT; echo '[]' > "$COMP"
fi

# bash 3.2 (macOS) treats an empty array as unset under `set -u`, so expand it only when it has items.
res=$(bash "$here/resolve-environment.sh" "$SRC" ${pass[@]+"${pass[@]}"}) || exit 1
# Pick the row by exact id, else by exact (case-insensitive) name. Never by alias, URL or org id.
pick=$(printf '%s' "$res" | jq -c --arg t "$TGT" '
  ([.environments[] | select(.id == $t)]) as $byid
  | (if ($byid | length) > 0 then $byid else [.environments[] | select((.name | ascii_downcase) == ($t | ascii_downcase))] end) as $m
  | {count: ($m | length), row: ($m[0] // null)}')
[ "$(printf '%s' "$pick" | jq -r .count)" = 1 ] || { echo "target not found, or the name is not unique (pass the environment id)" >&2; exit 2; }
printf '%s' "$pick" | jq -e '.row.isSource | not' >/dev/null || { echo "target is the source org" >&2; exit 2; }
printf '%s' "$pick" | jq -e '.row.state == "selectable" and .row.userAuth == "configured"' >/dev/null \
  || { echo "target is not configured for this user (not selectable, or not signed in by this user)" >&2; exit 2; }
tgt=$(printf '%s' "$pick" | jq -c .row)

sfj() { env FORCE_COLOR=0 SF_CLI_DISABLE_AUTOUPDATE=true "$@" 2>/dev/null; }
if command -v timeout >/dev/null; then tmo="timeout 30"; elif command -v perl >/dev/null; then tmo="perl -e alarm(30);exec(@ARGV) --"; else tmo=""; fi

# Source org type: IsSandbox on Organization (scratch orgs count as Sandbox). Unreadable -> "—", never guessed.
src_type="—"
if [ "$ENRICH" = 1 ]; then
  q=$(sfj $tmo sf data query --target-org "$SRC" --json --query "SELECT IsSandbox FROM Organization LIMIT 1" </dev/null)
  case "$(printf '%s' "$q" | jq -r '(.result.records[0].IsSandbox) as $v | if $v == null then empty else $v end' 2>/dev/null)" in
    true) src_type="Sandbox" ;; false) src_type="Production" ;; esac
fi

jq -nr --argjson t "$tgt" --argjson s "$(printf '%s' "$res" | jq -c .source)" --slurpfile comp "$COMP" \
  --arg st "$src_type" --arg tests "$TESTS" --arg note "$NOTE" --arg vid "$VID" --argjson title "$TITLE" '
  def host: (. // "") | sub("^https?://"; "") | sub("[/?].*$"; "");
  def cut: gsub("[\\r\\n|]+"; " ") | if length > 120 then .[0:117] + "..." else . end;
  def tlabel: (. // "" | ascii_upcase) as $x | if $x == "PRODUCTION" then "Production" elif $x == "SANDBOX" then "Sandbox" elif $x == "ORGFARM" then "Sandbox"
              elif $x == "" then "—" else ($x | ascii_downcase | .[0:1] | ascii_upcase) + ($x | ascii_downcase | .[1:]) end;
  # The merged manifest says DEPLOY for both new and changed components, so it is shown as "add or modify".
  def op: ((.operation // "") | ascii_downcase) as $o | if $o == "" or $o == "deploy" then "add or modify" else $o end;
  [ $comp[0][] | { file: (.name | cut), type: .type, op: op } ] as $rows
  | ($rows | sort_by([.type, .file])) as $sorted
  | ($rows | length) as $n
  | ([ $rows[] | select(.op == "delete") ] | length) as $dels
  | ($t.orgType | tlabel) as $tt
  | ( if $title == 1 then
        ( if $vid != "" then "Quick deploy to \($t.name) (\($tt))?"
          else "Deploy \($n) \(if $n == 1 then "change" else "changes" end) to \($t.name) (\($tt))?" end )
      else
        ( (if $note != "" then "Note: \($note | gsub("[\\r\\n]+"; " ") | if length > 200 then .[0:197] + "..." else . end)", "" else empty end),
          "**Source Org (This Org)**",
          "- Host: \($s.instanceUrl | host)",
          (if $st != "—" then "- Type: \($st)" else empty end),
          "- Org Id: \(($s.orgId // "")[0:15] | if . == "" then "—" else . end)",
          "",
          "**Target Org**",
          "- Host: \($t.orgUrl | host)",
          "- Type: \($tt)",
          "- Org Id: \(($t.orgId // "")[0:15] | if . == "" then "—" else . end)",
          (if $vid == "" or $tests != "" then "", "Tests: \(if $tests == "" then "Default" else $tests end)" else empty end),
          (if $vid != "" then "", "Validation Id: \($vid)"
           else (if $dels > 0 then "", "Removes: \($dels) \(if $dels == 1 then "component" else "components" end) will be deleted from the target" else empty end),
                "", "**Changes**", "",
                "| File Name | Metadata Type |", "|---|---|",
                ($sorted[] | "| \(.file)\(if .op == "delete" then " (delete)" else "" end) | \(.type) |") end) )
      end )'
