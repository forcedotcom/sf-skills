# Dependencies

What this skill needs next to it, how to check for it, and how its voice block format relates to the sibling skills.

## `agentforce-generate` (required to build, migrate or optimize)

The audit and the rewrite both depend on knowing what `.agent` syntax compiles. Phase 5 writes directives into an `.agent` structure, Phase 7 renders them into a deployable file, and Phase 8 publishes it. Without `agentforce-generate`, the rewrite drifts into instructions the platform won't accept.

It ships in the same collection as this skill. Install both with:

```bash
npx skills add forcedotcom/sf-skills
```

### The gate

Run the check yourself as the first tool call of the session. Don't ask the user whether it's installed, and don't take their word for it: check the files.

```bash
# agentforce-generate-resolver
# Set SKILL_DIR to this skill's own folder (the one holding this SKILL.md).
SKILL_DIR="${SKILL_DIR:-.}"
AGENTFORCE_GENERATE_SKILL=""
for candidate in \
    "$SKILL_DIR/../agentforce-generate/SKILL.md" \
    "$PWD/.agents/skills/agentforce-generate/SKILL.md" \
    "$HOME/.agents/skills/agentforce-generate/SKILL.md" \
    "$PWD/.claude/skills/agentforce-generate/SKILL.md" \
    "$HOME/.claude/skills/agentforce-generate/SKILL.md"
do
    if [ -f "$candidate" ]; then
        AGENTFORCE_GENERATE_SKILL="$candidate"
        break
    fi
done

if [ -z "$AGENTFORCE_GENERATE_SKILL" ]; then
    exit 1
fi
printf '%s\n' "$AGENTFORCE_GENERATE_SKILL"
```

The first candidate is the sibling folder in the same install, which is where it lives when both skills came from the same collection. If your harness keeps skills elsewhere, look for `agentforce-generate/SKILL.md` next to this skill's folder. A skill that's installed but not listed among the skills the model can call still counts: the file on disk is what matters.

**Found:** go on, with at most one short line.

**Not found:** stop and say this, then do nothing else:

```text
This skill needs `agentforce-generate` to build, migrate or optimize an agent,
and I couldn't find it next to this skill or under `.agents/skills/` or
`.claude/skills/`. Install it with:

    npx skills add forcedotcom/sf-skills

Then ask me again.
```

You can help with install problems (paths, permissions, `npx` not found, network), but don't start Phase 1 or ask for the Script until the file exists. When the user says it's installed, run the check again.

**Exceptions:**

- **Brief-only requests** skip the gate: no `.agent` is read or written.
- **Design mode** runs the check but doesn't stop on a miss. Report it in one line ("`agentforce-generate` not found; you'll need it to build from this bundle"), add it to the D7 hand-back, and go on. The gate is hard again the moment the user asks to build, migrate or optimize.

## The offline validator (Phase 7)

Phase 7 needs a local build of the open-source Agent Script compiler ([salesforce/agentscript](https://github.com/salesforce/agentscript)) at `$AGENTSCRIPT_HOME`. It's the user's own build, set up once; see `offline-validator-setup.md`. The shipped runner `scripts/validate-agent.mjs` loads it and nothing else.

## Optional companions

- **`agentforce-persona-generate`** designs the character. When a completed Persona exists (`persona-handoff.json` and/or `persona.md`), this skill takes it as the character contract. If the source has no coherent character, recommend running it before Phase 4.
- **`agentforce-test`** runs test specs after deploy; the V1 review checklist's pilot-testing section is what it runs.
- **`agentforce-observe`** reads production session traces. In optimize mode with an agent already live, the audit can ground itself in real conversations instead of the instructions alone.
- **Structure docs.** If you have a design of the agent's subagents and actions (`subagents.yaml`, `actions.yaml` or similar), read it in design mode for real subagent and action names. If not, the design bundle proposes a structure.

## V1 and V2 voice blocks coexist

Agent Script has two formats for the `modality voice:` block: V1 (flat keys such as `voice_id`, `inbound_keywords`, `pronunciation_dict`) and V2 (nested `inbound:` / `outbound:`). The compiler accepts either, but never both in one block.

- Sibling skills such as `agentforce-generate` and `service-agentforce-channel-configure` may emit the flat V1 block. That's valid, and a V1 block nobody touches can stay.
- This skill reads both formats. Whenever it writes to a voice block, it writes V2, and if the block was V1 it migrates the whole block (H03, "Migrating a V1 block").
- It never mixes formats in one block. A mixed block fails to compile and blocks save (Z09, E008).
