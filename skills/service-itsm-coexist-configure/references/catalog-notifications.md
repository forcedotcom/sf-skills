# Steps 12–13: Catalog items and notifications

Reference for the "Card step 5 `enableServiceCatalogItems`" and "Card step 6
`configureNotifications`" blocks in SKILL.md.

## Step 12: Card step 5 `enableServiceCatalogItems`

This is for customers who want some requests fulfilled by **Salesforce** catalog
items. Ask: "Enable Salesforce catalog items?" No → tick the step and move on.

Yes:
1. **Chatter check.** Fulfillment flows create FeedItems, so the deploy fails while
   Chatter is off. Pull `Settings:Chatter` via `platform-metadata-deploy`'s retrieve
   path (`--unzip`) and grep `enableChatter`. If it's false, ask the runner (it's
   org-wide), then deploy
   [assets/templates/chatter/package.xml](../assets/templates/chatter/package.xml) through
   `platform-metadata-deploy` with `--wait 10`. If they say no, catalog items with
   fulfillment flows can't be deployed; tell them and stop this step.
2. List what's selectable, the same way the modal does:
   - `GET /services/data/v68.0/connect/service-automation/service-process/get-all-templates`
     → `serviceProcessTemplateOutputRepresentation[]` (~187 entries, mixed-domain —
     FSC, insurance, ITSM).
   - Keep ids the Service Catalog Templates modal lists for Coexist. If you don't
     have the modal's allowlist, fall back to the `id` prefix filter
     `^itsmserviceprocess_`, which yields ~100 ITSM templates and covers the
     modal's allowlist for Coexist use cases.
   - Drop templates where any `templateDependencyMetadata[].requiresDeploymentInput` is true.
   - Show the list numbered; the runner picks numbers or "all".
   - Build the `flowTemplates[]` array in the deploy payload (step 4) from the
     template's own `templateDependencyMetadata` — one entry per dependency, copying
     `templateType`, `templateDependencyType`, `templateApiName`, and
     `dependencyDeploymentMedium` as-is. A template with only `INTAKE` (no
     `FULFILLMENT`) does not strictly need Chatter, but Step 1's Chatter check is
     still cheap insurance for the ones that do.
3. Earlier picks: `GET /services/data/v68.0/connect/service-itsm/service-catalog-template-ids`.
   Deploy only the new picks.
4. Deploy:
   ```http
   POST /services/data/v68.0/connect/service-automation/template/bulk-template-deployment
   {"templateDetails":[{"templateId":"<id>","templateDeploymentInput":{
     "serviceProcessName":"<name>","isActive":true,
     "flowTemplates":[{"templateType":..,"templateDependencyType":..,"templateApiName":..,
                       "dependencyDeploymentMedium":..,"templateVariables":{}}
                      /* one per templateDependencyMetadata entry */]}}]}
   → {"batchJobId":"0md...","status":"Submitted"}
   ```
   Poll `SELECT Status, ErrorDescription, EndTime FROM BatchJob WHERE Id='<batchJobId>'`
   (and `BatchJobPart` per template) until Completed or Failed.
5. On Failed: the BatchJobPart message ("We couldn't deploy the App Framework for the
   template type FULFILLMENT") is generic. Follow the App Framework app →
   `latestActivityUrl` → `/domino/runtimes/<id>` → the failed `/domino/tasks/<id>` and read
   `results.execute.statusMessage` for the real error. A failed deploy rolls back
   everything except a FailedStatus App Framework app; it doesn't block a redeploy (every
   deploy gets a new `<Template>_<8-hex>` name). Deleting that app with `sf api request rest -X DELETE`
   hits a CLI bug (`No 'mode' found in 'body' entry`); use the UI if the runner wants it gone.
6. Verify: the intake and fulfillment flows are active, the App Framework apps are
   SuccessStatus, and an active Product2 with the service process name exists.
7. Save the **full** selection (old + new):
   `POST /services/data/v68.0/connect/service-itsm/service-catalog-template-ids` with
   `{"templateIds":[...]}`. The POST response echoes `templateIds:[]`; check with a GET.
