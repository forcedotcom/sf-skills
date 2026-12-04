# usage: API_VERSION=<ver> python3 -I <skill-dir>/assets/scripts/sdmq.py [--dataspace DS] [--model-json "$WORK/sdm_model.json"] [--no-context] \
#          <org> <MODEL> '<spec-json>' ['<outer SQL suffix>']
# spec = {"fields":[...], "filters":[...]}  — compact field forms:
#   "Table.Field"      -> table_field, grouped
#   "Name_clc"         -> semantic_field, grouped   (calculated dimension)
#   "=Name_clc"        -> semantic_field, aggregated (calculated measure)
import argparse, json, os, re, subprocess, sys, tempfile, time, urllib.parse
ap = argparse.ArgumentParser()
ap.add_argument("--dataspace", default="default"); ap.add_argument("--model-json")
ap.add_argument("--no-context", action="store_true", help="keep every filter in flatten_filter")
ap.add_argument("org"); ap.add_argument("model"); ap.add_argument("spec"); ap.add_argument("suffix", nargs="?", default="")
a = ap.parse_args()
org, model, spec, suffix = a.org, a.model, json.loads(a.spec), a.suffix
ver = os.environ.get("API_VERSION") or sys.exit("ERROR: set API_VERSION (SKILL.md Phase 0)")
if a.model_json:  # drop _clc fields this model version does not define
    m = json.load(open(a.model_json))
    # A list-endpoint or filtered cache would otherwise mark every _clc field "not available".
    if not all(m.get(k) for k in ("semanticCalculatedDimensions", "semanticCalculatedMeasurements")):
        sys.exit(f"ERROR: {a.model_json} is not the full model metadata; re-cache it per section 2")
    have = {x["apiName"] for k in ("semanticCalculatedDimensions", "semanticCalculatedMeasurements") for x in m.get(k, [])}
    keep = [x for x in spec["fields"] if "." in x or x.lstrip("=") in have]
    dropped = [x for x in spec["fields"] if x not in keep]
    for x in dropped: print("SKIPPED: " + x.lstrip("="), file=sys.stderr)
    # The outer suffix can only name selected columns, so a dropped field it depends on makes the whole
    # recipe unavailable. Skip it (exit 3) rather than send SQL the server will reject or mis-sort.
    why = ([f'suffix references "{x.lstrip("=")}"' for x in dropped if f'"{x.lstrip("=")}"' in suffix]
           or (["suffix uses positional ORDER/GROUP BY"] if dropped and re.search(r"\b(ORDER|GROUP)\s+BY\s+\d", suffix, re.I) else [])
           or (["every requested measure"] if any(x.startswith("=") for x in spec["fields"]) and not any(x.startswith("=") for x in keep) else []))
    if why or not keep: sys.exit(print("SKIPPED_RECIPE: not available in this model (" + (why or ["no requested field"])[0] + ")", file=sys.stderr) or 3)
    spec["fields"] = keep
def f(s):
    if s.startswith("="): return {"expression": {"semantic_field": {"name": s[1:]}}}
    if "." in s:
        t, n = s.split(".", 1)
        return {"expression": {"table_field": {"name": n, "table_name": t}}, "row_grouping": True}
    return {"expression": {"semantic_field": {"name": s}}, "row_grouping": True}
ssq = {"fields": [f(x) for x in spec["fields"]]}
# A context filter also narrows the FIXED/LOD calcs, which the server then runs on far fewer rows,
# so heavy queries finish faster. It is only safe on a field the LOD keys already
# contain: the session start date filters whole sessions, so every per-session calc keeps all of a
# kept session's rows. AGENT, TURN, step type and interaction dates filter rows *inside* a session
# and drop the SESSION_END/other rows the calcs need (escalation goes to 0, durations shift), so
# they always stay in flatten_filter.
CONTEXT_SAFE = {("AI_Agent_Session.Start_Timestamp", op) for op in ("Between", "GreaterThan", "LessThan")}
filters, ctx = list(spec.get("filters") or []), []
if not a.no_context:
    ctx = [x for x in filters if (x.get("fieldName"), x.get("operator")) in CONTEXT_SAFE]
    filters = [x for x in filters if x not in ctx]
if filters:
    ssq["flatten_filter"] = {"filters": filters,
        "filterLogic": " AND ".join(str(i + 1) for i in range(len(filters)))}
