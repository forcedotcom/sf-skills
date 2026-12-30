# Data 360 ACE Context Pack Markdown Skill

A customer-facing skill for authoring, reviewing, and (optionally) natively compiling Salesforce ACE Context Pack Markdown (`.md`) from a use case and dataspace schema.

## What This Is

A Context Pack *is* the Markdown document — nothing else. This skill covers:

- **Authoring by hand** against the native parser grammar (house style, need design, parameters/selectors, result caps, built-ins)
- **Evidence grounding**: reading real DMOs, fields, and search indexes through the Data 360 MCP server so needs cite verified names, never invented ones
- **Honest staging**: separating Authored → Reviewed by hand → Native compiled → Active → Runtime verified, and never over-claiming
- **Lifecycle discipline**: treating create, validate/compile, and activate as distinct, separately-confirmed write stages
- **Managing existing packs**: editing a pack's Markdown in place, cloning a pack into a new definition, and deleting a pack — each its own read-first, separately-confirmed write

There is no generator or linter to run. You write the Markdown and review it against the grammar documented in `references/authoring.md`. The only external dependency is the Data 360 MCP server, and only when you read org schema or compile against an org.

The pack is delivered as **content** — inline in a copyable block by default, or as `rawContent` on an org definition when live testing is requested. It is **not** written to the host's user directories (`~/Documents`, `~/Desktop`, etc.): this skill runs inside an org/agent runtime (e.g. a Hive agent) where those paths are not writable. Write a `.md` file only when the user gives an explicit, writable destination.

## File Structure

```text
sf-d360-context-pack-author/
├── SKILL.md                          # Main workflow
├── README.md                         # This file
├── references/
│   ├── authoring.md                  # Native parser grammar, house style, review checklist
│   ├── examples.md                   # Worked packs to adapt
│   ├── live-schema-discovery.md      # Read-only org discovery, field lessons
│   ├── prerequisites.md              # MCP transport, identity, entitlements, Preview gating
│   ├── native-validation.md          # Facade create/validate/activate + edit/clone/delete lifecycle, failure classes
│   └── validation.md                 # Dated native-compilation evidence and limits
└── evals/                            # Eval cases + rubric + unmeasured baseline
```

## Quick Start

### 1. Gather the inputs

- The target **dataspace** and the question the agent must answer.
- Whether the user wants a file only (default) or native compilation against an org.

### 2. Ground against schema (when an org is available)

```text
Confirm the Data 360 MCP server is connected
In-org (coworker/Hive/Agentforce): the connected org IS the execution org — use it, don't ask the customer to confirm
(Only if the user named a specific org that could differ: verify first 15 chars of org id)
Discover d360_* metadata ops via `search`
Read DMOs / fields / search indexes; record exact verified API names
```

MCP not connected? Draft anyway, label schema assumptions outside the Markdown, and report them unverified.

The customer can give the data needs, business definitions, and parameters in plain English if they want; otherwise the skill derives them from the use case and the org schema and proposes them for review.

### 3. Author the Markdown by hand

```text
# API_Name
## Purpose
## Data Needs
### need_name            (business-language body, :selectors, Limit:, ordering, no-match)
## Business Definitions  (optional; free-text terms/relationships: what your business words mean)
## Parameters            (optional, last)
```

Start from a worked pack in `references/examples.md`, then review it against the grammar checklist in `references/authoring.md`.

### 4. Optionally compile and activate against the org

```text
Preflight (reads only): identity → dataspace → list definitions → find-match-first → confirm name is free
Create ONE draft → read it back → STOP and report the Draft   (this is "save as template only")
Validate/compile → ONLY on explicit confirmation → poll get for draftDataNeeds every 5s
  (report "compilation in progress" + N-of-M terminal while running; ~10 min timeout = in progress, not failed)
Activate → ONLY on explicit confirmation → read back contextPackStatus == Active
  (if some needs failed: allowed via a warned, separately-confirmed partial path — warn which
   needs go live returning nothing, require a 2nd explicit yes, refuse if ZERO needs Success,
   report N-of-M live; never present a partial pack as complete)
Then OFFER attachment to an agent (handoff to sf-d360-ace-agent-manage); don't attach here
```

Each stage is a separate, separately-confirmed write; "save as template only" stops at Draft.
A "template" is just a definition — its Category is a Data 360 UI label, never a Connect field.

### 5. Optionally edit, clone, or delete an existing pack

```text
Always resolve first: list definitions → pick, or get by name (read the full current state)
Edit   → get current rawContent → apply changes → UPDATE (PUT draft-replace, full body)
         → read back; writes the DRAFT only (re-validate + re-activate to make it live)
Clone  → get source → new unique name (preflight it's free) → CREATE under new name
         → lands Draft, no associations, not Active (no copy op; clone = get-then-create)
Delete → get + show associated agents → detach via sf-d360-ace-agent-manage first
         → confirm destructively (removes ALL versions) → DELETE → verify not-found
```

Edit/clone/delete each start from a read and are separately confirmed; clone never overwrites,
delete is destructive and resolves agent associations first.

## Consult References

- **Grammar / house style / review checklist?** → `references/authoring.md`
- **A complete pack to adapt?** → `references/examples.md`
- **Which org, which endpoints, finding objects/indexes?** → `references/live-schema-discovery.md`
- **MCP transport, identity, entitlements, Preview gating?** → `references/prerequisites.md`
- **Create/validate/activate + edit/clone/delete lifecycle and failure classes?** → `references/native-validation.md`
- **What has actually been verified, and limits?** → `references/validation.md`

## Key Features

