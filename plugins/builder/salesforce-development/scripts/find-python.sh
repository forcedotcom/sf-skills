#!/bin/bash
# Shared by the hook wrappers. Resolve an interpreter that actually runs:
# python3, python, then `py -3`. `command -v` alone is not enough on Windows:
# the Microsoft Store app-execution alias for python3.exe is on PATH and prints
# "Python" (exit 49), so each candidate must pass `-c ""` before use
# (forcedotcom/sf-skills#456). Sets PYTHON_CMD; returns 1 when none works.
find_python() {
  PYTHON_CMD=()
  local candidate
  for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c "" >/dev/null 2>&1; then
      PYTHON_CMD=("$candidate")
      return 0
    fi
  done
  if command -v py >/dev/null 2>&1 && py -3 -c "" >/dev/null 2>&1; then
    PYTHON_CMD=(py -3)
    return 0
  fi
  return 1
}
