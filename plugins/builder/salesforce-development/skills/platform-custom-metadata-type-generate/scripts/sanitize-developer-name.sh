#!/usr/bin/env bash
# Sanitize a CMDT record label into a Metadata API-safe DeveloperName.
#
# Usage:
#   scripts/sanitize-developer-name.sh --from-file <FILE>
#   scripts/sanitize-developer-name.sh "<LABEL>" [ROW]   (literal developer-typed strings only)
#
# Prefer --from-file for any label that came from user data: it never puts the
# label on a shell command line. Output line N is the name for input line N.
#
# Args:
#   LABEL  Source label / key column value to sanitize.
#   ROW    Optional 1-based source-row index. Used only when the label collapses
#          to empty (all-symbol / non-Latin); defaults to 1.
#
# Rules (same input → same valid name):
#   1. Fold every run of non-[A-Za-z0-9] characters to a single _
#   2. Strip leading _
#   3. If the result starts with a digit, prefix X
#   4. Strip trailing _
#   5. Truncate to 40 characters, then strip a trailing _ the cut may have introduced
#   6. If empty, emit Record_<ROW> — never an empty name
#
# Prints the DeveloperName on stdout. Exits 0 on success, 1 on usage error.
# ASCII-only and lossy for accented / non-Latin labels — see references/cmdt-records.md §7.

set -euo pipefail
# Byte-wise matching: under a UTF-8 locale BSD sed can abort on non-UTF-8 input mid-batch.
export LC_ALL=C

sanitize() {
  local label="$1" row="$2" out
  out=$(printf '%s' "$label" \
    | sed -E 's/[^A-Za-z0-9]+/_/g; s/^_+//; s/^([0-9])/X\1/; s/_+$//' \
    | cut -c1-40 | sed -E 's/_+$//')
  if [ -z "$out" ]; then
    out="Record_$row"
  fi
  printf '%s\n' "$out"
}

if [ "${1-}" = "--from-file" ]; then
  FILE="${2-}"
  if [ -z "$FILE" ] || [ ! -f "$FILE" ] || [ ! -r "$FILE" ]; then
    echo "Usage: sanitize-developer-name.sh --from-file <FILE>" >&2
    exit 1
  fi
  n=0
  while IFS= read -r line || [ -n "$line" ]; do
    n=$((n + 1))
    if [ -z "$line" ]; then
      echo "Error: line $n of $FILE is empty; one non-empty label per row, no header" >&2
      exit 1
    fi
    sanitize "$line" "$n"
  done < "$FILE"
  exit 0
fi

LABEL="${1-}"
ROW="${2:-1}"

if [ -z "$LABEL" ]; then
  echo "Usage: sanitize-developer-name.sh \"<LABEL>\" [ROW] | --from-file <FILE>" >&2
  exit 1
fi

if ! [[ "$ROW" =~ ^[1-9][0-9]*$ ]]; then
  echo "Error: ROW must be a positive integer (got '$ROW')" >&2
  exit 1
fi

sanitize "$LABEL" "$ROW"
