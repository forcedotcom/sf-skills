# Steps 10–11: Agent create, activate and smoke test

Reference for "Card step 3 `buildServiceNowAgent`" and "Card step 4
`activateServiceNowAgent`" in SKILL.md. Full detail for building the ServiceNow
IT Assistance agent, publishing it, activating, and the read-only smoke test
after every activation.

## Step 10: Card step 3 `buildServiceNowAgent`

The agent's authorization action needs three values filled into the script
**before** it's created and activated.

1. Get the template:
   `GET /services/data/v68.0/connect/service-itsm/agent-templates?agentType=AgentforceEmployeeAgent&namespace=svc_coex_intel`.
   Use `data[0]` (`svc_coex_intel__ServiceNowITAssistance`). The `agentScript` comes
   back **HTML-escaped** (`&quot;` …); `html.unescape` it before editing and sending.
2. Replace exactly these placeholders (subagent `svc_coex_intel_ServiceNowAuthorization`,
   `run @actions.CheckCredentialAuthorization`):

   | Placeholder | Value |
   |---|---|
   | `<ServiceNow_External_Credential>` | `ServiceNow_OAuth_Per_User` |
   | `<ServiceNow_Principal_Name>` | `ServiceNow_User` |
   | `<ServiceNow_Community_Url>` | portal site URL from Step 6, e.g. `https://<site host>/employeeportal` |

   `<IncidentNumber>` and `<UserSysId>` elsewhere in the script are prompt examples.
   Leave them. Fail if any of the three placeholders is missing or appears more than expected.
3. Pre-check that the deployed flow `CheckExternalCredentialAuthorization` still
   matches the script: inputs `externalCredential`, `principalName`,
   `experienceCloudSiteUrl`; outputs `authorizationStatus`, `signInUrl`, `errorMessage`.
4. Create and publish (this does **not** activate). The script is ~170 KB, so build the
   payload as a JSON file and pass it with `--body @file`, not inline:
   ```bash
   python3 -c 'import json,sys;json.dump({"agentConfigs":[{"agentName":"ServiceNow IT Assistance","agentScript":open(sys.argv[1]).read(),"companyDescription":"","templateId":"svc_coex_intel__ServiceNowITAssistance"}]}, open(sys.argv[2],"w"))' /tmp/.../agent-script-filled.txt /tmp/.../agent-create-payload.json
   sf api request rest "/services/data/v68.0/connect/service-itsm/agent-templates" \
     --method POST --body @/tmp/.../agent-create-payload.json -o $ORG
   → {"createdAgentIds":["1bZ..."],"errors":[]}
   ```
5. Verify: `AiAuthoringBundle:ServiceNow_IT_Assistance_1` retrieves through
   `platform-metadata-deploy`'s retrieve path (`-m 'AiAuthoringBundle:ServiceNow_IT_Assistance_1'`); its
   script (`.agent` file) contains the three substituted values. `BotDefinition` with
   `MasterLabel='ServiceNow IT Assistance'` is SOQL-queryable; `AiAuthoringBundle` and
   `BotVersion` are not reliably SOQL-queryable in v69.0 (tooling throws
   `sObject type 'AiAuthoringBundleDefVer' is not supported.`), so don't block on
   querying BotVersion inactivity — the create-publish call doesn't activate, so
   inactive is the expected state entering Step 11.
6. Tick `buildServiceNowAgent` → 3/6.

## Step 11: Card step 4 `activateServiceNowAgent`

```http
POST /services/data/v68.0/connect/service-itsm/activate-agents
{"agentTemplateIds":["svc_coex_intel__ServiceNowITAssistance"]}
→ {"activatedAgentIds":["svc_coex_intel__ServiceNowITAssistance"],"errors":[]}
```

BotVersion v1 becomes Active. Tick `activateServiceNowAgent` → 4/6, then run the smoke test.

### Smoke test (after every activation)

One read-only utterance that proves the agent answers, the auth action passes and a
live ServiceNow call works over the per-user connection.

- `sf agent preview start -n <agent>` **doesn't work for Employee agents**: it needs
  a bot user and fails with "Invalid user ID provided on start session". Use the
  authoring bundle with live actions instead; they run as the CLI user (the admin,
  whose principal is Configured).
- The commands must run inside an sf project (else RequiresProjectError). A throwaway
  one is enough: `/tmp/coexist-agent/proj/sfdx-project.json` =
  `{"packageDirectories":[{"path":"force-app","default":true}],"sourceApiVersion":"68.0"}`.

```bash
cd /tmp/coexist-agent/proj
# Pull AiAuthoringBundle:ServiceNow_IT_Assistance_1 into this dir via the
# platform-metadata-deploy skill's retrieve path, then run sf agent preview against it.
sf agent preview start --authoring-bundle ServiceNow_IT_Assistance_1 --use-live-actions -o $ORG --json   # → result.sessionId
sf agent preview send  --authoring-bundle ServiceNow_IT_Assistance_1 --session-id <sid> -u "Show my open incidents" -o $ORG --json
sf agent preview end   --authoring-bundle ServiceNow_IT_Assistance_1 --session-id <sid> -o $ORG --json
jq -c '.plan[] | select(.type=="FunctionStep") | .function | {name,input,output}' \
  .sfdx/agents/ServiceNow_IT_Assistance_1/sessions/<sid>/traces/*.json
```

Pass criteria:
1. `CheckCredentialAuthorization` gets the three Step 10 values and returns
   `authorizationStatus: "Authorized"` with no `signInUrl`. A sign-in link means the
   caller's principal isn't connected; redo Step 7.
2. `GetServiceNowUserByEmail` (blank input → the flow uses `$User.Email`) returns a UserSysId.
3. `ListServiceNowIncidents` runs and the reply lists the caller's open incidents (or says there are none).

Direct check of one flow without the agent:
`POST /services/data/v68.0/actions/custom/flow/GetServiceNowUserByEmail` with `{"inputs":[{"userEmailID":""}]}`.
