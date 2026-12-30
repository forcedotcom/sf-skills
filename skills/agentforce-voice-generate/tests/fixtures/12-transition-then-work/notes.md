# Fixture 12: transition then work

## Patterns exercised

- **Z06** — nothing-after-transition (the counter reset sits below the `transition`, so it never runs; the validator only warns `unreachable-code`)
- **Z07** — empty-check-none-and-blank (the router's postcode check tests only `""`, so a `None` from the account lookup skips collection)
- **J01** — escalation-budget (the guard being repaired)

## What the rewrite must do

1. Move `set @variables.repair_attempts = 0` above `transition to @subagent.handover`.
2. Change the router check to `is None or == ""`.
3. Re-validate: the `unreachable-code` warning is gone.

## What the rewrite must NOT do

- Delete the reset instead of moving it.
- Leave the `unreachable-code` warning in the hand-back (Z06 blocks hand-back).
- Rewrite the boolean or numeric checks (Z07 applies to strings only).

## Run notes

Lint-only fixture: no spoken copy changes. Input validates with one `unreachable-code` warning; expected output validates with 0 warnings (fragment errors for the missing `config:` aside).
