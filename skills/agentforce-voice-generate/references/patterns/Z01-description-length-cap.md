---
id: Z01
name: description-length-cap
category: lint
severity: high
applies_to: [migrate, optimize]
detection:
  - structural: "any description field longer than 255 chars (scripts/check-descriptions.py)"
    in: [config, variables, actions, inputs, outputs, transitions, subagents]
principle_refs: []
---

# Description length cap (255 chars)

## Why it matters

The org-side metadata API rejects `description:` fields longer than 255 chars on any AiAuthoringBundle metadata location:
- `config.description`
- variable descriptions
- action descriptions, and their input and output descriptions
- transition descriptions

The offline `@agentscript/agentforce` validator does NOT enforce this length limit. The error only surfaces at publish time, with a single misleading message:

```text
There were custom validation error(s) encountered while saving the affected
record(s). The first validation error encountered was "Description: data value
too large: <quoted text>... (max length=255)".
```

The error names ONE specific field, hiding however many others were also over. In one migration, 28 descriptions were over the limit; the publish error only mentioned one. Without proactive lint, you fix one, re-publish, hit the next, fix that, re-publish, etc. — many wasted minutes.

## Detection

Run the checker over the whole file before pattern application. It reads the file and never edits it:

```bash
python3 scripts/check-descriptions.py <file.agent>          # one line per hit
python3 scripts/check-descriptions.py <file.agent> --json   # rows for the audit
```

It measures every `description:` (double-quoted, single-quoted, plain, or block scalar), lists each one over 255 chars with its line, its location (config, variable, action, action input or output, transition, subagent) and its name, and exits 1 while any remain. One run finds every hit, not just the one the org error names.

## Fix (by location, not by wording)

Descriptions are not just labels. Action and variable descriptions tell the model when it may call an action, what a flag means, and what it must never disclose (G01 relies on this; so does the `flag_unclear` action in J01). Cutting one at a character count can delete exactly that sentence and still pass every check. Wording can't tell you which sentence matters: "Requires a verified caller", "Not for refunds" and "Always confirm the date first" carry no "never" or "only", yet each is a constraint. So the rule goes by where the description lives, and the checker reports it as `fix`:

1. **`cut-ok`: `config.description` only.** It says what the agent is, and nothing calls on it. Shorten to ≤240 chars at a sentence or comma boundary.
2. **`rewrite`: everywhere else.** Variables, actions, action inputs and outputs, transitions, subagents. Rewrite to ≤240 chars by meaning, keeping every condition, prohibition, permitted input, and effect. Drop examples, catalog lists, and restated context first. Move long catalog data (the usual cause of very long descriptions) into instructions or a lookup the action reads.
3. **If a rewrite can't keep every constraint in 240 chars, stop and ask the developer.** Don't publish a description that lost one.
4. **Record** each change in the bundle's audit (`[changed]`, with the before and after, from the `--json` rows) so a reviewer can confirm nothing was lost.
5. **Re-run the checker** until it exits 0.

Example (`config.description`, safe to cut):

```yaml
# Before (286 chars)
description: "This virtual assistant supports patients and visitors of Fictional Clinic. It helps answer questions related to clinic services, departments, doctors, billing, insurance, and general enquiries. It can also guide patients through the appointment booking process."

# After (sentence-boundary cut)
description: "This virtual assistant supports patients and visitors of Fictional Clinic. It helps answer questions related to clinic services, departments, doctors, billing, insurance, and general enquiries."
```

Example (action description, rewrite — never cut):

```yaml
# Before (over 255 chars; the prohibition is the last sentence)
description: "Looks up the caller's account balance and recent transactions using the verified account ID, then summarises the balance and up to three recent transactions for the caller in plain spoken language. Never read out the full account number."

# After (by meaning; the prohibition survives)
description: "Look up the verified caller's balance and up to three recent transactions; summarise them in plain spoken language. Never read out the full account number."
```

## Anti-patterns

- **Cutting anything but `config.description` at a character count.** It passes the length check and silently drops the constraint the action depended on. Rewrite by meaning.
- **Deciding by keywords whether a description is "safe" to cut.** Constraints come in too many wordings; a keyword list fails open. Go by location.
- **Targeting exactly 255 chars.** Different surfaces have counted the limit slightly differently. Aim for ≤240 to leave a margin.
- **Hard-truncating mid-word.** "This virtual assistant supports patients and visitors of Fictional Cli…" reads as broken. Always prefer sentence or comma boundary first.
- **Skipping the lint because "the offline validator passes".** Offline doesn't enforce this. Skip → publish failure → wasted iteration.

## Where it lives

Phase 7.2 — pre-emptive lints, before pattern application. Re-run `scripts/check-descriptions.py` in Phase 7.5 in case patterns added new long descriptions.

## Worked example

One migration had dozens of over-length descriptions, one of them over 2,000 chars. The longest was on a `save_specialty_choice` action describing the supported specialty list inline — pattern shows up when authors stuff catalog data into descriptions. The long catalog lists moved into instructions, and the remaining descriptions were shortened by meaning to ≤240 chars, keeping every condition and prohibition.
