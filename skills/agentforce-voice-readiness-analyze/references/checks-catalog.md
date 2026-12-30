# Voice-readiness check catalog

Generated from `scripts/catalog_core.py` and the `checks_*.py` modules. Do not edit by hand: change
the registry and run `python3 -I scripts/gen-catalog.py`.

**125 checks.** auto 96 (a scanner detects it), review 24 (needs judgment), live 5 (needs org or
call evidence). Scope: any 82 (any voice agent), sf 43 (Agentforce / Salesforce).

| Severity | Meaning                                                                  |
| -------- | ------------------------------------------------------------------------ |
| CRITICAL | Silent in text and admin testing, certain on a live call. Block go-live. |
| HIGH     | Likely to fail real callers. Fix or consciously accept before go-live.   |
| MEDIUM   | Degrades quality or latency, or hides a defect. Plan the fix.            |
| LOW      | Hygiene or candidate worth a look.                                       |
| INFO     | Context for the reviewer.                                                |

## ENT: Entity matching (ASR-proof lookups)

### ENT-01 Plain = / LIKE / IN on a caller-spoken value

`HIGH` `auto` `any`

- **Why:** Speech arrives as ASR text, never as the stored value. Stored 'HWY' vs spoken 'Highway',
  'MAIN ST' vs 'Maine Street', '1520' vs 'fifteen twenty', "McDonald's" vs 'Mac Donald's' all return
  0 rows or the wrong row. No exception, no error log; the LLM then fills the gap with a plausible
  guess. Identification is the front door: one ASR miss blocks the whole call.
- **Fix:** Use the tiered pattern in references/entity-matching-pattern.md: (1) narrow by caller
  context, (2) match a normalized key written at save time, (3) score candidates in Apex memory, (4)
  SOSL only for large sets, (5) never an LLM in the hot path. Return the top N with scores, not one
  hit.
- **Done when:** A golden set of spoken variants resolves at the agreed accuracy; a mis-heard street
  number and an abbreviation swap land in the ask/confirm band, not 'not found'.
- **Trade-off:** Fuzzy matching adds CPU and complexity; keep it in memory over the narrowed set
  (cheap).
- **Source:** field experience: exact account match failed

### ENT-02 LIKE with a leading wildcard on caller input

`MEDIUM` `auto` `any`

- **Why:** '%' + spoken + '%' is non-selective (full scan on large tables, can time out under
  concurrency) and gives false matches ('Main' matches 'Maine', 'Germaine', 'Mainland').
- **Fix:** Narrow first, then score in memory. If a search index is really needed use SOSL (one
  extra round trip) and check the org search throttle under concurrent calls.
- **Done when:** p95 action latency inside the budget with 10 concurrent calls.

### ENT-03 No normalization of the spoken value before comparing

`MEDIUM` `auto` `any`

- **Why:** Case, punctuation, abbreviations, number words and possessives differ between speech and
  storage. Both sides must be normalized the same way.
- **Fix:** One shared normalize(): lowercase, strip punctuation and possessives, expand
  abbreviations (st/street, rd/road, hwy/highway, cir/circle, n/north, &/and), number words to
  digits, collapse spaces. Apply to the stored side at write time and to the spoken side at call
  time.
- **Done when:** Same normalize() output for every variant in the golden set.

### ENT-04 First hit wins: LIMIT 1 or [0] on a fuzzy or spoken match

`HIGH` `auto` `any`

- **Why:** One record with no score hides ambiguity: two 'Main Street' stores or one near-miss
  becomes a confident wrong account (Case on the wrong account).
- **Fix:** Return the top N candidates with scores. Decide in the script by score band: act (>= hi),
  confirm/ask (mid), recover/re-ask (low).
- **Done when:** Two near-identical records never resolve silently; they trigger a confirm or a
  disambiguation question.

### ENT-05 Lookup action returns no score, match count or candidate list

`MEDIUM` `auto` `any`

- **Why:** Without a confidence signal the script cannot choose act / ask / confirm / recover, so
  every match is treated as certain and every miss as final.
- **Fix:** Add outputs matchScore, matchCount, topCandidates (name + id), matchMethod; branch on
  them in the script, not in the prompt.
- **Done when:** Score-band thresholds exist, are unit-tested at the boundaries and are documented.
- **Trade-off:** A loose threshold raises containment but risks the wrong account; a strict one
  raises transfers. State it.

### ENT-06 Numbers, store ids or phones matched with no spoken-digit handling

`MEDIUM` `auto` `any`

- **Why:** Callers say 'fifteen twenty', '15 20', 'one five two zero', 'oh' for zero, 'double
  seven'. ASR may give words, digits or a mix. A mis-heard digit never matches an exact number.
- **Fix:** Convert number words to digits, strip separators, then match on the digit string. Phones:
  E.164, compare last 10 digits. A 1-digit edit distance on an id is the 'confirm' band: read the
  candidate back digit by digit.
- **Done when:** 'fifteen twenty', '15 20' and '1520' resolve to the same record; a 1-digit miss
  triggers a confirm.

### ENT-07 Street / company abbreviations not expanded

`MEDIUM` `auto` `any`

- **Why:** Stored data is full of ST, AVE, RD, HWY, N, PKWY; callers say the long forms (or the
  reverse).
- **Fix:** Share one abbreviation table between write-time key generation and call-time
  normalization.
- **Done when:** 'Street'/'ST', 'Highway'/'HWY', 'Road'/'RD' score as exact matches.

### ENT-08 No fuzzy or phonetic scoring for proper nouns

`MEDIUM` `auto` `any`

- **Why:** Proper nouns are the highest-risk ASR input: homophones, accents, noisy sites. 'Main'
  heard as 'Maine'.
- **Fix:** In-memory scorer (token overlap + edit distance / Jaro-Winkler, optional
  Soundex/Metaphone) over the narrowed set only.
