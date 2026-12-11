---
id: E001
name: locale-restricted-picklist
match:
  regex: "Agent Primary Language.*restricted picklist"
severity: blocking
auto_fix: false
narrows: true
---

# Locale restricted picklist

## Symptom

```text
Failed to publish agent with the following errors:
There were custom validation error(s) encountered while saving the affected
record(s). The first validation error encountered was "Agent Primary Language:
bad value for restricted picklist field: en_GB".
```

The validator passes (the `.agent` script compiles), but the platform rejects the locale value when creating the `BotDefinition` record.

## Root cause

`BotDefinition.PrimaryLanguage` is a Salesforce restricted picklist. The accepted values are language-only codes: `en_US`, `fr`, `de`, `es`, `it`, `ja`, etc. Locale variants like `en_GB`, `en_AU`, `fr_CA`, `pt_BR` are NOT valid as primary language — they're only valid as `additional_locales`.

This commonly catches scripts where the source agent was authored with `default_locale: "en_GB"` because the brand or service is region-specific. The script still works, but the platform won't accept the regional code as primary.

## Canonical fix (review before applying)

Changing the primary language changes how the platform treats the agent, so this fix is proposed, not applied silently. Show the developer the diff and get a yes.

1. **Keep every locale the source already supports.** Read `additional_locales` and `all_additional_locales` first. Add the regional code to the existing list if it isn't there; never replace the list, and never turn `all_additional_locales` off.
2. **Propose a language-only primary** that the org supports and that fits the regional code (for example `en_US` for `en_GB`). Mark the choice `[review needed]`: whether the org accepts it, and whether callers get the same behavior, depends on the org's language setup.

Example where the source had no other locales:

```diff
 language:
-    default_locale: "en_GB"
-    additional_locales: ""
+    default_locale: "en_US"        # [review needed] confirm the org supports this primary
+    additional_locales: "en_GB"
     all_additional_locales: False
```

Example where the source already supported other locales (they stay):

```diff
 language:
-    default_locale: "en_GB"
-    additional_locales: "fr, de"
+    default_locale: "en_US"        # [review needed]
+    additional_locales: "fr, de, en_GB"
     all_additional_locales: False
```

If `all_additional_locales` was `True`, leave it `True`.

`additional_locales` is one comma-separated string; the compiler splits it on commas and trims each code, so `"fr, de, en_GB"` is three locales.

**Keep the voice on the regional locale.** Flipping the primary can move the voice with it. Without a voice-level `language:`, newer compilers voice the agent's `default_locale` only, so after the fix the voice settings attach to `en_US`, not `en_GB`, and nothing errors (older compilers declare no voice language at all). Add the voice-level `language:` in the same change; this form compiles on both:

```yaml
language:
    default_locale: "en_US"
    additional_locales: "en_GB"

modality voice:
    language:                       # added by the E001 fix
        default_locale: "en_GB"     # [review needed] confirm on a test call that callers are heard and answered in en-GB
    outbound:
        persona_id: "<voice>"
```

If the block already has a voice-level `language:` or `language_settings` keyed `en_GB`, leave them as they are; `en_GB` stays valid because it's now in `additional_locales`. The compiled config proves which locale the voice settings are declared for, not how the call behaves, so test it before go-live.

Then re-run:

```text
sf agent publish authoring-bundle --api-name <name> --target-org <org>
```

## Manual fallback

If the regional locale isn't accepted as primary AND the customer requires the regional locale exclusively (no fallback to `en_US`):

1. Check the org's supported language list (Setup → Translation Workbench → Supported Languages).
2. Confirm with the platform team whether the org has a custom locale configuration.
3. If `en_GB` truly is required as primary, file a Salesforce platform support case — this is rarely customer-fixable.

The customer-facing voice content (UK spellings, UK turns of phrase) lives in the agent's instructions and copy, so it survives a change of primary language. Whether callers otherwise get identical behavior isn't guaranteed; test the published agent with the regional locale before go-live.
