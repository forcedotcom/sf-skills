---
name: sandboxed-sf-cli
description: "Run Salesforce CLI (sf) commands inside an NVIDIA OpenShell sandbox where the agent never holds a Salesforce credential. The OpenShell gateway mints the org's access token with an External Client App (OAuth client credentials) and the sandbox proxy injects it only at the org's My Domain host. TRIGGER when the user asks to query, inspect or change a Salesforce org from a sandbox, asks for sf without local credentials, or mentions OpenShell with Salesforce. SKIP for orgs the user already authorizes locally with sf org login web and wants to use directly."
metadata:
  version: "1.0"
  domains: ["Platform"]
  cliTools:
    - tool: ["sf"]
      semver: ">=2.124.3"
    - tool: ["openshell"]
      semver: ">=0.1.12"
---

# Sandboxed sf CLI

Run `sf` in an OpenShell sandbox. The sandbox sees `SF_ACCESS_TOKEN` as a
placeholder. The OpenShell proxy swaps it for a gateway minted token only on
requests to the one org host the provider profile pins.

## Required Inputs

- `SF_SANDBOX`: name of a running OpenShell sandbox with the Salesforce provider attached
- `SF_INSTANCE_URL`: the org's My Domain URL, for example `https://acme.my.salesforce.com`

Export both before running the commands below. If either is missing, ask the user, or
point them to the [setup guide](https://github.com/zozo123/sf-sandboxed-shell/blob/main/docs/guide.md)
to set up the External Client App, the provider and the sandbox. Do not ask for a token, a client
secret or an auth URL, and never run `sf org login web` or `sf org login jwt` on the
host for this workflow.

## Workflow

`<skill_dir>` is the absolute path to the directory containing this SKILL.md.

1. Check that the sandbox holds a placeholder, without printing the value:
   `openshell sandbox exec -n "$SF_SANDBOX" --no-tty -- bash -c '[[ "${SF_ACCESS_TOKEN:-}" == openshell:resolve:env:* ]] && echo placeholder || echo "not a placeholder"'`.
   Anything other than `placeholder` means the provider is not attached; stop and tell
   the user.
2. Log sf in once per sandbox with the bundled helper:
   `openshell sandbox exec -n "$SF_SANDBOX" --no-tty -- env SF_INSTANCE_URL="$SF_INSTANCE_URL" bash -s < "<skill_dir>/scripts/sf-login.sh"`
3. Run each sf command through `sfx`, for example
   `"<skill_dir>/scripts/sfx" data query -q "SELECT Id, Name FROM Account LIMIT 5" --json`.
4. Report results. If a command fails with `credential_endpoint_mismatch` or
   `policy_denied`, the request left the pinned org or hit a denied path; explain
   that rather than retrying with another host.

## Rules

- Never print, export or copy a Salesforce token, client secret or sfdx auth URL.
- Never call `/services/oauth2/token` from the sandbox; only the gateway mints tokens.
- The token carries the Run As user's permissions. Do not try to widen them; ask the
  user to change the permission set instead.
- The profile allows `node` (which runs `sf`) and `curl`, so any node program or curl
  call in the sandbox can use the credential at the pinned host. Do not install
  untrusted node packages in the sandbox.

## What the bundled profile allows

[assets/salesforce.yaml](assets/salesforce.yaml) allows GET, POST and PATCH on
`/services/data/**`, plus GET on `/services/data` for API version discovery and
`/services/oauth2/userinfo` for login. Queries, REST API calls and record creates and
updates fit. These do not:

- Record deletes (`sf data delete record`) and Bulk API uploads, which use DELETE and PUT.
- `sf apex run` and, by default, `sf project deploy` and `sf project retrieve`, which use
  SOAP under `/services/Soap/`.

If the user needs one of these, tell them the profile blocks it. Widening the profile is
their decision; do not work around it.

## Why the login helper

`sf org login access-token` accepts only `00D...!` tokens or three part JWTs whose
header has `"typ": "JWT"`. The helper wraps the placeholder as
`header.e30.OPENSHELL-RESOLVE-ENV-<suffix>`, which sf accepts and OpenShell resolves.
See [references/how-it-works.md](references/how-it-works.md) for the full token flow. The
sandbox image is in [assets/Dockerfile](assets/Dockerfile).