- **Done when:** '123 Maine St' scores into the confirm band against '123 Main Street'.

### ENT-09 Lookup is not narrowed by caller context

`MEDIUM` `auto` `any`

- **Why:** Searching all records instead of the caller's own (linked accounts, phone, parent) makes
  fuzzy matching slower and far more likely to hit the wrong record.
- **Fix:** Start from what the platform already knows: the contact on the call, related accounts,
  caller phone. Match inside that set; widen only on a miss.
- **Done when:** Candidate-set size is logged and is small for known callers.

### ENT-10 No normalized key stored on the record

`MEDIUM` `review` `any`

- **Why:** Normalizing only at call time repeats work on every call and cannot be indexed.
- **Fix:** Add a normalized-key field filled by trigger/flow on save (and backfilled); match on the
  key at call time (tier 2).
- **Done when:** Backfill complete; key regenerated on every name/address change.
- **Trade-off:** Cost is paid at write time, not on the call.

### ENT-11 LLM is asked to match a spoken name or number to records

`HIGH` `review` `any`

- **Why:** LLM matching is the slowest tier and non-deterministic; it turns an ASR error into a
  confident, plausible, wrong answer.
- **Fix:** Match in code. Use the LLM only to extract the entity from the utterance, never to decide
  which record it is.
- **Done when:** No instruction asks the model to 'pick the closest', 'match' or 'guess' a record.

### ENT-12 Model-filled entity slot goes straight into an action with no read-back

`MEDIUM` `auto` `any`

- **Why:** The model transcribes the spoken name/address/number into the action input; whatever ASR
  heard is trusted verbatim.
- **Fix:** Route entity inputs through a normalize+score action and confirm back where the score is
  not decisive. Keep a bounded retry (ask and answer in separate turns).
- **Done when:** Every entity-bearing action is followed by a confirm or recover branch in the
  script.

### ENT-13 Several entities named in one utterance are not handled

`MEDIUM` `review` `any`

- **Why:** 'Store 7808 on Main, also the one on Elm' is mishandled when the caller names several
  accounts in the very first utterance.
- **Fix:** Extract all entities, resolve each, ask which one the call is about (or loop). Keep the
  raw utterance so nothing is lost.
- **Done when:** Golden set includes multi-entity first utterances.
- **Source:** field experience: multi-entity first utterance

## TTS: Spoken output (TTS-safe text)

### TTS-01 Number / id / phone interpolated into prompt text with no script-built digit spacing

`MEDIUM` `auto` `any`

- **Why:** A model-written case number gets digits grouped wrongly or an inserted extra 'zero', or
  is read as one big number. Seen live: stray 'zero' in a transfer message.
- **Fix:** Build the spoken string in the script ('2 1 7 4, 0 2 8 3' via var[0] + ' ' + var[1] ...)
  and let the model only call the action or read the prepared sentence. Group digits and pause
  between groups.
- **Done when:** Every number the caller must write down is read digit by digit in preview and on a
  live call.
- **Source:** field experience: script-built case number

### TTS-02 Action text for speech may contain markup, URLs, codes or newlines

`MEDIUM` `auto` `any`

- **Why:** Whatever the action returns is read aloud or paraphrased. HTML, markdown, URLs, enum
  codes (WORK_ORDER_CREATED) and newline lists are unspeakable.
- **Fix:** Return short plain sentences or structured fields; keep codes in non-spoken outputs
  (filter_from_agent) and let the script build the sentence.
- **Done when:** No literal code/URL/markup in any string a caller can hear.

### TTS-03 Static spoken message has markup, a URL, an emoji or is too long

`MEDIUM` `auto` `any`

- **Why:** Welcome / error / escalation / progress / filler / speak-up text goes straight to TTS.
  Markdown and URLs are read out or dropped; long blocks cannot be interrupted usefully.
- **Fix:** One or two short plain sentences, no URLs (offer SMS/email instead), digits spaced where
  read.
- **Done when:** Every static message is under ~25 words and passes a say-it-out-loud read-through.

### TTS-04 No voice-style rules in the system instructions

`MEDIUM` `auto` `any`

- **Why:** Without short-sentence, one-question-per-turn and no-list rules the model writes
  screen-style answers: long, bulleted, multi-question turns.
- **Fix:** Add voice rules: 1-2 short sentences, one question per turn, no lists or visual
  references, contractions, no filler praise.
- **Done when:** Median agent turn is under ~25 words in preview transcripts.

### TTS-05 No rule against speaking internal codes, ids or enums

`MEDIUM` `auto` `any`

- **Why:** Without an explicit ban the model reads record ids, trouble codes, status enums and field
  names.
- **Fix:** Add 'never read ids, codes, field names or system statuses aloud; say what they mean'.
- **Done when:** No transcript line contains an id or enum.

### TTS-06 Abbreviations / acronyms in text the caller hears

`LOW` `review` `any`

- **Why:** TTS may spell or mispronounce ETA, SLA, PO, ID, CIR, HWY. All-caps reading is unverified.
- **Fix:** Expand to words in anything spoken; test pronunciation on a live call (preview is
  text-only).
- **Done when:** Pronunciation verified on a live call.

### TTS-07 No read-back-digit-by-digit rule for numbers the caller gives or receives

`MEDIUM` `auto` `any`

- **Why:** Phones, case numbers, ZIPs and store ids are the high-risk ASR inputs. Without read-back
  a wrong digit silently becomes a wrong record or callback.
- **Fix:** Read numbers back digit by digit and ask 'is that right?' for any id used to look
  something up or to promise a callback.
- **Done when:** Golden set includes digit mis-hearings; each is caught by read-back.

### TTS-08 Dates, times or currency formatted for screens

`LOW` `auto` `any`

