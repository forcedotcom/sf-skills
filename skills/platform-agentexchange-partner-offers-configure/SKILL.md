---
name: platform-agentexchange-partner-offers-configure
description: "Enable or disable the org preference that controls whether a Salesforce org can receive partner offers from the Transactable Marketplace. Use this skill when the user wants to turn partner offer reception on or off for an org. TRIGGER when: user asks to enable or disable partner offers, configure TransactableMarketplaceReceivePartnerOffers, configure enableTransactableMarketplaceReceivePartnerOffers, set up marketplace partner offer reception, toggle the TM partner offers setting, edit a TransactableMarketplacePrivateOffer.settings file, or configure org preferences related to transactable marketplace. DO NOT TRIGGER when: user needs to create or manage the partner offer records themselves, configure marketplace listing settings, or work with SfdcPartnerOffer objects (use platform-metadata-deploy or platform-apex-generate instead)."
metadata:
  version: "1.0"
  domains: ["Platform"]
  minApiVersion: "67.0"
  relatedSkills:
    - "platform-apex-generate"
    - "platform-metadata-deploy"
  cliTools:
    - tool: ["sf"]
      semver: ">=2.0.0"
    - tool: ["jq"]
      semver: ">=1.6.0"
---

# Enabling Transactable Marketplace Receive Partner Offers Org Preference

This skill configures the `enableTransactableMarketplaceReceivePartnerOffers` org preference via the `TransactableMarketplacePrivateOfferSettings` Metadata API type, which controls whether a Salesforce org is eligible to receive partner offers through the Transactable Marketplace. It is required for subscriber orgs that participate in the TM partner offer flow.

It works in two modes, chosen from the folder you run it in:

- **Project mode** — the current folder contains an `sfdx-project.json`. The settings file is written into your project's package directory, so you can review it and commit it to source control.
- **Direct mode** — there is no `sfdx-project.json` in the current folder. The change is deployed straight to the org from a temporary project that is deleted afterwards. **Nothing is saved to your machine or to source control.**

## Scope

- **In scope**: Reading the current value of the pref, enabling or disabling it via Metadata API (`TransactableMarketplacePrivateOfferSettings`), and verifying the change took effect.
- **Out of scope**: Creating or managing partner offer records, configuring marketplace listings, or any Apex/trigger changes related to offer processing.
- **Filesystem write scope**: In project mode this skill writes exactly one file, `<project root>/<packageDir>/main/default/settings/TransactableMarketplacePrivateOffer.settings-meta.xml`, where `<project root>` is the folder containing `sfdx-project.json`; nothing is written if `<packageDir>` fails the containment check. In direct mode it writes nothing to the user's folders. In both modes, reads and verification use a temporary project that is deleted when the script ends.

---

## Declarations

What this skill needs and where it stops. These are declarations for reviewers and for the host that runs the skill; the skill cannot enforce them on itself, so a host that restricts commands, orgs or filesystem roots should be configured to match.

| Area | Declared scope |
|------|----------------|
| Commands | `scripts/partner-offers-pref.sh` in this skill, which runs `sf project retrieve start --metadata "Settings:TransactableMarketplacePrivateOffer"`, `sf project deploy start --source-dir <settings file>`, `jq`, `grep`, `sed`, `cat`, `printf`, `mkdir`, `chmod`, `mv` and `mktemp`, and `rm` on its own temporary directory only. Directly: `sf org display` and `sf data query` (read-only: `Organization.IsSandbox` via standard SOQL). Nothing else. |
| Target org | Exactly one org, the alias the user gives. Phase 1 only reads from it; nothing is written or deployed until the user confirms the org in Phase 2. Never an org the skill discovers or infers. |
| Filesystem | Project mode: reads `sfdx-project.json` in the current folder and writes only `<project root>/<packageDir>/main/default/settings/TransactableMarketplacePrivateOffer.settings-meta.xml`. Direct mode: no writes to the user's folders. Both: a temporary directory under the system temp location, removed on exit. |
| Network | Only what the `sf` CLI calls for the confirmed target org. No other hosts, downloads or webhooks. |
| Credentials | Uses the user's existing `sf` CLI authentication. Never read, print, copy or pass tokens, session ids or auth URLs in prompts, arguments, files or logs. |
| Data flow | Inputs: org alias and a true/false value. Data read: one org preference value. Data written: that preference in the target org and, in project mode only, one local settings file. No personal data, no customer records. |
| Dependencies | `sf` CLI and `jq` (versions in `cliTools`). Related skills `platform-apex-generate` and `platform-metadata-deploy` are only pointers for out-of-scope requests and are not run by this skill. |

