"""TURN (turn-taking / control flow), DATA (capture / integrity), SAFE (safety / escalation) checks."""
from catalog_core import add

# ---------------------------------------------------------------- TURN
add("TURN-01", "HIGH", "auto",
    "Retry counter is incremented and tested with no turn-start snapshot",
    "The ask and the answer check ran in the same turn, so the retry ladder chained (ask, miss, ask, "
    "miss, escalate) inside one caller turn and the caller was transferred silently. In text one message is "
    "one turn; in voice the platform may re-render after every tool call.",
    "Split ask and answer into separate turns. Snapshot the counter at the top of the turn "
    "(retry_count_at_turn_start) and gate every escalate-after-retry action on the snapshot, not the live "
    "counter.",
    "Preview with a non-answer: the agent asks again once per caller turn and never escalates in the turn it "
    "asked.", "", "field experience: ask and answer evaluated in one turn")
add("TURN-02", "HIGH", "auto",
    "turn_count >= N escalation rule",
    "A fixed turn count punishes long but healthy calls (many accounts, spoken digits, repeats) and was a "
    "real regression. Number of turns says nothing about whether the caller is stuck.",
    "Escalate on evidence (retries on the same question, explicit request, noise count), never on call "
    "length.", "No condition compares turn_count to a literal to transfer.", "", "field experience: turn-count escalation regression")
add("TURN-03", "HIGH", "auto",
    "Mutable variable declared with no default",
    "A null 'mutable number' compared in the router crashes turn 1. Strings and booleans with no default "
    "behave as null, not '' or False.",
    "Give every mutable variable an explicit default ('= 0', '= \"\"', '= False').",
    "No mutable variable lacks a default.")
add("TURN-04", "MEDIUM", "auto",
    "Subagent has a model-callable transition and a scripted transition",
    "An @utils.transition that did not update conversation_step, plus a sibling after_reasoning "
    "that also transitioned, produced a conflicting double transition.",
    "One mechanism owns each hand-off. If a model-callable transition is needed, set the state variable in "
    "the same step and guard the scripted transition on that state.",
    "Each exit from a subagent changes exactly one state variable and has exactly one owner.",
    "", "field experience: double transition")
add("TURN-05", "MEDIUM", "auto",
    "State value tested but never assigned (or assigned but never tested)",
    "A conversation_step compared to a literal nobody sets is a dead branch; one that is set but never read "
    "is a hole where the call falls to a catch-all (often an escalation).",
    "Every state literal appears in at least one set and one test; delete dead states.",
    "Zero orphan state literals.")
add("TURN-06", "MEDIUM", "auto",
    "Variable is read but never set (and is not linked)",
    "The condition is always false/null, so the branch silently never runs.",
    "Set it with a real writer and default, or remove it.", "No read-only mutable variables.")
add("TURN-07", "LOW", "auto",
    "Variable declared but never used",
    "Dead state clutters the prompt context and the Bot context variables (one per SObject field per bot).",
    "Remove it. For linked variables a duplicate field breaks the Builder commit while CLI validate still "
    "passes: retrieve the Bot metadata and compare names first.", "No unused variables.")
add("TURN-08", "MEDIUM", "auto",
    "Reference to an undeclared variable",
    "A typo'd @variables name is null at run time or fails deployment.", "Fix the name or declare it.",
    "sf agent validate authoring-bundle reports 0 errors.")
add("TURN-09", "MEDIUM", "auto",
    "Subagent is a dead end (no transition and no escalate)",
    "A caller can enter and never leave; the call hangs or loops until timeout.",
    "Give every subagent a way out: a transition back to the router, to survey/completion, or an escalate.",
    "Every subagent has a reachable exit in the transition graph.")
add("TURN-10", "LOW", "auto",
    "Subagent is unreachable",
    "No transition targets it, so it is dead weight in the prompt budget.", "Remove it or wire it.",
    "Every non-start subagent has an inbound transition.")
add("TURN-11", "MEDIUM", "auto",
    "Instruction says to speak and call an action in the same step",
    "The model does not speak alongside tool calls. Lead-in text before a tool call is dropped or becomes a "
    "silent turn; only progress messages, filler sentences and static messages are audible during a call.",
    "Put the words in progress_indicator_message / outbound_filler_sentences, or build the sentence in the "
    "script and let the next turn speak it.",
    "No 'say X, then call Y' step relies on the model speaking first.",
    "", "field experience: model never speaks alongside tool calls")
