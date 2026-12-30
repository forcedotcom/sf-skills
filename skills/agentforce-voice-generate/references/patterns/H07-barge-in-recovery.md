---
id: H07
name: barge-in-recovery
category: configuration
severity: medium
applies_to: [migrate, optimize, design]
couples_with: [A04, I02]
detection:
  - structural: "voice agent whose system instructions say nothing about what to do after the caller interrupts"
    in: [system.instructions]
  - regex: '(?i)(continue|resume|pick up) (where you left off|your (previous|last) (answer|reply|response))'
    in: [system.instructions, instructions]
principle_refs: [P1]
pattern_refs: [T-repair]
---

# Barge-in recovery

> The core rule (stop, take the interruption as the turn, answer it directly) is established voice practice. The `@system_variables.last_reply` branch is now documented (*Agent Script Reference: System Variables*, voice agents only) and compiles clean in the current compiler, so the skill emits both: the branch in each subagent, and the prose rule in `system.instructions` as the fallback for orgs on older releases.

## Why it matters

Barge-in is always on in Agentforce Voice. The platform detects the interruption and stops TTS, and there's no sensitivity setting to tune. What the script controls is **what the agent does next**, and that's where agents most often go wrong. After being cut off, a naive agent either resumes the reply it was giving or re-asks for something the caller already confirmed. The caller interrupted *because* they had something to say, so either move tells them they weren't heard.

The docs say it directly: without this check, an agent can re-ask for details the caller already confirmed, or go off script, after a barge-in (*Agent Script Reference: System Variables*; PF-lastreply). The rule from P1 is: yield, treat the interruption as the current turn, and **answer it directly**. That last part is what turns yielding into something useful.

Interruptions also carry reference. "That one." "Yeah, the second." The caller is pointing at the part of the reply they heard. `last_reply.interrupted_heard_text` tells the agent how much of its last reply actually played, so it can resolve the reference against what the caller heard rather than what it meant to say. Two kinds of reference resolve differently. A pointing word ("that one", "this one", "the last one") points at the most recent item they heard, usually the one playing when they cut in. An ordinal ("the second") counts items in the order they heard them.

## Detection

- System instructions are silent on interruption. Most chat-origin scripts are, because chat has no barge-in.
- Instructions tell the agent to "continue where you left off" or "finish your previous answer". In voice, that is the wrong move after barge-in.
- Optimize mode: transcripts where the agent's turn after an interruption repeats its previous reply, or re-asks a value already set in a variable.

## Chat example (before)

```text
system:
    instructions: |
        You are the event assistant. Help attendees find and book sessions.
        If you are asked several things, answer each one in turn.
```