if ctx:
    for x in ctx: print("CONTEXT: " + x["fieldName"] + " " + x["operator"], file=sys.stderr)
    ssq["contextFilter"] = {"simpleDimensionFilter": {"unifiedFilter": {
        "filterLogic": " AND ".join(str(i + 1) for i in range(len(ctx))),
        "filters": [{"fields": [{"model": x["fieldName"]}], "operator": x["operator"],
                     "values": x["values"] if "values" in x else str(x["value"]).split("|")} for x in ctx]}}}
sq = json.dumps({"semantic_model_api_name": model, "structured_semantic_query": ssq}, separators=(",", ":"))
sql = "SELECT * FROM semantic_query('" + sq.replace("'", "''") + "') " + suffix
fd, p = tempfile.mkstemp(); os.chmod(p, 0o600)
with os.fdopen(fd, "w") as fh: json.dump({"sql": sql, "querySettings": {}}, fh)
base = f"/services/data/v{ver}/ssot/query-sql"
ds = "dataspace=" + urllib.parse.quote(a.dataspace, safe="")
def sf(path, *extra):
    res = subprocess.run(["sf", "api", "request", "rest", path, *extra, "-o", org], capture_output=True, text=True)
    if res.returncode != 0: sys.exit("ERROR (sf exit %d): %s" % (res.returncode, (res.stderr or res.stdout)[:600]))
    try: r = json.loads(res.stdout)
    except json.JSONDecodeError: sys.exit("ERROR: non-JSON response: " + (res.stdout or res.stderr)[:600])
    if isinstance(r, list): sys.exit("ERROR: " + r[0].get("message", "")[:600])
    return r
try:
    r = sf(f"{base}?{ds}", "-X", "POST", "-H", "Content-Type: application/json", "-b", "@" + p)
finally:
    os.remove(p)
# Terminal success is Finished or ResultsProduced (QuerySqlStatusEnum). Never print rows for any other status.
# A slow query answers the POST with Running or Unspecified (progress 0) plus a partial first chunk and a
# partial rowCount; only the status endpoint reports the final count, so poll it before trusting either.
st = r.get("status") or {}
qid, wait, polled = st.get("queryId"), 1, False
while st.get("completionStatus") in ("Running", "Unspecified") and qid and wait <= 32:  # ~60 s total
    polled = True
    time.sleep(wait); wait *= 2
    st = sf(f"{base}/{urllib.parse.quote(qid, safe='')}?{ds}")
    st = st.get("status", st)
if st.get("completionStatus") not in ("Finished", "ResultsProduced"):
    sys.exit(f"ERROR: query did not complete (completionStatus={st.get('completionStatus')}, queryId={qid}); "
             "no rows printed. Narrow DATE or add LIMIT, then retry.")
q = urllib.parse.quote(qid or "", safe="")
total = st.get("rowCount")
if total is None and qid:  # the status endpoint reports rowCount once the query is terminal
    total = sf(f"{base}/{q}?{ds}").get("rowCount")
if total is None:  # /rows past the end is a BAD_REQUEST, not an empty page, so paging can't find the end
    sys.exit(f"ERROR: server reported no rowCount (queryId={qid}); cannot confirm the result is complete, not printed")
meta, rows = r.get("metadata"), list(r.get("data") or [])  # no "data" key => 0 rows (or rows still to page in)
if not meta or (polled and total):  # columns missing, or the POST chunk predates the final result: re-read from 0
    if not qid: sys.exit("ERROR: response has no metadata and no queryId; no rows printed")
    first = sf(f"{base}/{q}/rows?{ds}&offset=0")
    meta, rows = first.get("metadata"), list(first.get("data") or [])
    if not meta: sys.exit(f"ERROR: no column metadata for queryId={qid}; no rows printed")
cols = [c["name"] for c in meta]
while qid and len(rows) < total:  # page in the rest of the result set
    page = sf(f"{base}/{q}/rows?{ds}&offset={len(rows)}&omitSchema=true")
    if not page.get("data"): break
    rows += page["data"]
if len(rows) < total:
    sys.exit(f"ERROR: fetched {len(rows)} of {total} rows (queryId={qid}); result incomplete, not printed")
print(json.dumps([dict(zip(cols, row)) for row in rows], indent=1))
