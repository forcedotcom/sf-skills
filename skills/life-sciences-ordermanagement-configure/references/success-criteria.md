<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Success criteria

- [ ] **"Passes" means** a step status `PASSED`, or `PASSED_WITH_NOTES` whose only deviations are `KNOWN_LIMITATION` outcomes; an admin-side substitution (Rep-session rule) is recorded as `PASSED` with the substitution listed. `BLOCKED` and `FAILED` are not passes.
- [ ] Every Act ends with a checkpoint report, and the run manifest shows every step `done`, `reused` or `gated`, with nothing left `pending`; each `gated` step is listed with its gate.
- [ ] Configuration verified, web: every postcondition in Acts 1–9 passes (as defined above).
- [ ] Configuration verified, iPad: Act 10 ZIP acceptance passes (non-empty pricing files, every DbSchema present), and the rep's first sync completes.
- [ ] Customer workflow verified, web: a Draft Quote with lines is priced (8.30–8.32 smoke test), and the Store Check Visit renders with its path.
- [ ] Customer workflow verified, iPad: SC1–SC14 and Q1–Q17 are accepted per the checklist, and Act 15 Last Order is accepted or gated. If gate G4 fired, iPad Quote creation is reported as `BLOCKED (G4)` and this item is not met; the steps run on the web-created Quote are reported separately.
- [ ] Every deviation that matches a Known limitations entry (K1–K29) is recorded as `PASSED_WITH_NOTES` with the tag `KNOWN_LIMITATION`, listed in the checkpoint report, and did not stop the run.
- [ ] Quote from visit: the Store Check Visit's Quoted Order tab lists the visit's quotes; New pre-fills Visit and Account for Quote; the saved quote has `Quote.VisitId` set (13.2–13.4). The rep does not see the Approval tab; the approver does.
- [ ] Pricing: the active `<PRICING_PROCEDURE>` version includes the header adjustment and the `ResetToListForOverride` step; a Total Price Override with Proportionate distribution lands exactly on the target in simulation, and the device `NetUnitPrice` values match the Act 7 simulation. The only accepted price-waterfall gap is K25.
- [ ] Each gate G1–G12 that fired is reported with its signature, with state preserved and no blind retries.
- [ ] Every runtime input was pre-filled, answered or explicitly accepted by the customer (the manifest records which), and was asked no later than its "Asked at" step; nothing was applied from the illustrative example.
- [ ] Every irreversible or hard-to-reverse action and every access grant (C1–C14: including the Act 1 org preferences, Account Plans, Enable Sales Territory, 8.9c, 8.15, 8.16a, 8.25, 9.21, 9.22a and G12) had customer consent: pre-consented at 0.11 with a passing precondition check recorded in the manifest, or a live ⏸ STOP confirmation. Every delete had a live ⏸ STOP.
- [ ] The customer received the build inventory of what was created, and the Gap journal.
- [ ] `run-learnings.jsonl` has a row for every step that was not a clean first-attempt pass, and one `act_summary` row per Act.
- [ ] Every branch taken is traceable to a runtime input, a recorded query or describe result, or a STOP outcome in the manifest.
