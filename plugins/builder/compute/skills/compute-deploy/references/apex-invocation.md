# Offering an Apex class that invokes the deployed app

Referenced from [../SKILL.md](../SKILL.md) - step 8, "Offer to author an Apex class that invokes the app." A post-deploy, developer-initiated step - never run without an explicit yes each time.

## Pre-invocation checklist

Before any Apex caller can invoke the app, both of these must be in place:

| Step | What | How |
|---|---|---|
| 1 | Invoke PermissionSet assigned | `post_deploy.py` (step 8a) assigns it automatically |
| 2 | ECA App Policies grant | `post_deploy.py` (step 8a) inserts `SetupEntityAccess` automatically |

**Apex type name**: always `elasticcompute.<AppName>` — not `ExternalService.<AppName>`. The generated Apex must use this exact type.

If a caller gets `Invalid type: elasticcompute.<App>` at compile time, the PermissionSet is not assigned. Run step 8a again.
If a caller gets a runtime auth error, the ECA App Policies grant may be missing. Run step 8a again.

## Preconditions

**Only after App Status reaches `ACTIVE` and `display --json`'s `externalServiceRegistered` is true** - both conditions matter: a build can succeed while the app is still `DEPLOYING`, and the app can go `ACTIVE` before Core finishes publishing the External Service from `api-spec.yaml`. Neither alone means there's an invokable Apex interface yet. If `externalServiceRegistered` isn't true yet, don't offer this step - say the app deployed but the External Service integration is still being generated, and that this offer will make sense once it's registered (a developer can re-trigger this skill's check later, or ask [compute-observe](../../compute-observe/SKILL.md) via `display --verbose`).

## Steps

Once both conditions hold, **ask the developer if they'd like a simple Apex class that invokes the compute app** - offer it, don't generate it unprompted. If they say yes:

1. Ask which operation to invoke, if the spec declares more than one (read the operation list from `api-spec.yaml` in the source directory resolved in [../SKILL.md](../SKILL.md) step 2, same file already validated there).
2. Salesforce Core generates one Apex class per operation from the published External Service, named `elasticcompute.<AppName>` (the compute app's own name, exactly as deployed), with one method per `operationId` and a nested `<OperationId>_Request` wrapper type whose `body` field is a generated `<AppName>_<SchemaName>` type matching the operation's request schema. Author a small class that: builds that request object from real data (e.g. a SOQL query against whatever the operation's schema needs), calls the method, and `System.debug`s or otherwise surfaces the response - don't invent a different invocation shape.

   Confirmed reference shape (an operation whose request schema wraps a `data` object with an `accountId` field):
   ```apex
   global with sharing class InvokeCreditScoringCompute {

       global static void invoke() {
           List<Account> accounts = [
               SELECT Id FROM Account
               WHERE WorkingCapital__c != null
                 AND TotalAssets__c != null
                 AND RetainedEarnings__c != null
                 AND EBIT__c != null
                 AND MarketValueEquity__c != null
                 AND TotalLiabilities__c != null
                 AND Sales__c != null
               WITH USER_MODE
               LIMIT 200
           ];
           Integer idx = (Integer) Math.floor(Math.random() * accounts.size());
           Account acct = accounts[idx];

           elasticcompute.CreditScoringCompute creditScoringCompute = new elasticcompute.CreditScoringCompute();
           elasticcompute.CreditScoringCompute.GenerateCreditScoring_Request request = new elasticcompute.CreditScoringCompute.GenerateCreditScoring_Request();
           request.body = new elasticcompute.CreditScoringCompute_CreditScoringData();
           request.body.data = new elasticcompute.CreditScoringCompute_CreditScoringRequest();
           request.body.data.accountId = acct.Id;
           System.debug('Invoking credit scoring for Account: ' + acct.Id);
           System.debug(JSON.serialize(creditScoringCompute.GenerateCreditScoring(request)));
       }
   }
   ```
   Confirmed reference shape for a simple GET (no request body - the operation takes no parameters):
   ```apex
   public static void invoke() {
       elasticcompute.CreditScoringCompute api = new elasticcompute.CreditScoringCompute();
       System.debug(JSON.serialize(api.GetAccounts()));
   }
   ```
   Not every operation needs a `_Request` wrapper - a parameterless GET is just a direct method call on the generated class. Match the shape to the operation: build a `_Request`/`body` only when the operation's spec actually declares a request body or parameters, don't add one out of habit.

   The exact generated type/method names depend on the operation's `operationId` and schema in `api-spec.yaml` - don't guess them; if unsure of the generated Apex shape for a given operation, tell the developer to confirm it in Setup > External Services (or via `sf sobject describe`-equivalent introspection) before hand-authoring against a guessed name.
3. **Running this Apex is itself an org mutation (or at least an org-side action with side effects determined by whatever the Apex does) - confirm before running it**, same posture as every other mutating step in this skill. Write the class to a local `.apex` file, show the developer its full contents, and get an explicit go-ahead before executing.
4. Execute with:
   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/run_apex.py" --file <path>.apex --target-org <alias> --json
   ```
   Don't run `sf apex run` yourself; `run_apex.py` checks the file and org, runs it, and returns `result.ok`, `result.logs` and `result.error`.
5. **Immediately after (or concurrently with) running the Apex, start `tail_logs.py --name <ServiceName> --target-org <alias> --duration 30 --json`** (as in [compute-invoke](../../compute-invoke/SKILL.md) step 6) so the developer sees the compute app's own output reacting to the invocation in real time - reuse [compute-observe](../../compute-observe/SKILL.md)'s tail guardrails (define a stop condition, e.g. stream for a fixed window after the Apex call returns, then summarize; translate raw log vocabulary before repeating it). Don't run the Apex and the log tail as two disconnected steps the developer has to correlate manually - narrate that the log output shown is the app reacting to the request just sent.

This step is optional and developer-initiated every time - never author or run Apex proactively as part of a deploy the developer didn't ask to extend this way.

## Guardrails

- **Always developer-initiated, never automatic** - only offer once App Status is `ACTIVE` and `externalServiceRegistered` is true, and never author or run the generated `.apex` file without an explicit go-ahead each time, same confirm-before-mutate posture as the deploy itself.
- **Never guess generated Apex type/method names.** They're derived from the operation's `operationId` and schema in `api-spec.yaml` by Salesforce Core, not by this skill - if unsure, point the developer at Setup > External Services to confirm the real generated names before hand-authoring against them.

## Error handling

| CLI condition | User-facing response |
|---|---|
| `run_apex.py` returns `ok: false` (compile error, exception) | Surface `result.error` verbatim - it's already developer-facing Apex diagnostic text, don't paraphrase it. |
| External Service not yet registered when the developer asks about invoking the app | "The app deployed, but the External Service integration is still being generated from your OpenAPI spec - once `externalServiceRegistered` shows true (check via [compute-observe](../../compute-observe/SKILL.md)'s `display --verbose`), I can offer to author an Apex class that invokes it." |

## CLI reference

`tail_logs.py` wraps `sf compute tail runtime-log` and `run_apex.py` wraps `sf apex run`, a generic `sf` CLI command (not Compute-specific). `-f/--file` points at a local anonymous-Apex file; `-o/--target-org` is required unless a default org is set.
