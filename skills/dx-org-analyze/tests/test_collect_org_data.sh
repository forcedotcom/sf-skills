#!/usr/bin/env bash
# Security tests for collect_org_data.py (instanceUrl validation, redirects, pagination caps).
# Offline: no network or sf CLI needed.
#
# Usage: bash tests/test_collect_org_data.sh
# Exit 0 on all-pass, 1 on any failure.

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPTS="$SCRIPT_DIR/../scripts"

python3 - "$SCRIPTS" <<'PY'
import sys, urllib.error, urllib.request
sys.path.insert(0, sys.argv[1])
import collect_org_data as c

fails = 0
def check(name, cond):
    global fails
    print(("  PASS: " if cond else "  FAIL: ") + name)
    if not cond:
        fails += 1

print("=== instanceUrl validation ===")
for good in ["https://na1.salesforce.com", "https://foo.my.salesforce.com/",
             "https://foo.my.salesforce.com:443", "https://x.force.com", "https://x.salesforce." + "mil"]:
    try:
        c.validate_instance_url(good); ok = True
    except ValueError:
        ok = False
    check(f"accepts {good}", ok)
for bad in ["http://foo.salesforce.com", "https://evil.com", "https://salesforce.com.evil.com",
            "https://evilsalesforce.com", "https://foo.salesforce.com:8443",
            "https://u:p@foo.salesforce.com", "https://foo.salesforce.com@evil.com",
            "https://foo.salesforce.com/path", "ftp://foo.salesforce.com", "", "https://foo.salesforce.com:abc"]:
    try:
        c.validate_instance_url(bad); ok = False
    except ValueError:
        ok = True
    check(f"rejects {bad!r}", ok)

print("=== NoRedirect ===")
h = c.NoRedirect()
req = urllib.request.Request("https://a.salesforce.com/x", headers={"Authorization": "Bearer t"})
try:
    h.redirect_request(req, None, 302, "Found", {}, "https://evil.com/")
    check("redirect refused", False)
except urllib.error.HTTPError:
    check("redirect refused", True)

print("=== pagination caps ===")
calls = []
def fake(pages):
    def _req(base, tok, path):
        calls.append(path)
        return pages(path)
    return _req

orig = c.rest_request
try:
    # loop: page A -> B -> A
    c.rest_request = fake(lambda p: {"records": [1], "done": False,
        "nextRecordsUrl": "/services/data/v1/query/B" if p.endswith("A") or p.startswith("/services/data/v62.0") else "/services/data/v1/query/A"})
    calls.clear()
    r = c._query_all_pages("https://x.salesforce.com", "t", "/services/data/v1/query/A")
    check("cycle detected", "loop detected" in str(r.get("error", "")) and len(calls) <= 3)

    # endless distinct pages -> MAX_PAGES
    n = [0]
    def endless(p):
        n[0] += 1
        return {"records": [1], "done": False, "nextRecordsUrl": f"/services/data/v1/query/{n[0]}"}
    c.rest_request = fake(endless); calls.clear()
    r = c._query_all_pages("https://x.salesforce.com", "t", "/services/data/v1/query/0")
    check("MAX_PAGES cap", "capped" in str(r.get("error", "")) and len(calls) == c.MAX_PAGES)

    # MAX_RECORDS cap
    c.rest_request = fake(lambda p: {"records": [0] * 40000, "done": False, "nextRecordsUrl": "/services/data/v1/query/" + str(len(calls))})
    calls.clear()
    r = c._query_all_pages("https://x.salesforce.com", "t", "/services/data/v1/query/s")
    check("MAX_RECORDS cap", "capped" in str(r.get("error", "")) and len(r["records"]) <= c.MAX_RECORDS)

    # off-host nextRecordsUrl rejected
    c.rest_request = fake(lambda p: {"records": [1], "done": False, "nextRecordsUrl": "https://evil.com/x"})
    r = c._query_all_pages("https://x.salesforce.com", "t", "/services/data/v1/query/s")
    check("non-/services/data nextRecordsUrl rejected", "error" in r)

    # normal two-page query still works
    pages = {"/services/data/v1/query/s": {"records": [1], "done": False, "nextRecordsUrl": "/services/data/v1/query/s2"},
             "/services/data/v1/query/s2": {"records": [2], "done": True}}
    c.rest_request = fake(lambda p: pages[p])
    r = c._query_all_pages("https://x.salesforce.com", "t", "/services/data/v1/query/s")
    check("normal pagination unaffected", r["records"] == [1, 2] and r["done"] is True)
finally:
    c.rest_request = orig

print("")
print("================================================")
print(f"Results: {'FAIL' if fails else 'all passed'} ({fails} failed)")
print("================================================")
sys.exit(1 if fails else 0)
PY