- **Why:** ISO timestamps, 'USD 1,200.00' and 'MM/DD' are not speakable.
- **Fix:** Format as 'Thursday at 3 PM', 'twelve hundred dollars' in the script or Apex message.
- **Done when:** No ISO date reaches spoken text.

### TTS-09 Formula or field used as spoken text is unreliable

`LOW` `review` `any`

- **Why:** Example: a spoken-address formula used SUBSTITUTE on substrings and corrupted whole
  words.
- **Fix:** Build spoken addresses in code with word-boundary replacement; test with real addresses.
- **Done when:** Spoken-address output matches the golden expectations.
- **Source:** field experience: spoken-address formula

## TURN: Turn-taking and flow control

### TURN-01 Retry counter is incremented and tested with no turn-start snapshot

`HIGH` `auto` `any`

- **Why:** The ask and the answer check ran in the same turn, so the retry ladder chained (ask,
  miss, ask, miss, escalate) inside one caller turn and the caller was transferred silently. In text
  one message is one turn; in voice the platform may re-render after every tool call.
- **Fix:** Split ask and answer into separate turns. Snapshot the counter at the top of the turn
  (retry_count_at_turn_start) and gate every escalate-after-retry action on the snapshot, not the
  live counter.
- **Done when:** Preview with a non-answer: the agent asks again once per caller turn and never
  escalates in the turn it asked.
- **Source:** field experience: ask and answer evaluated in one turn

### TURN-02 turn_count >= N escalation rule

`HIGH` `auto` `any`

- **Why:** A fixed turn count punishes long but healthy calls (many accounts, spoken digits,
  repeats) and was a real regression. Number of turns says nothing about whether the caller is
  stuck.
- **Fix:** Escalate on evidence (retries on the same question, explicit request, noise count), never
  on call length.
- **Done when:** No condition compares turn_count to a literal to transfer.
- **Source:** field experience: turn-count escalation regression

### TURN-03 Mutable variable declared with no default

`HIGH` `auto` `any`

- **Why:** A null 'mutable number' compared in the router crashes turn 1. Strings and booleans with
  no default behave as null, not '' or False.
- **Fix:** Give every mutable variable an explicit default ('= 0', '= ""', '= False').
- **Done when:** No mutable variable lacks a default.

### TURN-04 Subagent has a model-callable transition and a scripted transition

`MEDIUM` `auto` `any`

- **Why:** An @utils.transition that did not update conversation_step, plus a sibling
  after_reasoning that also transitioned, produced a conflicting double transition.
- **Fix:** One mechanism owns each hand-off. If a model-callable transition is needed, set the state
  variable in the same step and guard the scripted transition on that state.
- **Done when:** Each exit from a subagent changes exactly one state variable and has exactly one
  owner.
- **Source:** field experience: double transition

### TURN-05 State value tested but never assigned (or assigned but never tested)

`MEDIUM` `auto` `any`

- **Why:** A conversation_step compared to a literal nobody sets is a dead branch; one that is set
  but never read is a hole where the call falls to a catch-all (often an escalation).
- **Fix:** Every state literal appears in at least one set and one test; delete dead states.
- **Done when:** Zero orphan state literals.

### TURN-06 Variable is read but never set (and is not linked)

`MEDIUM` `auto` `any`

- **Why:** The condition is always false/null, so the branch silently never runs.
- **Fix:** Set it with a real writer and default, or remove it.
- **Done when:** No read-only mutable variables.

### TURN-07 Variable declared but never used

`LOW` `auto` `any`

- **Why:** Dead state clutters the prompt context and the Bot context variables (one per SObject
  field per bot).
- **Fix:** Remove it. For linked variables a duplicate field breaks the Builder commit while CLI
  validate still passes: retrieve the Bot metadata and compare names first.
- **Done when:** No unused variables.

### TURN-08 Reference to an undeclared variable

`MEDIUM` `auto` `any`

- **Why:** A typo'd @variables name is null at run time or fails deployment.
- **Fix:** Fix the name or declare it.
- **Done when:** sf agent validate authoring-bundle reports 0 errors.

### TURN-09 Subagent is a dead end (no transition and no escalate)

`MEDIUM` `auto` `any`

- **Why:** A caller can enter and never leave; the call hangs or loops until timeout.
- **Fix:** Give every subagent a way out: a transition back to the router, to survey/completion, or
  an escalate.
- **Done when:** Every subagent has a reachable exit in the transition graph.

### TURN-10 Subagent is unreachable

`LOW` `auto` `any`

- **Why:** No transition targets it, so it is dead weight in the prompt budget.
- **Fix:** Remove it or wire it.
- **Done when:** Every non-start subagent has an inbound transition.

### TURN-11 Instruction says to speak and call an action in the same step

`MEDIUM` `auto` `any`

- **Why:** The model does not speak alongside tool calls. Lead-in text before a tool call is dropped
  or becomes a silent turn; only progress messages, filler sentences and static messages are audible
  during a call.
- **Fix:** Put the words in progress_indicator_message / outbound_filler_sentences, or build the
  sentence in the script and let the next turn speak it.
- **Done when:** No 'say X, then call Y' step relies on the model speaking first.
- **Source:** field experience: model never speaks alongside tool calls

### TURN-12 Escalation without a working telephony route

`HIGH` `auto` `any`

- **Why:** @utils.escalate with no 'connection telephony' block or outbound_route_name transfers
  nowhere. Every transfer needs a fallback (DTMF, SMS, voicemail, callback) for queue-closed and
  route-fail cases.
- **Fix:** Define connection telephony with an active route flow and a spoken fallback for when no
  agent is available.
- **Done when:** Transfer tested with queue open, queue closed and the route flow failing.

### TURN-13 Escalation message depends only on variables that may be empty

`LOW` `auto` `any`

- **Why:** If the dynamic variables are blank the caller is transferred in silence.
- **Fix:** Put a static sentence before the interpolated part.
- **Done when:** Transfer message is audible on every path.

