# Agent ID (client ID) and callback lookup

The client ID is the **agent ID** of the agent the user set up in Agentic Identity. Setting up the agent auto-generates a managed External Client App (ECA) whose consumer key is that agent ID. The user can supply it directly; the helper below can read it from the org instead. Run it from the selected SFDX project root; `<skill-dir>` is this skill's absolute directory.

Order of preference:

1. Reuse an agent ID already supplied in this session (for example handed over by `experience-app-mcp-generate`) for the same org.
2. Otherwise ask the user to set up an agent in Agentic Identity and provide its agent ID. Do not point to a Setup location.
3. Or offer to look it up. Ask for the agent's developer name if not known, then **ask for the user's approval before retrieving anything from the org**. Only then run:

```bash
node "<skill-dir>/scripts/retrieve_agent_client_id.mjs" <target-org-alias> <AGENT_DEV_NAME> [component-full-name] --json
```

The helper lists `ExtlClntAppGlobalOauthSettings` components (`.ecaGlblOauth-meta.xml`) whose name contains the agent developer name, retrieves the single match in metadata format into a temporary directory outside the project, and reads only `<consumerKey>` and `<callbackUrl>`. The temporary directory is deleted afterward; project source and tracking are untouched.

With `--json`, success prints `{componentName, clientId, callbackUrls}`; without it, the bare client ID. `clientId` is the public OAuth client ID. `callbackUrls` also supplies the callback port (see the plugin reference).

| Result | Meaning | Next step |
|---|---|---|
| Non-zero exit | Listing, retrieval or parsing failed | Report the failure; it does not show the agent is missing |
| Exit 0, `status: not_found` | No component name contains the developer name | Confirm the exact developer name, or ask for the agent ID directly |
| Exit 0, `status: selection_required` | Several components matched | Show `candidates`, ask once which to use, rerun with that full name as the third argument |

If the consumer key is absent, the user may lack permission to view consumer keys in metadata; ask them to provide the agent ID directly. Never fetch or print a consumer secret, access token or refresh token.
