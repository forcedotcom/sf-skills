# Build and publish (Phases 7, 7.7, 8)

How to generate a deployable `.agent` from the bundle, check it against an org without changing anything, and publish it as a draft. All three phases are optional, and each one starts only when the developer asks for it.

## Contents

- Phase 7: generate the `.agent`, with self-heal
  - 7.0 Validator setup gate
  - 7.1 Generation strategy
  - 7.2 Z-class lints
  - 7.3 Pattern application and the voice block
  - 7.4 Iteration table
  - 7.5 Final lint, compiled-voice check, side artifacts
  - 7.6 What Phase 7 guarantees
- Phase 7.7: org-side dry-run validate
- Phase 8: publish with self-heal

## Phase 7: generate the `.agent` (self-heal is mandatory)

**Hard rule:** the developer never sees a draft with publish-blocking errors or uncleared Z-class warnings that could have been caught offline. Keep iterating until the file is clean of errors and of every Z-class warning. Z01, Z02, Z04, Z06 and Z07 auto-fix. Z05 auto-fixes and flags each hit `[review needed]`. Z08 auto-fixes and blocks until the replacement line is in. Z09 rewrites a mixed voice block as V2 and blocks until it compiles. Z03 blocks hand-back until the developer resolves it. Other warnings are listed in the hand-back but don't block. This applies to warnings carried in from the source too: the output is cleaner than the input.

### 7.0 Validator setup gate

1. **Validator present.** Check that `$AGENTSCRIPT_HOME/packages/agentforce/dist/index.js` exists (default `~/dev/agentscript`). If not, walk the user through `offline-validator-setup.md` and pause until they confirm.
2. **Build knows V2 voice (blocking).** Run `grep -q voice-version-mixing "$AGENTSCRIPT_HOME/packages/agentforce/dist/index.js"`. No match means the build predates V2 voice support: it compiles a nested `modality voice` block to nothing and can't catch format mixing (Z09). Rebuild at upstream HEAD first.
3. **Use the shipped runner:** `node scripts/validate-agent.mjs <file>` from this skill's folder. It honors `AGENTSCRIPT_HOME`, exits 0 clean / 1 errors / 2 validator not found, and `--dump-voice` prints the compiled voice config (a `PUBLISH BLOCKER` there also exits 1; see 7.5).
4. **Freshness (informational).** The upstream repo has no release tags, so compare commits: `git -C "$AGENTSCRIPT_HOME" rev-parse HEAD` against `git ls-remote https://github.com/salesforce/agentscript main`. More than 30 days behind: suggest a rebuild, don't block. The org can run a release behind the open-source build; where they disagree, the org's compile wins (7.7).

Without the validator, don't skip validation: stop at Phase 6, since the bundle is still useful.

### 7.1 Generation strategy

Start from a clean copy of the source `.agent`, apply changes as small `Edit` batches, validate after every batch, and never let errors pile up. Don't write the file from scratch in one big `Write`: on the same task, the from-scratch path produced about 1,800 errors on its first run, and surgical edits to a clean copy produced none in 14 iterations.

1. Copy the source to `_local/generated/<api_name>.agent`. The original stays untouched.
2. Validate the baseline. Expect 0 errors. Record source-carried warnings in the iteration table; 7.2 clears or surfaces each Z-class one. Baseline errors mean the source was broken: tell the user before going on.
3. Apply the Z-class lints first (7.2).
4. Apply patterns in the Application order (7.3) as small batches.
5. Validate after every batch. On errors, fix that batch before moving on.
6. Cap at 20 iterations. After that, stop and hand back what's left: "I couldn't get this fully clean."

### 7.2 Z-class lints

Run before pattern application, and again at the end. The table of checks, auto-fixes and blocking rules is in `patterns/README.md` ("Z-class lints"); each pattern file has the detail.

- **Z01:** the org rejects descriptions over 255 characters on `config.description`, variable, action, input, output and transition descriptions. Its error names only one field, so run `python3 scripts/check-descriptions.py <file.agent>` to find them all. Only `config.description` may be cut mechanically; rewrite every other description by meaning and keep every condition and prohibition.
- **Z02:** rewrite `^topic\s+\w+:` declarations and `@topic.<Name>` references in one batch; both must flip together.
- **Z03:** surface each duplicate key with its location and both values. No auto-fix: picking the wrong one silently breaks runtime.

### 7.3 Pattern application and the voice block

Apply patterns in the canonical Application order from `patterns/README.md` (H → I → A → per-topic A → D/E/F/G → action progress messages → final C strip). Within a category, batch by location, not by pattern. Use `Edit` for surgical changes; use `Write` only to replace a whole section you can predict is parser-safe (no multi-line quoted strings with embedded dashes).

