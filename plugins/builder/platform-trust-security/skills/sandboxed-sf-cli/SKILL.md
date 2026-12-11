---
name: sandboxed-sf-cli
description: "Run Salesforce CLI (sf) commands inside an NVIDIA OpenShell sandbox where the agent never holds a Salesforce credential. The OpenShell gateway mints the org's access token with an External Client App (OAuth client credentials) and the sandbox proxy injects it only at the org's My Domain host. TRIGGER when the user asks to query, inspect or change a Salesforce org from a sandbox, asks for sf without local credentials, or mentions OpenShell with Salesforce. SKIP for orgs the user already authorizes locally with sf org login web and wants to use directly."
metadata:
  version: "1.0"
  domains: ["Platform"]
  cliTools:
    - tool: ["sf"]
      semver: ">=2.0.0"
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

If either is missing, ask the user, or point them to the [setup guide](https://github.com/zozo123/sf-sandboxed-shell/blob/main/docs/guide.md) to set up the
External Client App, the provider and the sandbox. Do not ask for a token, a client
secret or an auth URL, and never run `sf org login web` or `sf org login jwt` on the
host for this workflow.

## Workflow

1. Check the sandbox: `openshell sandbox exec -n "$SF_SANDBOX" --no-tty -- printenv SF_ACCESS_TOKEN`.
   The value must start with `openshell:resolve:env:`. Anything else means the
   provider is not attached; stop and tell the user.
2. Log sf in once per sandbox with the bundled helper:
   `openshell sandbox exec -n "$SF_SANDBOX" --no-tty -- env SF_INSTANCE_URL="$SF_INSTANCE_URL" bash -s < scripts/sf-login.sh`
3. Run each sf command through `scripts/sfx`, for example
   `scripts/sfx data query -q "SELECT Id, Name FROM Account LIMIT 5" --json`.
4. Report results. If a command fails with `credential_endpoint_mismatch` or
   `policy_denied`, the request left the pinned org or hit a denied path; explain
   that rather than retrying with another host.

## Rules

- Never print, export or copy a Salesforce token, client secret or sfdx auth URL.
- Never call `/services/oauth2/token` from the sandbox; only the gateway mints tokens.
- The token carries the Run As user's permissions. Do not try to widen them; ask the
  user to change the permission set instead.
- `sf` runs as `node`, so any node program in the sandbox can use the credential at the
  pinned host. Do not install untrusted node packages in the sandbox.

## Why the login helper

`sf org login access-token` accepts only `00D...!` tokens or three part JWTs whose
header has `"typ": "JWT"`. The helper wraps the placeholder as
`header.e30.OPENSHELL-RESOLVE-ENV-<suffix>`, which sf accepts and OpenShell resolves.
See `references/how-it-works.md`. The provider profile and sandbox image are in `assets/`.
