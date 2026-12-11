---
name: data360-context-pack-generate
description: "Author, review, and test Salesforce ACE Context Pack Markdown (.md) from a use case and dataspace schema. Use for Context Pack generation, reusable pack templates, parameter design, or diagnosing Markdown compilation. Deliver the Markdown content by default (inline, not written to host user directories); submit it to an org only when live testing is requested."
metadata:
  version: "2.6.0"
  minApiVersion: "68.0"
  maxApiVersion: "68.0"
  accessCheck: "CDP.userCanAccessCustomerDataCloudAPI || CDP.orgHasRemoteGeniePlatform"
---

# ACE Context Pack Markdown

Deliver readable Context Pack Markdown with precise data needs. A Context Pack *is* the Markdown document — nothing else. You author it by hand and review it against the native parser grammar documented in [authoring.md](references/authoring.md); there is no generator or linter to run. Deliver it as content — inline in a copyable block, or (when live testing is requested) as `rawContent` on an org definition through the MCP server — not by writing a file to the host's user directories. See "Deliver and prove" for where the pack belongs.

## Prerequisites

Authoring and reviewing a `.md` needs nothing from an org — you write the Markdown by hand and check it against the grammar in [authoring.md](references/authoring.md). Reading schema or compiling against an org goes through the **Data 360 MCP server** (`search` / `payload_examples` / `execute`; bare names, prefix varies by environment), never raw `sf`/CLI calls or hand-rolled HTTP — the server signs with session-bound credentials, so this skill never handles tokens, org aliases, or instance URLs. Confirm these before promising anything org-specific (full checklist, exact ops, and failure reporting in [prerequisites.md](references/prerequisites.md)):

1. **The MCP server is connected.** If not, you cannot read schema or compile — deliver the hand-checked `.md` and say so.
2. **You are on the right org.** The server is bound to one org. Inside an org runtime (coworker/Hive/Agentforce) that binding *is* the execution org — use it; do not ask the customer to name or confirm an org id. Verify identity explicitly only when the user named a specific org that could differ (compare the first 15 chars of the org id), and if they differ, stop and ask.
3. **Entitlements already in place** (verify through the MCP server, never assume or invent): Data Cloud enabled with the target **dataspace** and its cited objects/indexes present; the agentic Context Pack capability enabled (may be Preview/pilot); and the MCP-bound user holding the `context-pack-definitions` permission. This skill ships **no** permission-set/license SKU name (none is authoritatively confirmed) — the step-4 probe is the real access test; ask the admin for the exact grant if it fails.
4. **Prove access read-only before any write.** Use `search` → `payload_examples` → `execute` to confirm the dataspace is listed and to **list** context-pack definitions for it — a successful list is the practical proof of reach. A permission error → step 3; a not-found/unavailable response → see Preview below.

**"Preview availability remains org-dependent" concretely:** this surface may be gated, so an org with Data Cloud and Agentforce can still report the definition endpoints unavailable (a `404`/`405`-class response through the tool) if the feature is off for that org/version — not something a `.md` author can toggle. If the list op reports the collection unavailable while identity and dataspace succeed, treat the feature as not enabled, say so, and deliver the hand-checked `.md` without a native claim. Confirm enablement with the feature owner; never re-route around the MCP tool by hand-constructing Connect paths.

## Author from evidence

