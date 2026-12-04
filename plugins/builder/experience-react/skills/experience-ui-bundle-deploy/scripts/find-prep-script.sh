#!/usr/bin/env bash
# Detect the optional data-import prep script for Step 7.
#
# Locates `prepare-import-unique-fields.js` recursively (build/dependency dirs
# node_modules, dist and .git are pruned so a vendored copy never produces a
# false positive) and requires EXACTLY ONE match.
#
# Exit codes:
#   0  exactly one match: prints its path to stdout
#   1  no match — the signal that there is no prep step to run (silent; also
#      used for a bad search-dir, with a message on stderr)
#   2  more than one match — ambiguous; all candidates are listed on stderr and
#      nothing is printed to stdout. Resolve by removing/narrowing to one copy
#      or passing a narrower search-dir.
#
# Usage: scripts/find-prep-script.sh [search-dir]
#   search-dir defaults to the current directory.
set -euo pipefail

search_dir="${1:-.}"

if [[ ! -d "$search_dir" ]]; then
  echo "find-prep-script: '$search_dir' is not a directory" >&2
  exit 1
fi

matches=()
while IFS= read -r -d '' f; do
  matches+=("$f")
done < <(find "$search_dir" \
  \( -type d \( -name node_modules -o -name dist -o -name .git \) -prune \) -o \
  \( -type f -name 'prepare-import-unique-fields.js' -print0 \))

if [[ ${#matches[@]} -eq 0 ]]; then
  exit 1
fi

if [[ ${#matches[@]} -gt 1 ]]; then
  echo "find-prep-script: expected exactly one prepare-import-unique-fields.js but found ${#matches[@]}:" >&2
  printf '  %s\n' "${matches[@]}" >&2
  exit 2
fi

echo "${matches[0]}"
