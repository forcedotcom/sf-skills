#!/bin/bash
# QA mock: behaves like sf with @salesforce/plugin-compute NOT installed

# Strip our own directory from PATH so the fallback exec finds the real sf.
_MOCK_DIR="$(cd "$(dirname "$0")" && pwd)"
_CLEAN_PATH=$(printf '%s' "$PATH" | tr ':' '\n' | grep -v "^${_MOCK_DIR}$" | tr '\n' ':' | sed 's/:$//')

if [ "$1" = "plugins" ] && [[ " $* " == *" --json "* ]]; then echo "[]"; exit 0; fi
if [ "$1" = "compute" ]; then echo " ›   Error: command compute not found" >&2; exit 2; fi
exec env PATH="$_CLEAN_PATH" sf "$@"
