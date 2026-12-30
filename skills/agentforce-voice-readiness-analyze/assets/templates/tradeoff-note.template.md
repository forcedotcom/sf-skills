# Trade-off note: <short name of the change>

One page. Written before the change ships, kept next to the code. Every voice optimization trades
something; this records what, so the next person does not undo it blind.

| Field               | Entry                                                                 |
| ------------------- | --------------------------------------------------------------------- |
| Check id(s)         | e.g. ENT-01, ENT-04                                                   |
| Date / author       |                                                                       |
| Agent + version     | draft `vNN`, rollback = `vMM`                                         |
| Artifact(s) shipped | new `_Vn` class / flow version / agent draft (never an in-place edit) |

## 1. Problem (one real failed call)

Call/ticket id, what the caller said, what the agent did, what should have happened. Paste the raw
ASR string.

## 2. Change

What now happens, in two or three sentences. Name the tier used (see
`references/entity-matching-pattern.md`).

## 3. What we gave up

- Recall vs precision (threshold values and why).
- Latency added or saved (measured ms, not guessed).
- Complexity / maintenance (key backfill, trigger, new class version).
- New failure mode introduced and how it is caught.

## 4. Acceptance criterion (testable, binary)

Example: "All 24 golden variants for the 3 stores resolve top-1; the near-duplicate pair lands in
`confirm`; zero extra SOQL per call; replaying call `<id>` ends with the right account."

## 5. Proof

- [ ] runAs(bot) test name + result
- [ ] golden set run id + pass count
- [ ] live call / preview log reference
- [ ] permission grant verified by query for the new class
- [ ] TraceFlag active

## 6. Rollback

Exact steps and the version to re-activate. Note anything that is NOT reversible (data written, keys
backfilled).

## 7. Follow-up metric

How we will know in 30 / 60 / 90 days it still holds (see
`assets/templates/change-rate-metric.template.md`).
