# Command reference (264)

Commands the plan gives to partners. **The skill never runs these.** The partner runs them.

This version of the skill supports security-reviewed packages only. Support for packages that aren't security reviewed is coming soon, in the next version.

## Push migration

Push migration only works if the package is security reviewed, and `fetch-state.mjs` checks the security-review status of the converted 2GP version. If a push fails with "Specify a package that has passed the AppExchange security review.", the partner contacts Salesforce Partner Support.

Schedule a push migration for a wave of subscriber orgs. Run it from the folder that contains the plan:

```bash
sf package push-upgrade schedule \
  --package <2GP 04t ID> \
  --migrate-to-2gp \
  --org-file "2gp-migration-plan-waves/<sandbox|production>-wave-<N>.csv" \
  --start-time "<YYYY-MM-DDTHH:MM:SSZ>" \
  --target-dev-hub <devhub alias>
```

- A wave can't have more orgs than the partner's daily push migration limit (default 5).
- Sandbox waves come first. Production waves follow, ordered trial orgs, then demo orgs, then active orgs, then any other status.
- The command prints a push request ID.

### Wave files

The plan writes each wave's org IDs to its own file in a folder named after the plan file, next to the plan (`2gp-migration-plan-waves/` for the standard plan file): `sandbox-wave-1.csv`, `sandbox-wave-2.csv`, …, `production-wave-1.csv`, …. Each run of the same plan file replaces them. The folder's `.plan-file` names the plan file it belongs to, and a different plan file never replaces its wave files.

- One org ID per line, with no header and nothing else on the line.
- Each org ID is the 15-character form, starting with `00D`. The CLI keeps only lines that match `^00D[a-zA-Z0-9]{12}$` and silently drops anything else, including 18-character IDs and lines with commas or spaces.
- `--org-file` and `--org-list` can't be used together.

Check a push request's status:

```bash
sf package push-upgrade report --push-request-id <push request ID> --target-dev-hub <devhub alias>
```

List push requests:

```bash
sf package push-upgrade list --package <package ID> --target-dev-hub <devhub alias>
```

## Daily push migration limit

- The default is 5 orgs per day. Some partners have a higher limit.
- To raise it, the partner files a case with Salesforce Partner Support. The plan includes draft case text when production migration needs more than 10 waves at the current limit.

## What the scripts read

`fetch-state.mjs` reads this data, read-only. It stops, and writes nothing, if the 2GP version wasn't converted from the given 1GP package, or if any of the data comes back incomplete. Only the script reads it. Don't query it yourself, and don't write out or give the partner a query for it.

| Data | Org |
|---|---|
| Package name and namespace | Packaging org |
| Security-review status of the converted 2GP version | Dev Hub |
| Which 1GP package and 1GP version the 2GP version was converted from | Dev Hub |
| 1GP versions | Packaging org |
| Subscribers and installed versions (only when the version is security reviewed) | Packaging org |
| Already-migrated orgs | Dev Hub |
| Scheduled push migrations | Dev Hub |

Reading subscribers needs push upgrades enabled for the packaging org, and a user who can view package subscribers. If the script stops because it can't read them, the partner asks Salesforce Partner Support to enable push upgrades for the packaging org, then runs the skill again.
