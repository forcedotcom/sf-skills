# Prerequisites and access checklist

Managing ACE agents touches the org for every operation (there is no offline mode). All
checks and calls go through the **Data 360 MCP server**, never raw `sf`/CLI calls or
hand-rolled HTTP. Verify; do not assume or invent.

## The MCP facade is the only transport

All org operations use the Data 360 MCP server's three facade tools. The configured server
name varies by client and environment, so use the bare facade names rather than inventing a
prefix:

- **`search`** — discover the agent / data-space / context-pack operations by intent.
- **`payload_examples`** — retrieve the live input schema and example for a `d360_*` op.
- **`execute`** — invoke the underlying `d360_*` op.

The MCP server signs every request with its session-bound credentials. This skill therefore
never handles tokens, org aliases, instance URLs, or OAuth flows, and never constructs a
`/services/data/...` path. If an operation this skill expects is not surfaced by
`search`/`payload_examples`, treat the capability as unavailable rather than falling back to
the CLI.

## What you must have before touching an org

| # | Requirement | How to confirm (through the MCP server) |
|---|---|---|
| 1 | The Data 360 MCP server is connected | The facade tools (`search`/`payload_examples`/`execute`) are available in this session |
| 2 | You are on the right org | **In-org runtime (coworker/Hive/Agentforce): the MCP binding is the execution org — use it, do not ask the customer to confirm.** Only when the user named a specific org that could differ: run a read-only identity op; the returned org id's first 15 chars match the org they named |
| 3 | Data Cloud enabled with at least one data space | A dataspace-list op returns a space (empty/failed → Data Cloud not enabled) |
| 4 | The agentic ACE capability is reachable | The agent-list op returns (not a permission error, not an unavailable/not-found response) |
| 5 | The user holds agent-setup and Data Cloud app access | The agent-list / get op returns rather than a permission error (403-class) |

The MCP-bound user — not "the org" in the abstract — must hold items 4–5. If any is missing,
the fix is an org admin granting access (or pointing the MCP server at the right org), not
this skill minting access or widening scopes.

## Read-only preflight probe

All reads; nothing here writes. Run each through `execute` after confirming the exact op
name/shape with `search` and `payload_examples`:

1. **Identity** — an identity/tenant op (only needed to disambiguate a user-named org; see
   item 2). In an in-org runtime the binding is the execution org, so you do not ask the
   customer to confirm it.
2. **Dataspaces** — a dataspace-list op; confirm at least one space (and the target space,
   when one is named) is present.
3. **Agents** — the agent-list op; a successful return is the practical proof the MCP-bound
   user/org can reach the ACE API, and it is the uniqueness source for create.

## Reading a probe result

- **Agent-list returns** — the user/org can reach the ACE API. Proceed.
- **Permission error** — missing agent-setup / Data Cloud app access (item 5). Stop before
  any write; ask the admin for the required permission; do not re-route around the MCP tool.
- **Not-found / unavailable on the agent-list op while identity and the dataspace list
  succeed** — the feature is likely not enabled on this org or API version (Preview/pilot
  gating). State it plainly; do not try to reach it by hand-constructing Connect paths.
- **Dataspace list empty or failed** — Data Cloud or the dataspace is not set up (item 3).
  Fix that first.

## What "Preview availability remains org-dependent" means

The agentic ACE API can be gated. An org with Data Cloud can still report the agent/context
endpoints as unavailable (a not-found/not-allowed response surfaced through the MCP tool) if
the capability is not switched on for that org or API version. Enablement is an
org/feature-owner action, outside this skill. Never convert a gated unavailable response
into "bad input", and never reach the feature by hand-constructing Connect paths outside the
MCP facade — report it as a prerequisite not yet met.

## Report a failed prerequisite honestly

When a prerequisite is missing, say which one and what the user must do (sign in, ask an
admin for access, enable the feature). Do not imply an agent was created, updated, deleted,
or associated in an org you could not reach.
