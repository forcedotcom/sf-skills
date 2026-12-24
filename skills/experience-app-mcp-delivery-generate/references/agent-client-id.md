# Agent ID (client ID) and callback lookup

The client ID is the **agent ID** of the agent registered for the MCP client in Agentic Identity. Run the helpers below from the selected SFDX project root; `<skill-dir>` is this skill's absolute directory.

## Explain Agentic Identity first

Before asking anything, tell the user briefly why this step exists: Agentic Identity registers the MCP client (for example, Claude) as an agent in the org. Salesforce generates a managed External Client App (ECA) for that agent, and its consumer key is the agent ID. The client sends the agent ID as its public OAuth client ID so users can sign in with PKCE (no secret), and the org can see, govern and revoke what that agent accesses. Without an agent, the client cannot authenticate to the MCP server.

## Order of preference

1. Reuse an agent ID already supplied in this session for the same org.
2. Otherwise list the org's agents (below) and let the user pick one or ask for a new one. Do not guess or suggest a developer name for an existing agent, and do not create an agent or ask for the agent ID by hand at this point.
3. Run the creation flow (below) only when the user asks for a new agent or the org has none, then retrieve its agent ID.
4. Ask the user to provide the agent ID directly only when listing, retrieval or creation fails, or the user declines both.

## Look up the agent ID

Ask **for approval to list the agents in the org**. Only then run:

```bash
node "<skill-dir>/scripts/retrieve_agent_client_id.mjs" <target-org-alias> --json
```

It prints `{status: "listed", agents: [...]}`, the developer names of the org's `ExternalAiAgentSetup` components. Show every agent and ask the user, in one message, to pick one or to create a new agent. When `agents` is empty, say the org has no agents and offer the creation flow. Then retrieve the chosen agent's ID:

```bash
node "<skill-dir>/scripts/retrieve_agent_client_id.mjs" <target-org-alias> <AGENT_DEV_NAME> --json
```

The helper retrieves the agent's managed ECA settings (`ExtlClntAppGlobalOauthSettings` component `AiAgent_<AGENT_DEV_NAME>_defGlblOauthSet`) in metadata format into a temporary directory outside the project, and reads only `<consumerKey>` and `<callbackUrl>`. The temporary directory is deleted afterward; project source and tracking are untouched.

With `--json`, success prints `{agentDeveloperName, clientId, callbackUrls}`; without it, the bare client ID. `clientId` is the public OAuth client ID. `callbackUrls` also supplies the callback port (see step 3 of the skill).

| Result | Meaning | Next step |
|---|---|---|
| Non-zero exit | Listing, retrieval or parsing failed | Report the failure; it does not show the agent is missing. Ask for the agent ID directly |
| Exit 0, `status: not_found` | The agent's managed ECA is not in the org yet | If the lookup ran without `--wait` right after creation, rerun once with `--wait 60`; otherwise report it and ask for the agent ID directly |

If the consumer key is absent, the user may lack permission to view consumer keys in metadata; ask them to provide the agent ID directly. Never fetch or print a consumer secret, access token or refresh token.

## Create an agent

Use this only when the user asked for a new agent or the org has none. The agent is an `ExternalAiAgentSetup` record that the helper deploys to the org. Ask for explicit approval in one message that states what will happen:

- Agent developer name (letters, digits and single underscores; suggest one such as `ClaudeCodeAgent`) and an optional label.
- Callback URL the client uses for OAuth. For Claude Code it is `http://localhost:<port>/callback`; ask for the port, suggesting `8080`. For another client, ask for its callback URL; do not guess.
- The agent is a public client (PKCE, no secret) with that one callback URL.
- Deploying it changes org configuration and assigns the **Manage Headless Toolkit** permission set (`HeadlessToolkitManage`) to the authenticated user if missing. No files are added to the project.

After approval, run from the project root:

```bash
node "<skill-dir>/scripts/create_agent.mjs" <AGENT_DEV_NAME> <callback-url> <target-org-alias> [--label "<label>"]
```

It deploys the agent from a temporary directory that it removes afterward, refuses to modify an agent that already exists, and prints `{status: "created", agentDeveloperName, ecaDeveloperName, callbackUrl, permissionSetAssigned}`. Then retrieve the agent ID. The managed ECA can take a few seconds to appear, so let the helper wait for it:

```bash
node "<skill-dir>/scripts/retrieve_agent_client_id.mjs" <target-org-alias> <AGENT_DEV_NAME> --wait 60 --json
```

Treat `not_found` after the wait as a failure.

Only when the user asks for the metadata files instead of a deployment, pass `--out-dir <dir>` in place of the org alias, using a new directory outside the project's package directories. It refuses a non-empty directory and writes `package.xml` and `externalAiAgentSetups/<AGENT_DEV_NAME>.externalAiAgentSetup` (metadata format, since `sf` has no source format for this type) to that directory without touching the org, and prints `status: "written"` plus `packageDir`. Tell the user the path and that rerunning with the org alias, or `sf project deploy start --metadata-dir <packageDir>`, registers the agent; the agent ID exists only after deployment.

On a non-zero exit, report the error. A missing `HeadlessToolkitManage` permission set means Agentic Identity is not enabled in the org (org permissions `EnterpriseAgenticHarnessApp` and `EnterpriseAiHarness`); the helper cannot enable them. For an existing agent, retrieve its ID instead. If the problem cannot be resolved, ask for the agent ID directly.

Users who sign in from the MCP client also need **Manage Headless Toolkit**; mention it in the handoff when they differ from the authenticated user. Restricting what the agent can reach (agent permission sets, scoped access) is optional and done in the Headless Toolkit app; do not configure it here.
