# List connected orgs (Operation A)

Shows the orgs that can receive a deploy: the **DX Inspector environments** stored in the source org. The same lookup resolves a target the user names (alias, URL, org id, or name) for Deploy and Connect.

The targets are the DX Inspector environments, **not** the orgs authorized on this machine. Never build the list from `sf org list` or local aliases: an org can be authorized locally yet not connected, and the reverse.

## 1. Run the resolver

```bash
bash scripts/resolve-environment.sh "<source-org-alias>" ["<identifier>"] [--check-sessions]
```

Add `--check-sessions` when showing the list (section 4). It probes each workspace login that belongs to a listed environment with one cheap query and fills `session`. Leave it off when only resolving a target for Deploy or Connect: the session probes are skipped there (the per-user sign-in check and the hub read still run, in parallel with a timeout), so that path needs no extra org calls.

`<source-org-alias>` is the alias the user named, else the default org from `sf org display --json`. Pass `identifier` exactly as the user gave it. It accepts:

| The user gives | Example |
|---|---|
| Environment name | `MySandbox` |
| Local `sf` alias | `my-sandbox` |
| Org URL (My Domain, setup, or lightning host) | `https://mydomain--mysandbox.sandbox.my.salesforce.com` |
| Org id (15 or 18 characters) | `00D5g000001AbCd` |

The script runs `SELECT Id, Name, NamedCredential, OrgType, IsExpired, OrgUrl, OrgIdentifier FROM DevopsEnvironment ORDER BY Name` and prints one JSON document:

- `source`: `alias`, `username`, `orgId`, `instanceUrl` of the source org.
- `environments[]`: each row with `state` (`selectable`, `expired`, `unauthenticated`) and the workspace fields. `workspaceAlias` is `registered`, `missing`, or `unknown`, and `workspaceAliasName` is the `sf` alias that holds the login (named like the environment, or any alias on the same org). `session` is `valid`, `expired`, or `unknown` (only with `--check-sessions`; `unknown` also covers a probe that timed out). `userAuth` is `configured`, `notConfigured`, or `unknown`: whether the **current user** has signed in to that environment (rows are shared by everyone with access to the dev org, the login is per user; `unknown` means the check failed, never treated as not signed in). `aliasConflict` is `true` when an alias named like the environment points at a different org. `readiness` combines them: `ready`, `needs-sync`, `needs-refresh`, `alias-conflict`, `needs-my-signin`, `needs-signin`, `retired`, or `unverified`. `needs-my-signin` wins over every sync state: the row is connected, but not by this user. Aliases are never used to choose a target.
- With an identifier: `matchStatus`, `matches[]`, `match`, and `sourceMatched`.

The Lifecycle Center org's own row is never in `environments[]`. The resolver reports it separately as `hub` (`label`, `url`, `userAuth`, `workspaceAlias` as `registered`, `missing`, `conflict` or `unknown`, `cliAlias`, `isDeployTarget: false`), present only when the hub is connected: its row exists or its credential is readable (see `hub-org.md`).

## 2. If the script fails

It exits `1` and prints one reason on stderr. Say only what the reason supports:

| Script says | Tell the user | Then |
|---|---|---|
| `DevOps Center not enabled or no access` | "DX Inspector is not enabled for this org or user, so there are no environments to list or deploy to. An admin needs to enable it." | Stop. Do not run another query, do not fall back to `sf org list`, and do not offer a deploy. |
| `query failed, not an enablement problem` | The error in plain words (often an expired session). | Tell them to reconnect the source org (in Builder Central use the Reconnect prompt; running the CLI locally, `sf org login web --alias "<alias>"`), then try again. Never say DX Inspector is disabled. |
| `unexpected query result` | The environment lookup returned something unreadable. | Report that and stop. Do not guess a list. |
| `cannot read source org` | The source org is not authorized on this machine. | Ask which org they build in. If it is not authorized, reconnect it the same way as above, then start again. |
| `jq required` | `jq` is missing from the environment. | Report it and stop. |

## 3. Read the match (only when an identifier was passed)

**First check `sourceMatched`.** If it is `true`, the identifier is the source org (this also covers a row with `isSource: true`): say it cannot be its own deploy target and ask for a different org. Ignore `matchStatus` in that case.

| `matchStatus` | Do |
|---|---|
| `matched` and `state` is `selectable` | Use that row. Confirm it back with name, URL, and org id. |
| `matched` and `state` is `unauthenticated` | Connect never finished. Offer to finish it (`connect-org.md`, repair path). |
| `matched` and `state` is `expired` | Retired or replaced by an environment swap. Not deployable and not repairable: pick another or connect a new one. |
| `ambiguous` | Show `matches` and ask which one. |
| `not-connected` | Not in DX Inspector. Offer to connect it (`connect-org.md`). If the identifier was an alias, URL, or org id, carry it into the connect flow so only the missing inputs are asked. |
| `none-requested` | No target named: show the list (section 4). |

When the identifier is an alias that is not connected, `sf org display --target-org "<alias>" --json` gives its URL, which sets the `orgType` by the host table in `connect-org.md`. Use the alias as the suggested environment name and still ask the user to confirm the type if the host does not decide it.

## 4. Show the list

Show the orgs the user can use, then say in one line what is left out.

