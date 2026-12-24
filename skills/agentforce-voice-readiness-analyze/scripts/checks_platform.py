"""APEX, FLOW, PERM (Salesforce / Agentforce), LAT (latency), TEST, OPS checks."""
from catalog_core import add

# ---------------------------------------------------------------- APEX
add("APEX-01", "HIGH", "auto",
    "Query / DML in agent-called Apex without SYSTEM_MODE",
    "Agentforce enforces CRUD/FLS in the action context even when the class is 'without sharing'. The bot "
    "user (Einstein Agent User) has no VoiceCall grants, so plain SOQL returns 0 rows and plain DML throws "
    "INSUFFICIENT_ACCESS. It looks like 'record not found' and passes every test run as admin.",
    "Use Database.query / queryWithBinds / insert / update with AccessLevel.SYSTEM_MODE (or WITH SYSTEM_MODE "
    "in static SOQL) for ALL data access in the class. Prove it with System.runAs(<bot user>) tests.",
    "A runAs(bot) test reads the VoiceCall it creates; a live preview shows the same row count as admin.",
    "", "field experience: VOICE_CALL_NOT_FOUND for the bot user", "sf")
add("APEX-02", "CRITICAL", "auto",
    "Plain query on VoiceCall in agent-called Apex",
    "The org has zero VoiceCall ObjectPermissions for the bot user, so the row is invisible. Silent: the "
    "retry limit never fires, register-caller reports VOICE_CALL_NOT_FOUND, a Case is not linked.",
    "Same as APEX-01, then re-test as the bot user.",
    "A runAs(bot) test on a real VoiceCall returns the row.", "", "field experience: bot user without VoiceCall grants", "sf")
add("APEX-03", "CRITICAL", "auto",
    "Retry / attempt counter read with a plain query",
    "The counter always reads 0 or 1, so 'escalate after retry limit' never fires and the caller loops "
    "forever (a retry-count helper that read VoiceCall with a plain query).",
    "Read the counter with SYSTEM_MODE, or keep the counter in a script variable and pass it to the action.",
    "The third miss escalates in a runAs(bot) test.", "", "field experience: bot user without VoiceCall grants", "sf")
add("APEX-04", "HIGH", "auto",
    "SOQL / DML inside a loop",
    "Per-iteration queries blow governor limits and stack latency in the caller's silent gap.",
    "Bulkify: one query into a Map, one DML on a list.",
    "Query count is constant as input size grows.", "", "", "sf")
add("APEX-05", "MEDIUM", "auto",
    "High SOQL count in a single agent action",
    "Every SOQL adds latency while the caller waits. Merging two lookups into one query removes a round trip from every call.",
    "Merge queries, cache lookups in a script or linked variable, drop unused reads.",
    "A query-count guard (Limits.getQueries() <= budget) in the test; p95 action latency within budget.",
    "", "field experience: SOQL per case", "sf")
add("APEX-06", "MEDIUM", "auto",
    "Invocable class has no test class",
    "Nothing proves the action works for the bot and nothing guards the thresholds.",
    "Add a test class: golden utterances, boundary scores, runAs(bot), query guard.",
    "A test class exists and fails on a deliberate regression.", "", "", "sf")
add("APEX-07", "MEDIUM", "auto",
    "Tests do not run as the bot user",
    "Tests run as admin see everything, so plain SOQL passes in test and fails live (a real "
    "incident).",
    "Add System.runAs(botUser) tests (SeeAllData for real VoiceCalls where needed) or replay the real failing "
    "payload under runAs.", "A runAs(bot) test is present and passing.", "", "field experience: bot user without VoiceCall grants", "sf")
add("APEX-08", "LOW", "auto",
    "Tests have no query-count or CPU guard",
    "Latency regressions stay invisible until a customer hears them.",
    "Assert Limits.getQueries() / getCpuTime() against the budget.", "Guard present.", "", "", "sf")
