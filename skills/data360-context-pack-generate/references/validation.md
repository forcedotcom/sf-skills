# Validation evidence and limits

The native-compilation evidence below was produced November 10, 2026 Pacific time (November 11 UTC) against native Connect API v68.0 in one explicitly authorized Salesforce org and its isolated demo dataspace. The lifecycle it exercised (create → validate → poll `draftDataNeeds`, no activation) is the one this skill runs through the **Data 360 MCP server** facade. Org identifiers, raw responses and credentials are not bundled with this skill. Re-verify native compilation through the MCP server for new templates, orgs or API versions.

## Scope of this evidence

This is bounded empirical evidence from one org and API version, not proof that arbitrary natural language or every tenant/version is supported. It establishes that packs authored in this skill's house style compile natively; it does not establish runtime retrieval, SQL correctness, or owner isolation (see "Proof boundaries" below). Treat each new org, template or API version as unverified until re-checked through the MCP server.

## Native compilation matrix

Six distinct test drafts were created and validated once each. A final independent read-back checked source, dataspace, draft state, complete need names, and successful needs' parameters and result caps. The same read-after-write discipline applies through the MCP facade's get op.

| Authored test | Result |
|---|---|
| Media subscription lookup | All needs Success |
| Search against a verified catalog index | All needs Success |
| Minimal selected-order status lookup | All needs Success |
| Messages + ConversationSummary | Both needs Success |
| Full order + deliveries | Deliveries Success; order Failed with WAII_ERROR |
| Messages + ConversationSummary + Insights | First two Success; Insights Failed with WAII_NO_SQL |

Four complete packs compiled successfully; two remained partial failures. The full order failure included an upstream HTTP 500 and unstructured-search fallback despite a verified structured source. A separately named smaller order pack compiled, but this does not establish the cause or prove the full requested pack. The full source and failed result were retained. No uncertain write was retried — the same stop-on-uncertainty rule applies to the MCP create/validate ops.

The natural-language `Insights` pattern failed to compile in this run; treat Insights needs as unverified and requiring separate target-version testing. Brace macros (`{preferences}`, `{facts}`, `{summary}`, `{messages}`, `{memory}`) are used by the core platform's default starter Context Pack, but they are not a construct of the markdown grammar (the parser stores an unrecognized body line as query request text) and this validation run did not compile a pack built from them; confirm they resolve to memory on the target org and API version.

## Proof boundaries

No test draft was activated or associated. No records, models, streams, search indexes or grants were created by this skill-validation run. Native access is session-bound credentials held by the Data 360 MCP server; this skill mints no grants and accepts no unrelated OAuth approval. Generated SQL was not available in the tested definition projection, so successful compilation does not prove SQL correctness, owner isolation, actual retrieval or Agentforce behavior. Those remain separate runtime tests.

Broader org preservation checks detected changes relative to an earlier baseline in five standard-model/mapping responses, four source-stream/DLO configurations and three default Agentic graphs. Their cause was not established by these tests; do not describe the entire org as unchanged. The original Snowflake connection settings and three existing search-index configurations matched their baseline. This observation does not change the pack-only write scope of this skill.

Refresh the target schema and native validation (through the MCP server) for new templates, orgs or API versions. Do not promise that a pack always compiles.
