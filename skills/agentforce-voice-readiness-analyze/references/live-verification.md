# Live verification: what static analysis cannot prove

The audit reads source. It cannot see the org, the bot user, or the call. Every `live` check and
every CRITICAL needs one of the proofs below before it is closed. Read-only checks are safe to run
without asking; **ask before deleting** any test Case, VoiceCall or Contact.

Replace `<org>` with the target org alias. These are Salesforce CLI commands; adapt the idea for
other platforms (run the same lookup as the production service identity, not as an admin).

## 1. Which user does the agent run as?

The bot user (Einstein Agent User) is what CRUD/FLS is enforced against, not you.

```bash
sf data query -o <org> -q "SELECT Id, Username, Profile.Name FROM User WHERE Profile.Name LIKE '%Einstein Agent%' OR Username LIKE '%agent%'"
```

## 2. Does the bot hold what the bound actions need? (PERM-01 / 02 / 03)

```bash
# Apex classes granted to the bot's permission sets
sf data query -o <org> -t -q "SELECT SetupEntityId, Parent.Name FROM SetupEntityAccess WHERE SetupEntityType = 'ApexClass' AND Parent.Name = '<PermSetName>'"
# VoiceCall object and field grants (a deploy has reported success while the org dropped these)
sf data query -o <org> -q "SELECT Parent.Name, PermissionsRead, PermissionsEdit FROM ObjectPermissions WHERE SobjectType = 'VoiceCall'"
sf data query -o <org> -q "SELECT Parent.Name, Field FROM FieldPermissions WHERE Field LIKE 'VoiceCall.%'"
```

Run these **after every deploy** of a permission set, and every time a new `_Vn` is bound (PERM-04:
the grant belongs to the new class name).

## 3. Prove a lookup works as the bot (APEX-01/02/03)

Plain SOQL passes as admin and returns 0 rows for the bot. Prove the fix with a test that creates
the data and reads it back as the bot:

```apex
@IsTest static void botCanReadVoiceCall() {
  User bot = [SELECT Id FROM User WHERE Username = :BOT_USERNAME LIMIT 1];
  VoiceCall vc = TestData.makeVoiceCall();   // created as admin
  System.runAs(bot) {
    List<MyAction.Result> r = MyAction.run(new List<MyAction.Request>{ TestData.req(vc.Id) });
    System.assertEquals('OK', r[0].status, 'bot must see the VoiceCall');
  }
}
```

## 4. Is logging on? (PERM-06)

An expired TraceFlag means the next failed call leaves no evidence. The 24 h cap is hard; renew
daily while testing.

```bash
sf data query -o <org> -t -q "SELECT Id, TracedEntityId, ExpirationDate, DebugLevel.DeveloperName FROM TraceFlag WHERE ExpirationDate > TODAY ORDER BY ExpirationDate DESC"
sf data query -o <org> -t -q "SELECT SUM(LogLength) FROM ApexLog"      # keep well under the 1000 MB org cap
```

Old ApexLogs can be deleted freely once reviewed (one Tooling DELETE per record).

## 5. Is the org copy the one you think? (APEX-09, draft/active semantics)

```bash
sf project retrieve start -o <org> -m ApexClass:MyAction_V3 AiAuthoringBundle:My_Agent
md5 force-app/main/default/classes/MyAction_V3.cls     # compare with the file you reviewed
sf org list metadata -o <org> -m AiAuthoringBundle      # drafts appear here; the BotVersion table does not show them
```

Rules this protects: an Active version is immutable; a draft is the only editable one; saving in the
Builder is not activating; never write planner/topic/action bindings through the Tooling API (the
compiled agent script does not pick them up). Agent changes go through the Builder UI draft loop.

## 6. Replay the call (ENT, TURN, LAT, DATA-06)

Preview is **text-only**: it cannot reproduce ASR errors, barge-in, silence, or moderation
redaction. Use it for logic, then confirm on a real call.

- Pull the VoiceCall and its Apex log by VoiceCall Id. Compare the raw spoken string, candidate list
  and scores with what the agent said.
- Time each turn from the log: action start to end, and gaps with no outbound speech. Anything over
  about 3 s with no filler is dead air (LAT).
- Count queries/DML per turn from the log summary; compare with the Apex limits and the budget in
  `assets/templates/latency-budget.template.md`.

## 7. Regression run (TEST-01..07)

Fan the golden set and the flow scenarios out in parallel: 10 runs at a time, one preview project
each, results keyed by each run's own VoiceCall Id, and watch the ApexLog cap while they run. A fix
is not done until the golden set passes **and** the previous failure replays clean.

## 8. Close-out checklist

- [ ] CRITICAL findings each have a runAs(bot) test or a live-call log line that shows the fix.
- [ ] New `_Vn` classes are granted in the bot's permission set (query it, do not assume).
- [ ] TraceFlag is active and expires after the next planned test window.
- [ ] Org copy md5 equals the reviewed file.
- [ ] The failed call that started this is in the golden file.
- [ ] A rollback version is named in the change note.