add("APEX-09", "MEDIUM", "auto",
    "Agent binds an older version while a newer one exists",
    "A _V3 binding next to a _V10 class usually means fixes shipped but were never bound.",
    "Bind the intended version; retire superseded ones; never edit a bound class in place - ship _Vn+1.",
    "The binding table matches the intended versions.", "", "", "sf")
add("APEX-10", "MEDIUM", "auto",
    "Exception swallowed (catch with only a log)",
    "A failed VoiceCall write-back was caught and logged; the call carried on and nobody saw it.",
    "Return a failure status to the script, or retry/escalate; keep logging.",
    "Each catch rethrows, returns an error status, or has a documented reason.", "", "", "sf")
add("APEX-11", "MEDIUM", "auto",
    "Hardcoded record Id in Apex",
    "Breaks on sandbox refresh and promotion.", "Use custom metadata or named lookups.", "No Id literals.",
    "", "", "sf")
add("APEX-12", "HIGH", "auto",
    "Callout with no explicit timeout",
    "A slow third party freezes the caller in silence (default 10 s).",
    "setTimeout(<= 3000), a spoken fallback and a circuit breaker.", "The timeout path is tested.",
    "", "", "sf")
add("APEX-13", "LOW", "auto",
    "FOR UPDATE lock in the hot path",
    "Serializes concurrent actions on one record.",
    "Keep only if needed for idempotency, and keep it short.", "", "", "", "sf")
add("APEX-14", "MEDIUM", "auto",
    "Required invocable input for an ASR-derived value",
    "If ASR gives nothing, the required input fails the action with a platform error instead of a graceful "
    "script branch.",
    "Make entity inputs optional and handle blank in Apex/script.",
    "Blank input returns a clean status.", "", "", "sf")
add("APEX-15", "MEDIUM", "auto",
    "String method on an input with no blank guard",
    "ASR can give empty strings or nulls; trim() / toLowerCase() on null throws NullPointerException.",
    "Guard with String.isBlank() and return a typed status.", "A blank-input test passes.", "", "", "sf")
add("APEX-16", "MEDIUM", "auto",
    "Exception text returned to the agent",
    "getMessage() inside a response message can be spoken ('System.QueryException ...').",
    "Return a stable status code and log the detail.", "No stack text in outputs.", "", "", "sf")
add("APEX-17", "LOW", "auto",
    "Unbounded query (no LIMIT)",
    "Large result sets add heap and latency; one noisy account makes every call slow.",
    "Add LIMIT.", "", "", "", "sf")
add("APEX-18", "LOW", "auto",
    "'with sharing' class used for a lookup the bot must always see",
    "A sharing rule or private OWD can hide accounts from the bot user; it looks like 'not found'.",
    "Decide deliberately: without sharing + SYSTEM_MODE for lookups the bot must always see.",
    "", "", "", "sf")
add("APEX-19", "MEDIUM", "auto",
    "SOSL (FIND) in a voice action",
    "Extra round trip plus search-rate throttling under concurrent calls.",
    "Use only when the candidate set is large and narrowing is impossible; load-test with concurrent calls.",
    "A 10-call concurrency test is within the budget.", "", "", "sf")
add("APEX-20", "MEDIUM", "live",
    "Case / Work Order DML chain dominates action time",
    "CaseTrigger + flow chains took 1.4-9.6 s of DML in measured calls; a placeholder Case took 9-12 s.",
    "Measure DML duration per Case from the debug log; cut trigger/flow work from the call path; defer "
    "non-critical updates.", "p95 create time within the budget.", "", "field experience: action latency", "sf")

# ---------------------------------------------------------------- FLOW
add("FLOW-01", "HIGH", "auto",
    "Get Records with EqualTo on a spoken field",
    "Same failure class as ENT-01 inside a flow: exact match on text from the caller.",
    "Pass the value to a normalize+score Apex action, or match a normalized key field.",
    "Golden variants resolve.", "", "", "sf")
