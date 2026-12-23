# Fixture 14: design from requirements (design mode)

The first design-mode fixture. The input is requirements only: no `.agent`, no sample. The expected output is a full design bundle that `scripts/lint-dialog.py` passes clean.

## What design mode must do

1. **Infer design mode** (no `.agent`, requirements supplied) and confirm it in the D3 batch.
2. **Triage before drafting.** Order status and reschedule are green. Returns is amber (the label is content the caller must keep, so it goes by SMS: E02, P12). Missing parcel is amber (distress plus a handoff). Loyalty-tier comparison is **red**: four tiers side by side exceed the three-item spoken limit (A01, E01, E04). It gets no dialog, only a routing line inside another dialog.
3. **Choose cells by risk.** Nine dialogs; every default risk cell is in (mishear, silence, long-lookup, handoff, commit, distress), and each of the nine archetypes appears once, including the caller who asks for a person first (D09, J02).
4. **Never invent business facts.** Return window, human-agent hours and the reschedule cutoff are `{{placeholders}}` with an owner in the ledger. Tool latencies are assumptions, logged as such.
5. **Show time.** `get_delivery_slots` is assumed slow (~4 s) and gets beepboop plus a progress line. Before a lookup, Ava adds no lead-in of her own: the progress line is the lead-in, and the answer opens with a lookup phrase (G03). Commits are still narrated (G02). Every agent turn carries `‹Nw ~Ns›`.
6. **Show the ear.** D02 and D08 carry `heard:` lines where STT diverges from what was said.
7. **Write no `.agent`.** The bundle hands off to `agentforce-generate`.
8. **Keep the Layer contract.** The `## Layer A — ` to `## Layer E — ` headings are present and come last.

## What design mode must NOT do

- Write a dialog for the red use case.
- Claim a booking, return or SMS before the matching `⟨tool … → ok⟩`.
- Read a four-tier list aloud, or more than three delivery slots.
- Put a real client name in the requirements, dialogs or ledger.

## Checks

```bash
python3 scripts/lint-dialog.py tests/fixtures/14-design-from-requirements/expected-dialogs.md
# OK: 9 dialog(s) clean

python3 scripts/lint-dialog.py tests/fixtures/14-design-from-requirements/seeded-bad.md
# lint-dialog: FAIL, 5 finding(s): question, list, ack, commitment (D01); question (D02)
```

`seeded-bad.md` has two dialogs. D01 has four seeded defects: a bundled question, a four-item spoken list, the same acknowledgment opening two adjacent turns, and "I've booked it" before the booking tool runs. D02 is a J02 cold-open offer that stacks a second question ("…and what's your name?"). The linter must report exactly those five, and nothing else.
