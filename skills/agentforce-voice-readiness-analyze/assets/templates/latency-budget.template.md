# Latency budget (per turn)

A caller hears silence as failure. The budget is what the caller experiences, not what the server
logs. Measure from the call log, per turn, and fill the table before go-live.

| Segment                                                       | Target                | Hard ceiling       | Notes                                                                    |
| ------------------------------------------------------------- | --------------------- | ------------------ | ------------------------------------------------------------------------ |
| Caller stops speaking -> agent starts speaking (no tool call) | <= 1.5 s              | 2.5 s              | model + TTS start                                                        |
| Turn with one lookup action                                   | <= 2.5 s              | 4 s                | one indexed query, no DML chain                                          |
| Turn with a write action (Case create, update)                | <= 4 s                | 6 s                | filler sentence must play first                                          |
| Anything longer                                               | filler or hold phrase | never > 8 s silent | an outbound filler must be configured for any action that can exceed 3 s |

## Budget the cost of each action

Fill one row per bound action.

| Action | Typical ms | Worst ms | SOQL | DML | Callouts | Filler? | Can it be a linked variable instead? |
| ------ | ---------- | -------- | ---- | --- | -------- | ------- | ------------------------------------ |

Known costs seen on Salesforce voice agents: Case create with assignment/trigger chain 1.4-9.6 s;
placeholder Case creation 9-12 s; SOSL throttles under concurrency; each extra VoiceCall read ~0.25
s (read it once as a linked variable instead).

## Cuts, cheapest first

1. Read call-scoped data from linked variables, not an action (FLOW-14).
2. One round trip per turn: merge lookups into one action that returns a bundle.
3. Narrow before you match (tier 0), score in memory, no SOSL.
4. Defer non-critical writes (callback notes, survey) to after the caller has their answer.
5. Move DML chains off the hot path: create once at the end, not per turn.
6. Add `outbound_filler_sentences` and per-action progress messages so the wait is voiced, not
   silent.

Record what you cut and what it cost in the trade-off note.
