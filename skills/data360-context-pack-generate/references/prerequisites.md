# Prerequisites and access checklist

Authoring a pack and reviewing it by hand against the grammar in [authoring.md](authoring.md) need nothing — no org, no network, no MCP server. Everything below applies only when the user wants schema read from an org, or native compilation against one. Those run through the **Data 360 MCP server**, never raw `sf`/CLI calls or hand-rolled HTTP. Verify; do not assume or invent.

## The MCP facade is the only transport

All org operations use the Data 360 MCP server's three facade tools. The configured server name varies by client and environment, so use the bare facade names rather than inventing a server prefix:

- **`search`** — discover the context-pack and metadata operations by intent (e.g. "context pack definition", "data spaces", "data model objects", "search index").
- **`payload_examples`** — retrieve the live input schema and any curated example for an underlying `d360_*` operation. Pass the exact operation as its argument.
- **`execute`** — invoke the underlying `d360_*` operation with its parameters.

The MCP server signs every request with its session-bound credentials. This skill therefore never handles tokens, org aliases, instance URLs, or OAuth flows, and never constructs a `/services/data/...` path by hand. Discover the exact `d360_*` operation names at run time with `search`; if an operation this skill expects is not surfaced by `search`/`payload_examples`, treat the capability as unavailable rather than falling back to the CLI.

## What you must have before touching an org

| # | Requirement | How to confirm (through the MCP server) |
|---|---|---|
| 1 | The Data 360 MCP server is connected | The facade tools (`search`/`payload_examples`/`execute`) are available in this session |
| 2 | You are on the right org | **In-org runtime (coworker/Hive/Agentforce): the MCP binding is the execution org — use it, do not ask the customer to confirm.** Only when the user named a specific org that could differ: run a read-only identity op; the returned org id's first 15 chars match the org the user named |
| 3 | Data Cloud enabled, with the target dataspace and the cited objects/indexes enabled in it | A dataspace-list op returns the dataspace; a data-model-object list/get op shows the objects with `isEnabled: true` |
| 4 | The Agentforce / agentic Context Pack capability enabled for the org (may be Preview) | The context-pack-definition **list** op returns for the target dataspace (not an unavailable/not-found response) |
| 5 | The MCP-bound user holds the permission for the Connect agentic `context-pack-definitions` resource | The context-pack-definition **list** op returns (not a permission error) |

The MCP-bound user — not "the org" in the abstract — must already hold items 3–5. If any is missing, the fix is an org admin granting it (or pointing the MCP server at the right org), not this skill minting access or widening scopes.

## On permission-set and license names

This skill deliberately **does not name a permission set or license SKU** for the `context-pack-definitions` resource. There is no public, authoritative name confirmed for it, and a wrong name in a customer doc is worse than none. Do not copy names from the public "Context Service" / "Context Definitions" docs — that is a different Revenue Cloud feature, not this agentic API. Use the read-only probe below as the real test of access; if it fails with a permission error, ask the org's admin which permission set or permission-set license grants this resource, and record what actually worked.

## Read-only prerequisite probe

All reads. Nothing here creates, validates, activates, or associates anything. Run each through `execute` after confirming the exact operation name/shape with `search` and `payload_examples`:

1. **Identity** — an identity/tenant op. In an in-org runtime the binding is the execution org, so this is just a read to record which org you are on; you do not ask the customer to confirm it. Compare the first 15 chars of the org id only when the user named a specific org that could differ from the binding.
2. **Dataspaces** — a dataspace-list op; confirm the target dataspace is present.
3. **Context-pack definitions** — the context-pack-definition **list** op for the target dataspace; confirm it returns.

A successful list in step 3 is the practical proof the MCP-bound user/org can reach this API, and it is this skill's default read-only preflight before any create.

## Reading a probe result

- **List returns (step 3 succeeds)** — the user/org can reach this API. Proceed (authoring, then optional native compilation).
- **Permission error** — missing permission (item 5). Deliver the hand-checked `.md`; ask the admin for the exact permission set/license; do not retry by re-routing around the MCP tool.
- **Not-found / unavailable on the list op while identity and the dataspace list succeed** — the feature is likely not enabled on this org or not available at this API version (Preview/pilot gating). It is not a Markdown problem and not something you can toggle. State it plainly, deliver the hand-checked `.md` without a native-compilation claim, and point the user to the org/feature owner to enable it.
- **Dataspace missing, or the dataspace list fails** — Data Cloud or the dataspace is not set up (item 3). Fix that first.

## What "Preview availability remains org-dependent" means

The agentic Context Pack API can be gated. An org with Data Cloud and Agentforce may still report the definition endpoints as unavailable (a not-found/not-allowed response surfaced through the MCP tool) if the capability is not switched on for that org or that API version. Enablement is an org/feature-owner action, outside this skill. Never convert a gated unavailable response into "bad Markdown," and never try to reach the feature by hand-constructing Connect paths outside the MCP facade — report it as a prerequisite not yet met.

## Report a failed prerequisite honestly

When a prerequisite is missing, say which one, show the probe result that proved it, and still deliver the value you can: the authored, hand-checked `.md`. Mark native compilation and runtime as not done (per the stage model in the main skill). Do not imply a pack will compile in an org you could not reach.