1. **Establish the question, expected evidence, dataspace, and the pack's Profile DMO** (see [Profile DMO](#profile-dmo)). **Settle the dataspace first, by discovery:** list the org's dataspaces, pick when more than one (preselect `default`), and never silently default or ask the customer to recall a name — it scopes the schema, the Profile DMO options, and the needs you can ground, so fix it before schema discovery. **A use case alone is enough:** infer the Data Needs, Parameters, and Business Definitions from the use case and the org schema and propose them for review; honor anything the customer states in plain English verbatim and fill only the gaps. For an org-specific file, inspect that org's live schema through the MCP `d360_*` metadata ops (discover with `search`) and record exact object/field API names (and, for search, a real catalog index). Never infer a target org from a cluster or old demo label.
2. **When schema is unavailable,** draft anyway if possible, label schema assumptions outside the Markdown, and report it unverified. A worked example is synthetic and does not establish live availability.
3. **Write the Markdown by hand** in this house-style structure: `# API_Name`, `## Purpose`, `## Data Needs` (one `### need_name` each), optional `## Business Definitions` (after Data Needs, before Parameters — plain bullets, one business sentence per term, never which object/field backs it), and optional `## Parameters` (`- parameter_name: description`). Caps are a **bare integer — `Limit: 20`, never `Limit: up to 20`**. Read [authoring.md](references/authoring.md) for need design, the Business Definitions section, and the full parser grammar (`Limit:`, `Builtin:`, `{profile}`, length bounds) — that grammar is the authority you review every pack against; [examples.md](references/examples.md) has complete packs to adapt.
4. **Per need, state** what to retrieve, exact verified sources/fields, explicit selectors (`:member_id`, `:record_id`), an appropriate cap, and what no match means. When the request requires the same scope on every record source, enforce that selector on **every** structured need, not just somewhere in the pack. Include ordering when the task depends on latest/top results. Model business questions independently; do not add tables or ACE features merely for coverage. Write each need as a natural-language business request, not pseudo-SQL — prefer business labels over raw API names and a described relationship over an explicit join.
5. **Treat identity/authorization as trusted runtime configuration.** A Markdown selector is not an enforced access policy; do not inject an owner ID from arbitrary user text (built-ins use the authenticated owner/conversation). Never include credentials, real personal records, internal Slack discussion, or deployment instructions in a shareable pack — use fictional examples.
6. **"Checked against the grammar" is not "works in the org".** Search needs also require an index that actually has chunks; a by-hand review cannot see that.

For read-only org discovery (which org/endpoints, finding objects and search indexes, and what to do when the org lacks the requested domain), read [live-schema-discovery.md](references/live-schema-discovery.md) before inspecting an org.

Supported built-in memory templates are `Messages` and `ConversationSummary`. `Insights` failed the live test; do not offer it as verified. See [validation.md](references/validation.md) for dated results and other known limits.

## Profile DMO

A context-pack definition is grounded to **one Profile DMO** — the profile data model object whose records the pack's context is keyed to. It is **singular** on the create/clone body (unlike an agent's *plural* `profileDmos`, owned by `sf-d360-ace-agent-manage`) and **required to create a definition**: choose it before the create write and show it in the confirmation.

- **Discover, then let the user pick — never invent a name.** List the profile DMOs present in the selected dataspace (see [live-schema-discovery.md](references/live-schema-discovery.md)) and present the real ones by label. The selectable family is **Individual / User / Unified Individual**. One pack, one Profile DMO — a use case spanning two profile audiences is two packs.
- **It must live in the pack's dataspace** (exist and be enabled there) — the same dataspace rule every need follows. Re-ground it on a cross-dataspace clone exactly as you re-ground needs.
- **It is the downstream association filter.** At attach time `sf-d360-ace-agent-manage` offers only packs whose Profile DMO matches the agent's *effective* Profile DMO (derived from the agent's type), so a pack grounded to the wrong one is never offered. Pick it to match the agents you expect to use the pack: **User Agent** → the **User** DMO; **Enterprise Agent, no unified DMO** → the base **Individual** DMO; **Enterprise Agent, unified DMO selected** → that **specific Unified Individual** DMO.
- **Discover the exact field at run time** with `payload_examples` — do not hardcode a JSON key. Treat the capability as unavailable (and say so) if the discovered create schema exposes no profile-DMO field on this org/version.

## Templates are packs, not a separate entity

When the user asks for a "context pack template" or to "save this as a template," do not look for a template API — there isn't one. A **template is just a context pack definition**; what makes it a template is how it's used (a reusable starting point), not a different type. Its **Category** (Sales, Retail & Consumer Goods, Travel & Logistics, Manufacturing, Staffing, Uncategorized) is a **Data 360 UI label, not a Connect field** — mention it as organizational context, never send it in a payload, and never claim to have set it through the facade.

