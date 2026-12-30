# Publish error catalog

Known `sf agent publish authoring-bundle` errors and their fixes. Used by Phase 8 (publish-with-self-healing, optional).

## How the catalog is used

When `sf agent publish authoring-bundle` fails, the skill captures stderr and matches it against each entry's `match` regex/keyword. On match:
1. Surface the canonical fix to the developer with a one-line diff preview.
2. Apply it silently only when the entry says `auto_fix: true` and `narrows: false`. Otherwise ask first.
3. Re-run publish.
4. If new error, re-match.

Bounded by `MAX_PUBLISH_ITERATIONS` (default 15). On exhaustion, surface remaining errors plus all attempted fixes for manual resolution.

## Error file format

```yaml
---
id: E001
name: locale-restricted-picklist
match:
  regex: "Agent Primary Language.*restricted picklist"
severity: blocking      # blocking | warning | informational
auto_fix: false         # true when the canonical fix is mechanical and needs no developer choice
narrows: true           # true when the fix removes or narrows something the source declared and the agent could still run with
---

# <error name>

## Symptom
<verbatim error string and where it appears>

## Root cause
<why this happens>

## Canonical fix
<concrete edit, with file path and old/new strings>

## Manual fallback
<if auto_fix fails, what the developer should check>
```

### `narrows`

Set `narrows: true` when the canonical fix removes or narrows something the source declared that the agent could still have run with: a supported locale, an action, an action input, a behavior. Removing a key the compiler or platform rejects outright (E004's `disable_graph_runtime`, E008's mixed or invalid voice keys) is not narrowing, because the agent could never have run with it. Every entry declares the field. `auto_fix: true` with `narrows: true` is not allowed: a narrowing fix always goes to the developer, and `tests/test_publish_error_contract.py` enforces it.

## Catalog (current)

| ID | Symptom | Auto-fix | Narrows |
|---|---|---|---|
| E001 | `Agent Primary Language: bad value for restricted picklist field: en_GB` | no — propose, keep existing locales | yes |
| E002 | `Invocation Target: bad value for restricted picklist field: <ApexName>` | no — needs Apex/Flow deployment | yes |
| E003 | `Cannot find bundle-meta.xml file for '<name>'` | yes | no |
| E004 | `Disabling the graph runtime is not permitted` (`disable_graph_runtime` at any value; older orgs: agent opens in legacy Bot Builder) | yes — delete the key | no |
| E005 | `Cannot set properties of undefined (setting 'target')` (post-publish retrieve) | yes — re-run with `--skip-retrieve` | no |
| E006 | `Required field is missing: bundleType` (post-publish deploy) | yes — case-sensitive; must be uppercase `AGENT` | no |
| E007 | `property X was not found in the available list of properties: [...]` (publish step) | no — three fix options to surface; developer chooses (strip / update target / re-author) | yes |
| E008 | `modality voice` compile errors: `voice-version-mixing`, "Both Voice schema versions were detected", `voice-language-*`, unknown voice field, phoneme `type` (offline validator, Builder save, validate or publish) | yes — rewrite as one V2 block (Z09, H03); `persona_id` lookup stays `[review needed]` | no |

## Adding entries

When you hit a publish error not in this list:
1. Capture the verbatim stderr string.
2. Identify the root cause (don't guess — verify with platform docs or by reproducing).
3. Write the canonical fix with the actual file path and edit.
4. Add an entry. Run a test deploy after the fix to confirm.
5. PR.

## What's NOT in scope

- **Schema/syntax errors in `.agent` files.** Those are caught by `sf agent validate authoring-bundle` before publish. Validation errors are handled in Phase 4 (audit), not Phase 8. **One exception: E008.** Voice-config compile errors are in the catalog because the skill writes the `modality voice` block itself, and they show up at every stage: the offline validator (Phase 7.0), a Builder save, and publish. The Phase 7 self-heal loop matches them the same way Phase 8 matches publish errors.
- **Org-level configuration (Connected Apps, OAuth, permissions).** These are pre-requisites; the skill doesn't auto-fix org config.
- **Network errors / transient platform errors.** Re-run publish; not a catalog issue.
