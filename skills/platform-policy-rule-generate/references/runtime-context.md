# Runtime Context

Keep three version concepts separate:

- `MIN_API_VERSION`: static skill capability floor (`66.0` in the skill metadata).
- `ORG_API_VERSION`: target org's discovered maximum API version; use it when a call requires an explicit version-qualified path.
- `EVIDENCE_API_VERSION`: historical version attached to retrieved examples; provenance only.

In normal author mode, the headless-360 dispatcher injects the target org's API version into versionless `/services/data/...` calls. Use this for the read-only Connect REST lookups and the Access Policy Connect REST delete that are the fallback when no Data 360 MCP session is connected (reference resolution and the policy delete default to Data 360 MCP); pass query filters through `queryParams`. Do not call `/services/data` by itself to discover a version, because that route is not MCP-reachable. `/headless/metadata` also receives automatic API-version injection. Only resolve `ORG_API_VERSION` through another documented, reachable path when a future operation genuinely requires an explicit version-qualified URL; verify that version against `MIN_API_VERSION` and carry it unchanged through that operation. Never copy an evidence version such as `69.0` into authored output. Explicit evidence-recreation eval fixtures retain `{API_VERSION}` for harness substitution while recording API 69.0 as provenance in their instructions. Never modify `sfdx-project.json` to set an operation-specific version.
