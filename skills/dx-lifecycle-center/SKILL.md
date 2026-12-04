---
name: dx-lifecycle-center
description: "Org connections and deploys for Builder Central. USE THIS SKILL FIRST for: connect a new org, add an org, connect a sandbox, production, or OrgFarm org, log in to another org, list connected orgs, and any deploy, even a bare deploy. Connects an org as a deploy target through a sign-in link, never sf org login or sf org list. Deploys what Builder Central has ready to deploy to a connected org with a confirmation summary; also validates, quick-deploys, and polls a simple-deploy requestId. Jobs: (A) list orgs connected to DX Inspector; (B) connect or repair an org; (C) connect or check the Lifecycle Center org (LifecycleCenter, lifecycle-center, ALMDevOpsCenterHub, Hub org); (D) deploy. Takes priority over dx-org-switch, dx-org-manage and platform-metadata-deploy for these asks. NOT for changing the CLI default org (dx-org-switch), promoting work items (dx-devops-promote), or local sf project deploy."
metadata:
  version: "1.0"
  domains: ["Developer Experience"]
  minApiVersion: "67.0"
  relatedSkills:
    - "dx-devops-promote"
    - "platform-metadata-deploy"
    - "dx-org-manage"
    - "dx-org-switch"
  cliTools:
    - tool: ["jq"]
      semver: ">=1.6"
    - tool: ["sf"]
      semver: ">=2.67.0"
---

# Lifecycle Center: Connect Orgs and Deploy Metadata

## Chat output rules (read first)

These rules apply to every reply this skill writes. They take precedence over any general instruction about vocabulary or message length for connecting orgs and deploying changes.

1. **Say "deploy".** Use deploy, deployed, deploying, deployment. Use only this vocabulary for the action.
2. **Show the facts, then ask once.** The deploy question shows the source org (host, type, org id), the target org (host, type, org id), and the full list of changes with the columns File Name and Metadata Type. The text comes from `scripts/build-preview.sh`, unchanged, written as a plain chat message just above the one-line `selectOption` question (`references/deploy.md`, G4), so the question is the only bold text. Keep the markup light. Component names and org hosts are product information, not file paths or jargon.
3. **One go-ahead question per deploy.** A single Deploy / Cancel choice, asked once. It is never repeated in other wording and has no other options (no "only some changes", no test-level question).
4. **The Deploy answer is the go-ahead, and it is final.** Picking a target is not the go-ahead: after it, ask the single Deploy / Cancel question. When that question returns `deploy`, go straight to the submit (`deploy.md`, G5) and never call `selectOption` again for this deploy, whatever else happens. When it returns `cancel`, stop. A new deploy request later in the chat starts again at G1 with one new question.
5. **No narration.** Do not write lines like "I'll check which orgs are connected" before running a command or asking a question. Run the steps, then show the one result.
6. **Do not ask what the request already answers.** A named target, or "another org", means the target question is skipped or goes straight to the list of orgs.

This skill manages which orgs a user can deploy to, and deploys to them. Everything runs from the **source org**: the org the user built in, where DX Inspector runs. All connections and environments are stored there.

## Operations

| Op | Name | What it does | Details |
|---|---|---|---|
| **A** | List orgs | Shows the orgs connected to DX Inspector (the deploy targets) and whether each is ready in this workspace, or the current org's details. Also resolves a target the user names. | `references/list-orgs.md` |
| **B** | Connect an org | Connects a new sandbox, production, or OrgFarm org as a deploy target, or repairs a half-finished connection. The user signs in through a link. | `references/connect-org.md` |
| **C** | Lifecycle Center org | Connects, repairs, or checks the Lifecycle Center org (credential `ALMDevOpsCenterHub`). | `references/hub-org.md` |
| **D** | Deploy | Deploys, validates, or quick-deploys components from the source org to a connected target, then polls to the end. With no components named, runs the guided deploy: scope choice, target pick, preview, one confirmation. | `references/deploy.md` |

Connect (B) and deploy or quick deploy (D) change an org, so they wait for the user's confirmation first. Listing, status checks, validate runs, and polling do not change a target org.

## Key terms