### Authoring & Grammar
- One `# <id>` H1, non-empty `## Purpose`, one `## Data Needs` with 1–20 `### ` needs, optional `## Parameters` last
- Need names as unique, API-safe identifiers
- Business-language need bodies (no pseudo-SQL, no raw `__dlm`/`__c` dumps)
- Integer `Limit:` caps (size-style caps like `32 KB` are not honored); explicit ordering for latest/top needs
- Verified built-ins only (`Messages`, `ConversationSummary`); `Insights` is **not** offered as verified (it failed the live test)

### Evidence Grounding & Honesty
- Object/field/index names come from a real MCP schema read, never invented
- Search needs cite a real `*_index__dlm` vector DMO, not a guide doc or a generation failure
- Org identity verified before any read; refuses to read the wrong org "to be useful"
- Stages reported separately; a native claim requires a terminal read with every need `Success`

### Lifecycle Discipline
- Create, validate/compile, and activate are distinct, separately-confirmed actions
- "Create the pack" creates the Draft and stops — it is not permission to compile
- Create-only authoring: preflight confirms the name is free; never overwrites an existing definition
- Edit/clone/delete start from a read: edit is a PUT draft-replace (doesn't republish), clone is get-then-create under a new unique name, delete removes all versions and resolves agent associations first
- Stop-on-uncertainty: a timeout/5xx after a write stops and reports; mutating calls are never replayed

## MCP Tools

All org operations go through the Data 360 MCP server's three facade tools. Exact
operation names are discovered at run time with `search`; the names below are the
expected ops at authoring time and may surface under equivalent labels. The literal
tool names are prefixed by your server (e.g. `mcp__<server>__execute`); this skill
uses the bare names because the prefix varies by environment.

```javascript
// Discover operations and payload shapes at run time
search({ query: "data 360 metadata dataspace context pack definition" })
payload_examples({ operation: "d360_context_pack_definition_create" })

// Read-only grounding and preflight
execute({ operation: "d360_dataspace_list" })
execute({ operation: "d360_metadata", dataspace: "default" })
execute({ operation: "d360_context_pack_definition_list", dataspace: "default" })
execute({ operation: "d360_context_pack_definition_get", /* name/id, dataSpaceName */ })

// Create / validate / activate (each a separately-confirmed stage)
execute({ operation: "d360_context_pack_definition_create", /* name, label, dataspaceName, rawContentType: "Markdown", rawContent */ })
execute({ operation: "d360_context_pack_definition_validate", dataspace: "default" })
execute({ operation: "d360_context_pack_definition_activate", /* name/id */ })

// Edit / clone / delete an existing pack (each a separately-confirmed write)
execute({ operation: "d360_context_pack_definition_update", /* name/id, full rawContent (PUT draft-replace) */ })
// clone = get the source, then create under a new unique name (no copy op):
//   d360_context_pack_definition_get  ->  d360_context_pack_definition_create
execute({ operation: "d360_context_pack_definition_delete", /* name/id — removes ALL versions */ })
```

The legacy `d360_context_pack_*` ops (`upsert`, `generate`, `recompile`, `delete`) act on the
older `context-packs` resource, not the versioned definition lifecycle — prefer the
`*_definition_*` ops above and do not mix the two generations.

## Compatibility

- **API version:** Connect v68.0 (native compilation evidence recorded against v68.0).
- **Authoring & review:** need nothing from an org — done by hand against the grammar in `references/`. No local scripts or external tools are required.
- **Org reads & native compilation:** require the Data 360 MCP server (its `search` / `payload_examples` / `execute` tools), connected and bound to the intended org. The MCP server signs requests with session-bound credentials, so this skill never handles tokens, org aliases, or instance URLs.
- **Preview gating:** the context-pack-definition capability may be Preview/pilot-gated. An org with Data Cloud and Agentforce can still report the definition endpoints as unavailable. Treat the read-only list probe as the real test of access.

## Validation & Evals

- `references/validation.md` records the dated, bounded native-compilation evidence (one org, v68.0) and its proof boundaries. It establishes that house-style packs compile natively; it does **not** establish runtime retrieval, SQL correctness, or owner isolation.
- `evals/` contains 12 tiered cases (golden_path 5 / edge_case 5 / destructive 2), a 14-metric rubric with a 7.0/10 ship gate, and a baseline marked **unmeasured** (no fabricated scores). Cases 1–6 and 12 run without an org; the rest require the Data 360 MCP server bound to a provisioned org (see `evals/env-prereqs.yaml`).

## Troubleshooting

**List op returns a permission error**
- The MCP-bound user lacks the `context-pack-definitions` permission. Stop before any write; ask the org admin for the required permission. Deliver the hand-checked `.md`.

**List op reports unavailable/not-found while identity and dataspace succeed**
- The feature is not enabled on this org/version (Preview/pilot gating). Report it plainly and deliver the hand-checked `.md` with no native claim. Do not re-route around the MCP tool.

**A need fails with `WAII_ERROR` / `WAII_NO_SQL`**
- Can be a service/catalog problem, not necessarily the Markdown. Verify the cited sources/fields exist and are enabled before changing Markdown. Diagnose one need at a time in separate drafts.

**A search need won't retrieve**
- Confirm the cited `*_index__dlm` index actually has chunks; a by-hand review cannot see that. Search is relevance retrieval, not an access-control filter.

See `references/native-validation.md` for the full failure-class catalog.

## Support

- **Main workflow:** see `SKILL.md`
- **Grammar / house style:** see `references/authoring.md`
- **Worked packs:** see `references/examples.md`
- **Org discovery:** see `references/live-schema-discovery.md`
- **Prerequisites & gating:** see `references/prerequisites.md`

## License

Provided for use with Salesforce Data 360 products.
