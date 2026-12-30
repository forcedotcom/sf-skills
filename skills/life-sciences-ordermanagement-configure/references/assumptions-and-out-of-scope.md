<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Assumptions and out of scope

**Assumptions**
- The target is a new production or sandbox org; the admin running the agent has System Administrator and can log in with `sf org login web`.
- The org edition supports Life Sciences Cloud for Customer Engagement: the Life Sciences Cloud for Customer Engagement org permission (`IndustriesLSOCE`) is available. No supported API exposes this permission, so Act 0 records it as a known constraint (0.4) rather than checking it, and Act 1 reports the Document Management gap it causes.
- The customer has the `lsc4ce` package version ID (04t…) and an iPad (or simulator) with the matching app build. Default device: the simulator when the operator provides one, otherwise a physical iPad. Device handling is in "iPad simulator and physical iPad" under [Tools and browser automation](how-the-agent-runs-this-thread.md).
- Every demo-data value (currencies, stores, products, price books, assortment, tiers, discount policy, disclaimer) comes from the customer in Act 0. The thread never applies a default silently.
- Order of preference for every setup step: an API or `/headless/metadata` call first, always confirmed by a read-back; then browser automation (Playwright) from the exact click path given; a human only when `PLAYWRIGHT_AVAILABLE = no`. **Exception: web verification checks** (8.30–8.33a, the rep and manager render checks of 8.9b and 8.16a, the 9.9d page check, the 9.23–9.25 rep render checks, 10.7a) always go to a person (👤 HUMAN, with the exact clicks and a **Report back** list), whatever `PLAYWRIGHT_AVAILABLE` says; the agent then verifies the results by REST or SOQL. Browser automation is for Setup configuration pages only (on Lightning lookups and grids a person is several times faster than browser automation). The only steps that always need a person are listed under Human-required steps.

**Out of scope**
- HCP / provider visit content (call reporting, samples, detailing). In-Person and Remote Visit record types are only kept on their existing experience by the routing rules.
- Presentation Content on the Visit: the tab renders, but no content is configured.
- Split delivery / Order Delivery runtime (a later release), ERP integration, and order fulfilment after Submitted.
- Approval-process design beyond the single gated unlock/approval route in Act 14.
- Translations beyond the org default language.
- Data migration and bulk loads beyond the demo data collected in Act 0.
