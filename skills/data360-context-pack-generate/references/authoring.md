# Authoring choices and the native parser grammar

You write the Context Pack `.md` by hand and review it against the grammar below. There is no generator or linter; the grammar in this file is the authority, and the "Review checklist" at the end is what you check every pack against before delivering. Worked, ready-to-adapt packs are in [examples.md](examples.md).

Use a narrow purpose: "Explain the recorded status and total of the selected order." State limitations that affect answers, such as no invented delivery promises. Avoid implementation narratives, authentication setup, and framework code inside the pack.

Write each need as a natural-language business request, not pseudo-SQL. The need body is the request handed to the text-to-SQL translator and read by humans reviewing the pack, so describe the data in business terms: what to return, for whom, and which conditions matter. Keep the verified objects/fields you recorded (as notes outside the pack) to ground your review, and do not restate them inside the pack — no raw `__dlm`/`__c` object/field dumps in the Markdown. Prefer business labels over raw API names, natural conditions over operators, and a described relationship over an explicit join.

Do not write a `## Business Concept Scope` section. The native parser accepts it, but it just restates object/field API names and reintroduces the pseudo-SQL content this house style removes from needs. Rely on your own notes for grounding and on the needs' business wording plus the org's semantic model for native grounding; confirm grounding by live compile. (If you are reviewing an existing pack that has the section, that is why it exists — you are not required to keep it.)

Avoid (pseudo-SQL): `Retrieve records from PersonPolicyEnrollment__dlm whose status__c equals :owner_id, joined to Policy__dlm where Policy__dlm.policyid__c equals PersonPolicyEnrollment__dlm.policyid__c. Return enrollmentid__c, coveragetier__c, effectivedate__c. Sort by effectivedate__c descending.`

Prefer (business language): `Return the active plan enrollments for :owner_id, including plan name, coverage tier, enrollment status, and effective date, most recent first. Include only enrollments that are active and effective now. Return no records when none match.`

Both bind `:owner_id` and both can be grounded to the same objects, but the second reads as a requirement and lets the translator and the org's semantic model map concepts to objects. Keep selectors as `:name` parameters, keep `Limit:`, and keep the "return nothing when no match" clause. A member ID plus record ID can express a lookup constraint; it does not prove the caller is authorized for that member. The runtime must bind identity and authorized selectors independently.

Even for a simple single-object lookup, write the need as a readable business request rather than a terse `Retrieve records from <object> whose <field> equals :<param>…` sentence. The terse form is acceptable for the narrowest one-object case, but for anything a reader would describe in business terms (multiple sources, a relationship, a time window, a status rule), use the business-language style above. Do not ship raw `__dlm`/`__c` names and `equals`/`joined to … where` as the need prose when a business phrasing conveys the same requirement.

For search, identify a catalog search-index object that actually exists. A guide DMO, source document, or SQL generation failure is not evidence that an index exists. Describe the evidence to return and its cap; verify metadata filters and actual grounding at runtime. Do not fabricate source/citation field names.

For built-ins, write `Messages` and `ConversationSummary` as natural language. Both compiled in live testing. `Insights` wording failed native validation in the tested org; investigate it separately against the target version before offering a memory template. Their runtime availability depends on conversation/owner state. A successful compile does not imply any messages or memory exist.

Brace macros (`{preferences}`, `{facts}`, `{summary}`, `{messages}`, `{memory}`) are what the core platform's default starter Context Pack uses, so they do work in the platform. But they are **not** a construct of the markdown grammar: that parser has no brace handling, so a need body of `{summary}` is stored as a query need whose request text is the literal `{summary}` and is resolved downstream (see "Brace macros are not a parser construct" below). Author them the way the starter pack does — one macro per `### <name>`, with a `Limit:` — if you want that starter-pack behavior, but treat them as request content: the grammar does not define them, and you must verify they resolve to memory on the target org and API version.

## Need design

Choose the smallest set of needs that answers the business question. Each need has a unique, API-safe name and a sensible integer `Limit:`. When the request requires the same scope on every record source — for example `:member_id` and `:record_id` for a selected-record pack — enforce that selector on **every** structured need, not just somewhere in the pack. This is not an authorization policy; it is a scoping convention you must check need by need.

- **Structured record lookup:** name the business entity, the selectors as `:name` parameters, the fields to return (in business terms), ordering when the task depends on latest/top results, and a "return nothing when no match" clause. Author range predicates, joins, aggregates and time windows directly as business language — do not reduce them to `equals`/`joined to … where`.
- **Built-in memory:** `Messages` or `ConversationSummary` only. No business parameters unless another need uses them. Built-ins use the authenticated owner / current conversation.
- **Search:** cite a real search-index object and a declared `:query` parameter. This expresses relevance search only, not a verified ACL filter.

