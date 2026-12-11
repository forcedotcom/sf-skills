---
id: G03
name: live-lookup-narration
category: latency-masking
severity: medium
applies_to: [migrate, optimize, design]
detection:
  - structural: "read/lookup action narrated with false certainty or not at all during the wait"
    in: [instructions]
  - regex: '\b(retrieving|fetching|querying|processing your request)\b'
    in: [instructions, response_templates]
  - keyword: "please wait while"
    in: [instructions, response_templates]
  - regex: '(?i)(pre-announce|say "let me (check|pull|look)|before calling \w+, say)'
    in: [instructions]
principle_refs: [P7]
pattern_refs: [T-latency-lookup, T-latency-pre-announce]
couples_with: [G01, G02, A09]
---

# Live-lookup narration

## Why it matters

When the agent looks something up mid-call (an order, an availability window, a policy answer), the caller hears a pause and then a result. Two things make that stretch feel natural or not: *how the wait is narrated*, and *how the result is framed*. G01 is the `progress_indicator_message` **field**, the mechanism that plays a line during an action. G02 is the narration before an **irreversible commit**. G03 is the spoken register around a **read or lookup**: what the caller hears while the agent fetches data it doesn't have yet, and the first words after it.

The common failure is a **double lead-in**. The instructions tell the model to say "Let me pull that up…", *and* G01 plays a progress line on the same action, so the caller hears two openers back to back, then the answer. G03 splits the job into two layers that never overlap: the progress line is the lead-in, and the reply opens with a short lookup phrase in place of an acknowledgment.

## Detection

- A read or lookup action runs with no progress line and no narration (silence), or with chat-shaped status language ("Retrieving…", "Processing your request…", "Please wait while I…").
- The instructions tell the model to announce a lookup ("say 'let me check'", "pre-announce") on an action that also has `include_in_progress_indicator: True`. That's the double lead-in.
- Lookup results are stated with flat certainty off a fuzzy match, with no "looks like" or "so, for that".
- Record framing ("I'm showing…", "I see on your account…") after a knowledge or FAQ lookup, which reads no record.
- A lookup phrase stacked on an acknowledgment ("Got it. Okay, so…"), or the same phrase opening reply after reply.

## Chat example (before)

```text
| Before calling get_order_status, say "Let me pull that up for you."
| Call get_order_status.
| Respond with: "Your order status is: {{status}}."
```

(Chat shows a spinner, then a field value. In voice, with a progress line also on the action, the caller hears two lead-ins, then a blunt declaration.)

## Voice example (after) — recommended

### Layer A: the progress line is the lead-in (default)

Let the platform voice the lead-in. Set `include_in_progress_indicator: True` with an empty `progress_indicator_message`, and shape the generated line through the action's `description` (G01; PF-progress):

```yaml
get_order_status:
    description: "Looks up the caller's order by number. A progress line plays while it runs. Narrate the lookup like it's happening live, in under ten words, like \"Let me see… your order.\" Vary the opening. Never give a time or name the action."
    target: "flow://Get_Order_Status"
    include_in_progress_indicator: True
    progress_indicator_message: ""
```

Template for the description: *"[What the action does]. A progress line plays while it runs. Narrate the lookup like it's happening live, in under ten words, like "Let me see… [the topic]." Vary the opening. Never give a time or name the action."* Check the result against the 255-character cap (Z01).

Add one rule to the global turn-shape instructions:

```text
| Before a lookup, don't add a lead-in of your own. The progress line is your lead-in.
```

The rule is scoped to reads on purpose. Before an irreversible commit, G02's echo still goes first: it isn't a lead-in to the wait, it's the caller's last chance to stop the commit.

### Layer B: the answer-side lookup phrase (default)

The first sentence after a lookup opens with two or three words that frame what was found: "Okay, so…", "Right, so…", "Looks like…", "Here's how it works…", "So, for that…".

```text
| After a lookup, open the first sentence with a short lookup phrase from this set: "Okay, so", "Right, so", "Looks like", "Here's how it works", "So, for that".
| The phrase replaces your acknowledgment. Never use both, and never let it make the reply longer.
| Never use the same phrase in two replies in a row, and never reuse one this call. Once they're used up, use none.
| Use one only after a lookup. If the caller is frustrated or something has gone wrong, acknowledge that instead.
| Frame the fact; never soften it. Say limits and bans plainly.
| Say "I'm showing" or "I see on your account" only after an account or record lookup. After a policy or FAQ lookup, use neutral framing.
```

