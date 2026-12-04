# Session reuse rules (Phase 0)

Each Phase 1 / Phase 2 read below carries a **skip-if-already-known** clause. Before
calling any `sf` command, check whether an earlier turn in this session already produced
the same fact **from a successful `sf` invocation tied to the current `--target-org`**
(a prior run of this skill, or an earlier `sf` call in the same conversation). Session
context here is per `--target-org <alias>`, so a different alias is a different session.
**An explicit user statement is NOT cache-eligible** — the picklist values, pref
booleans, matrix rows, and fallback priority all drive client-side validation and
duplicate prevention on Phase-4 mutations, so a mistaken or stale user assertion can
bypass those safeguards and create invalid or duplicate rows. When the only source is
a user statement (or you cannot identify a specific prior `sf` response), re-read.

- **`sf --version`** — if the CLI version was already reported this session, skip step 1.
- **Incident `describe` (active `Impact` / `Urgency` / `Priority` picklists)** — if the
  Incident describe was already read for the current `--target-org` this session and the
  three picklists are in context, skip step 2 and reuse them.
- **`IncPriorityMatrixEnabled` / `IncPriorityOverrideEnabled` pref values** — if either
  was already read this session AND has not been PATCHed since, skip its Phase-2 read.
- **`ServiceOpPriorityConfig` rows** — if the current-org Incident rows were already
  read this session AND no `POST` / `PATCH` / `delete` on `ServiceOpPriorityConfig` has
  been dispatched since, skip step 5 and reuse the row list.
- **`StandardValueSet:IncidentPriority` default** — if the fallback priority was already
  read this session AND no `StandardValueSet:IncidentPriority` deploy has run since,
  skip step 6.

**When in doubt, re-check.** Skip only when the fact is unambiguously in context, the
`--target-org` alias is unchanged, and no Phase-4 write since (a pref PATCH, a
`ServiceOpPriorityConfig` POST/PATCH/delete, or a `StandardValueSet:IncidentPriority`
deploy) could have invalidated it. A wrong skip on a live org is worse than a re-read.