Record the verified objects/fields (exact API names, org id, dataspace, when read) as notes **outside** the pack. For native compilation the dataspace must match the dataspace you target through the Data 360 MCP server; refresh stale schema before native tests. For search, separately establish that the object is a real index before citing it.

Directly authored files can use additional sections when justified; the house style below is the common shape, not every accepted native syntax. If a pack needs a format the house style does not cover, author it to the native contract and confirm by live compile — do not change the user's meaning to fit the house style.

## Native parser grammar

The rules below are the authority for authoring and review. Two layers apply:

- **Native contract** — what the md→json parser enforces (a 400 when violated). Verified against `ContextPackMarkdownParser` on 2026-11-11; the parser source is internal provenance, not something a customer must open. Re-verify by live compile if a newer API version behaves differently.
- **House style** — the stricter shape every `.md` this skill produces must follow. The native parser tolerates some sloppiness (multiple `# ` lines, needs scattered outside any wrapper, non-identifier need names); this skill does not emit those. Where the two layers differ, author to house style — it always satisfies the native contract.

**House style, required for every file this skill creates:**
- Exactly one `# <id>` H1. (The parser ignores extra H1s; house style forbids them — do not write more than one.)
- All `### <name>` needs under a single `## Data Needs` section, in this order: `# <id>`, `## Purpose`, `## Data Needs` with its needs, then optional `## Business Definitions`, then optional `## Parameters`. (The parser finds needs anywhere and ignores the `## Data Needs` header itself; house style requires needs to live under it — keep them there.) `## Business Definitions` is the Context Pack UI's free-text terms section and is fine to include; do not add a `## Business Concept Scope` section — see above.
- Unique, API-safe need names (`^[A-Za-z][A-Za-z0-9_]{0,127}$`).

### Document structure
- Lines are split on `\n`, `\r\n`, or `\r`, and each line is stripped before header matching.
- Header routing, checked in this order: a line starting `### ` opens a data need; `## ` opens a section; `# ` sets the pack id. Any other line is body text for whatever is currently open — the current need, else `## Purpose`, else `## Parameters`, else `## Business Concept Scope`. `## Business Definitions` is an unknown section to the parser, so it is ignored for routing and survives only in the stored raw markdown (see its section below).
- Section names are matched case-insensitively (`## purpose` works). Unknown `##` sections are ignored.
- Native: the parser ignores the `## Data Needs` header itself and finds needs by `### ` appearing anywhere. House style: put every `### ` need under one `## Data Needs` section.

### `# <id>` — required, exactly one
- Must match `^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$` (alphanumeric start, then letters/digits/`_`/`-`, 128 chars max).
- House style: exactly one H1 per file. Native: the parser takes the first `# ` and ignores later ones, but this skill writes only one.

### `## Purpose` — required
- Its body is the pack description. Empty body → 400. Over 2000 characters → 400.

### `### <name>` data needs — 1 to 20 required
- Fewer than 1 or more than 20 → 400. A `### ` with no heading text → 400.
- The parser does **not** require need names to be unique or to match an identifier charset. (House style: need names must be unique, API-safe identifiers.)
- A need is a BUILTIN need if its body contains a `Builtin:` line; otherwise it is a QUERY need.

### Need body lines
- `Builtin: <kind>` (label case-insensitive): marks a builtin need. `<kind>` is passed through verbatim and validated downstream against the `DataNeedBuiltin` enum — an unknown kind → 400. A builtin need carries no request and no parameters, but may still carry a `Limit:`. This skill writes built-ins as natural language instead (see examples).
- `Limit: <value>` (label case-insensitive): the result count cap (`maxItems`).
  - **House style: write `Limit: <n>` — a bare integer and nothing else** (`Limit: 20`, not `Limit: up to 20`). Do not add `up to`, `max`, `approximately`, a range, or any other prose around the number.
  - The parser reads the count as the first run of digits, so `Limit: up to 3` *parses* to 3 — but that tolerance is a parser fact, **not** a license to author it that way. Always emit the bare integer.
  - A decimal count (`Limit: 1.5`) → 400. A `Limit:` with no digits (`Limit: many`) → 400. A count above 2,147,483,647 → 400.
  - A size-style value (`32 KB`, `1.5 KB`, `2 MB`, `… byte`; units kb/kib/kilobyte/mb/mib/megabyte/gb/gib/gigabyte/byte, case-insensitive) is **ignored**, not a cap. Size caps are no longer honored — use an integer item count.
- Every other line is QUERY request text.

### Query needs
- The request is all non-`Builtin:`/`Limit:` body lines joined. Empty request → 400. Over 4096 characters → 400.
- A declared parameter attaches to a query need only when the request references it as `:name`: the `:` must not be preceded by a letter, digit, `_`, `:`, or `/`, and the `name` must not be followed by a letter, digit, or `_`. So `10:30`, `https://host`, and a bare word do not attach a parameter. Builtin needs never receive parameters.