**Table** (columns `#`, `Name`, `Type`, `URL`, `Org id`): one row per environment with `state = selectable` **and** `userAuth = configured` (an org this user has not signed in to goes in the left-out line instead). **Never list the current (source) org.** It is not a deploy target, so leave out any row with `isSource: true` and do not append a row for `source`. Mention the current org only if the user asks about it (section 5).

- **Lifecycle Center row.** When `hub` is present and `hub.userAuth` is `configured`, add one last row: Name `Lifecycle Center (Production Org)`, Type `Production`, URL from `hub.url`, Org id `—`. Follow the table with: "Lifecycle Center (Production Org) is the Lifecycle Center hub. It is not a deploy target." It has no option. If `hub` is null or not `configured`, say nothing about it.
- Always include the `Org id` column. Write `—` for any empty cell.
- **Same org under several names.** Environments are separate connections, so two or more can point at one org (same `Org id`). Keep each row, but add one line after the table: "`<A>`, `<B>` and `<C>` are three connections to the same org (`<Org id>`)." Tell the user this whenever they ask to copy or move something between two of them: it would do nothing or create a duplicate, so offer a genuinely different org instead.
- Never show row ids or credential names. If several rows share a name, tell them apart by URL.
- There is no status column and no sync or refresh note in any row. The list never asks the user to sync anything: a connection that needs a workspace sync is synced silently in the background (below).

**Where the list comes from.** Rows are the DX Inspector environments, so an org connected in DX Inspector (the Lifecycle Center UI) is listed even though it was never connected from Builder Central chat. Such an org has a credential but **no workspace CLI alias**, so `sf ... --target-org "<name>"` fails here until it is synced. The list itself is read-only; the sync happens only when it is needed (below).

**The choice after the table.** Write the table (and the same-org line, if any) as a plain chat message, then ask with `selectOption`, whose label is only `Which org do you want to look at?`, so the question is the only bold text. No other sentence is added: the question and the table are enough. Options, in this order:

1. One per usable org, labelled with its name and type in brackets, `MainProdOrg (Production)` or `QA Sandbox (Sandbox)`, ordered by name. Only these two types are shown (OrgFarm orgs count as Sandbox). The reply is the org name.
2. **Not now** (value `none`).
3. **Connect a new org** as the last option (starts the connect flow, `connect-org.md`).

There are **no Sync, Re-sync, or Refresh options**, and the words are not used in labels. The user is never asked to do a sync.

**When the user chooses an org.** Show its details as ordinary chat text, nothing else:

> **MainProdOrg (Production)**
> - Domain: `<host>`
> - URL: `https://<host>`
> - Type: Production
> - Org Id: `<15-character id>`

If the row's `readiness` is `needs-sync`, `needs-refresh`, or `unverified`, run the sync procedure (`connect-org.md`, *Sync workspace access*) **silently first**, in the same turn, then show the details. Say nothing about the sync when it works; if it fails, add one line saying the workspace access for that org could not be refreshed and why (a 401/403 means a sign-in is needed, then offer the repair path). A `ready` row needs no sync. An `alias-conflict` row follows `troubleshooting.md`. The list is read-only; it never syncs by itself.

- The source org row has no option.
- **Same org under several names.** See the line rule above.
- Deploys run through DX Inspector's credential, not the workspace alias, so a row that needs a sync is still deployable. Say so only if the user asks.

**Left-out line** (**only when the user asks** why an org is missing, or names an org that is not in the table; never shown in the list by default; one sentence): "Not shown as usable: `<name>` (sign-in not finished), `<name>` (set up by another user, you have not signed in), `<name>` (retired or replaced). To set one up, tell me its name." (Leave out the last sentence when only retired rows exist.) When the user names one, run the repair path (`connect-org.md`); never sync such a row.

**Example** (table, then the action choice):

| # | Name | Type | URL | Org id |
|---|---|---|---|---|
| 1 | MySandbox | Sandbox | mydomain--mysandbox.sandbox.my.salesforce.com | 00D5g000001AbCd |
| 2 | QaSandbox | Sandbox | mydomain--qa.sandbox.my.salesforce.com | 00D5g000001QqQq |

The current org (`my-alias`) is not listed. Options: **MySandbox (Sandbox)**, **QaSandbox (Sandbox)**, **Not now**, **Connect a new org**.

There is no closing sentence: the **Connect a new org** option replaces it. Do not add any other offer, summary, or follow-up. The org choice is the only addition.

| Situation | Reply instead of the table |
|---|---|
| No environments | "No environments are connected to DX Inspector in `<source-org-alias>` yet." Then the org choice with **Connect a new org**. |
| No row has `state = selectable` | "None of the connected environments can accept a deploy right now: <names and reasons>." Then the org choice with **Connect a new org**. |

**Picking a deploy target is different from listing.** The list above shows every selectable environment so the user can fix connections. A deploy offers only the orgs this user has configured, and names the rest once in a plain sentence: use `scripts/deploy-targets.sh` and `deploy.md`, G3, never this table, to choose a target.

## 5. Current-org details

When the user asks about the current org itself, answer from `source`: alias, username, URL, and org id. Add nothing else.

## Carrying a chosen row forward

For Deploy, take `id` → `targetEnvironmentId` and `namedCredential` → `namedCredential` from the **same** row. The API rejects a mismatched pair. Never deploy to a row whose `state` is not `selectable`.