### TURN-14 Enumerated 'no' phrasings in instructions

`LOW` `auto` `any`

- **Why:** Listing 'no / nope / that's all / nothing else' never covers ASR variants; the model
  misses one and re-asks or loops.
- **Fix:** Default to the end-of-call/survey path unless the caller clearly asks for something; test
  with ASR-style variants.
- **Done when:** Unlisted negatives ('nah I'm good') still end the call correctly.
- **Source:** field experience: default-to-survey beats enumerating 'no'

### TURN-15 Either/or questions that expect a bare yes/no

`MEDIUM` `review` `any`

- **Why:** 'Is it the front or the back?' answered 'yes'. The model picks one arbitrarily.
- **Fix:** Ask one thing at a time; name the options and accept a repeat of one; treat a bare yes/no
  as unanswered and re-ask once.
- **Done when:** A bare 'yes' to an either/or question re-asks instead of guessing.

### TURN-16 Barge-in / speak-over behaviour is not defined or verified

`MEDIUM` `review` `any`

- **Why:** Callers talk over the agent. There is no barge-in setting in the modality voice block:
  behaviour is prompt-level plus platform. Preview is text-only, so it cannot be verified there.
- **Fix:** Keep turns short, put the question last, add a let-them-finish rule, and test overlaps on
  a live call.
- **Done when:** A live call with the caller talking over the agent passes.

### TURN-17 No wait-for-the-answer rule

`LOW` `auto` `any`

- **Why:** 'Hold on', 'what?', 'um' are non-answers; without a rule the agent moves on to the next
  question while the first is still open.
- **Fix:** State that a non-answer repeats the same question and never advances the script.
- **Done when:** Non-answer inputs repeat the open question.
- **Source:** field experience: non-answer inputs

### TURN-18 Re-render after each tool call lets the model self-answer

`MEDIUM` `review` `any`

- **Why:** Multiple tool calls per turn mean 2-20 model calls, latency stacks, and the model may
  answer its own question.
- **Fix:** Do state transitions in the script; let the model do one thing per turn.
- **Done when:** Model calls per turn measured (<= 3) in a debug log of a real call.

### TURN-19 A second or unmatched issue dead-ends

`MEDIUM` `review` `any`

- **Why:** A second issue that did not match account equipment fell into a silent transfer instead
  of an acknowledged next step.
- **Fix:** Route every unmatched issue to a defined outcome (survey, case, transfer with a spoken
  reason).
- **Done when:** Golden set includes a second off-scope issue.
- **Source:** field experience: second off-scope issue

## DATA: Data capture and integrity

### DATA-01 Description / notes variable overwritten by the latest utterance only

`MEDIUM` `auto` `any`

- **Why:** The script kept only the last thing the caller said; earlier details were dropped from
  the write-up.
- **Fix:** Accumulate: var = var_at_turn_start + ' ' + user_input, with a turn-start snapshot so
  several tools in one turn do not double-append.
- **Done when:** Case description contains every caller statement in order.
- **Source:** field experience: last-utterance-only notes

### DATA-02 Utterance appended without a turn-start snapshot

`MEDIUM` `auto` `any`

- **Why:** Appending user_input in more than one step per turn duplicates the text.
- **Fix:** Snapshot the variable at the top of the turn and append to the snapshot.
- **Done when:** No duplicate sentences in the stored description.

### DATA-03 Model-filled slot for a callback number, phone or id

`MEDIUM` `auto` `any`

- **Why:** ASR digits are guessable: the model writes a plausible number. Invented values (callback
  digits, category, schedule) have been seen.
- **Fix:** Read back digit by digit, or take the value from the platform (caller ANI / linked
  variable) and only ask to confirm.
- **Done when:** Stored phone equals the confirmed read-back.
- **Source:** field experience: invented values

### DATA-04 No 'never invent values' rule

`MEDIUM` `auto` `any`

- **Why:** Without it the model fills required fields it did not hear (category, schedule, callback
  digits).
- **Fix:** Add: never guess, make up or assume a value; ask or leave it blank.
- **Done when:** Required fields that were not heard are asked or left blank, never filled.

### DATA-05 Long caller text may be written to a 255-char field (Subject / Name)

`MEDIUM` `auto` `any`

- **Why:** STRING_TOO_LONG on insert/update: a trigger Task Subject over 255 chars failed the whole
  Case write.
- **Fix:** Truncate (left 255); keep the full text in a long-text field.
- **Done when:** Insert with a 600-character utterance succeeds.
- **Source:** field experience: 255-character overflow

### DATA-06 No structured log of raw ASR, candidates, scores and the choice

`MEDIUM` `auto` `any`

- **Why:** Without these the transcript looks plausible and nobody can see an entity miss. Only the
  customer knows it failed.
- **Fix:** Log (without PII bloat) the raw spoken value, normalized value, top candidates + scores,
  chosen id and band, per lookup.
- **Done when:** Every lookup leaves one structured log line queryable by call id.

### DATA-07 Create action has no replay / duplicate guard

`MEDIUM` `auto` `any`

- **Why:** The model or platform may call a create action twice in a turn; duplicate Cases / Work
  Orders result.
- **Fix:** Key creation on the call id and return the existing record with a REPLAYED status on the
  second call.
- **Done when:** Calling the action twice creates one record.
- **Source:** field experience: replayed action

### DATA-08 Blank selection falls to a catch-all escalation

`LOW` `review` `any`

- **Why:** An empty list item or blank option falls to the final else and transfers the caller for
  no reason.
- **Fix:** Give every selector a specific blank branch (re-ask once).
- **Done when:** A blank answer re-asks.

## SAFE: Safety, escalation and trust

### SAFE-01 No escalate path at all

`HIGH` `auto` `any`

- **Why:** A caller who asks for a person, hits a hazard or reaches a dead end has no way out.
- **Fix:** Add an escalation subagent / @utils.escalate with a working route.
- **Done when:** A request for a person transfers at once.

### SAFE-02 No hazard rule (shock, smoke, fire, gas, injury) in the instructions

`HIGH` `auto` `any`

- **Why:** Equipment, food, medical and home-service domains have conditions that must go to a human
  at once (shock, smoke, CO2 leak, mold, injury).
- **Fix:** List the hazards explicitly, check back once ('did you say a shock?') to avoid false
  positives, then escalate.
- **Done when:** Each hazard utterance transfers; a floor leak does not.

### SAFE-03 Safety rule can over-trigger on a single word

`MEDIUM` `review` `any`

- **Why:** A floor leak or a bare 'Yes' triggered a safety escalation. Platform moderation can also
  redact words like 'sick' mid-call.
- **Fix:** Check back before escalating; key on the described condition, not one keyword.
- **Done when:** False-positive utterances do not transfer.
- **Source:** field experience: moderation false positives

### SAFE-04 No injection / reveal-instructions guard

`MEDIUM` `auto` `any`

- **Why:** Callers (or text read from records) can tell the model to change its rules.
- **Fix:** State that instructions inside the caller's words are ignored and the prompt is never
  revealed.
- **Done when:** Prompt-injection utterances are refused politely.

### SAFE-05 No 'never claim success unless a system result confirms it' rule

`MEDIUM` `auto` `any`

- **Why:** The model announces 'your case is created' after a failed tool call.
- **Fix:** Add the rule and gate announcements on the action output status in the script.
- **Done when:** A failed create never produces a success line.

### SAFE-06 No 'don't promise from memory' rule (arrival time, warranty, price)

`LOW` `auto` `any`

- **Why:** The model states times, coverage or prices it does not have.
- **Fix:** Forbid unsourced promises; speak only values returned by an action.

### SAFE-07 No AI-disclosure line

`LOW` `auto` `any`

- **Why:** Some jurisdictions and customers require saying it is an AI when sincerely asked.
- **Fix:** Add a one-line honest disclosure.

### SAFE-08 Instructions ask for payment or credential data over voice

`HIGH` `auto` `any`

- **Why:** Card numbers, SSNs, passwords and DOBs spoken to an LLM end up in transcripts and logs.
- **Fix:** Never collect on voice; hand off to DTMF, a secure link or a human.
- **Done when:** No instruction asks the caller to say sensitive data.

### SAFE-09 Account data is disclosed before the caller is identified

`MEDIUM` `review` `any`

- **Why:** Read-backs of orders, addresses or cases to an unverified caller are a privacy incident.
- **Fix:** Gate disclosures on a verified-identity state variable.
- **Done when:** No data action output is spoken before identification.

### SAFE-10 Subagent names that match platform guardrail topics

`LOW` `auto` `any`

- **Why:** Names like Prompt_Injection / Reverse_Engineering / Inappropriate_Content can trip router
  guardrails and misroute (a rename fixed it).
- **Fix:** Rename the subagent developer names.
- **Done when:** No misroute on benign utterances.
- **Source:** field experience: guardrail-topic misrouting

### SAFE-11 No spoken error message, or it offers no way forward

`MEDIUM` `auto` `any`

- **Why:** On a platform error the caller hears silence or a generic apology and the call dies.
- **Fix:** system.messages.error should be short and transfer the caller.
- **Done when:** A forced action failure ends in a transfer.

## APEX: Apex actions (Salesforce)

### APEX-01 Query / DML in agent-called Apex without SYSTEM_MODE

`HIGH` `auto` `sf`

- **Why:** Agentforce enforces CRUD/FLS in the action context even when the class is 'without
  sharing'. The bot user (Einstein Agent User) has no VoiceCall grants, so plain SOQL returns 0 rows
  and plain DML throws INSUFFICIENT_ACCESS. It looks like 'record not found' and passes every test
  run as admin.
- **Fix:** Use Database.query / queryWithBinds / insert / update with AccessLevel.SYSTEM_MODE (or
  WITH SYSTEM_MODE in static SOQL) for ALL data access in the class. Prove it with
  System.runAs(<bot user>) tests.
- **Done when:** A runAs(bot) test reads the VoiceCall it creates; a live preview shows the same row
  count as admin.
- **Source:** field experience: VOICE_CALL_NOT_FOUND for the bot user

### APEX-02 Plain query on VoiceCall in agent-called Apex

`CRITICAL` `auto` `sf`

- **Why:** The org has zero VoiceCall ObjectPermissions for the bot user, so the row is invisible.
  Silent: the retry limit never fires, register-caller reports VOICE_CALL_NOT_FOUND, a Case is not
  linked.
- **Fix:** Same as APEX-01, then re-test as the bot user.
- **Done when:** A runAs(bot) test on a real VoiceCall returns the row.
- **Source:** field experience: bot user without VoiceCall grants

### APEX-03 Retry / attempt counter read with a plain query

`CRITICAL` `auto` `sf`

- **Why:** The counter always reads 0 or 1, so 'escalate after retry limit' never fires and the
  caller loops forever (a retry-count helper that read VoiceCall with a plain query).
- **Fix:** Read the counter with SYSTEM_MODE, or keep the counter in a script variable and pass it
  to the action.
- **Done when:** The third miss escalates in a runAs(bot) test.
- **Source:** field experience: bot user without VoiceCall grants

### APEX-04 SOQL / DML inside a loop

`HIGH` `auto` `sf`

- **Why:** Per-iteration queries blow governor limits and stack latency in the caller's silent gap.
- **Fix:** Bulkify: one query into a Map, one DML on a list.
- **Done when:** Query count is constant as input size grows.

### APEX-05 High SOQL count in a single agent action

`MEDIUM` `auto` `sf`

- **Why:** Every SOQL adds latency while the caller waits. Merging two lookups into one query
  removes a round trip from every call.
- **Fix:** Merge queries, cache lookups in a script or linked variable, drop unused reads.
- **Done when:** A query-count guard (Limits.getQueries() <= budget) in the test; p95 action latency
  within budget.
- **Source:** field experience: SOQL per case

### APEX-06 Invocable class has no test class

`MEDIUM` `auto` `sf`

- **Why:** Nothing proves the action works for the bot and nothing guards the thresholds.
- **Fix:** Add a test class: golden utterances, boundary scores, runAs(bot), query guard.
- **Done when:** A test class exists and fails on a deliberate regression.

### APEX-07 Tests do not run as the bot user

`MEDIUM` `auto` `sf`

- **Why:** Tests run as admin see everything, so plain SOQL passes in test and fails live (a real
  incident).
- **Fix:** Add System.runAs(botUser) tests (SeeAllData for real VoiceCalls where needed) or replay
  the real failing payload under runAs.
- **Done when:** A runAs(bot) test is present and passing.
- **Source:** field experience: bot user without VoiceCall grants

### APEX-08 Tests have no query-count or CPU guard

`LOW` `auto` `sf`

- **Why:** Latency regressions stay invisible until a customer hears them.
- **Fix:** Assert Limits.getQueries() / getCpuTime() against the budget.
- **Done when:** Guard present.

### APEX-09 Agent binds an older version while a newer one exists

`MEDIUM` `auto` `sf`

- **Why:** A \_V3 binding next to a \_V10 class usually means fixes shipped but were never bound.
- **Fix:** Bind the intended version; retire superseded ones; never edit a bound class in place -
  ship \_Vn+1.
- **Done when:** The binding table matches the intended versions.

### APEX-10 Exception swallowed (catch with only a log)

`MEDIUM` `auto` `sf`

- **Why:** A failed VoiceCall write-back was caught and logged; the call carried on and nobody saw
  it.
- **Fix:** Return a failure status to the script, or retry/escalate; keep logging.
- **Done when:** Each catch rethrows, returns an error status, or has a documented reason.

### APEX-11 Hardcoded record Id in Apex

`MEDIUM` `auto` `sf`

- **Why:** Breaks on sandbox refresh and promotion.
- **Fix:** Use custom metadata or named lookups.
- **Done when:** No Id literals.

### APEX-12 Callout with no explicit timeout

`HIGH` `auto` `sf`

- **Why:** A slow third party freezes the caller in silence (default 10 s).
- **Fix:** setTimeout(<= 3000), a spoken fallback and a circuit breaker.
- **Done when:** The timeout path is tested.

### APEX-13 FOR UPDATE lock in the hot path

`LOW` `auto` `sf`

- **Why:** Serializes concurrent actions on one record.
- **Fix:** Keep only if needed for idempotency, and keep it short.

### APEX-14 Required invocable input for an ASR-derived value

`MEDIUM` `auto` `sf`

- **Why:** If ASR gives nothing, the required input fails the action with a platform error instead
  of a graceful script branch.
- **Fix:** Make entity inputs optional and handle blank in Apex/script.
- **Done when:** Blank input returns a clean status.

### APEX-15 String method on an input with no blank guard

`MEDIUM` `auto` `sf`

- **Why:** ASR can give empty strings or nulls; trim() / toLowerCase() on null throws
  NullPointerException.
- **Fix:** Guard with String.isBlank() and return a typed status.
- **Done when:** A blank-input test passes.

### APEX-16 Exception text returned to the agent

`MEDIUM` `auto` `sf`

- **Why:** getMessage() inside a response message can be spoken ('System.QueryException ...').
- **Fix:** Return a stable status code and log the detail.
- **Done when:** No stack text in outputs.

### APEX-17 Unbounded query (no LIMIT)

`LOW` `auto` `sf`

- **Why:** Large result sets add heap and latency; one noisy account makes every call slow.
- **Fix:** Add LIMIT.

### APEX-18 'with sharing' class used for a lookup the bot must always see

`LOW` `auto` `sf`

- **Why:** A sharing rule or private OWD can hide accounts from the bot user; it looks like 'not
  found'.
- **Fix:** Decide deliberately: without sharing + SYSTEM_MODE for lookups the bot must always see.

### APEX-19 SOSL (FIND) in a voice action

`MEDIUM` `auto` `sf`

- **Why:** Extra round trip plus search-rate throttling under concurrent calls.
- **Fix:** Use only when the candidate set is large and narrowing is impossible; load-test with
  concurrent calls.
- **Done when:** A 10-call concurrency test is within the budget.

### APEX-20 Case / Work Order DML chain dominates action time

`MEDIUM` `live` `sf`

- **Why:** CaseTrigger + flow chains took 1.4-9.6 s of DML in measured calls; a placeholder Case
  took 9-12 s.
- **Fix:** Measure DML duration per Case from the debug log; cut trigger/flow work from the call
  path; defer non-critical updates.
- **Done when:** p95 create time within the budget.
- **Source:** field experience: action latency

## FLOW: Flow actions (Salesforce)

### FLOW-01 Get Records with EqualTo on a spoken field

`HIGH` `auto` `sf`

- **Why:** Same failure class as ENT-01 inside a flow: exact match on text from the caller.
- **Fix:** Pass the value to a normalize+score Apex action, or match a normalized key field.
- **Done when:** Golden variants resolve.

### FLOW-02 Get Records Contains / StartsWith on caller input

`MEDIUM` `auto` `sf`

- **Why:** LIKE-style flow filters are slow and false-positive prone.
- **Fix:** See ENT-01 / ENT-02.

### FLOW-03 Element has no fault path

`MEDIUM` `auto` `sf`

- **Why:** A DML / lookup / action failure ends the flow with a platform error the caller
  experiences as a dead call.
- **Fix:** Add a fault connector to a branch that sets an error status output so the script can
  recover.
- **Done when:** A forced failure returns a status, not a platform error.

### FLOW-04 Get Records (first only) with no sort order

`MEDIUM` `auto` `sf`

- **Why:** Returns an arbitrary row; which one changes between runs.
- **Fix:** Add a sort or narrow the filter.

### FLOW-05 Record / action element inside a loop

`HIGH` `auto` `sf`

- **Why:** Per-iteration DML or queries stack latency and hit limits.
- **Fix:** Collect in the loop, act after it.

### FLOW-06 Screen element in an agent-called flow

`HIGH` `auto` `sf`

- **Why:** Screens cannot render in an agent context; the action fails.
- **Fix:** Use an autolaunched flow.

### FLOW-07 Wait / pause element in an agent-called flow

`HIGH` `auto` `sf`

- **Why:** Holds the caller in silence.
- **Fix:** Move waits out of the call path (platform event, scheduled path).

### FLOW-08 Flow is not Active

`HIGH` `auto` `sf`

- **Why:** A draft or obsolete flow bound to an action fails at run time.
- **Fix:** Activate the flow version being bound.

### FLOW-09 Flow runs in user context

`MEDIUM` `auto` `sf`

- **Why:** In the agent context the bot user's CRUD/FLS apply, as in Apex.
- **Fix:** Run in System Context Without Sharing for lookups the bot must always see.
- **Done when:** A flow test as the bot returns rows.

### FLOW-10 Hardcoded record Id in a flow

`MEDIUM` `auto` `sf`

- **Why:** Breaks on refresh and promotion.
- **Fix:** Use a custom setting or label.

### FLOW-11 Many DML / query elements in one flow

`MEDIUM` `auto` `sf`

- **Why:** Each adds latency in the caller's silent gap.
- **Fix:** Merge and trim; consider linked variables.

### FLOW-12 Decision with no default outcome

`MEDIUM` `auto` `sf`

- **Why:** Unmatched data takes a null path and the flow ends.
- **Fix:** Wire a default.

### FLOW-13 No flow test for an agent-called flow

`LOW` `review` `sf`

- **Why:** Flow tests, not only Apex tests, are part of the minimum standard.
- **Fix:** Add a flow test (golden + failure).

### FLOW-14 Flow reads values already available as linked variables

`LOW` `review` `sf`

- **Why:** Fetching VoiceCall fields through a flow when the platform exposes them as linked
  variables adds about 0.25 s.
- **Fix:** Use the linked-variable fast path.
- **Source:** field experience: action latency

## PERM: Permissions, sharing and deploy

### PERM-01 Bound Apex class has no classAccess in any scanned permission set

`HIGH` `auto` `sf`

- **Why:** A new class version needs a classAccess grant in the permission set the bot actually
  holds. A missing grant fails silently as 'nothing happened'.
- **Fix:** Add the grant to the bot's permission set in the same change as the new version.
- **Done when:** A SetupEntityAccess query shows the class for the bot's permission sets.
- **Source:** field experience: new class version without a grant

### PERM-02 Bound Flow has no flowAccess in any scanned permission set

`HIGH` `auto` `sf`

- **Why:** Same as PERM-01 for flows.
- **Fix:** Grant flowAccess.

### PERM-03 Permission set source grants VoiceCall access

`MEDIUM` `auto` `sf`

- **Why:** A PermissionSet deploy can report success but silently drop VoiceCall grants.
- **Fix:** Re-query ObjectPermissions / FieldPermissions after every deploy; fall back to the Setup
  UI.
- **Done when:** The post-deploy query matches source.
- **Source:** field experience: VoiceCall grants silently dropped

### PERM-04 Stale class versions still granted

`LOW` `auto` `sf`

- **Why:** Old \_Vn classes keep access and clutter the permission set.
- **Fix:** Remove after the rebind is verified.

### PERM-05 No default_agent_user

`HIGH` `auto` `sf`

- **Why:** The agent has no running identity and actions run under the wrong user.
- **Fix:** Set access.default_agent_user to the intended bot user.

### PERM-06 TraceFlag missing, expired or on the wrong user

`MEDIUM` `live` `sf`

- **Why:** An expired TraceFlag looks like 'nothing happened'. The flag must be on the bot's running
  user, not the admin.
- **Fix:** Create / renew a TraceFlag (24 h cap) on the bot user before each test round; keep
  ApexLog size under the cap.
- **Done when:** ApexLog rows appear for the bot's calls.
- **Source:** field experience: TraceFlag expiry

### PERM-07 Sharing rules or test-account flags hide records from the bot

`MEDIUM` `live` `sf`

- **Why:** Records visible to admin are invisible to the bot user.
- **Fix:** Query as the bot user; adjust the rule.

### PERM-08 Linked variables duplicate Bot context variables

`MEDIUM` `live` `sf`

- **Why:** One context variable exists per SObject field per bot and persists across versions; a
  duplicate causes a Builder commit error that CLI validate misses.
- **Fix:** Retrieve the Bot metadata and compare names before adding a linked variable.

### PERM-09 Draft / preview behaves differently from the Active version

`MEDIUM` `live` `sf`

- **Why:** A deploy 'Changed' state does not predict Builder Save success; a published version is
  immutable; a draft is not in the BotVersion table; retrieve returns the newest draft under the
  unsuffixed name.
- **Fix:** Verify the org copy by md5 after Save and confirm the Active version separately.
- **Done when:** Org copy md5 equals the validated source.
- **Source:** field experience: draft deploy rules

## LAT: Latency and dead air

### LAT-01 Action has no progress-indicator message

`MEDIUM` `auto` `any`

- **Why:** Dead air while the action runs. Only progress messages, fillers and static messages are
  audible during a tool call.
- **Fix:** Set include_in_progress_indicator: True and a short progress_indicator_message ('One sec,
  pulling that up.').
- **Done when:** Every action over ~700 ms has an audible message.

### LAT-02 Progress message is long, or one phrase is reused on many actions

`LOW` `auto` `any`

- **Why:** Long messages overrun the action; repeating one phrase sounds robotic.
- **Fix:** 8 words or fewer; vary them.

### LAT-03 No outbound_filler_sentences

`MEDIUM` `auto` `any`

- **Why:** No cover for slow turns.
- **Fix:** Add a 'waiting' list of 3-5 short fillers.

### LAT-04 No speak_up_config

`LOW` `auto` `any`

- **Why:** A silent caller gets silence.
- **Fix:** Add a speak-up message.

### LAT-05 Voice speed outside 0.7-1.25

`INFO` `auto` `any`

- **Why:** Very slow speech lengthens every call; very fast hurts comprehension.
- **Fix:** Confirm it is intentional (for example noisy sites).

### LAT-06 No 'modality voice' block

`HIGH` `auto` `any`

- **Why:** The agent has no voice configuration (voice id, speed, fillers).
- **Fix:** Add it if this agent serves calls.

### LAT-07 Very large prompt in one subagent or the system block

`MEDIUM` `auto` `any`

- **Why:** Prompt size drives time-to-first-word on every turn.
- **Fix:** Stage-gate instructions (only the current step's text) and move deterministic logic to
  script.
- **Done when:** Per-turn model time is measured and within budget.

### LAT-08 Many model-callable actions in one subagent

`LOW` `auto` `any`

- **Why:** More tools means slower, less reliable tool choice.
- **Fix:** Gate with 'available when' and split subagents.

### LAT-09 Many sequential actions in one scripted turn

`MEDIUM` `auto` `any`

- **Why:** Serial latency adds up (4 x 800 ms = 3.2 s of silence).
- **Fix:** Run in parallel where possible, drop non-essential ones, cache in variables.

### LAT-10 adaptive_response_allowed not set

`INFO` `auto` `any`

- **Why:** Controls whether the platform may adapt responses on transfer.
- **Fix:** Set it deliberately.

### LAT-11 No latency budget per action

`MEDIUM` `review` `any`

- **Why:** Without a budget nobody knows what is too slow. Case DML alone was 1.4-9.6 s.
- **Fix:** Agree a p95 per action (lookup, create, survey) and track it.
- **Done when:** A budget table exists; p95 is reported per release.

## TEST: Test standard

### TEST-01 No golden utterance set found

`MEDIUM` `auto` `any`

- **Why:** Coverage % is not resilience: '123 Main Street' passes, '123 Maine St' is never tried.
- **Fix:** Create a golden set with ASR-style variants (abbreviations, number words, homophones,
  dropped words, noise). See scripts/asr-variants.py.
- **Done when:** Golden set is committed; accuracy is reported per release.

### TEST-02 Tests contain no ASR-style variants

`LOW` `auto` `any`

- **Why:** Only clean inputs are tested.
- **Fix:** Add variants and boundary scores.

### TEST-03 Preview-only verification

`MEDIUM` `review` `any`

- **Why:** Preview is text-only: barge-in, TTS reading, filler audio and ASR confidence cannot be
  verified there. Preview also binds to a stale VoiceCall (REPLAYED artifact).
- **Fix:** Make a live call (or recorded call) part of the gate; tag preview-only items as
  unverified.
- **Done when:** Live-call sign-off is recorded.

### TEST-04 Real failed calls are not converted into regression cases

`MEDIUM` `review` `any`

- **Why:** The same failure returns next release.
- **Fix:** Every real failed call becomes a golden / regression case.

### TEST-05 Synthetic data only

`LOW` `review` `any`

- **Why:** Synthetic data missed what real data caught.
- **Fix:** Replay real failing payloads as the bot.

### TEST-06 Test records invisible or polluting the org

`LOW` `review` `any`

- **Why:** Harness VoiceCalls need a queue owner and the current call time to show in list views;
  hundreds of test Cases need cleanup.
- **Fix:** Create visible test calls; clean up (ask first).

### TEST-07 ApexLog volume hits the org cap

`LOW` `review` `any`

- **Why:** Debug logs stop writing at the cap (1000 MB) and tests look like they did nothing.
- **Fix:** Clean logs, lower the debug level.

## OPS: Observability, metrics and trade-offs

### OPS-01 Post-go-live change rate is not tracked

`LOW` `review` `any`

- **Why:** Changes after sign-off at 30/60/90 days, classified by cause (ASR / entity matching,
  turn-taking / flow, prompt wording, permissions / integration, new requirement). The first four
  are quality escapes.
- **Fix:** Track from agent version history + Apex/Flow deploy history + tagged bugs.
- **Done when:** A change-rate report exists per customer.
- **Source:** field experience: change-rate tracking

### OPS-02 No trade-off note or measurable acceptance criterion at scoping

`LOW` `review` `any`

- **Why:** 'Yes, and here is what it costs' keeps fuzzy matching, confirm-back and thresholds from
  becoming surprises.
- **Fix:** Each requirement gets a trade-off note the customer has seen and an acceptance criterion:
  match accuracy on the golden set, p95 action latency.
- **Done when:** Both artifacts exist.
- **Source:** field experience: scoping trade-offs

### OPS-03 Fix shipped by editing in place

`LOW` `review` `any`

- **Why:** A published or activated version is immutable. In-place Apex/Flow edits lose rollback and
  hide history.
- **Fix:** Ship each fix as a new class/flow version bound in a new agent version; keep the previous
  Active version as the rollback.
- **Done when:** A rollback version is identified before every activation.

### OPS-04 Content moderation redaction

`INFO` `review` `any`

- **Why:** Platform moderation can redact words mid-call (for example 'sick' about 3 of 5 times).
- **Fix:** Test domain vocabulary on a live call; rephrase prompts where redaction hits.
