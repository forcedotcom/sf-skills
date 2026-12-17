# Summary of Changes for Issue #486

## Files Modified

1. **skills/tableau-next-asset-create/SKILL.md**
   - Added new "MCP Server — Two Distinct Servers" section (lines 154-166)
   - Clarified the distinction between the public read-only server (`analytics/tableau-next`) and the pilot authoring server (`tableau-next-pilot-*` or `tableau-next-self-service`)
   - Updated G1 section to explicitly warn that the public server is insufficient

2. **skills/tableau-next-asset-create/references/shared-gates.md**
   - Updated G1 "RULE" section to include "Which server" subsection explaining the two-server distinction
   - Added note that authoring server availability is pilot-gated with instructions to contact Salesforce/Tableau Next account team
   - Updated "ON FAILURE" message to include the read-only server warning

## Questions Addressed

1. **Which MCP server provides the authoring tools, and is it publicly available?**
   - The pilot authoring server (`tableau-next-pilot-*` or `tableau-next-self-service`) provides 123 authoring tools. The public `analytics/tableau-next` server only exposes 8 read-only tools and is NOT sufficient.

2. **If so, what is its URL, and how is it enabled and authenticated?**
   - Public server URL documented: https://developer.salesforce.com/docs/platform/hosted-mcp-servers/guide/tableau-next.html
   - Authoring server is pilot-gated — users must contact their Salesforce/Tableau Next account team or the Tableau Next pilot program for access, provisioning, and authentication.

3. **If it is still a pilot, could SKILL.md document that and the prerequisites?**
   - Yes, both files now explicitly document the pilot status and prerequisites.

4. **Does the skill expect a specific server name prefix?**
   - Yes, clearly documented: match the `tableau-next` stem, not an exact name (e.g., `tableau-next-pilot-production`, `tableau-next-self-service`).