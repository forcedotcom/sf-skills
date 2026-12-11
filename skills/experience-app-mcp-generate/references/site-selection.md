# Experience Site selection

Read this reference in Phase 1 before reporting the selected site's status, and in Phase 7 when verifying a UI-bundle site. For tracing each site type's UI during Phase 4a, use [ui-frameworks.md](ui-frameworks.md).

## Supported site types

This skill supports two kinds of Experience Site with local source:

- **Aura** sites with ExperienceBundle source. The inventory checks the selected site's view components to determine source support.
- **MFW (Multi-Framework)** sites: a DigitalExperienceBundle whose site content is an app container for a `uiBundles/<name>/` UI bundle targeting `Experience`. The bundle can use any supported web framework (React, Vue, Angular, and others). The inventory reports `uiFramework: "ui-bundle"`, the bundle's `src` as `uiRoots`, and two path prefixes: `sitePathPrefixes` (the path users open) and `oauthIssuerPathPrefix` (the Network prefix, usually `<site>vforcesite`, which is the issuer in the site's tokens and openid-configuration).

## Inventory status

Check the selected entry's status before continuing:

- For `ready`, report **Ready** and continue with its UI source: Aura ExperienceBundle views, or the UI bundle's framework source for `uiFramework: "ui-bundle"`. For a UI-bundle site, keep both `sitePathPrefixes` and `oauthIssuerPathPrefix` for Phase 7 and delivery. If `oauthIssuerPathPrefix` is `null` (no Network or several Networks linked to the bundle), ask the user which Network serves the site and use its `<urlPathPrefix>`; do not guess. For a `ready` UI-bundle entry, mention any `uiNote` (for example a bundle outside `main/default`, which deploys from that project may miss).
- For `unsupported`, stop with a short report only: the site name and **Unsupported**, the entry's `uiNote` when present (for example an app container with an empty `appSpace`, a non-UI-bundle `appSpaceType`, or a UI bundle that doesn't target `Experience`), one sentence that this skill supports Aura Experience Sites with local ExperienceBundle source and MFW sites with a local Experience UI bundle, and that no MCP server or tool bindings were created. Omit script output, framework details, file-by-file lists, and next steps unless asked; if you created `sfdx-project.json` only to run the scripts, mention it in one clause.
- For `metadata-incomplete`, report its `reason` when present and resolve the selected site's source errors or Network-to-bundle association; obtain its ExperienceBundle or DigitalExperienceBundle and Network metadata as needed, then rerun the inventory. Inspect the entry's metadata evidence for its Network name and `<urlPathPrefix>`.
- For `ui-not-found`, or a requested site absent from the inventory, report the entry's `uiNote` when present, then ask the user to confirm the site and provide its ExperienceBundle or UI bundle (`uiBundles/<name>`) source location or authorize retrieval, then rerun the inventory. If `uiNote` says only build output was found, or that the bundle is from a managed package, retrieval won't bring back the framework source: ask for the source repository instead, and don't derive tools from minified build output.

Continue only with a `ready` entry and usable UI source. Problems with unselected sites do not block this workflow.

## Reconcile with the org

After listing deployed sites with `SELECT Name, UrlPathPrefix FROM Network`, reconcile the local and org results:

- If the site exists in both and the names and path prefixes agree, continue.
- If it exists only locally, treat it as a valid planned site and continue the local MCP generation workflow. The MCP server is org-level, so an undeployed Network does not block local MCP authoring. Report that the site is not deployed; do not claim there is no site or that nothing can be bound. Before Phase 5 deployment or Phase 7 activation, confirm that the site has been deployed by its owning workflow. Do not add unchanged site metadata to this skill's targeted deployment.
- If it exists only in the org, obtain its local site metadata as required by [Inventory status](#inventory-status) and rerun the inventory to determine source support before continuing.
- If local and org definitions conflict, show the mismatch and ask which definition is authoritative before continuing.
- Only report that the site must be created first when neither the local project nor the org contains it.

## UI-bundle issuer check

During Phase 7 client-readiness checks for a UI-bundle site, fetch `/.well-known/openid-configuration` under the site's `oauthIssuerPathPrefix` and confirm its `issuer` ends with that prefix; that document is the auth server metadata URL to hand to delivery. Do not use the document under the `sitePathPrefixes` path; its `issuer` doesn't match the tokens the site issues.