---

## Required Inputs

- **Target org alias or username**: The org where the pref should be set. Ask if not provided.
- **Desired state**: `true` (enable) or `false` (disable). Default: `true`.

---

## Workflow

`<skill-dir>` below is the folder that contains this `SKILL.md`. Run the script **from the folder the user is working in** (their project root, if they have one), not from `<skill-dir>`: the script uses the current folder to choose between project and direct mode.

### Phase 1 — Check current state

1. **Read the current value and detect the mode:**
   ```bash
   bash <skill-dir>/scripts/partner-offers-pref.sh read <alias>
   ```
   It prints JSON such as `{"mode":"project","current":"false","file":"force-app/main/default/settings/TransactableMarketplacePrivateOffer.settings-meta.xml"}`.
   - `current` is `true`, `false`, or `unset` (not set yet; behaves as `false`). If it already equals the desired state, tell the user and confirm before continuing.
   - `mode` is `project` or `direct`. Remember it for Phase 2.
   - The read always retrieves into a temporary project, so it never overwrites files in the user's project.
   - If the script fails, report its error and stop; a failed retrieve is not the same as "unset". It also stops and reports the problem if `sfdx-project.json` has no usable package directory.

   **Path containment (project mode).** `sfdx-project.json` can come from a repository you didn't write, so the script only accepts a `packageDirectories[0].path` that resolves inside the project root. It rejects an absolute path, a path containing `..`, a path that does not exist, and a path whose resolved location (symlinks followed) is outside project root, with a message saying it resolves outside project root. The settings folders and file below the package directory (`main`, `default`, `settings` and the `.settings-meta.xml` file itself) must not be symlinks either, because a link there could redirect the write elsewhere; the script refuses and writes nothing. If that happens, report the offending path to the user and do not write any file; ask which package directory to use instead of guessing.

### Phase 2 — Apply the preference

2. **Verify the target org.** Before any deploy, check who and what the alias resolves to:
   ```bash
   sf org display --target-org <alias> --json | jq '{username: .result.username, instanceUrl: .result.instanceUrl, orgId: .result.id}'
   sf data query -q "SELECT IsSandbox FROM Organization LIMIT 1" --target-org <alias>
   ```
   Always filter `sf org display` through `jq` as shown: on `sf` versions before 2.136.8 its JSON includes `result.accessToken`, which must never reach the agent's output. Show the user the username, instance URL and whether the org is a sandbox or production. If either command fails, the identity is missing, the query doesn't return exactly one row, or you can't tell whether it is production, stop and do not deploy. If it is production, say so explicitly and get the user's confirmation for production.

3. **Confirm with the user before deploying.** If the mode is `direct`, say this plainly first, in your own words:
   > There is no `sfdx-project.json` in this folder, so I'll deploy the setting straight to `<alias>` from a temporary project. Nothing will be saved to your machine, so this change won't be in source control. If you manage your org configuration in source control, run this again from your project folder to keep a settings file you can commit.

   If the mode is `project`, tell the user the file that will be written or replaced, and that it stays on their machine as an uncommitted change for them to review and commit.

   Then confirm:
   - [ ] Confirmed the target org alias with the user (deploying to the wrong org is not easily reversible)
   - [ ] Confirmed the org identity and whether it is production, as shown above
   - [ ] Confirmed the desired state (`true`/`false`) matches the user's intent
   - [ ] In direct mode, confirmed the user understands nothing is saved to source control

