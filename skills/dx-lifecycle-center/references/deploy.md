# Deploy, validate, or quick deploy (Operation D)

Deploys metadata that already exists in the **source org** (the org the user built in) to a **target environment** connected in DX Inspector. It calls `POST /connect/devops/simple-deploy/deploy`, then polls `GET` until the request reaches a final status.

Metadata only. Data (record) deploys are not supported. Needs the source org to be at or above `minApiVersion` in the SKILL.md front matter. The version in every path below is the org's own API version, read once (`API_VERSION`), never typed in.

| Mode | When | Request body |
|---|---|---|
| `deploy` (default) | The user wants the components in the target | `references/request-body.md` |
| `validate` | The user asks for a check only. Never switch the mode without their agreement | `isCheckDeploy: true` |
| `quickDeploy` | The user has a successful validation id (`0Af…`) to deploy | `isQuickDeploy: true` + `checkDeployIdentifier` |
| `guidedDeploy` | The user asks to deploy and names **no components**, or says "all", "everything", "pending", or "what we built" | See [Guided deploy](#guided-deploy-g1-to-g8) |

A request that **names components** skips G1 and uses Step 1 onward, with the same preview as its confirmation (Step 4). `validate` and `quickDeploy` always use Step 1 onward, because the manifest API has no check-only or quick-deploy mode.

## Guided deploy (G1 to G8)

Every deploy without named components runs the same eight steps in order. **Work files:** the shell resets between calls, so do not rely on shell variables. Create one folder per deploy, `mkdir -p "${TMPDIR:-/tmp}/dlc-deploy"`, and use these literal paths in every command: `merged.json` (G2 read), `confirmed.json` (the exact merged response the preview was built from), `components.json` (the `[{name,type,operation}]` list), and `body.json` (the submit body). Delete the folder's files when a new deploy starts. Each step asks at most one question. **Message layout:** the facts (org table, preview) are written as a plain chat message just above the `selectOption` question, and the label is only the question, because the whole label renders bold. Keep the markup light. Source org, API version, one target per run, test levels, polling, and reporting are the same as in the rest of this file.

| Step | What | Question asked |
|---|---|---|
| G1 | Scope | "What do you want to deploy?" (radio) |
| G2 | Read the components | none |
| G3 | Target org | "Which org do you want to deploy to?" (radio) |
| G4 | Preview and confirmation | "Deploy N changes to <org>?" (Deploy / Cancel, once) |
| G5 | Submit | none |
| G6 | Poll | none |
| G7 | Report and re-list | none |
| G8 | Same changes to another org | only when the user asks |

**G1. Scope.** The label is the question followed by the **current-org hint**, exactly:

```text
What do you want to deploy?

To deploy to the current org, choose the Deploy option at the top. It deploys your metadata to the current org.
```

Write the hint word for word and add nothing about it. Call `selectOption` with that label and exactly two options. The hint goes once per guided deploy: when the request already decides the scope and G1 is skipped, put it at the end of the G3 label instead. The options are:

| Option | Value | Components come from |
|---|---|---|
| All Pending Changes | `all` | The merged manifest (G2, source `all`) |
| Components on this chat | `chat` | What this conversation created or changed (G2, source `chat`) |

Skip the question only when the request already decides it: "everything", "all", "pending", "waiting", "Builder Central changes" mean `all`; "what we built", "this chat", "these", "the class I just made" mean `chat`. A request that names components skips G1 and G2 (Step 1 gives the list). If `selectOption` is unavailable, show the two choices as a short list and wait for the reply. When G8 applies, G1 has a third option (see G8).

**G2. Read the components.**

*Source `all`* (read-only, no confirmation):

```bash
API_VERSION=$(sf org display --json -o "<source-org-alias>" | jq -r .result.apiVersion)
sf api request rest "/services/data/v${API_VERSION}/connect/devops/manifests/merged" \
  -H "X-Chatter-Entity-Encoding:false" --target-org "<source-org-alias>" > "${TMPDIR:-/tmp}/dlc-deploy/merged.json"
```

Each component has `name`, `type`, `operation` (`DEPLOY` or `DELETE`), and `lastModifiedDate` (not shown in the preview). The response also has `manifestIds`, `componentCount`, `deployInProgress`, and `lastDeployError`. Keep `manifestIds` unchanged. Never show an id. The merged list holds only manifests that are **pending or failed**: a manifest already deployed to some org is not in it (see G8).

| Result | Do |
|---|---|
| The call fails (403 `FUNCTIONALITY_NOT_ENABLED`, 401, timeout, no `components` field) | Do not guess a list. 403 `FUNCTIONALITY_NOT_ENABLED`: say deploying from Builder Central is not turned on for this org or user, and offer to deploy named components instead (Step 1). 401 or an expired session: sync or retry once yourself, then stop. Anything else: `references/error-handling.md`. |
| `deployInProgress` is `true` | Say a deploy is already running. Submit nothing. |
| `components` is empty | Say "Nothing is waiting to deploy from Builder Central." If G8 applies, offer it; otherwise offer to deploy components from this chat or named components (Step 1). Stop. |
| Otherwise | Keep the list and `manifestIds`. Go to G3. |

*Source `chat`*: the components are the ones this conversation created or changed, with the exact name and Metadata API type from the work done here, never guessed. Operation is `add` for a new component and `modify` for an edited one; `delete` only when the user asked to remove one. If this chat produced nothing, ask which components to deploy (Step 1) and use that list. A chat deploy never uses the manifest API.

Write the list to `components.json` as the JSON array `[{"name","type","operation"}]`: for `all`, `jq '.components' "${TMPDIR:-/tmp}/dlc-deploy/merged.json" > "${TMPDIR:-/tmp}/dlc-deploy/components.json"` and copy `merged.json` to `confirmed.json` in the same folder once the preview is shown (G4).

**G3. Target org.** Run the picker data:

```bash
bash scripts/deploy-targets.sh "<source-org-alias>"
```

`configured` holds the only orgs this user can deploy to now: selectable, and **this user's own sign-in is configured**. `notConfigured` holds orgs listed in DX Inspector that this user cannot use yet: sign-in not finished, connected only by another user, or not verifiable. **They are never offered as a deploy target**, even when someone else authorized them. The source org, the Lifecycle Center org, and retired environments never appear in either list.

If the request already names a target, find it in `configured` by name, URL, or org id. Found: use it and go to G4. Named but only in `notConfigured`: say it is not configured for this user and start the configure step below for that org. Named but nowhere: offer to connect it (`connect-org.md`). Source org named: say it cannot be its own target.

Otherwise write the table and the note as a plain chat message, then ask once with `selectOption`. The `selectOption` label is only the question, because the whole label renders bold:

```text
Which org do you want to deploy to?
```

The plain chat message above it (not bold, no bold in the table):

```text
| Environment Name | Type | URL | Org Id |
|---|---|---|---|
| <name> | Production | <host> | <15-char id> |

Not configured, so not shown above: <name> (<reason>), <name> (<reason>). To set one up, tell me its name, or say connect a new org.
```

Options: the configured orgs, one per org, ordered by name, then **Connect a new org** (value `connect`) as the last option. The option label is the name with its type in brackets, `<Name> (Production)` or `<Name> (Sandbox)` (value `env:<id>` using the row's `id`). An org that is not configured is never a radio option: no Configure or Check again options. It stays in the plain sentence above the question, which ends "To set one up, tell me its name, or say connect a new org." When the user then names one (a typed reply, or "configure dev12"), run the repair path (Configure below) for it, or the connect flow for "connect a new org". A row whose reason is "sign-in could not be verified" cannot be fixed by signing in again: tell the user, and re-run `deploy-targets.sh` once if they ask to check again. Always carry the row `id` forward, never the name: two environments can share a name or point at one org. The sentence is left out when the not-configured list is empty. When `configured` is empty, write "No org is configured for you yet." and the sentence in chat, then ask with the question label and a radio that has the single option **Connect a new org**. If `selectOption` is unavailable, print the same table and sentence and ask for the name.

- **Configure** (the user named a not-configured org): run the repair path in `connect-org.md` for that environment: fresh sign-in link, the user replies done, one PATCH. It covers both "sign-in not finished" and "connected by another user" (the link signs in **as this user**). After **Done**, run `deploy-targets.sh` again. If the org is now in `configured`, say "`<name>` is configured. Continuing with your deploy." and go to G4 with it. If it is still not configured, say what is missing (`references/troubleshooting.md`) and ask again. Never use an org that is not in `configured`.
- **Connect a new org** (`connect`, or the user asked for it): run the Connect text-box question and flow (`connect-org.md`, Steps 1 to 5). Afterwards run `deploy-targets.sh` and require the org to be in `configured`; then say "`<name>` is configured. Continuing with your deploy." and go to G4.

Choosing a target only answers the target question. It is never the go-ahead.

**G4. Preview and confirmation.** Ask **exactly once** per deploy. Build the preview text with the script so the layout never varies:

```bash
bash scripts/build-preview.sh "<source-org-alias>" "<target environment id>" "${TMPDIR:-/tmp}/dlc-deploy/components.json" [--tests "<level>"] [--note "<lastDeployError>"]
bash scripts/build-preview.sh ...same arguments... --title     # one line: Deploy N changes to <name> (<Type>)?
```

Run it twice with the same arguments: once for the preview text, once with `--title` for the first line of the label.

Pass `--tests "<level>"` only when the user asked for a specific test level (G5); otherwise leave it out and the preview shows `Tests: Default`. Pass `--note` with `lastDeployError` from the merged response when it is set (it means an earlier deploy of these changes failed). Without `--title` the script prints, under bold section titles the Source Org (host, type, org id) and Target Org (host, type, org id) as bullets, and the change table `File Name | Metadata Type` (a delete row shows "(delete)" after its name, and the source type is left out when it cannot be read), every row, none left out, ordered by Metadata Type then File Name. There are no Operation, Last Modified By or Modified On columns. The target is given by environment **id** (from the picked row), so the preview describes exactly the row whose credential G5 sends. Exit `2` means the target is not usable (go back to G3, or Step 2 for named components); exit `3` means no components (stop). The script adds a `Removes: N` line when any row is a delete; do not write your own callout.

Print the preview text (the script run without `--title`) **unchanged** as a plain chat message, then call `selectOption` once. The label is only the `--title` line, because the whole label renders bold. Options **Deploy** (value `deploy`) and **Cancel** (value `cancel`), and nothing else: no "change target", no second question. Write nothing after the question and do not repeat the facts in other words; the preview message is the only text before it. If `selectOption` is not available, print the script output, then "Reply **deploy** to continue or **cancel** to stop." and wait.

- Only **Deploy**, or a yes to the question shown last, counts. A "deploy" or "yes" that arrives after anything else happened (another question, a connect, a failed call, a new topic) starts over at G1. Never reuse an old preview, list, or `manifestIds`.
- When the question returns `deploy`, go straight to G5. Never call `selectOption` again for this deploy. When it returns `cancel` or anything else, submit nothing and say nothing was deployed.
- The script's `Removes:` and `Tests:` lines are the only callouts, apart from the one redeploy sentence G8 adds. Do not edit the preview by hand.
- The list cannot be edited in chat. If the user wants to leave one out, say a Builder Central deploy takes everything pending, and offer the `chat` scope or named components (Step 1).
- One component: the title says "1 change".

**G5. Submit.** Test level: always omit it, so the org's default applies, and the preview shows `Tests: Default`. Only when the user asks for specific tests (`RunSpecifiedTests`), ask for the Apex test class names before G4 so they appear in the preview. `tests` is only allowed with that level.

*Source `all`.* First re-run the merged read (G2), right before the call. If `deployInProgress` is now `true`, submit nothing and say a deploy is already running. Compare the re-read with `confirmed.json` using the same canonical form on both: `jq -S '{ids:(.manifestIds|sort), comps:(.components|map({name,type,operation,lastModifiedDate})|sort_by(.name,.type,.operation))}'`. The two outputs must be byte-identical: same manifest ids **and** same components, so a manifest saved again with different content is caught. Equal: submit. Different (a manifest was added, removed, changed, or deployed from another tab): submit nothing, say the waiting list changed and that nothing was deployed, and stop. This is not a second question: the user's next "deploy" starts a new deploy at G1. The manifest API takes `testLevel` and `tests` at the top level, not `testOptions`:

Build the body from `confirmed.json` with `jq`, never by typing the ids. Omit `testLevel` unless the user asked for a specific level. Read the API version again in this command (shell variables do not survive):

```bash
API_VERSION=$(sf org display --json -o "<source-org-alias>" | jq -r .result.apiVersion)
D="${TMPDIR:-/tmp}/dlc-deploy"
jq --arg nc "<NamedCredential>" --arg env "<DevopsEnvironment Id>" \
  '{manifestIds, namedCredential:$nc, targetEnvironmentId:$env}' "$D/confirmed.json" > "$D/body.json"
sf api request rest "/services/data/v${API_VERSION}/connect/devops/manifests/deploy" \
  --method POST --body @"$D/body.json" -H "X-Chatter-Entity-Encoding:false" --target-org "<source-org-alias>"
```

*Source `chat` (and G8 `again`).* Build `changes[]` as `{fullName, type, operation}` from the confirmed list (`name` becomes `fullName`; `add`, `modify`, `delete` as is; a manifest `DEPLOY` becomes `modify`, `DELETE` becomes `delete`) and build the body as in Step 3 (body shape and `testOptions` only; the validate recommendation in Step 3 does not apply here) and submit with Step 5.

`namedCredential` and `targetEnvironmentId` come from the **same** `configured` row. Read `requestId`. If it is absent, use `references/error-handling.md`. One attempt only. If the call times out with no answer, never resubmit: for `all`, run the merged read once. `deployInProgress` `true` means it went through (report the status when asked). If the same `manifestIds` are all still listed, `deployInProgress` is `false`, and `lastDeployError` is unchanged, say it did not start and ask before trying again. Anything else (the list is empty or changed, or `lastDeployError` is new) means the deploy may already have finished: say the result is unknown, show what the list now holds, and ask before doing anything.

**G6. Poll.** Exactly as Step 6 with the `requestId`. While it runs say "Deploying your changes to **<target host>**…".

**G7. Report and re-list.** Report as Step 7, then for source `all` read the merged list again.

- **Succeeded:** for `all` the list is empty. Say "Your changes have been successfully deployed to **<environment name>**." and add one line with a link `[Open <Sandbox|Production|name>](https://<target host>)`, using only the resolver host. Keep the confirmed components (name, type, operation) and the target name as the **last deployed set** of this conversation (G8).
- **Partly done or unknown** (the list still has components, or the re-read fails): say what the poll reported, do not claim everything deployed, and give the `requestId`.
- **Failed:** Step 7's failure report. For `all` the manifests come back as pending or failed and the changes stay available for the next deploy. Ask before trying again; a retry starts at G1 and needs a new preview.

**G8. Same changes to another org.** Deploying the same changes to a second org (QA, then UAT) is common, but after a successful deploy those manifests are marked deployed and drop out of the merged list. Core records the status per manifest, not per target (see `examples/workflows.md`, *Same changes to a second org*). The skill covers it inside one conversation:

- It applies when the user says "same changes", "now to <org>", "another org", or "deploy to <org> too" **and** this conversation holds a last deployed set (G7).
- Before G1, run the read-only merged read (G2) so the question can be built from real data. G1 then offers a third option, "The same N changes just deployed to <org>" (value `again`), in addition to the two above. If that read shows the merged list is empty, ask the same question without the `all` option. If the user's words already decide it ("the same changes"), skip the question and use `again`.
- `again` skips G2's read, takes the stored set, and continues at G3 with the target list **without any org the set was already deployed to** (the conversation keeps every target it went to, not only the last). G4 shows the same preview layout, and G5 submits as source `chat` (named components through simple-deploy). The preview works as the confirmation for the new target. Add the sentence "This deploys the current versions of these components from <source>." in the preview text, because simple-deploy retrieves the source org's current state, which can differ from the first deploy if components were edited since.
- Stored sets live only in the conversation. In a new chat, or after the conversation was compacted so that no set is held, say that the changes were already deployed and that the pending list no longer has them. Then offer to deploy named components (Step 1) or to save the changes again from Builder Central so they return to the pending list. Never invent a set.
- The permanent fix is a Core change: keep the manifest as content and record each deploy per target environment, so the merged list can skip only what is already deployed to the chosen target. Until then this skill must not claim the changes are still pending.

Only the user's own manifests are listed and deployed.

## Before Step 1

1. Source org: the alias the user named, else the default org from `sf org display --json`. If it cannot be read, ask which org they build in.
2. Read `result.apiVersion` from that output as `API_VERSION` and use it in every path. If it is below `minApiVersion` (SKILL.md front matter), stop and say the org's API version is too old for this skill.
3. One target per run. If the user names several, deploy to the first, finish, and ask before starting the next. Each target gets its own confirmation (Step 4).

## Step 1: Components

Skip this step for `quickDeploy`: it sends no `changes`.

Also skip the question below when the components came from the G1 `chat` choice: use the components created or changed in this conversation, with their types, and go straight to the operation mapping.

Ask: "Which components do you want to deploy? Give the name and type of each (for example `AccountService` ApexClass, `Account.Tier__c` CustomField), and tell me whether each is **new**, **changed**, or **removed**."

Map the answer to the wire `operation`: new → `add`, changed → `modify`, removed → `delete`. Anything unclear → `modify`.

Build `changes[]` as `{fullName, type, operation}`. All three are required and non-blank. Types are Metadata API type names (`ApexClass`, `CustomObject`, `CustomField`, `Flow`, `LightningComponentBundle`, …). If the user gives a name without a type, ask; do not guess.

## Step 2: Target environment

Run `scripts/deploy-targets.sh` (G3) so only orgs **configured for this user** are offered. With a named identifier, also follow `references/list-orgs.md` (sections 1 to 3) to resolve it. Then:

| Outcome | Do |
|---|---|
| Target is `matched`, `selectable`, and in the `configured` list | Carry `id` and `namedCredential` from that row. Go to Step 3. |
| No target named yet | Ask with the G3 picker (configured orgs only). |
| `selectable` but not in `configured` (`userAuth` is not `configured`) | Not usable by this user. Say it is not configured for this user and, if they agree, run the repair path, then continue as below. |
| `not-connected` | Offer to connect it. If the user agrees, run `references/connect-org.md` (deploy-target mode), then **continue as below**. |
| `unauthenticated`, or `selectable` but the current user has not signed in to it (`needs-my-signin`) | Offer to finish connecting it (repair path), then continue as below. |
| `expired` | Not deployable. Ask for another target or offer to connect a new one. |

**Continuing after a connect.** When the connect flow finishes and the environment shows as `selectable`, tell the user in one sentence that `<name>` is now connected, and that you will continue the deploy of `<components>` to it. Then go straight to Step 3 and Step 4. The Step 4 message is the confirmation they give before anything is deployed; connecting an org never deploys by itself.

If the user connected the org but gave no components yet, ask for them (Step 1) after the connect.

## Step 3: Build the request

Create the work folder (`mkdir -p "${TMPDIR:-/tmp}/dlc-deploy"`) and write the POST body to `${TMPDIR:-/tmp}/dlc-deploy/body.json` (this avoids shell-quoting nested JSON):

```json
{
  "namedCredential": "<NamedCredential>",
  "targetEnvironmentId": "<DevopsEnvironment Id>",
  "requestBody": {
    "changes": [{"fullName": "AccountService", "type": "ApexClass", "operation": "modify"}]
  }
}
```

Mode variants and test-level rules: `references/request-body.md`.

- **Production target:** the test level is the default, shown as `Tests: Default` on the preview. Recommend a `validate` run first **only when the user asked for validate or check-only**, or has not yet confirmed anything (before the Step 4 question, never after the user picked Deploy). An explicit user choice of test level always wins.
- **Quick deploy:** the validation id comes from the user or from an earlier `validate` in this conversation (`metadata.deployId`). If you have neither, ask for it. Never invent one. Send only `isQuickDeploy` and `checkDeployIdentifier`, never `changes` or `testOptions`.

## Step 4: Confirmation gate

**This call changes the target org (except `validate`). Do not proceed without an explicit yes.** Build the preview with `scripts/build-preview.sh` and ask the single Deploy / Cancel question exactly as G4 does (same label, same options, same rules), with the components written to `${TMPDIR:-/tmp}/dlc-deploy/components.json` as `[{name,type,operation}]` (`name` is the `fullName`; `add`, `modify`, `delete`). The `deploy` answer is final. Without `selectOption`, end with "Reply deploy to continue or cancel to stop." and wait.

For **quick deploy**, build the preview text and the `--title` line (the preview is the plain chat message above the question and the label is the title line only, as in G4) with `build-preview.sh "<source>" "<target environment id>" --validation-id <0Af…>`, and use the same target environment the validation ran against. If the user gives only the id, ask which target it was validated against.

The script's `Removes:` and `Tests:` lines are the only callouts, apart from the one redeploy sentence G8 adds; add nothing else. `validate` does not change the target, so it needs no confirmation, but still state what you are about to validate.

## Step 5: Submit

```bash
API_VERSION=$(sf org display --json -o "<source-org-alias>" | jq -r .result.apiVersion)
sf api request rest \
  "/services/data/v${API_VERSION}/connect/devops/simple-deploy/deploy" \
  --method POST \
  --body @"${TMPDIR:-/tmp}/dlc-deploy/body.json" \
  --target-org "<source-org-alias>"
```

Read `response.requestId`. If it is absent, the call failed: use `references/error-handling.md`. Make **one** attempt. Never retry in a loop, never resubmit after a timeout, and never invent a `requestId`.

## Step 6: Poll to completion

Polling is automatic and read-only. Every check reads **two sources**, and a terminal state from **either** one ends it: the Simple Deploy status endpoint (live `step`, `metadata.deployId`) and the `DevopsRequestInfo` record for the `requestId` (`Status` is `SUCCESS` or `ERROR`; it is the same record commit polling uses).

```bash
bash scripts/poll-deploy-status.sh <requestId> "<source-org-alias>" 10 100
```

Checks come at 3 s, then 5 s, then every 10 s, for at most **100 seconds**, about 2 minutes in all. Set the shell tool timeout to at least 180 seconds so the run is not killed before it exits. Progress lines (`status=… step=… request-info=…`) go to stderr; relay the current step to the user while waiting. Never say the deploy is "still waiting" after the script has printed a result.

On a failed deploy the script also reads the failure detail that Core attaches to the request (the `DEPLOYMENT_COMPLETED` `DevopsActivityLog` row). Core fills it in a few seconds after the failure by calling the target org's Metadata API through the deploy's named credential, so **no login to the target org is needed**. The script waits up to 20 s for it (`DETAIL_WAIT`), and skips the wait when the deploy failed before reaching the target org.

The script prints one JSON object when it ends:

| Field | Meaning |
|---|---|
| `outcome` | `SUCCEEDED`, `FAILED`, `NOT_FOUND`, `TIMEOUT` (poll ran out of time), or `IN_PROGRESS` (`--once` only) |
| `step`, `status` | Last phase seen (`RETRIEVE_METADATA`, `DEPLOY_METADATA`, `VALIDATE_METADATA`, …) and its status |
| `deployId` | The target org's deploy id (`0Af…`). For a successful `validate` this is the id for a quick deploy |
| `message`, `errorDetails`, `activityMessage` | Failure text. For a failure before the target org (retrieve or validation) this already names the problem; for a failed target deploy it is generic ("Metadata deployment failed with status: Failed"). Prefer these over `errorMessage`, which can be HTML-escaped (`&#39;`) |
| `deployJobLogURL` | Per-component detail, in the target org |
| `errorDetail` | Core's detail for a failed target deploy: `numberComponentErrors`, `componentFailures[]` (`componentType`, `fileName`, `problem`, `problemType`, `lineNumber`, `columnNumber`), `testFailures[]` (`name`, `methodName`, `message`, `stackTrace`), `errorMessage` (for example a code-coverage shortfall), `truncated` (only the first 5 of each are kept). `null` when none |
| `errorDetailUnavailable` | `true` when Core recorded that no detail will come |
| `decidedBy` | `endpoint` or `request-info`: which source reported the final state |
| `response` | The raw endpoint response |

Exit codes: `0` succeeded, `2` failed or not found, `3` timeout, `1` usage error or both sources failed, `4` still processing (`--once` only). `outcome` tells `FAILED` from `NOT_FOUND`.

`NOT_FOUND` right after a submit can be transient (the script allows a short grace period, and a `DevopsRequestInfo` row overrides it). If it persists, the id is unknown or older than about 2 days.

On timeout (exit `3`, `outcome` `TIMEOUT`, about 2 minutes), stop polling and tell the user, in plain words, that the deploy has not reported a final status yet but may still be running. Give them what they need to check it later:

- **Request token (`requestId`)**: "Send this id back to get its status."
- **Deployment id (`deployId`, starts `0Af`)**, only if the result has one: it is the deploy job in the target org. They can find it in the target org under Setup → Deployment Status, or at `deployJobLogURL`.
- The `step` it had reached.
- That the deploy also shows in DX Inspector's activity history for this org.

Example: "Your deploy to `<target>` has not reported a final status after 2 minutes. It was at `DEPLOY_METADATA` and may still be running. Request token: `<requestId>`. Deployment id: `<deployId>`. Send the request token back at any time to check the status, or look up the deployment id in `<target>` under Setup → Deployment Status." Never resubmit, and do not keep polling.

For a one-off check, put `--once` **first**: `bash scripts/poll-deploy-status.sh --once <requestId> "<source-org-alias>"`. It exits `4` while the request is still processing: report the current `step` and do not poll again unless the user asks. With `--once` there is no grace period, so `NOT_FOUND` right after a submit may be transient: say the request is not visible yet and check again shortly, not that it failed.

If the user gives a `requestId` to check (also when they come back with the id from a timeout), skip Steps 1 to 5 and check it once with `--once`, using the source org alias. If the user asks for the status without an id, use the `requestId` from earlier in this conversation; if there is none, ask for it. Then report as in Step 7.

## Step 7: Report

Summarize in plain language: what was deployed, from where, to where, and the outcome. No raw JSON.

- **Succeeded:** say so, with the completion time (`completedAt`). After a successful `validate`, give `deployId` as the validation id and offer a quick deploy with it.
- **Failed:** always show the error, never just "failed".
  1. Say which `step` failed. If `errorDetail` is present, use it: list each `errorDetail.componentFailures` entry as `<fileName> (<componentType>), line <lineNumber>: <problem>`, each `testFailures` entry as `<name>.<methodName>: <message>`, and always include `errorDetail.errorMessage` when set (a code-coverage shortfall appears only there, with `numberComponentErrors` at 0). If `truncated` is true, say only the first few are shown and give `deployJobLogURL`.
  2. If `errorDetail` is `null`, quote `activityMessage` (else `errorDetails`, else `message`). A failure at `RETRIEVE_METADATA` or validation, such as "Entity of type 'CustomField' named 'Book__c.Author__c' cannot be found", is complete as is: the component is missing from the source org.
  3. If `errorDetail` is `null` and the message is only the generic "Metadata deployment failed with status: Failed", the detail was not attached in time (or `errorDetailUnavailable` is `true`). Say so, give `deployJobLogURL` (also Setup → Deployment Status in the target org), and offer to check again shortly with `--once`.
  4. Map the error with `references/error-handling.md`, and ask before retrying. Never resubmit on your own.

## Gotchas

| Gotcha | What to do |
|---|---|
| Component not in the source org | The deploy retrieves from the source org. Confirm the name and type exist there before submitting. |
| Quick deploy with `changes` | Forbidden. Send only `isQuickDeploy` and `checkDeployIdentifier`. |
| Target equals the source org | Not allowed. Ask for a different target. |
| An id starting `0Af` | It is a validation id, not a `requestId`. Never poll it. If the user gives one alone, ask whether to quick deploy it, and to which target. |
| Stale target login | Shows only at deploy time (`Bad_OAuth_Token`, `TARGET_ORG_SESSION_EXPIRED`). Reconnect that environment (`connect-org.md`, repair path), then ask before retrying. |
