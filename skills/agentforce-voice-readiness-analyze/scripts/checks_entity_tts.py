"""ENT (entity matching) and TTS (spoken output) checks."""
from catalog_core import add

# ---------------------------------------------------------------- ENT: entity matching
add("ENT-01", "HIGH", "auto",
    "Plain = / LIKE / IN on a caller-spoken value",
    "Speech arrives as ASR text, never as the stored value. Stored 'HWY' vs spoken 'Highway', 'MAIN ST' vs "
    "'Maine Street', '1520' vs 'fifteen twenty', \"McDonald's\" vs 'Mac Donald's' all return 0 rows or the "
    "wrong row. No exception, no error log; the LLM then fills the gap with a plausible guess. Identification "
    "is the front door: one ASR miss blocks the whole call.",
    "Use the tiered pattern in references/entity-matching-pattern.md: (1) narrow by caller context, (2) match "
    "a normalized key written at save time, (3) score candidates in Apex memory, (4) SOSL only for large sets, "
    "(5) never an LLM in the hot path. Return the top N with scores, not one hit.",
    "A golden set of spoken variants resolves at the agreed accuracy; a mis-heard street number and an "
    "abbreviation swap land in the ask/confirm band, not 'not found'.",
    "Fuzzy matching adds CPU and complexity; keep it in memory over the narrowed set (cheap).",
    "field experience: exact account match failed")
add("ENT-02", "MEDIUM", "auto",
    "LIKE with a leading wildcard on caller input",
    "'%' + spoken + '%' is non-selective (full scan on large tables, can time out under concurrency) and gives "
    "false matches ('Main' matches 'Maine', 'Germaine', 'Mainland').",
    "Narrow first, then score in memory. If a search index is really needed use SOSL (one extra round trip) "
    "and check the org search throttle under concurrent calls.",
    "p95 action latency inside the budget with 10 concurrent calls.")
add("ENT-03", "MEDIUM", "auto",
    "No normalization of the spoken value before comparing",
    "Case, punctuation, abbreviations, number words and possessives differ between speech and storage. Both "
    "sides must be normalized the same way.",
    "One shared normalize(): lowercase, strip punctuation and possessives, expand abbreviations "
    "(st/street, rd/road, hwy/highway, cir/circle, n/north, &/and), number words to digits, collapse spaces. "
    "Apply to the stored side at write time and to the spoken side at call time.",
    "Same normalize() output for every variant in the golden set.")
add("ENT-04", "HIGH", "auto",
    "First hit wins: LIMIT 1 or [0] on a fuzzy or spoken match",
    "One record with no score hides ambiguity: two 'Main Street' stores or one near-miss becomes a confident "
    "wrong account (Case on the wrong account).",
    "Return the top N candidates with scores. Decide in the script by score band: act (>= hi), confirm/ask "
    "(mid), recover/re-ask (low).",
    "Two near-identical records never resolve silently; they trigger a confirm or a disambiguation question.")
add("ENT-05", "MEDIUM", "auto",
    "Lookup action returns no score, match count or candidate list",
    "Without a confidence signal the script cannot choose act / ask / confirm / recover, so every match is "
    "treated as certain and every miss as final.",
    "Add outputs matchScore, matchCount, topCandidates (name + id), matchMethod; branch on them in the "
    "script, not in the prompt.",
    "Score-band thresholds exist, are unit-tested at the boundaries and are documented.",
    "A loose threshold raises containment but risks the wrong account; a strict one raises transfers. State it.")
add("ENT-06", "MEDIUM", "auto",
    "Numbers, store ids or phones matched with no spoken-digit handling",
    "Callers say 'fifteen twenty', '15 20', 'one five two zero', 'oh' for zero, 'double seven'. ASR may give "
    "words, digits or a mix. A mis-heard digit never matches an exact number.",
    "Convert number words to digits, strip separators, then match on the digit string. Phones: E.164, compare "
    "last 10 digits. A 1-digit edit distance on an id is the 'confirm' band: read the candidate back digit by "
    "digit.",
    "'fifteen twenty', '15 20' and '1520' resolve to the same record; a 1-digit miss triggers a confirm.")
add("ENT-07", "MEDIUM", "auto",
    "Street / company abbreviations not expanded",
    "Stored data is full of ST, AVE, RD, HWY, N, PKWY; callers say the long forms (or the reverse).",
    "Share one abbreviation table between write-time key generation and call-time normalization.",
    "'Street'/'ST', 'Highway'/'HWY', 'Road'/'RD' score as exact matches.")
add("ENT-08", "MEDIUM", "auto",
    "No fuzzy or phonetic scoring for proper nouns",
    "Proper nouns are the highest-risk ASR input: homophones, accents, noisy sites. 'Main' heard as 'Maine'.",
    "In-memory scorer (token overlap + edit distance / Jaro-Winkler, optional Soundex/Metaphone) over the "
    "narrowed set only.",
    "'123 Maine St' scores into the confirm band against '123 Main Street'.")
add("ENT-09", "MEDIUM", "auto",
    "Lookup is not narrowed by caller context",
    "Searching all records instead of the caller's own (linked accounts, phone, parent) makes fuzzy matching "
    "slower and far more likely to hit the wrong record.",
    "Start from what the platform already knows: the contact on the call, related accounts, caller phone. "
    "Match inside that set; widen only on a miss.",
    "Candidate-set size is logged and is small for known callers.")