**H01 goes first.** If the source has `additional_parameter__disable_graph_runtime: True`, strip it as the first edit (E004).

**Write the voice block in V2 only** (H03). If the source block is V1 and this rewrite touches voice, migrate the whole block (H03, "Migrating a V1 block"; Z09).

- **H06:** `additional_configs` with `beepboop_config.max_wait_time_ms: 500` and `speak_up_config` (10000 ms timers and a phrasebook pursuit line).
- **H05:** `inbound.keywords` from the predicted term list. Set `inbound.filler_words_detection` on purpose: `False` or omitted for a clean transcript (the documented default), `True` only where hesitation is signal.
- **H03/H04:** `outbound.persona_id` from the casting record (H09: the catalog ID for the chosen model, not the ElevenLabs `voice_id`), the tuned `outbound.model.parameters`, and any `outbound.pronunciations` (including the agent name and brand from the H08 name block). On v3 only `stability` applies; `speed` and `similarity` are Flash-only; Flash v2.5 takes no pronunciations. With A08 tags, pin `outbound.model.id` to `eleven_v3_conversational` and set `audio_tags: "true"`.

Mark each written value `[review needed]` so a developer tunes it on a real call. Map Persona Tone Flex to situational prosody (P5, A08) without changing its triggers, shift, maximum, hard boundary or reset. Keep values inside compiler ranges (H06, `T-config`).

**Per-topic action declarations are not duplicates.** Each subagent's `actions:` block is scoped: an action referenced in a subagent's instructions must be declared in that subagent's `actions:`. If two subagents call `Check_Postcode`, declare it in both. Removing a "duplicate" breaks publish.

### 7.4 Iteration table

Keep a table to show at hand-back, honest about retries:

```text
Iteration | Errors | Warnings | Info | Notes
--------- | ------ | -------- | ---- | -----
0 (clean) | 0      | 8        | 0    | baseline (7× Z02 topic deprecation, 1× Z03 dup-key)
1         | 0      | 1        | 0    | Z02 rewrite: topic→subagent (declarations + @-refs)
2         | 0      | 0        | 0    | Z03 resolved by developer (kept later occurrence)
3         | 0      | 0        | 0    | H01 + welcome + connection blocks
…
N         | 0      | 0        | 1    | final
```

Errors reach 0 and Z-class warnings reach 0; other warnings are listed.

### 7.5 Final lint, compiled-voice check, side artifacts

1. **Final lint:** Z01 again, Z06–Z08 over every block the skill wrote (J01 guards, I01/I02 checks, after-speech `run` lines, D08 waits), and Z09 over the voice block.
2. **Check the compiled voice config (blocking).** A clean compile doesn't prove the settings arrived (E008). Run `node scripts/validate-agent.mjs --dump-voice _local/generated/<api_name>.agent` and confirm `voice2_config` carries:
   - `outbound.voice_id` (from `persona_id`). A placeholder or a 20-character ElevenLabs ID stops here (the dump prints `PUBLISH BLOCKER` or `CHECK`): don't hand off for publish until the catalog ID is in.
   - `outbound.model.id` and the parameters you wrote (`stability`, and `audio_tags` with A08 tags).
   - every pronunciation (count them: an entry without `type` is dropped) and every keyword.
   - `filler_sentences`, `additional_configs`, and one `languages[]` entry per declared voice locale.

   An untouched V1 block compiles to a flat `voice` object instead; check the same settings there.
3. **Side artifacts:** `pronunciation-dictionary.md` (if H04), `key-term-prompting.md` (if H05), `v1-review-checklist.md` (always) and the vocal identity file (always; update it if tuning changed), each from its skeleton in `assets/`.
4. **`.bundle-meta.xml`** next to the `.agent` in `force-app/main/default/aiAuthoringBundles/<api_name>/` (E006 for case):

   ```xml
   <?xml version="1.0" encoding="UTF-8"?>
   <AiAuthoringBundle xmlns="http://soap.sforce.com/2006/04/metadata">
       <bundleType>AGENT</bundleType>
   </AiAuthoringBundle>
   ```
5. **Sample dialog (optional):** 5–7 voice turns replaying the sample's scenario with the new instructions, as a quick check before publish.

Output:

```text
_local/generated/<api_name>.agent
_local/generated/<api_name>-pronunciation-dictionary.md   (if H04)
_local/generated/<api_name>-key-term-prompting.md         (if H05)
_local/generated/<api_name>-v1-review-checklist.md
_local/generated/<api_name>-vocal-identity.md
force-app/main/default/aiAuthoringBundles/<api_name>/<api_name>.agent
force-app/main/default/aiAuthoringBundles/<api_name>/<api_name>.bundle-meta.xml
```

The bundle copy is what Phase 8 publishes; the `_local/generated/` copy is for diffing and review.