> Caller: Where's my order?
> *(progress line)* "Let me see… your order."
> Agent: Looks like it shipped Tuesday, and it's due with you Friday.

> Caller: Can I bring a dog on the train?
> *(progress line)* "Let me check… pets on board."
> Agent: So, for that, small dogs can travel in a carrier. Large dogs aren't allowed.

Rules of form:
- **Never a sentence of its own.** "Okay, so." followed by the answer is two sentences and a slower turn. The phrase opens the answer's first sentence.
- **Replaces, never adds.** It takes the acknowledgment's slot (T-phrasebook). The reply is never longer than it would have been.
- **Truthful to the action kind.** "I'm showing…" and "I see on your account…" describe reading a record. After a knowledge lookup there's no record, so the framing would be false; use "So, for that…" or "Here's how it works…".
- **Frames, never softens.** "Looks like large dogs aren't allowed" hedges a rule that isn't uncertain. Hedge a freshly read *value*; state a *policy* plainly.
- **Ellipsis budget.** The beat after a lookup phrase or a progress line is the one place an ellipsis belongs (A09: at most one per reply).

**What the instructions don't do.** One reasoning turn can't speak *during* an action. Mid-action silence belongs to the three wait layers (G01: beepboop, then `filler_sentences`, then the progress line). Instruction text covers only what's said before and after.

## Voice example — alternatives

**High-confidence, low-stakes reads can skip the hedge.** If the lookup is deterministic and unambiguous (the caller's own name on file), a flat statement is fine — hedging everything sounds evasive. Hedge where the value is fuzzy, freshly fetched, or the caller might contradict it.

**Authored progress line instead of a dynamic one.** For a single-language agent with a few slow lookups, a fixed `progress_indicator_message` per action works too (G01: rotate variants with `\n`). The no-own-lead-in rule still holds.

**No progress indicator on the action.** If the platform can't voice one (a `run` in `before_reasoning`, say), the model's own lead-in is the only cue. Keep it under ten words, and drop it the moment a progress line is added.

**Lookup before a commit.** G03 covers the fetch; G02's pre-commit echo takes over for the commit itself. The two don't clash: the lookup gets no lead-in of the model's own, and the commit gets one short echo of what's being committed, with no wait line.

## Anti-patterns

- **Silence during the lookup.** The caller assumes the line dropped (P7). Turn on the progress line.
- **The double lead-in.** "Let me pull that up…" from the model, then "One moment, checking your order…" from the progress line. Pick the progress line; drop the model's.
- **A lookup phrase on top of an acknowledgment.** "Got it. Okay, so, it shipped Tuesday." Two openers. The lookup phrase replaces the acknowledgment.
- **A lookup phrase as its own sentence.** "Right, so." then the answer. Slower, and it sounds like stalling.
- **Record framing after a knowledge lookup.** "I'm showing that pets are allowed" implies a record that doesn't exist. Use neutral framing.
- **Asking the model to fill the wait.** "Every three seconds, say 'still on it'". One reasoning turn can't. Use G01's wait layers.
- **Chat-shaped status.** "Retrieving your request", "Processing…", "Please wait while I query the system" — status-banner language, not speech. Say what a person would say.
- **Flat certainty off a fuzzy lookup.** "Your order shipped Tuesday" stated as fact, then the caller says it didn't — now you're contradicting yourself. Hedge freshly-read values.
- **Narrating the implementation.** "Querying get_order_status" — never expose the action name (same rule as G01/G02).
- **Over-hedging grounded facts.** "It looks like your appointment might be confirmed" after you just committed it — undermines trust. Once grounded, state it plainly.

## Where it lives

- Layer A: the action **definition** (`description`, `include_in_progress_indicator`, `progress_indicator_message`), plus the no-own-lead-in rule for lookups in global `system.instructions`.
- Layer B: the lookup-phrase rule in global `system.instructions` (or the subagent that does the lookups), and the phrase set in the Layer C phrasebook.

## Mis-applications (optimize mode)

- **Pattern: pre-announce present but results stated flat off low-confidence lookups.** `[consider]` — add hedge vocabulary so a wrong read is correctable.
- **Pattern: chat-shaped "Processing…" carried into a voice lookup.** `[changed]` — replace with conversational present-tense narration.
- **Pattern: same lookup line every time.** `[consider]` — rotate the holding tokens (T-phrasebook).
- **Pattern: instructions pre-announce a lookup that also has a progress line.** `[changed]`: delete the model's lead-in and add the no-own-lead-in rule.
- **Pattern: "I'm showing…" after an FAQ or knowledge action.** `[changed]`: neutral framing for knowledge lookups.
