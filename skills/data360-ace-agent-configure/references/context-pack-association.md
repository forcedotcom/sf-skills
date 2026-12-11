# Attach a context pack — full procedure

The detailed procedure for [Attach a context pack](../SKILL.md#attach-a-context-pack).
Find, compare, choose, and attach an active context pack to an agent, then verify both sides.

**Use exactly one write op: `d360_agent_context_pack_definition_associations_replace`** (alias
`d360_agent_associations_replace`). It is **full desired state — it replaces the whole set and
does not append.** So you must **read the current associations first and send them back plus the
new pack**, or the ones you omit are detached. Read with
`d360_agent_context_pack_definition_associations_get` (alias `d360_agent_associations_get`). Do
**not** use any other attach/associate op for this — with several available it is easy to write
to the wrong one, which silently takes no effect.

**This op is the single lever for *every* association change — attaching a pack, detaching one,
and setting or clearing the starter (`initialContextPack`) are all one full-desired-state
replace.** So treat every such change as a write, and **re-read with
`..._associations_get` immediately before you build the desired set and again immediately after
the replace returns** — on the *same* turn, every time, including a quick follow-up like "now
also add X," "drop Y," or "mark Z as the starter." A read is cheap; a prior turn's list is stale
the instant any replace runs. **Never answer "what is attached / which is the starter" from a
list you showed earlier in the conversation — a write may have changed it; call
`..._associations_get` and answer from the fresh result.** This overrides the general "reuse
verified conversation state" guidance ([behavior-contract.md](behavior-contract.md) §2)
for association state specifically.

1. **Resolve and get the agent.** Not-found → hand off to [Create an agent](../SKILL.md#create-an-agent).
   `ERROR` → surface it and send the user to [Enable context and memory](../SKILL.md#enable-context-and-memory)
   first; do not attach to an agent that is not `ACTIVE` (unless the admin explicitly accepts
   attaching while `PROCESSING`).
2. **Check what's already attached — always, with a fresh GET, before any replace.** Call
   `d360_agent_context_pack_definition_associations_get` to read the current set (cross-check with
   the agent's `associatedContextPacks[]`). This is mandatory on **every** association turn — the
   first attach *and* each later "add another," "detach one," or "make this the starter" — because
   the replace op overwrites the list, so you need the *current live* set to carry forward and you
   cannot trust the set you built or displayed on an earlier turn. If the user asked "does this
   agent already have an appropriate pack / which one is the starter," answer from **this fresh
   read**, not from memory, and stop if the answer is yes-and-sufficient.
3. **Find candidates, then filter to this agent by its *effective* Profile DMO.** List context
   pack definitions for the agent's data space, then **filter client-side to the packs this agent
   can actually use**. A context-pack definition is grounded to exactly one **Profile DMO** (the
   context-pack side is singular). The agent does **not** always carry a usable `profileDmos` set —
   a User Agent carries none, and an Enterprise agent registered with None carries none — so the
   filter keys off an **effective Profile DMO derived from the agent's type**, not off the raw
   stored `profileDmos`. Derive the effective DMO first, then keep a pack only when it is in the
   agent's data space **and** its single Profile DMO matches that effective DMO:

   | Agent | Effective Profile DMO to match packs against |
   |-------|----------------------------------------------|
   | **User Agent** (`agentType = USER_AGENT`) | the **User** profile DMO (`*User__dlm`) |
   | **Enterprise Agent**, no unified profile DMO selected (empty/omitted `profileDmos`) | the base **Individual** profile DMO (`*Individual__dlm`) |
   | **Enterprise Agent**, a unified profile DMO selected | that **specific unified Individual** DMO (the exact `profileDmos[].name`) |

   **Match on the DMO family/suffix, not a hardcoded API name** — DMOs are prefixed per data space
   (`ssot__User__dlm` in `default`, `aix_User__dlm` in a custom space), so compare the trailing DMO
   type the same way the Real-Time Data Graph split does (see
   [connect-api-spec.md](connect-api-spec.md)). For the User case match the `User__dlm`
   suffix; for Enterprise+None match the base `Individual__dlm` suffix; for Enterprise+unified match
   the exact unified DMO name the agent carries. The platform does not return a pre-filtered list, so
   **fetch all packs in the data space and do this effective-Profile-DMO match in this skill** before
   showing them.

   Present the surviving candidates as a short labeled list — name, label, status, data space,
   **Profile DMO**, purpose/description, and source coverage (which data needs compiled `Success`).
   **Only `Active` packs are attachable**; show status honestly. There is **no Connect
   `isRecommended`/ranking** — compare client-side on effective-Profile-DMO match, status, and
   description/data-need fit, and explain *why* each is a good match; never invent a recommendation
   badge. Filter further client-side if the user typed a term.
   - A pack in the data space whose Profile DMO does **not** match the agent's effective Profile DMO
     is **not a candidate** — exclude it. If the user names such a pack explicitly, say plainly that
     it is grounded to a different Profile DMO than the agent's effective one (e.g. an `Individual`
     pack named for a User Agent, which needs a `User` pack) and so cannot be attached, rather than
     attaching a mismatch.
   - Empty candidate list (no pack matches the agent's data space **and** effective Profile DMO), or
     no matching `Active` pack fits → the pack must be authored/activated first against the agent's
     effective Profile DMO. Hand off to `sf-d360-context-pack-author` (tell it which Profile DMO to
     ground to — User, base Individual, or the named unified Individual), then return here to attach.
     Do not fabricate a pack and do not relax the Profile-DMO filter to pad the list.
4. **Let the user choose**, then show the chosen pack's purpose, status, data space, and source
   coverage for confirmation.
5. **Merge, don't replace blindly.** Combine the current association set with the user's pick
   into the full desired set. Show the final set and confirm. Designate `initialContextPack`
   only if the user wants one preloaded into the session.
6. `execute` **`d360_agent_context_pack_definition_associations_replace`** with the full
   `contextPackNames` set — the current packs from step 2 **plus** the new pick (plus
   `initialContextPack` when designated). Because this replaces the whole list, sending only the
   new pack would detach the rest; send the complete desired set.
7. **Verify both sides with a fresh read — after *every* replace, not just the first attach.**
   Re-read with `d360_agent_context_pack_definition_associations_get`, plus the agent's
   `associatedContextPacks[]` *and* the pack's `associatedAgents[]`; confirm each lists the other
   (and, when set, that `initialContextPack` is the pack the user named). For a detach, confirm the
   pack is **gone** from both sides. Report the resulting state from this read — never from the
   desired set you sent, which is what you *asked* for, not what the service stored.
8. **Retrieval test.** If the user asks to "run a representative retrieval test," state plainly
   that a live ACE retrieval test has **no Connect/MCP surface** — route them to the Data 360
   Agent Setup UI to test the conversation. You may offer the supported proxy (the pack's data
   needs compiled `Success`) as evidence the context resolves, but do not present it as a
   retrieval test with returned context, latency, or errors, and do not claim to have run one.