### `## Parameters` — optional
- A single list; each item is `- name: description` (a leading `-` or `*` bullet is optional).
- `name` must match `^[A-Za-z_][A-Za-z0-9_]*$` — it becomes a `:name` SQL bind. Otherwise 400.
- `- name {profile}: description` marks the session owner. At most one `{profile}` in the whole pack (a second → 400); any marker other than `{profile}` → 400. The `{profile}` token is stripped before translation. Write it directly when the pack should scope to the signed-in user.
- A line with no colon, or a blank name before the colon → 400.

### `## Business Definitions` — optional, free-text, emitted by the Context Pack UI
- **What it is for:** the terms and relationships that tell the agent what your business words mean. Define the business vocabulary behind the data needs — what "spouse", "coverage tier", or "active enrollment" means, and how your concepts relate (e.g. "a contract has a counterparty") — so the agent reads the needs the way the business intends.
- **Who provides it:** the customer may give these definitions in plain English; otherwise infer candidates from the use case and propose them for review. It is optional — omit the section entirely if there is nothing worth defining.
- **Grammar:** the official Context Pack editor serializes its "Business Definitions (Optional)" field as a `## Business Definitions` section whose body is a plain markdown bullet list — one free-text definition per item: `- <definition>` (for example `- Active enrollment means a coverage record that is currently effective and not cancelled.`). It is **free text**, not a `term: definition` or `Object: Field` grammar — write each item as a short business sentence. This is how the UI (`agentic-context-engine-ui` `contextPackMarkdown.ts`) writes and reads it, verified 2026-11-18.
- Keep items business-level: say what a term or relationship means, not which objects/fields back it. Object/field API names belong in your grounding notes, not here.
- **The backend parser does not currently extract this section.** It is an unknown `##` section to the markdown→json parser (which handles only Purpose, Parameters, and Business Concept Scope), so it is ignored for parsing and survives only inside the verbatim raw markdown the platform stores and the UI round-trips. Treat it as author/reader-facing context, not as something compiled into a structured need or a grounding constraint; verify any behavioral effect on the target org and version rather than assuming it.
- It is distinct from `## Business Concept Scope` below (which this skill does not emit): that section is an `Object` / `Object: Field, Field` ontology grammar, while Business Definitions is free-text business terms. Do not merge the two or restate catalog object/field API names here.

### `## Business Concept Scope` — recognized by the parser, but this skill does not emit it
- Grammar (for reading existing packs): a single list; each item is `- Object` or `- Object: Field, Field` (comma-separated fields; blank fields skipped).
- House style: do not write this section. It duplicates your grounding notes and reintroduces raw API names into the pack. Keep grounding in your notes; see the "Do not write a `## Business Concept Scope` section" note above.

### Brace macros are not a parser construct
- `{preferences}`, `{facts}`, `{summary}`, `{messages}`, `{memory}` are **not** recognized by this markdown parser. A need body containing one (with no `Builtin:` line) parses as a QUERY need whose request text is that literal string. The platform's default starter Context Pack uses them, so they are interpreted by a downstream resolver/translation — or seeded via the developer create path — not by this md→json grammar. Author them the way the starter pack does if you want that behavior, but treat them as request content: verify they resolve on the target org, and do not expect this grammar to define that a macro yields memory.

## Review checklist

Before delivering, read the pack once against the grammar above and confirm:

- [ ] Exactly one `# <id>` H1, matching `^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$`.
- [ ] A non-empty `## Purpose` under 2000 characters.
- [ ] One `## Data Needs` section with 1–20 `### <name>` needs; optional `## Business Definitions` and then `## Parameters` (if present) come after it.
- [ ] If `## Business Definitions` is present, it is a free-text bullet list of business terms/relationships (not `term: definition` or `Object: Field`, no raw `__dlm`/`__c` names).
- [ ] Every need name is unique and matches `^[A-Za-z][A-Za-z0-9_]{0,127}$`.
- [ ] Each query need has a non-empty request under 4096 characters and a `Limit:` written as a **bare integer** (`Limit: 20`) — no `up to`/`max`/prose, no decimals, no size-style `32 KB`, no non-numeric `many`.
- [ ] Every `:name` used in a need is declared under `## Parameters`; every declared parameter is used.
- [ ] At most one `{profile}` marker, and no other `{...}` marker, in the whole pack.
- [ ] Needs read as business language — no raw `__dlm`/`__c` names or `equals`/`joined to … where` operators in the prose.
- [ ] A required scope selector (when the request needs one) appears on **every** structured need.
- [ ] No `## Business Concept Scope` section.
- [ ] Every cited object/field/search index exists in the schema you verified; search needs cite a real `search_index` object.
- [ ] No credentials, real personal records, internal discussion, or deployment instructions anywhere in the pack.