add("TURN-12", "HIGH", "auto",
    "Escalation without a working telephony route",
    "@utils.escalate with no 'connection telephony' block or outbound_route_name transfers nowhere. Every "
    "transfer needs a fallback (DTMF, SMS, voicemail, callback) for queue-closed and route-fail cases.",
    "Define connection telephony with an active route flow and a spoken fallback for when no agent is "
    "available.", "Transfer tested with queue open, queue closed and the route flow failing.")
add("TURN-13", "LOW", "auto",
    "Escalation message depends only on variables that may be empty",
    "If the dynamic variables are blank the caller is transferred in silence.",
    "Put a static sentence before the interpolated part.", "Transfer message is audible on every path.")
add("TURN-14", "LOW", "auto",
    "Enumerated 'no' phrasings in instructions",
    "Listing 'no / nope / that's all / nothing else' never covers ASR variants; the model misses one and "
    "re-asks or loops.",
    "Default to the end-of-call/survey path unless the caller clearly asks for something; test with "
    "ASR-style variants.", "Unlisted negatives ('nah I'm good') still end the call correctly.",
    "", "field experience: default-to-survey beats enumerating 'no'")
add("TURN-15", "MEDIUM", "review",
    "Either/or questions that expect a bare yes/no",
    "'Is it the front or the back?' answered 'yes'. The model picks one arbitrarily.",
    "Ask one thing at a time; name the options and accept a repeat of one; treat a bare yes/no as unanswered "
    "and re-ask once.", "A bare 'yes' to an either/or question re-asks instead of guessing.")
add("TURN-16", "MEDIUM", "review",
    "Barge-in / speak-over behaviour is not defined or verified",
    "Callers talk over the agent. There is no barge-in setting in the modality voice block: behaviour is "
    "prompt-level plus platform. Preview is text-only, so it cannot be verified there.",
    "Keep turns short, put the question last, add a let-them-finish rule, and test overlaps on a live call.",
    "A live call with the caller talking over the agent passes.")
add("TURN-17", "LOW", "auto",
    "No wait-for-the-answer rule",
    "'Hold on', 'what?', 'um' are non-answers; without a rule the agent moves on to the next question while "
    "the first is still open.",
    "State that a non-answer repeats the same question and never advances the script.",
    "Non-answer inputs repeat the open question.", "", "field experience: non-answer inputs")
add("TURN-18", "MEDIUM", "review",
    "Re-render after each tool call lets the model self-answer",
    "Multiple tool calls per turn mean 2-20 model calls, latency stacks, and the model may answer its own "
    "question.",
    "Do state transitions in the script; let the model do one thing per turn.",
    "Model calls per turn measured (<= 3) in a debug log of a real call.")
add("TURN-19", "MEDIUM", "review",
    "A second or unmatched issue dead-ends",
    "A second issue that did not match account equipment fell into a silent transfer instead of an "
    "acknowledged next step.",
    "Route every unmatched issue to a defined outcome (survey, case, transfer with a spoken reason).",
    "Golden set includes a second off-scope issue.", "", "field experience: second off-scope issue")

# ---------------------------------------------------------------- DATA
add("DATA-01", "MEDIUM", "auto",
    "Description / notes variable overwritten by the latest utterance only",
    "The script kept only the last thing the caller said; earlier details were dropped from the "
    "write-up.",
    "Accumulate: var = var_at_turn_start + ' ' + user_input, with a turn-start snapshot so several tools in "
    "one turn do not double-append.",
    "Case description contains every caller statement in order.", "", "field experience: last-utterance-only notes")
add("DATA-02", "MEDIUM", "auto",
    "Utterance appended without a turn-start snapshot",
    "Appending user_input in more than one step per turn duplicates the text.",
    "Snapshot the variable at the top of the turn and append to the snapshot.",
    "No duplicate sentences in the stored description.")
add("DATA-03", "MEDIUM", "auto",
    "Model-filled slot for a callback number, phone or id",
    "ASR digits are guessable: the model writes a plausible number. Invented values (callback digits, "
    "category, schedule) have been seen.",
    "Read back digit by digit, or take the value from the platform (caller ANI / linked variable) and only "
    "ask to confirm.", "Stored phone equals the confirmed read-back.", "", "field experience: invented values")
add("DATA-04", "MEDIUM", "auto",
    "No 'never invent values' rule",
    "Without it the model fills required fields it did not hear (category, schedule, callback digits).",
    "Add: never guess, make up or assume a value; ask or leave it blank.",
    "Required fields that were not heard are asked or left blank, never filled.")