4. **Apply the change:**
   ```bash
   bash <skill-dir>/scripts/partner-offers-pref.sh apply <alias> <true|false>
   ```
   The script writes the settings file (see `assets/org-pref-template.md` for its exact structure), deploys it, then retrieves it again to verify. It prints JSON such as `{"mode":"project","deployed":true,"requested":"true","verified":"true","matches":true,"file":"..."}`; `file` is `null` in direct mode. If it fails, report its error and stop. If `matches` is `false`, report the mismatch instead of claiming success.

### Phase 3 — Report

5. **Report to the user** — see Output Expectations below.

---

## Rules / Constraints

| Rule | Rationale |
|------|-----------|
| Always read the current value (retrieve) before writing metadata | Avoids unnecessary deploys and detects conflicting changes |
| Address the pref as `Settings:TransactableMarketplacePrivateOffer` on retrieve and deploy by file | The `sf` CLI registry does not know the `TransactableMarketplacePrivateOfferSettings` type name; it only handles the generic `Settings` type, as for other settings-backed prefs |
| The settings file must be named `TransactableMarketplacePrivateOffer.settings-meta.xml` | Source format requires the filename to match the settings member name |
| Do not hardcode `force-app/main/default/` in project mode | Always read `sfdx-project.json` for the actual package directory; if it can't be read, stop and ask the user rather than guessing |
| Reject any `<packageDir>` that resolves outside project root | `sfdx-project.json` can come from a repository you didn't write; absolute paths, `..` or symlinks could redirect the write outside the project |
| Never write a file into the user's folders in direct mode | Without a project there is no source tree to update, and a stray file would be unexpected |
| Always tell the user in direct mode that nothing is saved to source control | The change exists only in the org, so it can't be reviewed or redeployed from their repository |
| Never deploy without confirming the org alias with the user | Deploying to the wrong org is not easily reversible |

---

## Gotchas

| Issue | Resolution |
|-------|------------|
| Current value is `unset` | Pref is unset (defaults to `false`). Safe to apply. |
| Retrieve fails with a registry or `INVALID_TYPE` error | The script already uses `--metadata "Settings:TransactableMarketplacePrivateOffer"`. A failure on an org below API 67.0 means the type is not available there. |
| Script reports the org alias is invalid | Pass the alias or username exactly as `sf org list` shows it; it may not start with `-`. |
| Direct mode when you meant project mode | You ran from a subfolder or a different folder. Run again from the folder that contains `sfdx-project.json`. |
| Deploy succeeds but value doesn't change | Another settings file in the project may be overriding this one. Search for other `TransactableMarketplacePrivateOffer.settings-meta.xml` files in the project. |
| `INSUFFICIENT_ACCESS_OR_READONLY` on deploy | User running the deploy must have the "Modify All Data" or org preference admin permission in the target org. |
| Pref not visible in UI | `enableTransactableMarketplaceReceivePartnerOffers` is not surfaced in Setup UI — the script's verification retrieve is the way to confirm it. |
| Deploy fails in project mode | The settings file has already been written into the package directory and stays there. Fix the cause and run again, or delete the file if you don't want it. |
| Run failed halfway | The script is safe to run again. It deletes its temporary project on exit, and re-applying the same value changes nothing. |
| Available from API version 67.0+ only | The type is available from API v67.0 — deploying against an older API version will fail. |

---

## Output Expectations

After completing all phases, report:

```text
Org: <alias>
Mode: <project|direct>
Preference: enableTransactableMarketplaceReceivePartnerOffers
Previous value: <true|false|unset>
New value: <true|false>
File written: <packageDir>/main/default/settings/TransactableMarketplacePrivateOffer.settings-meta.xml (project mode) | none - deployed directly, not saved to source control (direct mode)
Deploy status: Success
```

---

## Reference File Index

| File | When to read |
|------|-------------|
| `scripts/partner-offers-pref.sh` | Phase 1 and Phase 2 — the script the workflow runs; read it to see exactly what it does |
| `assets/org-pref-template.md` | Phase 2, step 4 — the exact XML structure of the settings file the script writes |
| `examples/org-preference.settings-meta.xml` | To verify the generated file matches expected format |