add("FLOW-02", "MEDIUM", "auto",
    "Get Records Contains / StartsWith on caller input",
    "LIKE-style flow filters are slow and false-positive prone.", "See ENT-01 / ENT-02.", "", "", "", "sf")
add("FLOW-03", "MEDIUM", "auto",
    "Element has no fault path",
    "A DML / lookup / action failure ends the flow with a platform error the caller experiences as a dead "
    "call.",
    "Add a fault connector to a branch that sets an error status output so the script can recover.",
    "A forced failure returns a status, not a platform error.", "", "", "sf")
add("FLOW-04", "MEDIUM", "auto",
    "Get Records (first only) with no sort order",
    "Returns an arbitrary row; which one changes between runs.", "Add a sort or narrow the filter.",
    "", "", "", "sf")
add("FLOW-05", "HIGH", "auto",
    "Record / action element inside a loop",
    "Per-iteration DML or queries stack latency and hit limits.", "Collect in the loop, act after it.",
    "", "", "", "sf")
add("FLOW-06", "HIGH", "auto",
    "Screen element in an agent-called flow",
    "Screens cannot render in an agent context; the action fails.", "Use an autolaunched flow.",
    "", "", "", "sf")
add("FLOW-07", "HIGH", "auto",
    "Wait / pause element in an agent-called flow",
    "Holds the caller in silence.", "Move waits out of the call path (platform event, scheduled path).",
    "", "", "", "sf")
add("FLOW-08", "HIGH", "auto",
    "Flow is not Active",
    "A draft or obsolete flow bound to an action fails at run time.",
    "Activate the flow version being bound.", "", "", "", "sf")
add("FLOW-09", "MEDIUM", "auto",
    "Flow runs in user context",
    "In the agent context the bot user's CRUD/FLS apply, as in Apex.",
    "Run in System Context Without Sharing for lookups the bot must always see.",
    "A flow test as the bot returns rows.", "", "", "sf")
add("FLOW-10", "MEDIUM", "auto",
    "Hardcoded record Id in a flow", "Breaks on refresh and promotion.", "Use a custom setting or label.",
    "", "", "", "sf")
add("FLOW-11", "MEDIUM", "auto",
    "Many DML / query elements in one flow",
    "Each adds latency in the caller's silent gap.", "Merge and trim; consider linked variables.",
    "", "", "", "sf")
add("FLOW-12", "MEDIUM", "auto",
    "Decision with no default outcome",
    "Unmatched data takes a null path and the flow ends.", "Wire a default.", "", "", "", "sf")
add("FLOW-13", "LOW", "review",
    "No flow test for an agent-called flow",
    "Flow tests, not only Apex tests, are part of the minimum standard.",
    "Add a flow test (golden + failure).", "", "", "", "sf")
add("FLOW-14", "LOW", "review",
    "Flow reads values already available as linked variables",
    "Fetching VoiceCall fields through a flow when the platform exposes them as linked variables adds about "
    "0.25 s.", "Use the linked-variable fast path.", "", "", "field experience: action latency", "sf")

# ---------------------------------------------------------------- PERM
add("PERM-01", "HIGH", "auto",
    "Bound Apex class has no classAccess in any scanned permission set",
    "A new class version needs a classAccess grant in the permission set the bot actually holds. A missing "
    "grant fails silently as 'nothing happened'.",
    "Add the grant to the bot's permission set in the same change as the new version.",
    "A SetupEntityAccess query shows the class for the bot's permission sets.", "",
    "field experience: new class version without a grant", "sf")
add("PERM-02", "HIGH", "auto",
    "Bound Flow has no flowAccess in any scanned permission set",
    "Same as PERM-01 for flows.", "Grant flowAccess.", "", "", "", "sf")
add("PERM-03", "MEDIUM", "auto",
    "Permission set source grants VoiceCall access",
    "A PermissionSet deploy can report success but silently drop VoiceCall grants.",
    "Re-query ObjectPermissions / FieldPermissions after every deploy; fall back to the Setup UI.",
    "The post-deploy query matches source.", "", "field experience: VoiceCall grants silently dropped", "sf")