### 7.6 What Phase 7 guarantees

**Guaranteed:** the file passes the offline compiler with 0 errors and 0 Z-class warnings, and its compiled voice config carries every setting the skill wrote. Other warnings are listed.

**Not guaranteed:** that it passes server-side validation against a given org. That catches schema drift (Apex, Flow and prompt-template signatures), missing dependencies and other org-specific issues. Say so at hand-back: "Offline-clean. Server-side and org-specific issues get caught in 7.7 or 8 if you continue."

## Phase 7.7: org-side dry-run validate (recommended)

Runs the server-side compiler without creating anything in the org:

```bash
sf agent validate authoring-bundle --api-name <api_name> --target-org <org> --json
```

No `BotDefinition` is created and nothing is deployed. It compiles the `.agent` against the org's flows, prompt templates, Apex targets and picklists. It catches schema drift (E007), missing targets (E002), locale picklist limits (E001) and org-side checks the offline compiler skips.

1. Confirm the target org (`AskUserQuestion`, or ask in plain text), showing `sf org display --target-org <alias>`.
2. Run the command.
3. On success: "Server-side compile passed. Ready for Phase 8."
4. On failure: match each error against `publish-errors/`, show the canonical fix and the options, apply the developer's choice, and re-run. After 5 dry-runs, stop and re-examine the source.

It's optional because publish runs the same checks, but publish leaves partial state (a `BotDefinition` and versions) when it fails. The dry-run fails clean, in about 5–30 seconds.

## Phase 8: publish with self-heal

1. **Confirm the target org and agent name.** Show `sf org display --target-org <alias>` (org ID, instance URL, alias) plus the agent label and API name, and get an explicit yes.
2. **Check the bundle.** The folder holds `<name>.agent` and `<name>.bundle-meta.xml` (not `.aiAuthoringBundle-meta.xml`), and the XML has `<bundleType>AGENT</bundleType>` in capitals (E006).
3. **Publish:**

   ```bash
   sf agent publish authoring-bundle --api-name <name> --target-org <org> --skip-retrieve
   ```

   `--skip-retrieve` avoids the post-publish retrieve and deploy-back, which has had recurring CLI bugs (E005, E006). The agent publishes correctly without it. Drop the flag only if you need the platform-generated metadata in your project.
4. **Self-heal on failure.** Allow up to 15 publish attempts. Match stderr against `publish-errors/`:
   - `auto_fix: true` and `narrows: false`: apply the fix, show the diff, publish again. Removing a key the compiler rejects outright (E004's `disable_graph_runtime`, E008's mixed or invalid voice keys) isn't narrowing.
   - `narrows: true` (or the field is missing): the fix removes or narrows something the source declared (locales, action inputs, actions, behavior). Never apply it silently: show it and ask.
   - `auto_fix: false`: show the fix or fixes and ask. For multi-option errors such as E007, show every option with its tradeoffs and wait.
   - No match: show the raw error and ask the developer to look.

   Schema and dependency mismatches with the org can't be known until publish; this loop is where they're handled.
5. **Verify.**

   ```bash
   sf data query --query "SELECT Id, DeveloperName, MasterLabel FROM BotDefinition WHERE DeveloperName = '<name>'" --target-org <org>
   sf data query --query "SELECT DeveloperName, PlannerType FROM GenAiPlannerDefinition WHERE DeveloperName LIKE '<name>_v%' ORDER BY LastModifiedDate DESC LIMIT 1" --target-org <org>
   ```

   Expect the `BotDefinition` row and `PlannerType = Atlas__ConcurrentMultiAgentOrchestration`, which confirms an Agent Script agent. Anything else: check the source for `additional_parameter__disable_graph_runtime`, delete it (E004) and publish again.
6. **Check the voice config arrived.** Open the published version in Agent Builder (or retrieve it) and confirm the voice, model, parameters, keywords, filler-words detection, pronunciations and `additional_configs`. Look, but don't edit voice in the canvas: it can rewrite the block in the other format (Z09). Fix anything missing in the V2 block and publish again; never add flat keys to a V2 block (E008). Confirm the model from a live session trace, since compiled planner bundles don't show model names.
7. **Hand back** the agent ID, label, org and an Agent Builder link, plus any auto-fixes applied. Say plainly that the agent is a **draft and inactive**: it takes no live traffic until someone activates it. Add the activation pre-flight, because "rings, then hangs up" comes from these, not from the script:
   - `access: → default_agent_user` is a real user (it moved out of `config:`; the old place is a deprecation warning).
   - That user can access every Apex class and flow the agent's actions call.
   - **Activate again after granting any permission.** The runtime plan is cached at activation.
   - Apex that runs `with sharing` can see the records it needs as that user.
