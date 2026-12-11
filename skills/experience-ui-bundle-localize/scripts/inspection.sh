#!/usr/bin/env bash

inspection_error() {
  printf 'ERROR: localization inspection failed while %s\n' "$1" >&2
  exit 74
}

# grep's status 1 means the search completed without a match.
# All other nonzero statuses must propagate, even if grep emitted matches.
scan_grep() {
  local status=0
  grep "$@" || status=$?
  case "$status" in
    0|1) return 0 ;;
    *) return "$status" ;;
  esac
}
