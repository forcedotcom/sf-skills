# Localization security scope

The UI Bundle developer uses this workflow to localize one selected app. The app
serves its labels to authenticated B2E users or to visitors of an explicitly
identified B2C site.

## Dependencies and capabilities

| Dependency | Reviewed scope |
|---|---|
| Bundled shell checks and framework references | Use the files from the same skill revision. Bash, find, grep, sed, awk, sort, comm, and jq inspect source and metadata for the selected bundle. The local manifest and wiring checks have no network or org access. |
| Salesforce CLI | Use the project's CLI (2.x) and jq (1.6+) to check the target's API version and identity, retrieve requested translations, and run explicitly approved metadata deployments or site publication. Use the developer's existing CLI session for the named org. |
| Node and npm | Use the project-pinned Node toolchain and npm 7+. Resolve the exact [React](../react/i18n-setup.md#dependencies) or [Angular](../angular/i18n-setup.md#dependencies) dependencies through the project's approved npm registry. Review the resolved lockfile and advisories before use. Use the bundle's reviewed build command. |
| Salesforce Platform SDK and bundle/build tooling | Use the project's aligned, reviewed SDK and tooling versions (11.49.3+). The app uses its existing authenticated session or B2C guest context to read locale settings and registered custom labels from its Salesforce runtime. |

Limit workspace edits and builds to the selected bundle and its relevant label and
translation metadata. Network operations use the approved package registry and the
verified Salesforce org or site. No separate MCP service, org login, secret storage,
permission changes, or background publication is needed. The runtime must enforce
the workspace, network, execution, and resource limits. Check these boundary
controls before relying on them for an approved run.

## Org identity

Before a deployment or publication, verify the Salesforce CLI identity and org ID,
then query the target org's classification. Show the resolved target and the
specific operation and obtain the developer's confirmation. An unresolved identity,
org, or environment classification blocks the privileged step.

Use the resolved alias in `ORG_ALIAS`. Filter the CLI output before displaying or
recording it. The first command can return a token in its unfiltered response.

```bash
set -o pipefail
sf org display --target-org "$ORG_ALIAS" --json |
  jq -e '.result | {id, username, instanceUrl} |
    select(.id and .username and .instanceUrl)'
sf api request rest '/services/data/v68.0/query?q=SELECT%20Id%2CIsSandbox%2COrganizationType%20FROM%20Organization' \
  --target-org "$ORG_ALIAS" |
  jq -e '.records | if length == 1 then .[0] | {Id, IsSandbox, OrganizationType} else empty end'
```

Verify that both IDs agree and that the identity, instance URL, and classification
match the intended target. Keep sessions in the CLI or app SDK. Keep raw credentials
out of prompts, source, logs, shell arguments, and generated artifacts.

## Data flows

- **Project source and metadata.** The developer and local tools read the selected
  bundle's UI text, label keys, and translations to prepare and verify the diff.
  Source, build output, and lockfiles stay in the project. The CLI sends only the
  approved metadata to the named org. Treat label text according to the project's
  classification. B2C guest labels are readable by site visitors and must contain
  only guest-visible UI text.
- **Runtime locale and labels.** The app and its org exchange locale context and
  manifest label keys and values during boot and translation lookup. Angular keeps
  translations in page memory. React uses a browser-origin label cache with a
  24-hour expiry. Locale context is held in page memory. Keep personal or secret
  values out of label text and cache entries.
- **Package resolution and diagnostics.** The package registry receives package
  identifiers and versions. Tool diagnostics are for the developer. Retain only
  the relevant status and redacted context in review evidence.
