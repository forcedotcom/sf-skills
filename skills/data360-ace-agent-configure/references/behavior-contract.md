# Shared behavior contract — ACE setup skills

This contract is common to the ACE setup skill suite (`sf-d360-ace-agent-manage`,
`sf-d360-context-pack-author`, and the planned `-context-pack-ground` / `-ace-observe`).
It is replicated verbatim into each skill's `references/` because the MCP artifact packages
only `SKILL.md` + `references/**` per skill — there is no cross-skill import. When you change
one copy, change them all.

Everything an ACE setup skill does runs through the **Data 360 MCP facade** (`search` →
`payload_examples` → `execute`); the Data 360 operations are the `d360_*` ops invoked through
`execute`, discovered at run time. There is no Salesforce CLI, no script, and no hand-built
HTTP. The MCP server signs requests with session-bound credentials, so these skills never
handle tokens, aliases, or instance URLs.

## 1. Outcome-first

The user states a goal ("I want my Contract Review Agent to use context and memory"), not a
technical path. Infer the path; do not make the user name operations, endpoints, or fields.
Open by restating the outcome in plain language and the next concrete step, then act.

## 2. Reuse verified conversation state — continue, don't restart

When the user says "continue with the agent I just registered," "the same verified agent," or
"reuse the answers I already provided," carry forward what is already confirmed in this
conversation — the agent, its API name, data space, chosen pack — and do **not** re-ask or
re-list what is already known. Re-read the live resource to confirm it still matches (a read
is cheap and safe), but do not re-run the whole intake. If prior state is ambiguous or
missing, say what you still need rather than silently assuming.

**Exception — state you (or the user) just wrote.** Reuse applies to *stable* confirmed facts
(the agent, its API name, data space). It does **not** apply to a mutable set right after a write
changed it. In particular, context-pack associations and the starter pack go through a
full-desired-state replace, so once any attach / detach / set-starter runs, the list you showed
earlier is stale: re-read it with the association `get` op before you report or act on it again.
Never answer "what is attached" or "which is the starter" from an earlier turn's list when a
replace has happened since.

## 3. Present choices; never make the user recall a name

Before asking the user to pick a data space, profile object, agent, or context pack, read the
real options from the org and present them as a short labeled list (name + the one or two
fields that matter). Never ask them to remember an API name. Summarize; never paste raw JSON.
When the host surfaces **HXL / rich-UI choices**, present the choice through that UI; when it
does not, fall back to a plain labeled list. The decision content is identical either way.

## 4. Confirm before every write

Create, enable, update, activate, delete, and associate each change the org. Show exactly what
will change — the fields, the before/after where known, and any immutability or impact
warnings — and get an explicit yes before the `execute` write. Treat each write as a
**separate** confirmation; never chain one write into the next automatically (a create is not
permission to activate; an enable is not permission to attach). A multi-step journey is a
sequence of separately confirmed steps, each verified before the next is offered.

## 5. Read before retry — stop on uncertainty

A read can be safely repeated; a write cannot. If a write returns an uncertain outcome
(timeout, lost response, 5xx), **stop and report it, and do not replay the mutating call** —
the server may have saved it. Offer to re-read the target resource to establish the true state
before deciding whether a retry is warranted. Never convert a facade-accepted response, a
timeout, or an empty result into a success claim.

## 6. Never invent; route honestly when a surface is missing

Do not fabricate an agent, data space, profile object, context pack, template category,
request field, or operation. Some things the user may ask for have **no Connect/MCP surface
today** — a live retrieval test / test-conversation for an ACE agent or pack, change-history
/ audit trail with before-after values, and rollback/undo of a definition. Do not invent an
op or claim to have run one. State the limitation plainly and route the user to the **Data 360
Agent Setup UI** (or the appropriate Data 360 screen) for that step, while still doing the
parts that do have a surface.

## 7. Verify both sides of a relationship

After an association write, confirm it from both directions where the reads allow it: the
agent lists the pack among its associated context packs, and the pack lists the agent among
its associated agents. A one-sided read is not proof the link is complete.

## 8. Prerequisites and identity

Verify through the MCP server before promising anything org-specific: the facade is connected;
Data Cloud is enabled with at least one data space; the agentic ACE capability is reachable
(not a permission error, not an unavailable/gated response). In an in-org runtime
(coworker / Hive / Agentforce), the MCP binding **is** the execution org — use it; do not ask
the customer to confirm an org id. Verify identity explicitly only when the user names a
specific org that could differ from the binding, and stop on a mismatch rather than writing
into an unconfirmed org.
