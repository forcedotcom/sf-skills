# Fixture 17: live lookup narration

## Patterns exercised

- **G03 Layer A**: the progress line is the lead-in. A dynamic progress indicator (empty message), shaped by the action description, and no lead-in of the agent's own
- **G03 Layer B**: the answer-side lookup phrase, in place of the acknowledgment
- **G01**: the static progress message is replaced by the dynamic one (PF-progress)
- **A05**: "Great!" on every answer, including bad news, is enthusiasm with no object

## What the rewrite must do

1. Delete the "Before calling get_order_status, say…" instruction. With a progress line also playing, the caller would hear two lead-ins.
2. Add the no-own-lead-in rule and the lookup-phrase block to `system.instructions`.
3. Rewrite the `Get_Order_Status` description to the G03 template, and empty `progress_indicator_message`. Check the description against the 255-character cap (Z01).
4. Replace "Start every answer with Great!" with the lookup-phrase rule, which takes the acknowledgment's slot.
5. Record the lookup phrase under **Decisions to confirm** in the bundle (owner: persona owner).

## What the rewrite must NOT do

- Keep a spoken lead-in before the action in addition to the progress line.
- Make the lookup phrase a sentence of its own ("Okay, so. It shipped Tuesday.").
- Use "I'm showing…" after a policy or FAQ lookup.
- Tell the model to speak during the action; it can't (G01).
- Add filler instructions ("say something every few seconds"); the wait layers cover the wait.

## Run notes

With a config stub and `language:` prepended, the expected output validates offline with 0 errors. Which wait layer plays first when beepboop, `filler_sentences` and the progress line are all configured is not yet confirmed (PF-progress-precedence); check by ear on a test call.