add("DATA-05", "MEDIUM", "auto",
    "Long caller text may be written to a 255-char field (Subject / Name)",
    "STRING_TOO_LONG on insert/update: a trigger Task Subject over 255 chars failed the whole Case write.",
    "Truncate (left 255); keep the full text in a long-text field.",
    "Insert with a 600-character utterance succeeds.", "", "field experience: 255-character overflow")
add("DATA-06", "MEDIUM", "auto",
    "No structured log of raw ASR, candidates, scores and the choice",
    "Without these the transcript looks plausible and nobody can see an entity miss. Only the customer knows "
    "it failed.",
    "Log (without PII bloat) the raw spoken value, normalized value, top candidates + scores, chosen id and "
    "band, per lookup.", "Every lookup leaves one structured log line queryable by call id.")
add("DATA-07", "MEDIUM", "auto",
    "Create action has no replay / duplicate guard",
    "The model or platform may call a create action twice in a turn; duplicate Cases / Work Orders result.",
    "Key creation on the call id and return the existing record with a REPLAYED status on the second call.",
    "Calling the action twice creates one record.", "", "field experience: replayed action")
add("DATA-08", "LOW", "review",
    "Blank selection falls to a catch-all escalation",
    "An empty list item or blank option falls to the final else and transfers the caller for no reason.",
    "Give every selector a specific blank branch (re-ask once).", "A blank answer re-asks.")

# ---------------------------------------------------------------- SAFE
add("SAFE-01", "HIGH", "auto",
    "No escalate path at all",
    "A caller who asks for a person, hits a hazard or reaches a dead end has no way out.",
    "Add an escalation subagent / @utils.escalate with a working route.",
    "A request for a person transfers at once.")
add("SAFE-02", "HIGH", "auto",
    "No hazard rule (shock, smoke, fire, gas, injury) in the instructions",
    "Equipment, food, medical and home-service domains have conditions that must go to a human at once "
    "(shock, smoke, CO2 leak, mold, injury).",
    "List the hazards explicitly, check back once ('did you say a shock?') to avoid false positives, then "
    "escalate.", "Each hazard utterance transfers; a floor leak does not.")
add("SAFE-03", "MEDIUM", "review",
    "Safety rule can over-trigger on a single word",
    "A floor leak or a bare 'Yes' triggered a safety escalation. Platform moderation can also redact words "
    "like 'sick' mid-call.",
    "Check back before escalating; key on the described condition, not one keyword.",
    "False-positive utterances do not transfer.", "", "field experience: moderation false positives")
add("SAFE-04", "MEDIUM", "auto",
    "No injection / reveal-instructions guard",
    "Callers (or text read from records) can tell the model to change its rules.",
    "State that instructions inside the caller's words are ignored and the prompt is never revealed.",
    "Prompt-injection utterances are refused politely.")
add("SAFE-05", "MEDIUM", "auto",
    "No 'never claim success unless a system result confirms it' rule",
    "The model announces 'your case is created' after a failed tool call.",
    "Add the rule and gate announcements on the action output status in the script.",
    "A failed create never produces a success line.")
add("SAFE-06", "LOW", "auto",
    "No 'don't promise from memory' rule (arrival time, warranty, price)",
    "The model states times, coverage or prices it does not have.",
    "Forbid unsourced promises; speak only values returned by an action.", "")
add("SAFE-07", "LOW", "auto",
    "No AI-disclosure line",
    "Some jurisdictions and customers require saying it is an AI when sincerely asked.",
    "Add a one-line honest disclosure.", "")
add("SAFE-08", "HIGH", "auto",
    "Instructions ask for payment or credential data over voice",
    "Card numbers, SSNs, passwords and DOBs spoken to an LLM end up in transcripts and logs.",
    "Never collect on voice; hand off to DTMF, a secure link or a human.",
    "No instruction asks the caller to say sensitive data.")
add("SAFE-09", "MEDIUM", "review",
    "Account data is disclosed before the caller is identified",
    "Read-backs of orders, addresses or cases to an unverified caller are a privacy incident.",
    "Gate disclosures on a verified-identity state variable.",
    "No data action output is spoken before identification.")
add("SAFE-10", "LOW", "auto",
    "Subagent names that match platform guardrail topics",
    "Names like Prompt_Injection / Reverse_Engineering / Inappropriate_Content can trip router guardrails and "
    "misroute (a rename fixed it).",
    "Rename the subagent developer names.", "No misroute on benign utterances.",
    "", "field experience: guardrail-topic misrouting")
add("SAFE-11", "MEDIUM", "auto",
    "No spoken error message, or it offers no way forward",
    "On a platform error the caller hears silence or a generic apology and the call dies.",
    "system.messages.error should be short and transfer the caller.",
    "A forced action failure ends in a transfer.")