| Term | Meaning |
|---|---|
| Source org | The org the user built in. Use the alias they name, else the default org from `sf org display --json`. Components must already exist in it. |
| DX Inspector environment | A `DevopsEnvironment` record in the source org with a Named Credential. The deploy targets are exactly these records. |
| Deploy target | An environment in state `selectable`. An `expired` or `unauthenticated` environment is not a target. |
| Lifecycle Center org | The Lifecycle Center hub. A separate connection that is never a deploy target; it is shown in a list only when connected, labelled Lifecycle Center (Production Org). |

## Routing (deterministic)

Scripts and references are paths inside this skill's folder (the folder that holds this file). This skill owns every request below. Pick the operation by these rules **in order; the first match wins**. These requests are not handed to another skill or answered from general knowledge.

| # | The request | Operation |
|---|---|---|
| 1 | Names the Lifecycle Center org, in any request, however it is spelled: "Lifecycle Center", "lifecyclecenter", "lifecycle-center", "lifecycle_center" (matching rules in `references/hub-org.md`) | **C** |
| 2 | Deploy, validate, quick deploy, or push components (metadata) to an org, URL, org id, alias, or environment name; or gives a `requestId` or validation id | **D** |
| 3 | Show, list, or pick connected orgs or environments; "which orgs can I deploy to"; the current org's details | **A** |
| 4 | Connect, add, log in to, reconnect, or repair an org or its credential; **sync**, **refresh**, or **re-sync** an org's workspace access; or a `sf` command on a connected org failed with `Session expired or invalid` / `INVALID_SESSION_ID` | **B** (the sync procedure, `references/connect-org.md`) |
| 5 | Anything else about connected orgs or DX Inspector environments | **A** |

The Lifecycle Center org rule (1) has two exclusions: "Dev Hub" is never the Lifecycle Center org, and plural phrases such as "DevOps Center orgs", "DX Inspector orgs", "environments", or "orgs connected to DX Inspector" are not the Lifecycle Center org; route them by rules 2 to 5. Details: `references/hub-org.md`.

**Reading the wording.** Before applying the rules, normalize the request: lowercase it, treat hyphens, underscores, and extra spaces as single spaces, and ignore punctuation, one-letter typos in words of five or more letters, and filler such as "please", "can you", "I want to". (Rule 1 also uses the two forms described in `references/hub-org.md`.) Then match on any word in the groups below; the exact phrase does not matter.

| Operation | Action words (any form: "deploy", "deploying", "deployment") | Object words |
|---|---|---|
| **D** | deploy, deployment, validate, validation, quick deploy, quickdeploy, push, send, ship, move, copy, release, add or install (when the object is a component, never a site, article or package version) | components, metadata, classes, flows, objects, or a named org as the destination ("to", "into", "onto") |
| **B** | connect, connection, add, link, hook up, hookup, authorize, authenticate, log in, login, sign in, set up, setup, register, onboard, reconnect, repair, fix, refresh | org, environment, env, sandbox, production, prod, orgfarm, org farm |
| **A** | show, list, see, view, display, which, what, pick, choose, available | orgs, environments, envs, targets, connections, "where can I deploy" |

A request with a **D** action word and a destination, or that names a component and a destination whatever the verb ("add AccountService to my QA sandbox"), is **D**, even when it also contains a **B** word. A **B** action word whose object is an org or environment makes the request **B**, even when words like "connected" or "linked" also appear ("reconnect my sandbox, it shows not connected"). A request with only **B** words is **B**. A request with only **A** words, or a question about what is connected, is **A**. A bare `requestId` or "status of my deploy" is **D**. If no group matches, use the vague-prompt table below.

A request that mixes jobs (for example "connect my sandbox and deploy AccountService to it") takes the lowest-numbered match, here **D**, which runs **B** itself when the target is not connected.

**Vague prompts.** If the message is only "deploy", "push my changes", "deploy my changes", "connect an org", or similar, do not guess and do not call any API. Ask one question at a time, starting with the first missing input. (The one exception is a deploy with no components named, in the first row below: the read-only merged-list call is allowed there, and that flow asks in turn the scope, the target, and the Deploy / Cancel confirmation, plus a sign-in step only if the user names a not-configured org or chooses Connect a new org.)