add("PERM-04", "LOW", "auto",
    "Stale class versions still granted",
    "Old _Vn classes keep access and clutter the permission set.",
    "Remove after the rebind is verified.", "", "", "", "sf")
add("PERM-05", "HIGH", "auto",
    "No default_agent_user",
    "The agent has no running identity and actions run under the wrong user.",
    "Set access.default_agent_user to the intended bot user.", "", "", "", "sf")
add("PERM-06", "MEDIUM", "live",
    "TraceFlag missing, expired or on the wrong user",
    "An expired TraceFlag looks like 'nothing happened'. The flag must be on the bot's running user, not "
    "the admin.",
    "Create / renew a TraceFlag (24 h cap) on the bot user before each test round; keep ApexLog size under "
    "the cap.", "ApexLog rows appear for the bot's calls.", "", "field experience: TraceFlag expiry", "sf")
add("PERM-07", "MEDIUM", "live",
    "Sharing rules or test-account flags hide records from the bot",
    "Records visible to admin are invisible to the bot user.",
    "Query as the bot user; adjust the rule.", "", "", "", "sf")
add("PERM-08", "MEDIUM", "live",
    "Linked variables duplicate Bot context variables",
    "One context variable exists per SObject field per bot and persists across versions; a duplicate causes "
    "a Builder commit error that CLI validate misses.",
    "Retrieve the Bot metadata and compare names before adding a linked variable.", "", "", "", "sf")
add("PERM-09", "MEDIUM", "live",
    "Draft / preview behaves differently from the Active version",
    "A deploy 'Changed' state does not predict Builder Save success; a published version is immutable; a "
    "draft is not in the BotVersion table; retrieve returns the newest draft under the unsuffixed name.",
    "Verify the org copy by md5 after Save and confirm the Active version separately.",
    "Org copy md5 equals the validated source.", "", "field experience: draft deploy rules", "sf")

# ---------------------------------------------------------------- LAT
add("LAT-01", "MEDIUM", "auto",
    "Action has no progress-indicator message",
    "Dead air while the action runs. Only progress messages, fillers and static messages are audible during "
    "a tool call.",
    "Set include_in_progress_indicator: True and a short progress_indicator_message ('One sec, pulling that "
    "up.').", "Every action over ~700 ms has an audible message.")
add("LAT-02", "LOW", "auto",
    "Progress message is long, or one phrase is reused on many actions",
    "Long messages overrun the action; repeating one phrase sounds robotic.",
    "8 words or fewer; vary them.", "")
add("LAT-03", "MEDIUM", "auto",
    "No outbound_filler_sentences",
    "No cover for slow turns.", "Add a 'waiting' list of 3-5 short fillers.", "")
add("LAT-04", "LOW", "auto",
    "No speak_up_config",
    "A silent caller gets silence.", "Add a speak-up message.", "")
add("LAT-05", "INFO", "auto",
    "Voice speed outside 0.7-1.25",
    "Very slow speech lengthens every call; very fast hurts comprehension.",
    "Confirm it is intentional (for example noisy sites).", "")
add("LAT-06", "HIGH", "auto",
    "No 'modality voice' block",
    "The agent has no voice configuration (voice id, speed, fillers).",
    "Add it if this agent serves calls.", "")
add("LAT-07", "MEDIUM", "auto",
    "Very large prompt in one subagent or the system block",
    "Prompt size drives time-to-first-word on every turn.",
    "Stage-gate instructions (only the current step's text) and move deterministic logic to script.",
    "Per-turn model time is measured and within budget.")
add("LAT-08", "LOW", "auto",
    "Many model-callable actions in one subagent",
    "More tools means slower, less reliable tool choice.",
    "Gate with 'available when' and split subagents.", "")
