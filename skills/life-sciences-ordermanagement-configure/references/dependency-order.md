<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Dependency order

The Acts are ordered so that no step runs before its prerequisite. The chain below summarises the Act dependencies. The step-level table is in [Appendix A — Step dependencies](appendix-a-step-dependencies.md).

**Order constraints** (details in each Act's steps)
- Act 1 sets every installer prerequisite before the single install in Act 2; the admin permission ladder comes first.
- Pricing: the Quote context mapping must be the sole default before the procedure is attached; the procedure embeds the tier schedule IDs, so it is authored in Act 7.
- Acts 8-9 server configuration must all exist before Act 10 (the mobile cache is a snapshot). Act 15 needs a submitted quote, so it runs after Act 14.
