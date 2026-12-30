<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Act 15 — Repeat order from Last Order + final acceptance

**Purpose.** Create a second Quote for the same store and confirm what the Last Order product view does now that a Submitted quote exists for that store, then close the run with a two-level completion report covering configuration and customer workflow, web and iPad. **Estimated duration:** 6–10 agent minutes (reconciliation + final report assembly; about 15 when 15.0 builds a replacement source quote, for its prechecks and signature checks) + 10–15 human minutes (second Quote walkthrough); add 10–15 human minutes if 15.0 has to build a replacement source quote and submit it (second C10 Submit) **Depends on:** Act 14 (signed Submit path). A `<STORE_n>` Quote in `<LAST_ORDER_STATUS>` (default `Submitted`) must exist for Last Order to have anything to show; the Act 14 unlock branch moves its quote out of `Submitted`, so 15.0 creates a dedicated source quote when none qualifies; Act 13 (same product/line mechanics)

**Run order:** 15.0, 15.1, 15.2, 15.3, **15.5, 15.4**, 15.6, 15.7 (15.4 compares the lines that reach the server only after the 15.5 Save and sync). Numbers are not changed.

### User Thread

| User Thread | Needed (features, settings, services) | Known Gaps |
| :---- | :---- | :---- |
| 🧑‍💼 Admin: "Does Last Order work?" 🤖 Agent: reports exactly what appears and whether picking it prefills *(P1)*. | `ProductsFromPreviousOrder` view, `<LAST_ORDER_STATUS>` gating | Prefill is partial by design: manual discount not copied (`KNOWN_LIMITATION`, K2, 15.4). |
| 🧑‍💼 Admin: "Ready for a real store team?" 🤖 Agent: two verdicts, configuration and workflow, for web and iPad; what is proven, proven with caveats, unverified, and what Support should see *(P1, P5)*. | Final run-manifest assembly; UNVERIFIED, Gap journal, Human-required | Open items (PDF stall, heading token, Last Order prefill) are reported, not hidden. |

### Build steps

Device guidance: the preamble, "iPad simulator and physical iPad" (Sync from the Profile & Territory tab bar, not the cart's "…" menu; passcode human-entered; verify the open quote's name before tapping).

| # | Step | API / metadata name | Mechanism | Postcondition (query/check) | Idempotency (detect → reuse, else create) | Playbook |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 15.0 | Ensure a Last Order source quote exists | `Quote` | Agent: first `SELECT Id, Name, Status FROM Quote WHERE Id = '<ID:quote14>'`; only if it is not at `<LAST_ORDER_STATUS>`, `SELECT Id, Name, Status FROM Quote WHERE QuoteAccountId = '<ID:STORE_n>' AND Status = '<LAST_ORDER_STATUS>' AND CreatedDate >= <run start time from the manifest, UTC> ORDER BY CreatedDate DESC LIMIT 1`, and tell the customer which quote is used (never one created before this run) (device-created quotes write `QuoteAccountId`; `AccountId` stays empty). Act 14's signed Submit normally leaves one: reuse it as the source (`<ID:quote14>`) and continue. If none (expected when Act 14 ran the unlock branch): a quote of this store back at `Draft` after the unlock Approve can be re-submitted through Act 14's signed path (below) and used as the source; otherwise create a source quote for `<STORE_n>` exactly as in Act 13 (steps 13.3, 13.5–13.9, 13.10, 13.12, 13.13, 13.13a; same Visit, Store Assortment, the Act 13 line set incl. the manual discount), then run Act 14's signed path on it: cart Save → Review → sign → lock icon + passcode (human-entered) → Submit Order, once, checking `Quote.Status` before any further action. Recommended default: re-submit a Draft-after-unlock quote if there is one, else build the source quote now (consent C10 is asked again for this second one-shot Submit; the human taps Submit Order). Alternative: stop here and run Act 15 later | Query returns one row with `Status = <LAST_ORDER_STATUS>`; record its ID as the source quote. Act 15 does not need its PDF: a re-submit creates no new `QuoteDocument`, and an `In Progress` one is left as it is (no Generate PDF tap needed; G2 kept: no re-publish, regenerate or delete without consent) | Detect → reuse a qualifying quote; never move an existing `Submitted` quote | FP-15.1 |
| 15.1 | Create a second Quote for the same store | `Quote` | 👤 HUMAN (iPad) — same mechanism as 13.3 (Quoted Order → New on the visit, or plain New), for `<STORE_n>`. If `Workflow_XIsLockedAndCannotBeCreated` appears, follow gate G4: record 15.1 `BLOCKED (G4)` and create the Quote on web | Human reports Quote record opens, `Status = "Draft"` | Detect: always create new; this Act needs a *second* quote, do not reuse the 15.0 source quote | — |
| 15.2 | Open Add Products and observe the Last Order card | `ProductsFromPreviousOrder` | 👤 HUMAN (iPad) — Actions → Add Line Items → Select Price Book → Select Products | Human reports exactly what cards render: Store Assortment, and whether a "Products from Last Order" card appears above it (expected, since the 15.0 source quote is `<LAST_ORDER_STATUS>`); it names the submit date and submitter. **The card itself is a hard expectation:** if it is absent while the 15.0 source quote is `Submitted` (re-check its status first), it is not a `KNOWN_LIMITATION`; follow FP-15.1 and report in the P5 format. Only the prefill content is a known limitation (15.4) | — | FP-15.1 |
| 15.3 | Confirm the Last Order card is selected, then Continue | n/a | 👤 HUMAN (iPad) — the Last Order card is pre-selected when it appears (listed first); do not tap it, because tapping deselects it. Confirm it shows as selected, then Continue | The cart opens pre-filled ("<n> products were added."): the source quote's products and quantities, Discount empty on every line (15.4). A product list or empty cart instead → FP-15.2 | — | FP-15.2 |
| 15.5 | Save and sync the second Quote | `QuoteLineItem` | 👤 HUMAN (iPad) — Save (does not need to go through Submit again; if Save is greyed out nothing changed since the last save), then Profile & Territory → Begin Sync → Sync. Agent re-reads the quote ID and lines on the server after the sync | Human reports Save completes; server shows the lines | — | — |
| 15.4 | Agent compares resulting lines against the Act 14 quote | `QuoteLineItem` query | After the human reports the 15.5 Save and sync done (lines reach the server only then): `SELECT Product2Id, Quantity, Discount, NetUnitPrice FROM QuoteLineItem WHERE QuoteId = '<ID:quote15>'` vs. the 15.0 source quote's lines (confirm field names with a describe) | Report match / partial match / no match; any is a valid finding, not a failure. **Pass rule (expected outcome, K2):** (a) every source product is on the repeat quote with the same `Quantity`; (b) manual discount is not copied (`Discount` empty or 0 on the repeat line); (c) tier pricing is re-applied on Save, so each repeat `NetUnitPrice` equals the Act 7 simulated tier price for that quantity; (d) repeat total − source total = every manual discount on the source, since none is copied: Σ over source lines of (tier price − source `NetUnitPrice`) × `Quantity`, plus any quote-level (header) adjustment amount, within ±0.01 per total (rounding tolerance; ±0.01 is a default the customer can change: record the value used in the manifest). All four hold → `PASSED_WITH_NOTES` `KNOWN_LIMITATION` (K2) and continue; reps re-enter manual discounts on repeat orders. The repeat total legitimately differs from the source total by the manual discounts; this is not a `FAILED`. Products or quantities missing, or (d) off by more than the tolerance → report partial/no match with the differing lines and follow FP-15.2 | Detect → do not force a retry if the result is "browse only, no prefill" | FP-15.2 |
| 15.6 | Assemble the two-level completion report | Run manifest | Agent synthesizes across Acts 1–15: configuration verified vs. customer workflow verified, each for web and iPad | Report produced covering both axes | — | — |
| 15.7 | Final run-manifest close-out | Run manifest; `org-changes.md` | Agent asks the C12 cleanup question **at run close** (by `ORG_KIND`: `customer` → ask whether to turn Login-As off, recommending off; `test` → leave it on, no question) and records the answer and, where it was turned off, how. Then records final state, open items, per-Act timing totals and appendix fragment references, and hands over `run-learnings.jsonl`, the Gap journal and `org-changes.md` (row count, rows still `kept`, rows whose thread change is not yet applied). Any later fix to this org is logged in the same `org-changes.md` | Manifest closed; C12 answer recorded; every Act has `activeMinutes` and `humanWaitMinutes`; every UNVERIFIED item tested in this run has a `verification` row | — | — |