add("LAT-09", "MEDIUM", "auto",
    "Many sequential actions in one scripted turn",
    "Serial latency adds up (4 x 800 ms = 3.2 s of silence).",
    "Run in parallel where possible, drop non-essential ones, cache in variables.", "")
add("LAT-10", "INFO", "auto",
    "adaptive_response_allowed not set",
    "Controls whether the platform may adapt responses on transfer.", "Set it deliberately.", "")
add("LAT-11", "MEDIUM", "review",
    "No latency budget per action",
    "Without a budget nobody knows what is too slow. Case DML alone was 1.4-9.6 s.",
    "Agree a p95 per action (lookup, create, survey) and track it.",
    "A budget table exists; p95 is reported per release.")

# ---------------------------------------------------------------- TEST
add("TEST-01", "MEDIUM", "auto",
    "No golden utterance set found",
    "Coverage % is not resilience: '123 Main Street' passes, '123 Maine St' is never tried.",
    "Create a golden set with ASR-style variants (abbreviations, number words, homophones, dropped words, "
    "noise). See scripts/asr-variants.py.",
    "Golden set is committed; accuracy is reported per release.")
add("TEST-02", "LOW", "auto",
    "Tests contain no ASR-style variants",
    "Only clean inputs are tested.", "Add variants and boundary scores.", "")
add("TEST-03", "MEDIUM", "review",
    "Preview-only verification",
    "Preview is text-only: barge-in, TTS reading, filler audio and ASR confidence cannot be verified there. "
    "Preview also binds to a stale VoiceCall (REPLAYED artifact).",
    "Make a live call (or recorded call) part of the gate; tag preview-only items as unverified.",
    "Live-call sign-off is recorded.")
add("TEST-04", "MEDIUM", "review",
    "Real failed calls are not converted into regression cases",
    "The same failure returns next release.", "Every real failed call becomes a golden / regression case.", "")
add("TEST-05", "LOW", "review",
    "Synthetic data only",
    "Synthetic data missed what real data caught.", "Replay real failing payloads as the bot.", "")
add("TEST-06", "LOW", "review",
    "Test records invisible or polluting the org",
    "Harness VoiceCalls need a queue owner and the current call time to show in list views; hundreds of "
    "test Cases need cleanup.", "Create visible test calls; clean up (ask first).", "")
add("TEST-07", "LOW", "review",
    "ApexLog volume hits the org cap",
    "Debug logs stop writing at the cap (1000 MB) and tests look like they did nothing.",
    "Clean logs, lower the debug level.", "")

# ---------------------------------------------------------------- OPS
add("OPS-01", "LOW", "review",
    "Post-go-live change rate is not tracked",
    "Changes after sign-off at 30/60/90 days, classified by cause (ASR / entity matching, turn-taking / flow, "
    "prompt wording, permissions / integration, new requirement). The first four are quality escapes.",
    "Track from agent version history + Apex/Flow deploy history + tagged bugs.",
    "A change-rate report exists per customer.", "", "field experience: change-rate tracking")
add("OPS-02", "LOW", "review",
    "No trade-off note or measurable acceptance criterion at scoping",
    "'Yes, and here is what it costs' keeps fuzzy matching, confirm-back and thresholds from becoming "
    "surprises.",
    "Each requirement gets a trade-off note the customer has seen and an acceptance criterion: match "
    "accuracy on the golden set, p95 action latency.", "Both artifacts exist.", "", "field experience: scoping trade-offs")
add("OPS-03", "LOW", "review",
    "Fix shipped by editing in place",
    "A published or activated version is immutable. In-place Apex/Flow edits lose rollback and hide history.",
    "Ship each fix as a new class/flow version bound in a new agent version; keep the previous Active "
    "version as the rollback.", "A rollback version is identified before every activation.")
add("OPS-04", "INFO", "review",
    "Content moderation redaction",
    "Platform moderation can redact words mid-call (for example 'sick' about 3 of 5 times).",
    "Test domain vocabulary on a live call; rephrase prompts where redaction hits.", "")
