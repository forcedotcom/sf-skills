# Pronunciation Dictionary — output skeleton

Generated as a side artifact when Phase 5 (or optional Phase 7) detects pattern H04. Not a full deliverable on its own — it's a starter list for the human reviewer to verify in voice preview before loading into the org's voice settings.

Suggested filename: `_local/generated/[agent-name]-pronunciation-dictionary.md`

---

```markdown
# Pronunciation Dictionary — [agent-name]

> ⚠️ **Starter list — verify by ear before deploy.**
>
> Every entry is a candidate based on terms found in the agent's user-visible
> content + subagent instructions. The IPA strings below are best-effort
> defaults; the voice model's interpretation may differ. They're written into
> the `.agent` at `modality voice: → outbound.pronunciations` (H04). Check them
> in Voice Preview or on a live call against representative utterances; CLI
> preview is text only.

**Generated:** [YYYY-MM-DD]
**Source agent:** [path to .agent file]
**Voice:** [persona_id and model from H03, e.g. `eleven_v3_conversational`]
**Phoneme type:** IPA. Pronunciations work on v3 and Flash v2, not on Flash v2.5. CMU isn't confirmed: use it only with a by-ear check.

---

## Entries

### Brand and product names

| Term | IPA | Source location | Notes |
|---|---|---|---|
| [Brand1] | [phonemes] | system.welcome, multiple subagents | Mispronounces by default — verify. |
| [Brand2] | [phonemes] | response_templates | Foreign origin; engine may default to source-language pronunciation. |

### Locations / hospitals

| Term | IPA | Source location | Notes |
|---|---|---|---|
| [City1] | [phonemes] | hospitals output | Stress varies. |
| [Town2] | [phonemes] | hospitals output | Often mispronounced in en-US engines. |

### Specialties / domain terms

| Term | IPA | Source location | Notes |
|---|---|---|---|
| [Specialty1] | [phonemes] | specialty list | Greek/Latin root — verify. |
| [Specialty2] | [phonemes] | specialty list | Hyphenated; engine may split. |

### Insurer / partner names

| Term | IPA | Source location | Notes |
|---|---|---|---|
| [Insurer1] | [phonemes] | find_provider output | Acronym; spell-out vs. say-as. |

---

## In-script block

Each entry needs all three fields; one without `type` compiles and is silently dropped. Terms a caller also says go into `inbound.keywords` too, so they're heard and said right (H05).

    modality voice:
        inbound:
            keywords:
                - "[Brand1]"
        outbound:
            persona_id: "<catalog hash for the cast voice on this model>"
            pronunciations:
                - grapheme: "[Brand1]"
                  phoneme: "[IPA]"
                  type: "IPA"

---

## Verification checklist

Before publishing:

- [ ] Compile with `node scripts/validate-agent.mjs --dump-voice <file>`: the compiled `pronunciation_dict` has as many entries as you wrote.
- [ ] Test each term in Voice Preview or on a live call with sample sentences.
- [ ] If a term still sounds wrong after a phoneme fix, respell it in the copy instead (H04).
- [ ] Verify each term in the actual sentence context — pronunciation can shift in connected speech.
- [ ] Confirm the dictionary doesn't conflict with any user-spoken inputs (key-term prompting biases STT, pronunciation dictionary biases TTS — they should align).
- [ ] Add to a periodic refresh process — new consultants, new hospitals, new insurers will need additions.

---

## Coverage report

| Category | Total terms found | Listed in dictionary | Skipped (standard pronunciation) |
|---|---|---|---|
| Brands | N | N | N |
| Locations | N | N | N |
| Specialties | N | N | N |
| Insurers | N | N | N |

Terms skipped because their default pronunciation is acceptable: [list].

---

## Out of scope

- Caller-spoken vocabulary (STT bias) — see `key-term-prompting.md` for that side artifact.
- General-English vocabulary — only domain-specific terms enter this dictionary.
```
