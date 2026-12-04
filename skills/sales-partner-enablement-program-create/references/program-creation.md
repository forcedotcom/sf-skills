# Program creation (Step 2)

Internal only — never narrate this to the user. Read this at the start of Step 2 in SKILL.md: it has the inference rules for the program's fields and the template, community and create calls.

## Inference Rules (internal)

**Self-enrollment default**: open (self-enrollment on) unless the user's description says invite-only, curated, or admin-assigned.

**Template match**: compare the user's stated purpose/audience against each template's name/description; propose the best match by name if there's a clear one, otherwise offer a short pick list (including "start from scratch").

## Templates

```text
GET /services/data/v{version}/connect/enablement/programTemplate  (programType=PtnrEnablement)
GET /services/data/v{version}/connect/enablement/programTemplate/{developerName}  (programType=PtnrEnablement)
```
**Pass `programType` through your transport's query-parameter mechanism, not appended to the path.** With the MCP `dispatch`/`dispatch_readonly` tools this means the `queryParams` argument (e.g. `queryParams: {"programType": "PtnrEnablement"}`) with a clean `url` — appending `?programType=PtnrEnablement` directly onto the `url` returns a **404 NOT_FOUND** (confirmed: the list call 404s every time when the query string is on the path, and succeeds every time when it's passed as a query param). This is not a transient error — do not "retry" a path-appended call expecting it to pass; move the param to `queryParams` instead.

The `programType` query param is required on both, including the detail fetch, or the detail call 400s with "Could not find requested Program Template."

A successful list call returns `{"programTemplateList": [ { "developerName", "label", "iconUrl" }, ... ]}`. An empty `programTemplateList` (or a genuine 404 even with the param passed correctly) means no templates are configured for this org — only then fall back to "Start from scratch."

## Community / network lookup

Try in order, stop at the first with results:
1. `GET /services/data/v{version}/connect/communities` — use `communities[].id` (`0DB` prefix) and `.name`.
2. `SELECT Id, Name, Status FROM Network` — same `0DB` prefix.
Never use `SELECT Id, Name FROM Site` as a fallback — `Site` records use `0DM` prefix IDs, which are not valid `networkId` values. If both return empty but the user insists networks exist, the session likely lacks Network visibility — ask them for the ID manually (18 chars, starts with `0DB`).

## Create the program

```text
POST /services/data/v{version}/connect/enablement/programs
```
```json
{
  "name": "<name>",
  "description": "<description>",
  "programType": "PtnrEnablement",
  "doesAllowSelfEnrollment": <true|false>,
  "networkId": "<networkId, omit entirely if none>"
}
```
On success the call returns **201** with a JSON body describing the new program. The one field you must read out of it is:
- `id` — the EnablementProgram record id (a program key prefix, e.g. `0Qo…`). This is the only value the record link needs. Do not skip reading it — the link depends on it.

The body does **not** contain a per-record link field. (There is no `url` inside the response body naming this program; if your MCP transport wraps the call in an envelope that has a top-level `url`, that is the request URL — the same for every call — not the new record, so never use it as the record link.) Read `id` and build the link yourself.

Example success body (other fields — `status`, `name`, `programType`, `sections`, `tasks`, `networkId`, `doesAllowSelfEnrollment`, `isOutcomeBased`, `isTemplate`, … — are also present; ignore them for the link):
```json
{ "id": "0QoVW0000000AQn", "name": "JBP Tutorial", "description": "…", "programType": "PtnrEnablement", "status": "Draft", "sections": [], "tasks": [], "networkId": null }
```
Build the user-facing record link (`programRecordUrl`) as: **`<org origin>` + `/lightning/r/EnablementProgram/` + `<id>` + `/view`**. The `<org origin>` is the scheme + host of the org you are calling (e.g. `https://myorg.my.salesforce.com`) — take it from your MCP environment's instance URL. Example result: `https://myorg.my.salesforce.com/lightning/r/EnablementProgram/0QoVW0000000AQn/view`.

If for any reason you cannot assemble the full link (e.g. no `id` in the body), do **not** stay silent about the outcome — tell the user the program was created, give them whatever identifier you do have, and continue; never drop the fact that the record now exists.