**"Save as template only" means: create the definition and keep it `Draft` — do not activate.** A Draft definition is a perfectly good reusable template; activation is what turns a pack into one agents can use at runtime, which is a separate, separately-confirmed step (below). So treat "save as a template" and "create and activate a pack" as two different endpoints of the same lifecycle: the first stops at Draft, the second goes through to Active on explicit approval.

## Optional live compilation and activation

When the user asks for native testing, creation, or activation, read [native-validation.md](references/native-validation.md) for the full step-by-step lifecycle, the op→REST contract, interpretation, and troubleshooting. Everything runs through the MCP facade (per Prerequisites); do not modify org features, associate agents, seed data, or publish merely to generate a file.

**Confirm before each write stage.** The lifecycle is a read-only preflight, then three distinct, separately-confirmed write stages — **create** the Draft, **validate/compile** it, and **activate** it. Do not chain them automatically: "create the context pack" (or "save as a template") means create the Draft and **stop**, not permission to compile or activate; "create and activate a pack" is the whole chain, but still confirm activation before it runs.

Key rules the step detail in [native-validation.md](references/native-validation.md) enforces:

- **Preflight is read-only and find-match-first:** verify identity, confirm the dataspace (pick when more than one), list definitions to prove reachability, and scan for an existing pack that already covers this use case (same dataspace, same Profile DMO, overlapping needs) before creating a near-duplicate. This skill is create-only — it never overwrites.
- **Create once, show the complete proposed pack first** (api name, dataspace, **Profile DMO**, purpose, audience, every data need, business definitions, parameters), read the result back, and stop at the `Draft` — that Draft is the "save as template only" deliverable.
- **Validate/compile only on explicit confirmation:** poll `draftDataNeeds` every 5 seconds, reporting progress; a 202 acceptance is not success — only a terminal per-need read is. After ~10 minutes still non-terminal is **in progress, not complete**, not a failure.
- **Activate only on explicit confirmation**, read back `contextPackStatus: Active` as proof. **Partial activation** (some needs failed) is allowed only through a warned, second explicit yes — name each dead need and that it goes live returning nothing; **never activate when zero needs compiled `Success`**, and never present a partial pack as complete.
- **Offer attachment, don't do it:** once `Active`, attaching to an agent belongs to `sf-d360-ace-agent-manage`, which offers a pack only when its Profile DMO matches the agent's effective one (see [Profile DMO](#profile-dmo)).
- **Stop on uncertainty:** a timeout, lost response, or server error may have saved the write — stop and report; never replay a create/activate. A poll-only read can be resumed; a mutating call cannot.

If a multi-need pack fails, preserve the complete requested file and failed result, and diagnose one need at a time with separately named test drafts. A smaller successful pack is a partial result, not a silent replacement of the requested scope — report source changes and untested needs.

## Edit, clone, and delete an existing pack

Editing, cloning, or deleting a pack that already exists is a separate lifecycle from authoring a new one, and each path is its own separately-confirmed write. See [native-validation.md](references/native-validation.md) for the full step-by-step procedures, the op-to-REST mapping, and failure handling.

**Always start from a read** — list definitions and let the user pick, or get the named pack — so you work from the pack's real current state; never invent a name, id, version, or source. The three paths in brief:

- **Edit** is a **draft replace** (`d360_context_pack_definition_update`, a PUT): start from the fetched `rawContent`, apply only the changes, review against the grammar in [authoring.md](references/authoring.md), and send the **full** body (a partial body discards what you omit). Keep `name` and `dataspaceName` unchanged (renaming/moving is a clone). It writes the draft only — an `Active` pack keeps serving its published version until you re-validate and re-activate, so do not auto-activate an edit (treat validate/activate as the separately-confirmed steps in [Optional live compilation and activation](#optional-live-compilation-and-activation)).
- **Clone** is **read-then-create** (there is no copy op): get the source, ask for a new unique `name` + `label` (preflight a get to confirm it is free), carry `rawContent` and the **Profile DMO** forward (re-grounding needs and re-picking the Profile DMO from the target dataspace on a cross-dataspace clone), then `execute` the **create** op. The clone lands a `Draft` with no associations and not `Active`.
- **Delete** (`d360_context_pack_definition_delete`) is **destructive — it removes all versions and cannot be undone.** Resolve associations first (detach via `sf-d360-ace-agent-manage`, which owns the association op), confirm destructively with the affected agents listed, delete the exact resolved pack only (never a broad name match), and verify absence with a get (not-found = success).

**Stop on uncertainty** applies to all three: if an update, create (clone), or delete returns a timeout, lost response, or server error, stop and report it — do not replay the write, because the server may have saved it. A read can be re-run to establish the true current state; a mutating call cannot.

## Deliver and prove

**Deliver the pack as content, not as a file on the host.** The pack's canonical home is the org — its `rawContent` on a definition (see Optional live compilation) — not the local filesystem. Return the Markdown **inline in one copyable block** by default. This skill runs inside a sandboxed org/agent runtime where user directories are not writable, so do **not** write to `~/Documents`, `~/Desktop`, the home directory, or any OS user path. Only write a `.md` file when the user gives an explicit writable destination (or asks you to pick one — use the cwd or a temp dir like `/tmp`), and then say exactly where it went. On a refused/failed write (e.g. `EPERM`), fall back to the inline block.

Keep notes, verification status and troubleshooting outside the pack. State each achieved stage separately:

- **Authored:** the pack content exists and is readable (delivered inline, or written only to an explicitly provided writable path).
- **Checked against the grammar:** reviewed by hand against the house style and native parser grammar in [authoring.md](references/authoring.md), and against the schema you recorded; no native claim.
- **Native compiled:** the selected org returned all expected needs as `Success` for the same source and dataspace.
- **Active:** the **activate** op ran and the definition was independently read back as `contextPackStatus: Active`, only if requested. Draft (save-as-template-only) stops before this.
- **Runtime verified:** associated-agent discovery and retrieval passed independent expected-data and negative-selector tests. Compilation alone cannot establish this.

Do not promise a pack will always compile: service availability, catalog state and generated-query behavior can change. Report a concrete failure instead of converting a facade-accepted response, a timeout, or an empty need list into success.

Current tested capabilities and limits are recorded in [validation.md](references/validation.md).

<!-- skill-validate: ignore-start -->
<!-- codey:operations start -->
## Operations Reference

Operations this skill uses — routing and dependency reference.

| Operation | Purpose | Status | Call | Depends on |
|-----------|---------|--------|------|------------|
| `list-data-spaces` | discovery | — | `GET /services/data/v{version}/ssot/data-spaces` | — |
| `list-context-pack-definitions` | discovery | — | `GET /services/data/v{version}/ssot/agentic/context-pack-definitions` | `list-data-spaces` |
| `list-data-model-objects` | discovery | — | `GET /services/data/v{version}/ssot/data-model-objects` | `list-data-spaces` |
| `get-data-model-object` | read | — | `GET /services/data/v{version}/ssot/data-model-objects/{dataModelObjectName}` | `list-data-model-objects` |
| `list-search-indexes` | discovery | — | `GET /services/data/v{version}/ssot/search-index` | `list-data-spaces` |
| `get-context-pack-definition` | verify | — | `GET /services/data/v{version}/ssot/agentic/context-pack-definitions/{contextPackIdOrName}` | `list-context-pack-definitions` |
| `create-draft-context-pack` | write | — | `POST /services/data/v{version}/ssot/agentic/context-pack-definitions` | `get-context-pack-definition` |
| `validate-context-pack` | validate | — | `POST /services/data/v{version}/ssot/agentic/context-pack-definitions/{contextPackIdOrName}/actions/validate` | `create-draft-context-pack` |
| `activate-context-pack` | write | — | `POST /services/data/v{version}/ssot/agentic/context-pack-definitions/{contextPackIdOrName}/actions/activate` | `validate-context-pack` |
<!-- codey:operations end -->
<!-- skill-validate: ignore-end -->
