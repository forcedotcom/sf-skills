# Seeded bad copy (lint-dialog negative test)

Five defects on purpose. D01: a bundled question, a four-item spoken list, the same acknowledgment opening two adjacent turns, and a booking claimed before the booking tool runs. D02: a cold-open offer (J02) that stacks a second question. `lint-dialog.py` must report exactly these five. See `notes.md`.

Acknowledgment set: Got it · Okay · Right · Sure

## Assumptions ledger

| ID | Placeholder or assumption | Used in | Owner | Status |
|---|---|---|---|---|

### D01 · Reschedule, seeded defects

```dialog
⟨mid-call⟩
CALLER: I need to move my delivery
AGENT: Sure. What's the order number, and which day suits you?  ‹10w ~4s›
CALLER: four four seven two nine one three six, Saturday
AGENT: Got it. I can do Thursday, Friday, Saturday or Monday.  ‹10w ~4s›
CALLER: Saturday
AGENT: Got it, I've booked it for Saturday the eighth.  ‹8w ~3s›
⟨tool book_delivery_slot ~2s · beepboop 0.5s · "Booking that now." → ok⟩
```

### D02 · Cold open, seeded stacked question

```dialog
⟨mid-call⟩
CALLER: agent
AGENT: Sure. I can often sort it out right here. What's it about, and what's your name?  ‹16w ~6s›
```
