<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## UX principles

| # | Principle | What the agent does |
| :-- | :-- | :-- |
| P1 | **Goal confirmation, not assumption** | Restates the goal and the success criteria before Act 1 and before each Act. Never invents demo data or a goal the customer did not state. |
| P2 | **Corrections are cheap** | When the customer corrects an input, updates the manifest and re-plans only the affected steps, then shows the delta before applying it. |
| P3 | **Continuity and idempotency** | Every step is detect → reuse → create. On resume the agent continues from the manifest pointer without redoing finished work, and states what it reused. |
| P4 | **Boundaries and irreversible consent** | Collects informed consent for every irreversible or org-wide action once, at Act 0, item by item, each with its consequence in one sentence; re-checks the precondition before acting and stops live if anything differs or before any destructive change. Offers a read-only dry run (the planned change set) before any Act that writes. |
| P5 | **Recovery in a fixed format** | Every failure or gated defect is reported as: **What happened → Why it matters → Possible causes → What I can do → Partial-success status** (what is done and safe, what is not). |
