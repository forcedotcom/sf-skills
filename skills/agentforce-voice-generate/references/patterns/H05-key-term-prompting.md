---
id: H05
name: key-term-prompting
category: configuration
severity: medium
applies_to: [migrate, optimize, design]
couples_with: [H03, H04]
detection:
  - structural: "agent collects domain-specific terms from user input"
    in: [instructions]
principle_refs: [P10]
---

# Key-term prompting (STT bias)

## Why it matters

STT engines have generic vocabularies. Domain-specific terms — insurer names, hospital names, consultant names, medical specialties — get mistranscribed at high rates because the model's prior probability for these tokens is low. "AXA" becomes "axe a", "Aviva" becomes "a viva", "Cardio-Thoracic" becomes "cardio thora SIC".

The fix is **key-term prompting** (also called context biasing or hot-words): a list of expected terms passed to the STT engine to raise their prior probability during recognition.

The predictable terms are authored **in the `.agent` file**, at `modality voice: → inbound: → keywords:` (a list). It sits in the same `modality voice:` block as the voice settings (H03) and the `additional_configs` timings (H06). The skill writes it directly; it is not Workbench-only. Fill it with the vocabulary you can predict or know from testing: product names, plan tiers, insurer/brand names, branch locations, specialties. Unbounded or caller-specific vocabulary (every possible surname) can't be enumerated — for those, the repair ladder (P10 / D-category spell-confirm) is the fallback, not biasing.

`inbound.keywords` is the listening-side twin of H04's `outbound.pronunciations`: **a term has to be heard, then said right.** The reasoning model reads the transcript, so a brand or drug name usually needs both. The skill still generates a starter list as a side artifact for review and for overflow vocab that exceeds a vendor hot-word cap, but the core list goes into the script.

**Check the listening model before you bias it.** Keywords help a model that's nearly right. Omitting `inbound.model` runs the language default, Deepgram `nova-3` for English. Japanese runs on Kotoba STT. H03, "Choosing a listening model", has the IDs and the conflicts.

## Detection

Source has topics that collect or recognize:
- Insurer or partner names (`find_provider`)
- Clinician names (`list_nearby_specialists`)
- Location names (from `get_locations_within_radius` results)
- Medical specialties (the supported-list mapping in E04)
- Alphanumeric postal codes (UK, Canada): the structure benefits from format biasing

## Chat example (before)

(Not applicable — chat input is typed text.)

## Voice example (after) — recommended

**Author the predictable terms in-script (`modality voice: → inbound: → keywords:`):**

```yaml
modality voice:
    inbound:
        keywords:
            - "AXA"
            - "Aviva"
            - "Zelvia"
            - "Cardio-Thoracic Surgery"
            - "Orthopaedics"
    outbound:
        persona_id: "<catalog hash for the cast voice on this model>"   # H03, H09
```

Terms that only matter in one of the agent's languages go in that language's `language_settings` entry (H03, "Per-language settings").

The skill writes this block from the predicted term list in Phase 7 and surfaces it as `[review needed]` so the developer trims/extends it against real recognition.

**Generate a companion starter list as a side artifact** (for review, and for overflow vocab beyond a vendor hot-word cap):

```markdown
# Key-Term Prompting — starter list (verify with STT preview)

## Insurer names
- AXA
- Aviva
- Zelvia
- ...

## Location names
- (branch, clinic, or site names from this agent's lookup results)

## Specialties
- Anaesthetics
- Cardiology
- Cardio-Thoracic Surgery
- Dermatology
- ENT
- Gynaecology
- Neurosurgery
- Oncology
- Ophthalmology
- Oral Maxillo-Facial Surgery
- Orthopaedics
- Paediatrics
- Pathology
- Plastic Surgery
- Psychiatry
- Radiology
- Rheumatology
- Sports Medicine
- Urology

## Postcode patterns (regex / context hint)
- /^[A-Z]{1,2}[0-9]{1,2}[A-Z]?\s?[0-9][A-Z]{2}$/i — UK postcode format (adapt per locale, e.g. Canadian A1A 1A1)

⚠️ Load into Voice Settings → Key-Term Prompting (or platform equivalent).
Verify recognition with sample utterances ("AXA", "Aviva", "Orthopaedics")
before deploy.
```

## Voice example — alternatives