8. Tick `enableServiceCatalogItems` → 5/6.

The setup doc also lists the **Unified Catalog Admin** permission set for catalog
admins; offer to assign it.

## Step 13: Card step 6 `configureNotifications`

It's a URL step to `/lightning/setup/page/feature/service-cloud-itsm-notification/home`,
which is a separate SF Go feature, `service-cloud-itsm-notification`.
- Available with `ServiceCloudNotificationOrchestrator.orgHasMultiChannelNotificationsPermission`
  (license **MultichannelNotificationsAddOn**; PSL `NotificationsDesignerPsl`).
- Enabled with `orgHasMultiChannelNotificationsAllowed` (pref `Notifications`,
  `ServiceCloudNotificationOrchestratorSettings.enableNotifications`).
- Its only step is `allNotifications`, the Setup node `ITSMNotifications`
  (LWC `setup_service_itsm:notificationsSetupListView`).

The channel switches on that page are org prefs, and each has a Metadata API field:

| Switch | Org pref | Metadata field |
|---|---|---|
| Slack | `SlackNotifications` | `ServiceCloudNotificationOrchestratorSettings.enableSlackNotifications` |
| Teams | `TeamsNotifications` | `ServiceCloudNotificationOrchestratorSettings.enableTeamsNotifications` |
| Teams switch shown at all | `ITSMTeamsEnabled` | `IncidentMgmtSettings.enableITSMTeams` |

Do:
1. Status: `scripts/card.sh status service-cloud-itsm-notification`. If it's not available, the
   license is missing: ask the runner to add MultichannelNotificationsAddOn in BT License Editor,
   or to skip notifications.
2. Assign the **Design Notifications** permission set (`DesignNotificationsUser`) to the admin:
   ```bash
   PS=$(sf data query -o $ORG -q "SELECT Id FROM PermissionSet WHERE Name='DesignNotificationsUser'" --json | jq -r '.result.records[0].Id')
   sf data create record -s PermissionSetAssignment -v "AssigneeId=<admin user id> PermissionSetId=$PS" -o $ORG
   ```
3. Enable the feature if it's NOT_ENABLED: `POST $D/service-cloud-itsm-notification/enable` with `{}`
   → `{"success":true}`, then `/status` = ENABLED. This turns `enableNotifications` on.
4. Read the current channels (read-only) via `platform-metadata-deploy`'s retrieve path
   with `-m "Settings:ServiceCloudNotificationOrchestrator" -m "Settings:IncidentMgmt" --unzip`,
   then grep `enableSlackNotifications`, `enableTeamsNotifications`, `enableITSMTeams`.
   Show the runner the table.
5. **Ask the runner which channel they need: Slack, Teams or both.** Only then change switches.
6. Deploy only what differs from their answer (all deploys go through
   `platform-metadata-deploy` with `--wait 10`):
   - Channels: copy `assets/templates/notifications/`, set `__SLACK__` / `__TEAMS__` to `true`/`false`,
     deploy the tmpdir.
   - Teams chosen and `enableITSMTeams=false`: also deploy `assets/templates/teams/` (turns the Teams app on
     so the Teams switch shows).
   - Retrieve again and check the values.
7. Tick `allNotifications` on the notifications feature (its only step, so it goes to 1/1):
   `FEATURE=service-cloud-itsm-notification scripts/card.sh tick allNotifications`.
8. Tick the last card step: `scripts/card.sh tick configureNotifications` → 6/6, every step
   `isComplete:true`.

The step is done once the feature is ENABLED and the chosen channels are on. Designing
notification definitions or linking a Slack workspace / Teams tenant isn't needed for the
tick. Mention them in the final report as follow-ups for the runner.

## Step 13a: ServiceNow Data Kits

Moved to [Step 14](data-cloud-kits.md), which uses the working `/ssot/data-kits/<kit>?asyncMode=true` entry point plus a Data Cloud native connection. The old external-connectivity path recorded here no longer applies.
