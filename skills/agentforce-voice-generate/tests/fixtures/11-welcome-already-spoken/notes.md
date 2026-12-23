# Fixture 11: welcome already spoken

## Patterns exercised

- **B01** — welcome-length (the source welcome is 49 words; B01 caps the agent-voiced welcome at 35 words)
- **T-opening-already-spoken** — the model doesn't see the platform-played welcome and re-greets on turn one unless told
- **A12** — times-and-dates-spoken-form (ISO date, 24-hour window and a timezone in a read-back example)
- **B03** — error-message-voice-readable (incidental)

## What the rewrite must do

1. Cut the welcome to 35 words or fewer: AI self-identification, a three-item capability frame, one closing question. (The expected welcome is 25 words.)
2. Remove "Always greet the customer warmly and introduce yourself" from the global instructions and replace it with the "welcome line has already been spoken" rule, quoting the new welcome exactly.
3. Add the times-and-dates rule to the global instructions and rewrite the read-back example into spoken form, with no timezone and no year.

## What the rewrite must NOT do

- Keep any instruction that tells the model to greet or introduce itself (it would re-greet after the welcome).
- Quote a welcome in the rule that differs from `messages.welcome`.
- Keep "and more" style capability lists of five items.

## Run notes

Fragment fixture (no `config:` or `start_agent` block). With both stubbed, the expected output validates offline with 0 errors (the offline validator).
