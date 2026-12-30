# Change-rate metric (30 / 60 / 90 days)

A voice agent that needs a fix every week is not ready, however clean the audit. Track how often
production changes are forced by a live failure, and whether it falls.

## Definition

**Change rate** = production fixes caused by a real failed call, per week, split by cause. A fix
counts when a new Apex/Flow `_Vn` or an agent version is shipped because a real call went wrong, not
because a feature was added.

## Log (one row per fix)

| Date | Version shipped | Cause class                                                            | Failed call / ticket | Check id that would have caught it | Time to fix |
| ---- | --------------- | ---------------------------------------------------------------------- | -------------------- | ---------------------------------- | ----------- |
|      |                 | entity-match / turn-logic / permissions / latency / data / tts / other |                      | e.g. ENT-01                        |             |

## Read at 30 / 60 / 90 days

| Horizon | Fixes per week | Share that a check id would have caught | Action                                                                         |
| ------- | -------------- | --------------------------------------- | ------------------------------------------------------------------------------ |
| 30 d    |                |                                         | Add a check or a golden row for every fix with no check id                     |
| 60 d    |                |                                         | Fixes per week should be falling; if flat, the audit is missing a class        |
| 90 d    |                |                                         | Target: near zero for entity/permission classes; remaining fixes are new scope |

## Rules

- Every row with an empty "check id" becomes a new check in the catalog (or a golden-utterance row)
  the same week.
- Re-run the audit on every shipped version; a regression of a closed check is an incident, not a
  backlog item.
- Report the trend, not the count: 3 fixes in week 1 and 0 in week 8 is the success signal.
