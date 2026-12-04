#!/usr/bin/env bash
# Derive the Experience Cloud site name for the self-registration step.
#
# The site is the base name of the SINGLE *.network-meta.xml file in the
# project. Prints that name (without the .network-meta.xml suffix) and exits 0.
# Exits non-zero with a message on stderr when zero or more than one such file
# exists — the reference implementation refuses to guess an ambiguous site.
#
# With --prefix, prints the site's URL path prefix instead: the value of the
# <urlPathPrefix> element in that same network file (this is what
# AuthConfig.Url is built from; for generated sites it is "{name}vforcesite").
# Falls back to the base name when the element is absent or empty. Refuses
# (exit 1) if the prefix contains anything outside [A-Za-z0-9_-].
#
# Usage: scripts/derive-site-name.sh [--prefix] [search-dir]
#   search-dir defaults to the current directory; the file is located
#   recursively, so both <packageDir>/main/default/networks/ and a project-root
#   networks/ layout resolve correctly.
set -euo pipefail

mode="name"
if [[ "${1:-}" == "--prefix" ]]; then
  mode="prefix"
  shift
fi
search_dir="${1:-.}"

if [[ ! -d "$search_dir" ]]; then
  echo "derive-site-name: '$search_dir' is not a directory" >&2
  exit 1
fi

# Collect matches into an array (null-delimited to tolerate odd paths).
matches=()
while IFS= read -r -d '' f; do
  matches+=("$f")
done < <(find "$search_dir" -type f -name '*.network-meta.xml' -print0)

count="${#matches[@]}"
if (( count == 0 )); then
  echo "derive-site-name: no *.network-meta.xml file found under '$search_dir'" >&2
  exit 1
fi
if (( count > 1 )); then
  echo "derive-site-name: ambiguous site — found $count *.network-meta.xml files:" >&2
  printf '  %s\n' "${matches[@]}" >&2
  exit 1
fi

base="$(basename "${matches[0]}")"
base="${base%.network-meta.xml}"

if [[ "$mode" == "name" ]]; then
  echo "$base"
  exit 0
fi

# --prefix: read <urlPathPrefix> (first occurrence), trim whitespace.
prefix="$(sed -n 's:.*<urlPathPrefix>\(.*\)</urlPathPrefix>.*:\1:p' "${matches[0]}" | head -n 1 | tr -d '[:space:]')"
if [[ -z "$prefix" ]]; then
  prefix="$base"
fi
if [[ ! "$prefix" =~ ^[A-Za-z0-9_-]+$ ]]; then
  echo "derive-site-name: refusing urlPathPrefix with unexpected characters in '${matches[0]}'" >&2
  exit 1
fi
echo "$prefix"