**Inline biasing per topic:** some platforms allow per-action / per-topic biasing. Useful if the term list varies (e.g., bias toward specialty names only when in the specialty-collection turn).

**Confidence-driven explicit confirmation as fallback:** if biasing isn't available or doesn't fix recognition, accept that some terms will mishear and design Tier-2 repair for them ("Sorry, did you mean AXA, A-X-A, or something similar?"). Combines with D-category spell-confirm patterns.

**Org-level vocabulary lists:** for large term sets (every location across the country), load into the org's persistent voice vocab rather than per-call biasing.

## Related inbound knob: `inbound.filler_words_detection`

`modality voice: → inbound:` has a second key, `filler_words_detection` (boolean, default `False`). It controls whether disfluencies ("um", "uh", false starts) reach the agent's transcript.

Per the current Agentforce Developer Guide ([Configure Voice Models in Agent Script](https://developer.salesforce.com/docs/ai/agentforce/guide/ascript-voice.html)), `True` *includes* filler words in the transcript and `False`, the default, leaves common fillers out. Some older material describes the opposite. Follow the documentation:

1. For a typical phone line, where you want a clean transcript for slot-filling and intent matching, leave the key out or set `filler_words_detection: False`.
2. Set `True` only when hesitation is signal (see below).
3. On the first test call, read the transcript once to confirm the org behaves as documented, and note the result in the hand-back.

```yaml
modality voice:
    inbound:
        filler_words_detection: False    # default; True keeps um/uh in the transcript (Agentforce Developer Guide)
        keywords:
            - "AXA"
            - "Aviva"
            - "Zelvia"
    outbound:
        persona_id: "<catalog hash for the cast voice on this model>"
```

**When you want the fillers kept:** a de-escalation flow (P13), where hesitation is a distress cue, or when you're debugging what the recognizer actually heard. Fillers interact with barge-in and repair: a cleaner transcript means fewer spurious no-match and repair loops, but over-aggressive stripping can swallow a genuine short reply, so confirm on a call.

## Anti-patterns

- **Listing 1000+ terms.** STT engines have practical limits (varies by vendor — some hard-cap at 100-500 hot-words). Prioritize the top recurring terms.
- **Including common English words.** Biases the engine away from natural speech. Domain-specific only.
- **Generating the list once and never updating.** New clinicians, new partners, new locations — the list ages. Add to a periodic refresh process.
- **Ignoring postcode biasing.** Postcodes mishear constantly; biasing to the local format dramatically improves capture.

## Where it lives

- **In-script:** `modality voice: → inbound: → keywords:` (the predictable terms, written by the skill). Per-language terms go in `language_settings.<locale>.inbound.keywords` (H03). Compiles to `voice2_config.inbound.keywords`.
- **In-script:** `modality voice: → inbound: → filler_words_detection` (boolean, default `False`; `True` keeps fillers, per the documentation cited above).
- **Legacy V1:** `inbound_keywords: → keywords:` and `inbound_filler_words_detection`. Read them as the same settings; migrate them with the rest of the block when you touch it (H03).
- **Before publishing:** `--dump-voice` (`build-and-publish.md` 7.5) shows the compiled keyword count. It must match the script.
- **After publishing:** confirm the keywords reached the org (`build-and-publish.md`, Phase 8 step 6). One production build reported them missing after a clean publish of a V1 block. They survive the offline compile, so that drop was org-side and hasn't been reproduced.
- Side artifact output: `key-term-prompting.md` (generated by Phase 5/7) — for review and for overflow vocab beyond a vendor hot-word cap.
- Org-level voice configuration for anything the in-script list can't hold (large persistent vocab / custom-vocabulary uploads, depending on platform).

## Mis-applications (optimize mode)

- **Pattern: list covers insurers but not specialties.** Specialties mishear at higher rates than insurers (more syllables, more medical-Latin). Add.
- **Pattern: list copied verbatim from another org.** Locale and customer base differ. Regenerate from this agent's actual vocabulary.
- **Pattern: list deployed but not verified with sample utterances.** Recognition still fails for terms that aren't actually being biased correctly. Test before relying.
- **Pattern: keywords fixing a model problem.** A long list compensating for wholesale misrecognition (clinical terms on the general model, Japanese on a non-Kotoba model) points at the listening model, not the list (H03).