add("ENT-10", "MEDIUM", "review",
    "No normalized key stored on the record",
    "Normalizing only at call time repeats work on every call and cannot be indexed.",
    "Add a normalized-key field filled by trigger/flow on save (and backfilled); match on the key at call "
    "time (tier 2).",
    "Backfill complete; key regenerated on every name/address change.",
    "Cost is paid at write time, not on the call.")
add("ENT-11", "HIGH", "review",
    "LLM is asked to match a spoken name or number to records",
    "LLM matching is the slowest tier and non-deterministic; it turns an ASR error into a confident, "
    "plausible, wrong answer.",
    "Match in code. Use the LLM only to extract the entity from the utterance, never to decide which record "
    "it is.",
    "No instruction asks the model to 'pick the closest', 'match' or 'guess' a record.")
add("ENT-12", "MEDIUM", "auto",
    "Model-filled entity slot goes straight into an action with no read-back",
    "The model transcribes the spoken name/address/number into the action input; whatever ASR heard is "
    "trusted verbatim.",
    "Route entity inputs through a normalize+score action and confirm back where the score is not decisive. "
    "Keep a bounded retry (ask and answer in separate turns).",
    "Every entity-bearing action is followed by a confirm or recover branch in the script.")
add("ENT-13", "MEDIUM", "review",
    "Several entities named in one utterance are not handled",
    "'Store 7808 on Main, also the one on Elm' is mishandled when the caller names several accounts in the "
    "very first utterance.",
    "Extract all entities, resolve each, ask which one the call is about (or loop). Keep the raw utterance "
    "so nothing is lost.",
    "Golden set includes multi-entity first utterances.", "", "field experience: multi-entity first utterance")

# ---------------------------------------------------------------- TTS: spoken output
add("TTS-01", "MEDIUM", "auto",
    "Number / id / phone interpolated into prompt text with no script-built digit spacing",
    "A model-written case number gets digits grouped wrongly or an inserted extra 'zero', or is read as one "
    "big number. Seen live: stray 'zero' in a transfer message.",
    "Build the spoken string in the script ('2 1 7 4, 0 2 8 3' via var[0] + ' ' + var[1] ...) and let the "
    "model only call the action or read the prepared sentence. Group digits and pause between groups.",
    "Every number the caller must write down is read digit by digit in preview and on a live call.",
    "", "field experience: script-built case number")
add("TTS-02", "MEDIUM", "auto",
    "Action text for speech may contain markup, URLs, codes or newlines",
    "Whatever the action returns is read aloud or paraphrased. HTML, markdown, URLs, enum codes "
    "(WORK_ORDER_CREATED) and newline lists are unspeakable.",
    "Return short plain sentences or structured fields; keep codes in non-spoken outputs "
    "(filter_from_agent) and let the script build the sentence.",
    "No literal code/URL/markup in any string a caller can hear.")
add("TTS-03", "MEDIUM", "auto",
    "Static spoken message has markup, a URL, an emoji or is too long",
    "Welcome / error / escalation / progress / filler / speak-up text goes straight to TTS. Markdown and "
    "URLs are read out or dropped; long blocks cannot be interrupted usefully.",
    "One or two short plain sentences, no URLs (offer SMS/email instead), digits spaced where read.",
    "Every static message is under ~25 words and passes a say-it-out-loud read-through.")
add("TTS-04", "MEDIUM", "auto",
    "No voice-style rules in the system instructions",
    "Without short-sentence, one-question-per-turn and no-list rules the model writes screen-style answers: "
    "long, bulleted, multi-question turns.",
    "Add voice rules: 1-2 short sentences, one question per turn, no lists or visual references, "
    "contractions, no filler praise.",
    "Median agent turn is under ~25 words in preview transcripts.")
add("TTS-05", "MEDIUM", "auto",
    "No rule against speaking internal codes, ids or enums",
    "Without an explicit ban the model reads record ids, trouble codes, status enums and field names.",
    "Add 'never read ids, codes, field names or system statuses aloud; say what they mean'.",
    "No transcript line contains an id or enum.")
add("TTS-06", "LOW", "review",
    "Abbreviations / acronyms in text the caller hears",
    "TTS may spell or mispronounce ETA, SLA, PO, ID, CIR, HWY. All-caps reading is unverified.",
    "Expand to words in anything spoken; test pronunciation on a live call (preview is text-only).",
    "Pronunciation verified on a live call.")
add("TTS-07", "MEDIUM", "auto",
    "No read-back-digit-by-digit rule for numbers the caller gives or receives",
    "Phones, case numbers, ZIPs and store ids are the high-risk ASR inputs. Without read-back a wrong digit "
    "silently becomes a wrong record or callback.",
    "Read numbers back digit by digit and ask 'is that right?' for any id used to look something up or to "
    "promise a callback.",
    "Golden set includes digit mis-hearings; each is caught by read-back.")
add("TTS-08", "LOW", "auto",
    "Dates, times or currency formatted for screens",
    "ISO timestamps, 'USD 1,200.00' and 'MM/DD' are not speakable.",
    "Format as 'Thursday at 3 PM', 'twelve hundred dollars' in the script or Apex message.",
    "No ISO date reaches spoken text.")
add("TTS-09", "LOW", "review",
    "Formula or field used as spoken text is unreliable",
    "Example: a spoken-address formula used SUBSTITUTE on substrings and corrupted whole words.",
    "Build spoken addresses in code with word-boundary replacement; test with real addresses.",
    "Spoken-address output matches the golden expectations.", "", "field experience: spoken-address formula")
