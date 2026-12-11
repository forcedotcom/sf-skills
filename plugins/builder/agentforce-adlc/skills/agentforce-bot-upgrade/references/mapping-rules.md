# Mapping Rules

## Objective

Convert extracted Einstein Bot behavior into a high-quality Agent Spec that `/agentforce-generate` can execute.

## Canonical Mappings

- **Dialog clusters** -> **Subagents/Topics**
- **Intent catalog** -> **Router instructions + transition actions**
- **Entity/slot collection** -> **Variables + eligibility/guard conditions**
- **Action inventory** -> **Action inventory in spec** (`NEEDS_STUB` when implementation unknown)
- **Fallback dialogs** -> **Boundary handling and recovery behavior**
- **Transfer/system handoff** -> **Built-in `@utils.escalate`** (escalation policy; never a new/standalone action)
- **End chat** -> **Built-in `@utils.end_session`** (conversation close; never a new/standalone action)
- **Menu redirections (including nested menus)** -> **Subagents that each handle one or more complete selection paths** (Flattened menu structure, recommended) or **menu-by-menu guided choice** (User selection per menu). The user picks one per bot; see [Menu Hierarchy Strategy Decision](handoff-output-format.md#menu-hierarchy-strategy-decision-required-when-menus-exist).
- **Dialog messages, link cards and options** -> **The subagent's reply, in the bot's order and with the bot's text** (see Dialog Reply Order Mapping Rule)

## Escalation Mapping Rule

Escalation/transfer behavior (Einstein Bot `SystemMessage` `Transfer`, or any "hand off to a live agent/human" handoff) MUST be mapped implicitly to the built-in `@utils.escalate` utility. Do NOT:

- create a new action for it in the action inventory (no `Transfer_To_Agent`-style action, no `NEEDS_STUB`/`NEEDS_CREATION` entry for the transfer),
- model it as a flow/apex/standard-invocable action, or
- represent it as generic "hand off to a human" prose without the explicit `@utils.escalate` control.

Instead:

- Express the escalation as an explicit `@utils.escalate` invocation in the relevant subagent's instructions (typically a terminal step of an escalation subagent).
- Exclude the transfer from the action inventory entirely (it is not an authored action).

## End Chat Mapping Rule

End-chat behavior (Einstein Bot `SystemMessage` `EndChat`, or any step that closes the conversation) MUST be mapped implicitly to the built-in `@utils.end_session` utility. Do NOT:

- create a new action for it in the action inventory (no `End_Chat`/`End_Session`-style action, no `NEEDS_STUB`/`NEEDS_CREATION` entry for the end chat),
- model it as a flow/apex/standard-invocable action, or
- represent it as generic "end the conversation" prose without the explicit `@utils.end_session` control.

Instead:

- Express the end chat as an explicit `@utils.end_session` invocation in the relevant subagent's instructions, at the point in the flow where the bot ended the chat (typically the terminal step of that path).
- Exclude the end chat from the action inventory entirely (it is not an authored action).

## Custom Knowledge Feedback Mapping Rule

Apply this rule only when the extraction found `custom_knowledge_feedback` (see [Extraction Blueprint](extraction-blueprint.md) section 4). The standard `logFeedback` capture (`standard_knowledge_feedback`) is not converted; the run summary lists it under Not converted.

Convert the bot's feedback steps as they are in the bot: its questions, conditions, logging calls with their inputs, and messages. The steps below make those feedback steps run after every knowledge answer:

1. Keep every custom feedback logging action (Apex or flow) in the action inventory, with status `EXISTS` (or `NEEDS_STUB` when its implementation is not available). These actions write business data, so they are not bot-only: never mark them `CANDIDATE_FOR_REMOVAL`.
2. Turn off knowledge pre-fetch: add `additional_parameter__skip_pre_orch_knowledge_retrieval: True` to `## Agent Configuration`. With pre-fetch on, the agent can answer from pre-fetched knowledge without calling the knowledge action, and the feedback steps never run.
3. Add a mutable boolean variable `last_turn_was_knowledge_answer` (default `False`). The knowledge action sets it to `True` after each search.
4. Gate the router: when `last_turn_was_knowledge_answer` is `True`, the router's first deterministic step transitions to the subagent that answers knowledge questions, so the customer's reply to the feedback question is handled there. If the reply is a new question, search again.
5. Run the logging actions deterministically (`run @actions.<name>`) in that subagent's `after_reasoning` block, not in `instructions: ->`: the answer exists only after the search. `after_reasoning` runs on every turn in the subagent, so guard each logging call with a variable so that it runs once per answer or rating.
6. When the feedback is handled, set `last_turn_was_knowledge_answer` back to `False` in `after_reasoning`. Do not reset it in `before_reasoning`: it runs on every turn.

## Action Input Source Mapping Rule

Apply this rule to every action input whose `input_source` is `context`, `literal` or `action_output` (see [Extraction Blueprint](extraction-blueprint.md) section 4). The bot sets these inputs itself; the customer never gives them. The agent sets them in the script too: bind each one to a variable (`with <input> = @variables.<name>`) or a fixed value (`with <input> = "<text>"`), never `with <input> = ...`, so the model does not fill or drop it.

1. **`context`** — the input comes from a context variable, directly or through `Set` steps:
   - Declare the context variable as a linked variable with the same source (for example `source: @MessagingSession.CaseId`), and bind the input to it: `with <input> = @variables.<linked variable>`.
   - Linked variables are read-only. When an action output also writes the bot variable that the input reads, declare a mutable variable instead: set it from the linked variable before the first call that reads it, only while the mutable variable is empty (so a later action output is not overwritten), bind the input to it, and set the action output into it.
   - A record id from a `MessagingSession` or `MessagingEndUser` field (for example `CaseId`) usually points to a record that the channel's routing flow created when the chat started. Pass the id to every action that the bot passes it to, so the action updates that record instead of creating a new one.
2. **`literal`** — bind the input to the same fixed value, for example `with case_origin = "Chat"`. When the bot calls the same action with different values, bind each call to its own value.
3. **`action_output`** — set the earlier action's output into a variable, and bind the input to that variable.

Keep every condition that the bot checks on these variables before the call, as a deterministic condition (`available when` or `if`).

## Dialog Reply Order Mapping Rule

Apply this rule to every dialog that shows the customer messages, links or options, with either menu hierarchy strategy. The agent says what the bot says, in the bot's order:

1. Keep the dialog's user-facing steps in their order in the bot: each `Message` with its text, each link card (`RichMessage`, see step 9 under Exhaustive bot-step handling) and each set of options. For example: "Thank you." → the FAQ page message → the FAQ link with its label → the question that introduces the options → the options.
2. Use the bot's message texts as they are. Do not reword, merge or drop them, including short messages such as "Thank you.".
3. Show the options in the bot's order, as an option list, so they show as buttons where the channel supports them (see the Start-of-Run Disclaimer limit on option count).
4. When a message or link uses an action output (for example a URL that a flow builds), call the action before the reply, and show the value in its place in the reply.
5. Steps that the bot shows only under a condition keep that condition.

## Dialog Functionality Extraction Rules

Capture the functional behavior of each bot dialog before action optimization.

### Processing steps

1. Process each bot dialog independently.
2. Parse the dialog's bot steps strictly in configured order.
3. For each bot step, generate one or more meaningful functional sentences that describe what the bot does at that step.
4. Build an ordered list per dialog (`step_functionality`) that preserves original step sequence.

### What each step description must capture

For each step, include applicable details:

- step intent/purpose (message, collect, invoke, transition, system behavior)
- conditions/guards (for example variable comparisons and branching criteria)
- action invocations (action name and type, when invoked)
- variable updates (set/unset/collect, including affected variable names)
- transition behavior (target dialog and transition type when present)

### Exhaustive bot-step handling

When generating `step_functionality`, handle all supported Einstein Bot step families using the rules below.

1. **Message**
   - Describe user-facing message intent and any branch context.
2. **VariableOperation**
   - **Set**: capture source -> target variable assignment.
   - **Unset**: capture variable clear/reset behavior.
   - **Collect**: capture which variable is collected, requiredness, and option source (static/dynamic).
   - **SetConversationLanguage** and **CollectAttachment** are not supported: do not convert them, and record each skipped step (dialog + step) in open questions so it appears in the run report.
3. **Invocation**
   - Capture invocation target, invocation type (`apex`, `flow`, `standardInvocableAction`, `externalService`, `quickAction`, `api`), input mappings with each input's `input_source` (see Action Input Source Mapping Rule), output mappings, and resulting variable writes.
4. **Navigation**
   - Capture transition type (`Redirect` / `Call`), target dialog, and trigger condition.
5. **Wait**
   - Capture as intent-routing pause point where control waits for user input and may route to intent-enabled dialogs.
6. **Group**
   - Process nested steps recursively in order, preserving parent conditions and emitting child step sentences in sequence.
7. **SystemMessage**
   - **Transfer**: capture escalation behavior and resolved target type/value (resolved per [Extraction Blueprint](extraction-blueprint.md) step 4: from `systemMessageMappings` variable `SObjectType` + assignments when present, otherwise from the bot's `defaultOutboundFlow`), and map it implicitly to the built-in `@utils.escalate` (see Escalation Mapping Rule) — do not emit it as a new action.
   - **EndChat**: capture terminal behavior and conversation close, and map it implicitly to the built-in `@utils.end_session` (see End Chat Mapping Rule) — do not emit it as a new action.
8. **RecordLookup**
   - Capture queried object/entity, filter criteria, and output variable/list assignment.
9. **RichMessage**
   - Agent Script has no link card or other rich message, so the card itself is not converted.
   - **Link card** (its `messageDefinitionMappings` give a link label and a URL): convert it to the label and the URL as text, `<label>: <URL>`, at the same position in the dialog's reply. Capture the label and the URL source (a fixed value, or the variable that an action output writes).
   - **Any other card** (for example `_Attachments`): do not convert it.
   - Record each RichMessage step (dialog + step) in open questions so it appears in the run report: for a link card, that the card layout is shown as a text link; for any other card, that it is not converted.
10. **GoalStep**
    - Not supported and not needed in the agent: do not convert it, and record each skipped step (dialog + step) in open questions so it appears in the run report.

### Step rendering rules

1. Preserve original step order exactly.
2. Emit one or more concise functional sentences per step.
3. Include conditional prefix when step is gated (for example `If <condition> ...`).
4. Preserve variable names and action names verbatim in step descriptions.
5. Do not skip nested steps inside `Group`.

### Output requirement

For every dialog, produce:

1. `dialog_functionality_summary` (short high-level summary)
2. `step_functionality` (ordered list of functional sentences derived step-by-step)

This output is the baseline for downstream subagent grouping and mapping decisions.

## Risk and Safety Rules

- Explicitly capture:
  - identity verification points
  - sensitive action boundaries
  - escalation to human support
  - refusal boundaries for unsupported asks

## Persistence Requirement

At the end of mapping, update `extraction-summary.json` with bot dialog functionality details for every dialog, including `dialog_functionality_summary` and ordered `step_functionality`.

When updating `extraction-summary.json` during mapping:

1. Preserve the canonical schema defined in [Extraction Blueprint](extraction-blueprint.md) (do not add/remove/rename top-level keys).
2. Update existing sections in place (`dialog_graph`, `intent_catalog`, `variables`, `action_inventory`, `dialog_clusters`, `unmapped_items`) instead of reshaping them.
3. Keep enum/status normalization stable (`redirect/call/intent_redirect`; `EXISTS/NEEDS_STUB/NEEDS_CREATION/CANDIDATE_FOR_REMOVAL`).
