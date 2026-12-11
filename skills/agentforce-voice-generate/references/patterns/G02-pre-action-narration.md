---
id: G02
name: pre-action-narration
category: latency-masking
severity: medium
applies_to: [migrate, optimize, design]
detection:
  - structural: "irreversible commit action called without pre-action narration"
    in: [instructions]
  - keyword: "confirm_booking"
    in: [instructions]
  - keyword: "Book_Appointment"
    in: [instructions]
  - keyword: "create_case"
    in: [instructions]
principle_refs: [P7, P9]
pattern_refs: [T-latency-pre-announce, T-latency-complex]
couples_with: [G03]
---

# Pre-action narration (irreversible commits)

## Why it matters

For high-stakes irreversible actions (booking commit, payment commit, case creation), the caller benefits from a narration **before** the call starts, in addition to the `progress_indicator_message` (G01) during the call. Narration gives the caller a final moment to interrupt if something is wrong, and frames the action so the caller understands why the upcoming silence exists.

For multi-second commits, cover the wait itself with the three wait layers (G01: beepboop, then `outbound.filler_sentences`, then the progress line), and put a "may take a moment longer" line among the `filler_sentences`. Instruction text can't do this part: one reasoning turn can't speak while an action runs, so an instruction to "voice a filler every few seconds" never fires. Instructions cover only what's said before the action and after it returns.

**Which writes G02 covers.** G02 is for writes whose outcome the caller has to hear: a booking, a payment, a case they'll get a reference for. Fire-and-forget writes the caller never hears about (call result, disposition, a case note) are different. Running them as an LLM tool keeps the caller waiting for nothing, so the Layer E latency triage suggests moving them to `run` in `after_reasoning`, after the reply (in the field that cut a final turn from 3.86 s to 1.53 s). The reply on that turn describes what will happen and never claims it's done (A11).

## Detection

Source calls irreversible actions (`confirm_booking`, `create_case`, `payment_commit`) without an immediately preceding narration line in the reasoning instructions.

## Chat example (before)

```text
| Invoke confirm_booking immediately only if patient_age >= 18.
| If the booking action returns a valid appointmentId with a success status,
| invoke mark_booking_confirmed.
```

(In chat, the user sees a spinner. In voice, silence.)

## Voice example (after) — recommended

**Echo before the call; let the progress line and the wait layers cover the call itself:**

```text
| Before you call confirm_booking, say in one short sentence what you're booking: "Right, booking Tuesday at five-thirty with Dr Shah."
| Don't add "one moment" or any other wait line. The progress line covers the wait.
| Invoke confirm_booking only if patient_age >= 18.
| On success, call mark_booking_confirmed.
| On failure, voice the booking-failure copy and offer transfer.
```

```yaml
modality voice:
    outbound:
        filler_sentences:
            - waiting: ["Still on it.", "This is taking a moment. Thanks for bearing with me."]
    additional_configs:
        beepboop_config:
            max_wait_time_ms: 500
```

The echo is the model's last words before the action. Everything the caller hears *during* it comes from the platform (G01, H06; PF-beepboop).

**An echo, not a lead-in.** G03 tells the model not to add a lead-in of its own before a lookup, because the progress line already is one. G02's narration does a different job: it says *what* is about to be committed, so the caller can still stop it. Keep it to the content and leave the wait to the progress line. "Right, booking Tuesday at five-thirty. One moment…" followed by a progress line saying "Booking that now…" is G03's double lead-in. Whether model text before an action is voiced before the action runs is `[verify]` (PF-preaction-speech).

**For payment / T&Cs commit:**

```text
| Before you call take_payment, say the amount and the card: "Okay, taking two hundred and fifty pounds from the card ending four two one seven."
| Then call take_payment. No wait line; the progress line covers it.
```

## Voice example — alternatives

**Combine narration with summary read-back:** the narration can re-state the booked thing, doubling as final implicit echo:

> "Right, booking Dr Priya Shah at Riverside, Tuesday at five-thirty, two hundred and fifty pounds."

Useful when there's a pause between summary confirmation and commit (e.g., T&Cs in between). Re-grounds the caller on what's about to happen.

**Skip narration for fast (<1s) commits.** Some actions are genuinely fast — narrating them is overkill. The `progress_indicator_message` alone is enough. If there's no progress line at all, one short spoken lead-in ("One moment…") is the only wait cue, as in G03.

**Reads and lookups use G03, not this pattern.** G02 is for *irreversible commits* — the pre-action echo that gives the caller a last chance to interrupt. G03's no-own-lead-in rule covers lookups only, so it doesn't forbid this echo. A plain *read / lookup* (fetching an order, checking availability) needs present-tense narration and a hedged read-back instead — that's G03 (live-lookup narration). When a lookup immediately precedes a commit, G03 covers the fetch and G02 covers the commit.

## Anti-patterns

- **Narrating the implementation.** "Calling Book_Appointment" — never expose internals.
- **Narrating after the call starts.** Defeats the purpose; narration must precede the action so the caller hears it before the silence.
- **Narrating every action including fast ones.** "Just checking the postcode now — one moment… [200ms] — just checking the hospitals — one moment… [300ms]" — overkill. Narrate only multi-second / irreversible actions.
- **Narration that's longer than the action.** "I'm now going to take all your details, send them to our booking system, validate them with the consultant's calendar, and create your appointment record — one moment please." The narration is 10 seconds; the action is 2 seconds.
- **No wait cover during long actions.** Caller hears the narration, then 8 seconds of silence, and assumes the call dropped. Configure beepboop and `filler_sentences` (G01).
- **Instructions that try to fill the wait.** "Every 3 seconds, say 'still on it'" can't run: the model doesn't get a turn while the action is running. Move those lines into `filler_sentences`.

## Where it lives

`reasoning.instructions` of the topic that calls the irreversible action — typically Phase 5 of booking topics.

## Mis-applications (optimize mode)

- **Pattern: narration exists for booking commit but not for case creation.** Both should have it.
- **Pattern: G02 narration wrapped around a fire-and-forget log write.** "Let me save that for you…" plus a wait, for a write the caller doesn't need to hear about. `[consider]` moving it after speech (Layer E latency triage).
- **Pattern: narration is identical for fast and slow commits.** Vary based on expected duration.
- **Pattern: narration uses chat-shaped tone ("Processing your request now").** Use phrasebook conversational tokens.
- **Pattern: voice script has narration but nothing covers a long operation.** Add beepboop at 500 ms and `filler_sentences` with a "may take a moment longer" line (G01, H06).
- **Pattern: instructions ask the model to voice fillers during the action.** `[changed]`: delete them and move the lines into `filler_sentences`.