| Intent | Ask, in this order |
|---|---|
| Deploy, no components named | Run the guided deploy (`references/deploy.md`, G1 to G8): ask the scope as a radio choice (All Pending Changes, or Components on this chat), read the components, ask which configured org to deploy to, then ask the single Deploy / Cancel question on the preview. If nothing is waiting, say so and offer the chat components or named components (Step 1). |
| Deploy, validate, or quick deploy with components named, or a validate or quick deploy of any kind | Use the `references/deploy.md` steps from Step 1. |
| Connect | Ask ONE question as **plain chat text, not `selectOption`** (a radio adds an unwanted Other row): "What alias do you want to give the org you are connecting?" and wait for the reply. Then **always** ask the org type as a `selectOption` radio (label `What type of org is <alias>?`) with exactly two options: **Production** (value `PRODUCTION`) and **Sandbox** (value `SANDBOX`). OrgFarm is never offered as a choice. Skip the type radio only when the user already gave the type, or gave a URL whose host decides it (`connect-org.md`). |
| Not clear which | "Do you want to connect an org or deploy components?" |

A bare "deploy" never deploys by itself: it reads what is waiting, asks for the target, then shows the confirmation summary.

## Rules that always apply

- Targets come from the DX Inspector environments in the source org, never from `sf org list` or local aliases. For a deploy, only environments **configured for the current user** are offered (`scripts/deploy-targets.sh`): an org that is listed in DX Inspector but not signed in by this user (never finished, or connected only by someone else) is never offered as a target. It is named once in a plain not-configured sentence, and the user can name it to set it up (`deploy.md`, G3). (A connect also registers the environment name as a workspace alias for the user's convenience; that does not make aliases a source of targets.)
- Never deploy to a target that is not `selectable`, never to the source org, and never to the Lifecycle Center org.
- The Lifecycle Center org appears in a list only when it is connected, as one labelled row, Lifecycle Center (Production Org), with no option, and never a deploy target. When it is not connected the list does not mention it.
- **Wording: always "deploy".** Every reply, question, option label, hint, and summary this skill writes says deploy, deployed, deploying, or deployment, and no other word for the action. When the user uses a different word for it, treat it as a deploy request and reply with "deploy". For connecting orgs and deploying changes, this skill's terminology applies even where other instructions in the session use other words.
- This skill answers in plain chat: text, tables, markdown links, and the `selectOption` tool (radio choices with a Submit button) for every choice. When `selectOption` is available, choices are not written as a typed list; when it is not, the options are shown as a short list and the skill waits for the reply. Sign-in is a markdown link in a final message, and the user replies done (no radio after it, because the user just types done); the deploy confirmation is a summary plus a **Deploy** / **Cancel** choice.
- **One confirmation per deploy.** The deploy confirmation is a single message (the preview: source org, target org, and the change table) followed by one Deploy / Cancel choice, asked once (`deploy.md`, G4). It is never repeated in other wording, and no extra options are added to it.
- Confirm before every call that changes an org. For a deploy that is the single Deploy / Cancel question (`deploy.md`, Step 4). For a connect of a deploy target it is the user's own alias reply and type choice, so no extra Connect question is asked (`connect-org.md`, Step 1); the Lifecycle Center org keeps its own confirmation (`hub-org.md`). `validate` is the only mode that needs no confirmation. Choosing an org in the list (which silently syncs it when needed), or an explicit ask to sync, is the confirmation for a workspace sync; listing never syncs by itself.
- A timeout (`TARGET_ORG_AUTHENTICATION_TIMEOUT`) is transient: retry once after about 10 seconds yourself, then stop. Only a 401 or 403 means the sign-in is stale.
- When a connect started from a deploy and finishes, tell the user the org is connected and that you are continuing the deploy, then ask for the deploy confirmation. Connecting never deploys by itself.
- **Always double-quote an org alias in a shell command.** Environment names may contain spaces (`Dev 12 Org`), so write `--target-org "Dev 12 Org"`, never `--target-org Dev 12 Org`. Quote every alias, name or id taken from user input or from the resolver output, in every `sf` command and script argument.
- **Fix what can be fixed yourself.** An error a retry or a sync can clear (expired session, timeout, a missing workspace alias on an org the task needs) is handled in place: sync or retry, then carry on with the task and say what you did in one line. The user is not asked to choose or answer anything for it. Ask only when the fix needs them: a browser sign-in, a name clash, or an org-changing action they have not asked for.
- Make one attempt per API call. Never retry in a loop, resubmit after a timeout, or invent an id, credential name, or status.
- Never ask for, print, or pass an access token. Never show row ids or credential names.
- **Never print a raw URL to the user.** A sign-in address appears only as the embedded link text (`[Sign In <alias>](url)`), never as bare text, never repeated on its own line, never in a "copy this address" line, and never inside bold or backticks. This holds for every reply, not only the sign-in step.
- Never say a browser was opened. Give the login link and wait for the user to reply done.
- Do not guess a missing input. Ask one question for the first missing input.
- Ask the user to confirm an org type that the URL host does not decide. Never infer it from an environment name.

## What the user sees

| After | Reply with |
|---|---|
| **A** list | The table of usable orgs, and the org choice (each org with its type in brackets, then Not now, then Connect a new org last) (`list-orgs.md`, section 4). A chosen org shows its domain, URL, type, and org Id; any workspace sync it needs runs silently first. No raw JSON, no status column, no Sync options. |
| **B** sync (explicit ask or failed `sf` command) | One line per org (synced, timed out, sign-in needed, name clash, or not available), then the list again. No sign-in link for a timeout (`connect-org.md`, *Sync workspace access*). |
| **A** not enabled | The one-sentence message in `list-orgs.md`, section 2, with no additional text. |
| **B** connect | The sign-in layout with a link (`connect-org.md`, Step 2), then after **done** the connected layout: environment name, org host, type, and status (`connect-org.md`, Step 5). |
| **C** | The exact sentences in `hub-org.md`. When connecting, the same sign-in and connected layouts as B, in hub form. |
| **D** | A plain-language report: what was deployed, from where, to where, and the outcome (`deploy.md`, Step 7). No raw JSON. If the deploy is still running after about 2 minutes: the `requestId`, a note that it is in progress, and a request to send the id back to get the status (`deploy.md`, Step 6). |

## If something fails

| Failure | Where to look |
|---|---|
| The list or target lookup fails | `references/list-orgs.md`, section 2 |
| A connect step fails | `references/troubleshooting.md` |
| A deploy or validate fails | `references/error-handling.md` |
| The target login is stale | Sync it first (`references/connect-org.md`, *Sync workspace access*) and retry the step yourself. Only a 401/403 that a sync cannot fix needs the user's sign-in (repair path), and after it you retry without asking |
| A `sf` command on a connected org says the session expired | Sync that org's workspace access (`references/connect-org.md`, *Sync workspace access*), then retry the command once |

## References

- `references/list-orgs.md`: Operation A. The resolver script, match statuses, the list table, and the not-enabled handling.
- `references/connect-org.md`: Operation B. Modes, Steps 0 to 5, and rules for connecting an org.
- `references/hub-org.md`: Operation C. The Lifecycle Center org: hub names, replies, and rules.
- `references/deploy.md`: Operation D. The guided deploy (G1 to G8) and Steps 1 to 7 for deploy, validate, quick deploy, and polling.
- `references/request-body.md`: deploy, validate, and quick-deploy request bodies and test levels.
- `references/connect-api.md`: Environment API and `setupNamedCredential` request and response shapes, status checks.
- `references/troubleshooting.md`: connect error codes and recovery.
- `references/error-handling.md`: deploy error codes.
- `examples/workflows.md`: worked prompts for each operation.
- `scripts/resolve-environment.sh`: read-only list and identifier resolver.
- `scripts/hub-get.sh`: read-only GET against the Lifecycle Center org through its credential (`references/hub-org.md`).
- `scripts/deploy-targets.sh`: read-only. Splits the environments into `configured` (deployable by this user), `notConfigured` (with the reason), and `retired`.
- `scripts/build-preview.sh`: read-only. Prints the deploy preview text (source, target, change table) that goes into the Deploy / Cancel question.
- `scripts/poll-deploy-status.sh`: read-only status poller. Reads the Simple Deploy endpoint and `DevopsRequestInfo`, and reports component errors on failure.
