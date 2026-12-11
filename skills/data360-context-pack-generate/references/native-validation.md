# Native compilation without conflating it with runtime

Run the whole native lifecycle through the **Data 360 MCP server** — its `search` / `payload_examples` / `execute` facade — never the Salesforce CLI (no sf-api-request calls) or hand-rolled HTTP. The MCP server owns credentials and org binding; this skill only needs the server connected to the correct org (verified per [prerequisites.md](prerequisites.md)) and the explicit dataspace.

## The verified Connect lifecycle, as MCP operations

The underlying Connect lifecycle (for reference — you invoke each through the facade, not by building the path yourself) is:

- Create: a context-pack-definition **create** op carrying `name`, `label`, `dataspaceName`, a single **Profile DMO** (the profile data model object the pack is grounded to — Individual / User / Unified Individual; required, and singular on the definition body, distinct from an agent's plural `profileDmos`), `rawContentType: "Markdown"`, and `rawContent`. Set the Profile DMO by the exact field name the discovered create schema exposes (`payload_examples`); do not hardcode a key.
- Read: a context-pack-definition **list** op, or a **get** op by name/id for the target dataspace.
- Validate: a context-pack-definition **validate** op for the target dataspace, then poll the **get** op for `draftDataNeeds`.
- Activate: a separate **activate** op that moves the definition from `Draft` to `Active`; read the definition back and confirm `contextPackStatus == "Active"`.
- Edit: a context-pack-definition **update** op that replaces an existing definition's draft source; read the definition back to confirm the stored source.
- Delete: a context-pack-definition **delete** op that removes all versions of a definition; verify absence with a get.
- Clone: there is **no copy op** — it is a **get** of the source pack followed by a **create** under a new name.

These paths were verified by live test against Connect API v68.0 on November 10, 2026. An older `context-packs` path exists in some material; at v68 it returned 405 while the `context-pack-definitions` lifecycle above succeeded — so the definition lifecycle is the one the Data 360 tools map to. Preview availability remains org-dependent.

### Op → Connect REST contract

Op names are the v264 generation surfaced through the facade; match on **capability**, not an exact string, and discover the live name with `search`. Underlying REST paths are relative to `/services/data/v{version}/ssot/agentic`, recorded for grounding only — you invoke each through the facade, never by building the path.

| Capability | Expected op | REST method + path | Role |
|---|---|---|---|
| List definitions | `d360_context_pack_definition_list` | GET `/context-pack-definitions?limit=&offset=&dataspaceName=` | read |
| Get one definition | `d360_context_pack_definition_get` | GET `/context-pack-definitions/{contextPackIdOrName}?dataSpaceName=` | read |
| Create definition | `d360_context_pack_definition_create` | POST `/context-packs` | write |
| Edit definition (replace draft) | `d360_context_pack_definition_update` | PUT `/context-pack-definitions/{contextPackIdOrName}` | write |
| Validate definition | `d360_context_pack_definition_validate` | POST `/context-packs/{contextPackIdOrName}/actions/validate` | write |
| Activate definition | `d360_context_pack_definition_activate` | POST `/context-packs/{contextPackIdOrName}/actions/activate` | write |
| Delete definition | `d360_context_pack_definition_delete` | DELETE `/context-pack-definitions/{contextPackIdOrName}` | write (destructive) |

Path notes (true of the underlying REST, surfaced through the facade):

- **The create body requires a single Profile DMO.** The context-pack-definition create (and clone) body carries exactly one Profile DMO — the profile data model object (Individual / User / Unified Individual) the pack is grounded to — alongside `name`, `label`, `dataspaceName`, and the Markdown. It is **singular** here, unlike the agent-registration `configuration.profileDmos` **array** in `sf-d360-ace-agent-manage`; do not conflate the two. Discover the exact field name/shape with `payload_examples` against the live create op; this skill does not hardcode the key because it cannot confirm one across org/version. The chosen Profile DMO must exist and be enabled in the pack's `dataspaceName`.
- **Clone has no op of its own** — call `d360_context_pack_definition_get` on the source, then `d360_context_pack_definition_create` with a new unique `name`. The create is the same op authoring uses; the clone lands as a `Draft` and copies neither active state nor agent associations.
- **Edit (`update`) is a draft replace (PUT)**, not a partial patch: it overwrites the definition's draft source with the body, so send the full `rawContent`. It writes the draft only — an `Active` pack keeps serving its published version until it is re-validated and re-activated.
- **Delete removes all versions** of the definition and cannot be undone; resolve agent associations first (the association op lives in `sf-d360-ace-agent-manage`). If the discovered delete schema exposes only an id/name and no data space, do not assume it can target another space — confirm the scope.
- The legacy `d360_context_pack_*` ops (`d360_context_pack_upsert`, `d360_context_pack_delete`, `d360_context_pack_generate`, `d360_context_pack_recompile`) act on the **legacy** `context-packs` resource, not the versioned definition lifecycle. Prefer the `*_definition_*` ops; do not mix the two generations.

Discover the exact `d360_*` operation names and their payload shapes with `search` and `payload_examples` at run time. Do not hardcode an operation name or payload this skill cannot confirm against the live facade, and do not fall back to the CLI if an operation is missing — treat it as unavailable and report that.

## Procedure (facade only)

**Each write stage is a separate, separately-confirmed action.** Create, validate/compile, and activate are distinct user requests. Creating a draft does **not** authorize compiling it, and compiling does not authorize activating it — confirm the activate step as its own write even inside a "create and activate" request. Do not chain stages in one turn unless the user explicitly asked for the combined action. Default behavior for "create the context pack" (or "save it as a template") is: do the preflight, create the Draft, report it, and **stop** — a Draft definition is the save-as-template-only deliverable.

1. **Preflight — reads only.** Identity op → confirm the MCP-bound org matches the org the user named (first 15 chars of the org id). Dataspace-list op → confirm the dataspace; when the org has more than one and it is not already settled from authoring, present the list and let the user pick rather than assuming `default`. Context-pack-definition **list** op for that dataspace → confirm reachability. Then a **get** by the intended pack name → confirm it does **not** already exist. This skill is create-only: it never overwrites an existing definition.
2. **Create once, then stop.** `execute` the create op with `{ name, label, dataspaceName, <profileDmo>, rawContentType: "Markdown", rawContent }` — the Profile DMO is required (set the field by the shape `payload_examples` returns). Read the result back and confirm: the name, the dataspace, the Profile DMO, `rawContentType == "Markdown"`, draft state, and that the stored source equals what you submitted. Report the created Draft (id, name, dataspace, state) and stop here. Do **not** continue to validate unless the user explicitly asked to create *and* compile together.
3. **Validate — only on explicit confirmation.** Validation/compilation is a separate step: it can be slow and it is where per-need failures appear, so confirm with the user before running it unless they already asked. When confirmed, `execute` the validate op for the dataspace. Acceptance (a 202-class response surfaced by the tool) is **not** success.
4. **Poll reads until terminal — every 5 seconds.** After validate is accepted, poll the **get** context-pack-definition op for `draftDataNeeds` on a **5-second cadence** (a read-only call; it is safe to repeat). A need is terminal when its result is `Success` or a `Failed` class (e.g. `WAII_ERROR`, `WAII_NO_SQL`); `Translating`, an empty/missing need list, or a need with no result yet means **still compiling**. Keep polling until **every** expected need is terminal.
   - **Show progress while it runs.** On each poll where the pack is not yet terminal, report that **compilation is in progress** — elapsed time and how many of the expected needs are terminal so far (e.g. "compiling… 3/9 needs back, ~45s elapsed"). Do not go silent between polls, and do not claim success, failure, or a part count before the read actually returns those results.
   - **On each read, re-confirm the readback source still matches** the submitted Markdown.
   - **Terminal success** requires every expected need name present with `Success`, each successful need's referenced parameters still declared, and every explicit authored cap (`Limit:`) matching the need's `maxItems`.
   - **Overall timeout.** If needs are still non-terminal after **10 minutes** of polling, stop polling and report it as **in progress, not complete** — not as a failure. Compilation keeps running server-side; the `get` poll can be resumed later from current state. Never convert an elapsed poll timeout into "compiled," "failed," or an activation.
5. **Activate — only on explicit confirmation.** Activation makes the pack usable by agents at runtime; it is the go-live step. Prefer activating only when every need compiled `Success`. A pack with some failed needs **may** still be activated, but only through the warned, separately-confirmed partial-activation path in SKILL.md step 4: name each failed need and its consequence (it goes live returning nothing), require a second explicit yes to go live with those failures, refuse if **zero** needs compiled `Success`, and report that the pack is `Active` with N of M needs live. When confirmed, `execute` the activate op, then **read the definition back** and confirm `contextPackStatus == "Active"` — a facade-accepted activate response is not proof. Discover the exact `d360_*` activate op name and payload with `search`/`payload_examples`; do not hardcode one. Never trigger activation implicitly, and never present a partial activation as a complete pack.
6. **Offer attachment, don't do it.** Once `Active`, attaching the pack to an agent belongs to `sf-d360-ace-agent-manage`. Offer that handoff; do not associate agents from this skill.

## Edit / clone / delete an existing pack (facade only)

These operate on a definition that already exists, so each begins with a read (list → pick, or get by name) and ends with a read-back. Each is its own separately-confirmed write; none chains into compile, activate, or attach.

### Edit (replace the draft source)

1. **Resolve + get.** List definitions for the dataspace or get the named pack; read its full `rawContent`, `label`, `dataspaceName`, and `contextPackStatus`.
2. **Edit from current source.** Start from the fetched `rawContent`, apply only the requested changes, and review against the grammar in [authoring.md](authoring.md). Confirm the diff.
3. **Update once.** `execute` `d360_context_pack_definition_update` by name/id with the full new `rawContent` (and `label` if changed). It is a **PUT draft-replace** — send the whole body; a partial body discards what you omit. Keep `name` and `dataspaceName` unchanged (edit never renames or moves a pack).
4. **Read back + stop.** Get the definition and confirm the stored source matches what you submitted. The update writes the **draft** only; it does not republish. If the user wants it live, validate and activate as the separate confirmed steps above — do not auto-activate an edit.

### Clone (get source → create new)

1. **Get the source** pack; read `rawContent`, `label`, `dataspaceName`, and its **Profile DMO**.
2. **New identity, preflight free.** Ask for the new `name` (required, unique) and `label`; get by the new name to confirm it does not already exist — clone is still create-only and never overwrites. Default to the source's dataspace **and Profile DMO**; if cloning into a different dataspace, warn that the needs **and the Profile DMO** re-ground against that space's schema and must be re-verified (re-pick the Profile DMO from the target dataspace).
3. **Carry source forward.** Reuse the fetched `rawContent` (update the `# API_Name` H1 and any in-body references to the new name), carry the **Profile DMO** forward (re-picked from the target dataspace on a cross-dataspace clone); review against the grammar.
4. **Create once.** `execute` `d360_context_pack_definition_create` with `{ name, label, dataspaceName, <profileDmo>, rawContentType: "Markdown", rawContent }` — the same create op as authoring (including the required Profile DMO). The clone lands `Draft` with **no** associations and **not** `Active`.
5. **Read back + stop.** Confirm the new Draft (id, name, dataspace, Draft state). Do not compile/activate/attach unless explicitly asked.

### Delete (remove all versions)

1. **Resolve + get.** Show name, dataspace, status, and `associatedAgents[]`.
2. **Resolve associations first.** If agents use the pack, detach them via `sf-d360-ace-agent-manage` (it owns the association replace op) before deleting, so no agent is left referencing a missing pack. Surface the affected agents; do not silently delete over live associations.
3. **Confirm destructively.** State plainly that delete removes **all versions** and cannot be undone, and list the affected agents. Only an explicit yes proceeds.
4. **Delete once.** `execute` `d360_context_pack_definition_delete` by the exact resolved name/id — never a broad name match.
5. **Verify absence.** Get by name; a not-found result is success. An accepted delete response alone is not proof.

## Stop-on-uncertainty rules

The create, update (edit), validate, activate, and delete ops are each submitted **once**. If a mutating call returns an uncertain outcome — a timeout, a lost/empty response, a 5xx-class error (including authorization-worded 5xx) surfaced by the tool — **stop and report it**. The server may have saved the change, so do not replay the write to "retry": a replayed create (or clone) can leave a duplicate, a replayed update can clobber a concurrent edit, and a replayed delete can hit the wrong state. Inspect the true current state with a read first. A poll-only **get** can be resumed after confirming current source/state; read-after-write is the authority, not an accepted response code alone.

## Interpretation

- **Create accepted:** verify source, dataspace and draft state. It does not imply built-in-only, Active, or successful compilation.
- **Validate accepted (202-class):** asynchronous validation accepted. Empty/missing needs, `Translating`, and an elapsed poll timeout are not successful compilation.
- **Success:** all expected names present with `Success`, each need's referenced parameters still declared, and explicit authored caps matching `maxItems`. Review generated SQL and actual bindings whenever the API exposes them. Parameter-name presence does not prove a predicate or access policy. If SQL is unavailable, say so.
- **Failed:** report per-need error classes. A WAII/query-generation error can be a service/catalog problem; verify sources before changing Markdown. A search fallback does not mean the task should become unstructured search.
- **Not-found / not-allowed / bad-payload (surfaced by the tool):** inspect the specific response. Do not universalize these into "nothing saved," "feature disabled," or "bad Markdown." A not-found can mean an absent definition, an unavailable endpoint, the wrong dataspace, or routing.

## Troubleshooting

Symptom → likely cause → action. Confirm the actual response and state before acting; these are starting points, not verdicts.

| Symptom | Likely cause | Action |
|---|---|---|
| List op returns a permission error | MCP-bound user lacks the `context-pack-definitions` permission | Stop before any write. Ask the org admin for the required permission (see [prerequisites.md](prerequisites.md)); deliver the hand-checked `.md`. |
| List op reports unavailable/not-found while identity and the dataspace list succeed | Feature not enabled on this org/version (Preview/pilot gating) | Report "feature not enabled on this org/version." Do not re-route around the MCP tool. Deliver the hand-checked `.md`, no native claim. |
| Create op reports a 405-class error | The tool routed to the old `context-packs` path | Confirm the correct create op with `search`/`payload_examples`; use the `context-pack-definitions` lifecycle. |
| Dataspace list fails, or dataspace not listed | Data Cloud/dataspace not set up, or wrong dataspace name | Fix the dataspace prerequisite; re-confirm the exact `dataspaceName`. |
| Need `Failed` with `WAII_ERROR` / query-generation error | Service or catalog problem, or an unsupported query shape — not necessarily the Markdown | Verify the cited sources/fields exist and are enabled before changing Markdown. Diagnose one need at a time in separate drafts. |
| Need `Failed` with `WAII_NO_SQL` | Translator produced no SQL for that need (seen with `Insights` wording) | Treat that need as unverified on this org/version; test it separately. Do not claim it compiled. |
| Structured need falls back to unstructured search | Translator could not ground the structured source | Re-verify the source is a real, enabled structured object; a fallback does not mean the task should become search. |
| Validate accepted then needs stay empty / `Translating` past the timeout | Async validation still running, or stalled | Not success. Resume poll-only reads after confirming current source/state; do not resubmit the validate call. |
| Readback source differs from submitted source | Source changed between write and read, or a concurrent edit | Stop and reconcile; do not replay the write. |
| Mutating call ended uncertainly (timeout, 5xx, lost response) | The server may have saved a revision before the error | Inspect current native state through a read op first. Never replay the create/update/validate/delete to force a retry. |
| `maxItems` differs from the authored `Limit:` | The platform adjusted or capped the value | Report the discrepancy; do not silently accept it as the requested cap. |
| Edit (`update`) "succeeded" but the pack still serves the old content | Update writes the **draft**; an `Active` pack keeps serving its published version | Expected — editing does not republish. Validate and activate as separate confirmed steps to make the edit live. |
| Clone name collides (409 / DUPLICATE on create) | A definition with the new name already exists in that dataspace | Preflight a get by the new name before creating; choose a unique name. Clone never overwrites. |
| Clone compiles in the source dataspace but needs fail in the target | Cloned into a different dataspace whose schema lacks the cited objects/fields/indexes | Re-ground the needs against the target dataspace schema; a cross-space clone is not verified until re-validated there. |
| Delete reports still-attached agents, or agents reference a missing pack after delete | Agent associations were not resolved before deletion | Detach via `sf-d360-ace-agent-manage` first, then delete. Resolve dependencies before a destructive write. |
| Delete returns not-found | The pack is already gone, or the id/name/scope was wrong | A not-found on verify is success. Otherwise re-resolve the exact pack; never delete by a broad name match. |

## Why there is no CLI fallback

All org access goes through the Data 360 MCP server, which signs requests with session-bound credentials, so the skill never touches access tokens, the `SF_TEMP_SHOW_SECRETS` flag, or Salesforce CLI org-display output. There is no CLI or raw-HTTP path, and none should be added. If the MCP server is not connected, native compilation is simply unavailable — deliver the hand-checked `.md` and say so, rather than reaching for the CLI.

Activation is in scope (step 5) and is read back as `Active`; **live runtime / retrieval testing is not** — it has no Connect/MCP surface, so route it to the Data 360 UI and never claim to have run one. Activating a pack is not runtime proof. Do not claim protected data isolation from Markdown or from an `Active` status alone. Runtime proof needs real authorized fixtures, generated-query inspection where available, exact agent/owner/dataspace association, advertised pack discovery, positive expected rows and mismatch/missing/injection-like selector controls. Never bypass an unanswered OAuth approval to run these checks.