#### Step details

**15.2–15.4 Last Order behavior**

- If the card is absent, first check the 15.0 source quote is still `Submitted` (→ Act 14 FP-14.3) before treating it as a Last Order defect (→ FP-15.1).
- Known outcome: card pre-selected; prefill partial (manual line discount not copied, tier pricing re-applied on Save). Report the literal outcome: full, partial, browse-only or empty (→ FP-15.2).

**15.6 Two-level completion report format**

Report both axes explicitly, not collapsed into one verdict:

```text
CONFIGURATION VERIFIED
  Web  : [configuration writes Acts 1-10 — status, any residual gaps]
  iPad : [Act 10 mobile cache — Active, ZIP acceptance per 10.7]

CUSTOMER WORKFLOW VERIFIED
  Web  : [Act 6-8 pricing/catalog simulations — pass/fail per scenario]
  iPad : [Act 12 Store Check E2E, Act 13-14 Quote E2E, Act 15 Last Order — pass/fail/unverified per step]

OPEN ITEMS (carried to appendices)
  [UNVERIFIED items, GAPS items, HUMAN-only items from Acts 10-15]
```

- Do not conflate the two claims: a configuration write succeeding does not mean a rep can complete a transaction with it.

### End State

| Area | End state | Where to see it | Verified by |
| :---- | :---- | :---- | :---- |
| Last Order source | One quote for `<STORE_n>` in `<LAST_ORDER_STATUS>`, untouched by the unlock test | `Quote` query | 15.0 |
| Second Quote | Draft (or further, if the admin chose to carry it through Submit) Quote exists for `<STORE_n>` | `Quote`/`QuoteLineItem` records | 15.1/15.4 |
| Last Order behavior | Documented actual behavior (card presence + prefill content) | Device screen (human-reported) + 15.4 query | 15.2–15.4 |
| Run closure | Two-level completion report produced; C12 answered; run manifest closed | Run manifest | 15.6–15.7 |

### Checkpoint 15

Report: status (`PASSED_WITH_NOTES` is the normal outcome: the prefill does not carry the manual discount (K2); `PASSED` only if prefill matches the source quote exactly and every other Act 10–15 item is clean; `AWAITING_CUSTOMER_VALIDATION` if the admin wants to review open items (PDF stall, Store Check heading token, Last Order prefill) before accepting the run), changed (second Quote + lines) / reused (n/a) / verified (per End State table), open items (full list from the two-level report), actual duration; update the run manifest with final close-out.

Act 15 is complete. This closes the steel thread.
