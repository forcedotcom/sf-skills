# MCP plan

Search the project and any user-provided path for a matching MCP spec or plan. Read matches and show their paths. Honor prior decisions. If undecided, ask whether to save a plan recording the user's intent and execution checklist. Offer reuse or an update for a match. Continue if declined.

Record goal, scope, org/site, server, intended bindings, and open decisions. For scope, record the user's stated intent, or "full site coverage" when none was given; do not narrow it yourself. Use goal-based checkboxes for implementation and verification. Omit preflight, phase labels, and internal commands. List one discovery goal per pass, in order (site operations, local Apex/Flow, org Apex/Flow with reconciliation and deduplication, Prompt Builder) before approved bindings.

Add an unchecked accuracy review to new or updated plans, then follow this order:

1. Draft the plan. In Plan mode, draft it in the host's plan.
2. If the user wants a saved plan, confirm its exact path, then write it. If the host blocks edits, as in Plan mode, save the same plan first in execution, before implementation.
3. Paste the full plan into your own reply text, not only its path or a summary. A file write or read doesn't count: tool calls and their output may be collapsed or hidden from the user. In Plan mode, the host's plan display counts.
4. In that same reply, below the plan, ask the user to confirm its accuracy, even for plan-only requests. Never ask before the full plan is in your reply text and, when edits are allowed, saved.

Reuse explicit approval of the same content and scope, including approval in Plan mode. Wait for accuracy confirmation before authoring metadata. Keep phase confirmations.

## Keep the plan current

After each step, update the same saved plan with its outcome, supporting evidence, and open issues. Use file paths, component names, or verified org records as evidence. Check off verified work. Leave future items unchecked and record reasons for blocked or skipped items beside their open checkboxes. Record user decisions when made.

- After site UI discovery, save the full operation inventory. Trace each capability to its view, component, and observed server call. Include inputs, outputs, filters, and read/write behavior.
- After each later discovery pass, save its findings: eligible local Apex/Flow actions, kept org actions with their describe results, dropped org action groups with reasons, and Prompt Builder templates with eligibility.
- After reconciliation, save the proposed tool list. Map each tool to its inventory row or candidate and its backing (existing, local, org, or new Apex/Flow). List capabilities that remain without a proposed tool, with reasons.
- Before authoring or binding tools or prompts, save the user-approved list. Record each item's backing and identifier when known. Link UI-backed tools to their inventory entries. For selected templates, record whether the user approved a tool, a prompt, or both. Keep declined and pending candidates separate.

On resume, read the saved plan and reconcile it with the progress check and current project and org state. Reuse verified results that still apply and approvals for the same content and scope. Update entries affected by changes and continue with the next actionable item.