(Nothing about interruption, because chat can't be interrupted. In voice, the agent resumes its list after the caller says "that one", or asks "Which session would you like?" again.)

## Voice example (after) — recommended

Two parts. **First, the prose rule in `system.instructions`.** It works on every release and covers turns the branch doesn't reach:

```text
system:
    instructions: |
        You are the event assistant. Help attendees find and book sessions.
        If the caller cuts in while you are speaking, stop. Treat what they just said as the current turn and answer it directly.
        Don't resume or repeat the reply they interrupted, and don't ask again for anything they have already confirmed.
        If they point at something ("that one"), take it to mean the item you had just said when they cut in. If they use a number ("the second"), count the items in the order you said them.
```

Sounds like:

> **Agent:** There's a keynote at ten, and a hands-on lab at eleven…
> **Caller:** That one. Add it.
> **Agent:** Done. The eleven o'clock lab is on your agenda.

**Second, the interruption-aware branch** at the top of each subagent's `reasoning.instructions`. Two system variables carry the barge-in: `@system_variables.last_reply.interrupted` (true when the caller cut off the last reply) and `@system_variables.last_reply.interrupted_heard_text` (the part they actually heard):

```text
reasoning:
    instructions: ->
        if @system_variables.last_reply.interrupted == True:
            | The caller cut in. They only heard this much of your last reply: {!@system_variables.last_reply.interrupted_heard_text}
            | If that's empty, they heard none of it. Answer what they said, and only bring back a part they missed if you still need it.
            | Treat what they just said as the current turn and answer it directly. Don't resume your previous reply, and don't re-ask anything they've confirmed.
            | If the question at the end of your reply isn't in what they heard, they haven't answered it. Don't map their words onto it.
            | "That one" means the last item in what they heard, not the last item you planned to say. "The second" means the second item in what they heard. If they name a number past what they heard, ask which one they mean, and say only the items they missed. Ignore any bracketed tags in the heard text.
        | Help the caller find and book sessions.
```

What the two variables tell you, line by line (PF-lastreply; voice only, read-only, usable anywhere a custom variable is):

1. **Empty heard text.** `interrupted_heard_text` is text *or empty*. Empty means the caller cut in before any of the reply played, so they heard nothing. Don't assume they know what you were about to say.
2. **An unheard question wasn't answered.** End-focus puts the question last (P9), which makes it the part most likely to be cut. If it isn't in the heard text, the caller's words answer something else.
3. **References resolve against the heard text.** "That one" points at the last item the caller heard. "The second" counts from the start of what they heard. A number past the heard items ("the third" when two played) can't be resolved, so ask; don't pick the last heard item, and don't pick from the unheard part.
4. **Bracketed tags.** Whether the heard text includes audio-tag brackets, or a progress line or filler that was playing, isn't documented (PF-lastreply-open). Until a live call settles it, the branch tells the model to ignore brackets.

**A "yes" during a cut-off read-back confirms only what was heard.** This matters most for capture, booking and payment. If the caller cut in mid-read-back (A02, E02) and the unheard part held a detail their consent depends on (the amount, the date, the recipient), read back only that missing detail before committing. Don't read back the whole thing again, and don't treat it as confirmed. Put this in the confirmation subagent's branch, and pair it with G02 for irreversible commits:

```text
if @system_variables.last_reply.interrupted == True:
    | If they cut in while you were reading back the details, they've confirmed only what they heard: {!@system_variables.last_reply.interrupted_heard_text}
    | If the amount, the date or the recipient wasn't in what they heard, say just that detail and ask them to confirm it before you go ahead.
```

**Keep barge-in out of the repair counter, deterministically.** Where J01 raises `turn_unclear`, an interrupted turn shouldn't count as a miss. In `after_reasoning`, gate the increment: `if @variables.turn_unclear and @system_variables.last_reply.interrupted == False:` `[verify]` that `@system_variables` reads in `after_reasoning` conditions. Note that in `after_reasoning`, `last_reply` still describes the *previous* agent reply, not the one just produced, so it says whether the caller's turn was a barge-in, not whether this reply will be cut. That's also why J02's flag write stays unconditional.

**Placement.** The branch goes at the top of each subagent the voice agent reaches. Whether `system.instructions` can hold it once instead is an open question (PF-lastreply-open); until it's settled, keep the per-subagent form.

The field names are checked: a typo (`last_reply.heard_text`) is an `undefined-reference` error. If an offline build reports `last_reply` itself as undefined, the build is stale; rebuild it (SKILL.md Phase 7.0) rather than dropping the branch.

## Voice example — alternatives

**Prose rule only.** For an org on a release older than `last_reply` (publish rejects the variable), keep the prose rule in `system.instructions`, drop the branch, and note it in the change log as `[consider]` once the org upgrades.

**Agents that serve chat and voice.** `last_reply` is voice only. In a multi-channel agent, the branch simply never fires on chat turns. If other voice-only instructions need the same gate, `@system_variables.current_modality` is `"voice"` on telephony and `"text"` on messaging (H01).

## Anti-patterns

- **"Continue where you left off."** After barge-in, the caller has moved the conversation. Resuming talks over their intent.
- **Re-asking confirmed details.** If the date is already in `@variables.booking_date`, don't ask for it again because a reply got cut off. Pair with I02 so volunteered values are captured, not re-collected.
- **Apologizing for being interrupted.** "Sorry, go ahead" spends a turn on nothing. Answer what they said.
- **Treating barge-in as an error to repair.** It's normal turn-taking (P1). Don't route it through the J01 repair counter.
- **Asking for a sensitivity setting.** There isn't one. Don't put barge-in tuning in Layer E as if it were configurable.

## Where it lives

`system.instructions` (the prose rule, always) and a conditional at the top of each subagent's `reasoning.instructions` (the `last_reply` branch).

## Mis-applications (optimize mode)

- **Pattern: the barge-in rule is present but the agent still re-asks.** Usually the confirmed value isn't held in a variable, so the agent has nothing to remember it by. The fix is I02-style capture, not more instruction text.
- **Pattern: the `last_reply` branch fails offline validation.** A misspelled field is a real error; fix the name. `last_reply` itself reported as undefined means a stale offline build; rebuild at upstream HEAD. Only if publish rejects it is the org's release too old: fall back to the prose rule.
- **Pattern: the branch is in one subagent but not the others.** The caller can barge in anywhere. Put it at the top of every subagent the voice agent reaches.
- **Pattern: the turns are so long that every reply gets interrupted.** That's a P1 turn-length problem (1–2 sentences, about 20 s). Fix the length before tuning recovery.
