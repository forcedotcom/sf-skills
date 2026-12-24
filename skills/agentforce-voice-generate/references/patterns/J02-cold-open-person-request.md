---
id: J02
name: cold-open-person-request
category: flow-control
severity: high
applies_to: [migrate, optimize, design]
couples_with: [J01, B01, F01]
applies_after: [H01]
detection:
  - structural: "a caller who opens by asking only for a person (no task content) is transferred at once, deflected more than once, or offered a capability list"
    in: [instructions, config]
  - regex: '(?i)\b(agent|representative|operator|real person|human|customer service)\b'
    in: [instructions]
  - keyword: "@utils.escalate"
    in: [config]
principle_refs: [P4, P13]
pattern_refs: [T-opening, T-repair-tier-3]
---

# Cold-open person request ("one honest offer")

## Why it matters

Many callers open with "agent" before they've said what the call is about. Often it's a habit carried over from old IVRs, not a considered choice. Transferring at once spends a queue slot on a call the agent might have closed in thirty seconds. Arguing spends the caller's trust. The middle path is **one honest offer**: one turn, one question, once per call, and a straight transfer if the caller still wants a person.

The one harmful failure is deflecting twice. A caller who has said "agent" again and hears another offer has been stonewalled. So the "already offered" flag is written deterministically, not left to the model to remember (J01 uses the same split: the model judges, the script counts).

**This is policy, not just design.** The pattern ships on by default, but some programs require an immediate path to a person (regulated lines, accessibility commitments, contract terms). The rewrite bundle records the opt-out under "Decisions to confirm", so the offer never ships unexamined.

## Detection

- The caller's first request is **only** for a person, with no task content: "agent", "representative", "customer service", "operator", "a human, please", "I don't want to talk to a robot". These are examples, not a closed list.
- Migrate or optimize, any of:
  - The router transfers a bare person request immediately, with no offer.
  - The agent deflects more than once (no flag, or a flag the model sets with a tool it can forget to call).
  - The offer lists capabilities ("I can help with orders, returns, deliveries…") or asks a second question ("…and can I take your name?").
  - The offer claims a wait the agent can't see ("there's a long queue").
  - The offer fires on safety, distress or a complaint.

A request with a topic in it ("someone about my refund") is not a cold open, but it still gets the one offer, in a different shape. If the agent can handle the topic, acknowledge it and let the caller choose: a person, or the fix right now. If it can't, transfer now. Don't route the caller to the job without asking: they asked for a person, and routing them silently is a deflection they never agreed to.

## Chat example (before)

```text
| If the user asks for a human agent, transfer them using the escalation action.
```

(Fine in chat, where the user has usually typed the problem already. On the phone, "agent" is often the first word, so the call reaches a person with no task, no context, and a queue wait.)

## Voice example (after) — recommended

**The offer.** Once per call, ever. One turn, exactly one question.

> Caller: Agent.
> Agent: Sure. I can often sort it out right here. What's it about?

- Add "…and save you the wait" only when a known queue-wait variable says the wait is non-trivial. Never claim a wait you can't see.
- No capability list, and no second question (not even a name).

**The choice offer** (a person plus a topic the agent can handle). Same once-per-call budget. Acknowledge the topic and give two options. The person goes first, because that's what they asked for:

> Caller: Can I talk to someone about my refund?
> Agent: Okay. I can connect you with a colleague, or I can look into your refund right now.

- Name the caller's topic in their own words. That shows they were heard, and it's the shortcut.
- It's one either/or question, not a menu. Don't add a third option.
- A person plus a topic the agent can't handle: no offer. Transfer now.

**After the offer:**
- A repeat ask, a decline, an out-of-scope topic, or an unclear answer: transfer now. A renewed person request or a "no" wins, even when it also names an in-scope topic ("No, someone about my refund"). A bare "yes" or "sure" to the choice offer is unclear, so it counts as asking for a person.
- They pick the fix ("look into it", "go ahead") or answer the open question without asking for a person again: route it normally.
- When you transfer, the model's reply is a short acknowledgment only ("Okay."). The platform speaks the handover line from `escalation_message` on `connection telephony:` right after, so a model line like "I'll put you through now" announces the transfer twice (PF-escalation-message, Z08).
- A caller who objects to the AI gets the one question. A second "no" transfers, with no argument.

**Skip the offer and transfer now** when any of these hold:
- Safety or an emergency. F01's safety line goes first.
- The caller is upset or distressed, or it's a complaint or a bereavement (P13).
- The topic needs a person anyway.
- The J01 repair ladder has already fired.
- The client's policy opt-out is set.

**After hours** (only when an availability variable is known): "Our team's closed right now, but I might be able to help. What's it about?" Never dangle a transfer that can't happen.

**Agent Script.** The gate lives in the handoff subagent, so the Hyperclassifier router stays transition-only (PF-hyperclassifier). The flag is written in `after_reasoning`, never by a model-called action:

```yaml
variables:
    person_offer_made: mutable boolean = False
        description: "True once the caller has heard the one offer to help before a transfer."
    person_offer_opt_out: mutable boolean = False
        description: "Client policy: transfer person requests at once, with no offer. Set by the program, not the caller."

start_agent router:
    description: "Route the caller."
    model_config:
        model: "model://sfdc_ai__DefaultEinsteinHyperClassifier"
    reasoning:
        actions:
            to_person: @utils.transition to @subagent.person_request
                description: "Caller asks for a person or a human, in any words, with or without a topic."

subagent person_request:
    description: "The caller asks for a person. Makes the one offer, or transfers."
    reasoning:
        instructions: ->
            if @variables.person_offer_opt_out == True:
                | The caller asked for a person. Transfer now. Your reply is only a short acknowledgment, like "Sure." The handover line plays next and says you're putting them through.
            if @variables.person_offer_opt_out == False and @variables.person_offer_made == False:
                | The caller asked for a person. If they're upset, in danger or complaining, transfer now.
                | If they gave no topic, make one offer, in one short turn with one question: "Sure. I can often sort it out right here. What's it about?"
                | If they gave a topic you can help with, name it in their words and offer the choice, person first: "Okay. I can connect you with a colleague, or I can look into your refund right now."
                | If they gave a topic you can't help with, transfer now.
                | Don't list what you can do. Don't ask for anything else.
            if @variables.person_offer_opt_out == False and @variables.person_offer_made == True:
                | You've already made your one offer. Don't make another.
                | If they ask for a person again or say no, transfer now, even if they also name something you can help with ("No, someone about my refund").
                | If they name something you can't help with, or their answer is unclear (a bare "yes" or "sure"), transfer now.
                | Route only when they pick your help or answer your question without asking for a person again.
                | When you transfer, your reply is only a short acknowledgment, like "Okay." The handover line plays next.
        actions:
            to_human: @utils.escalate
                description: "Transfer the caller to a person."
            to_orders: @utils.transition to @subagent.order_status
                description: "After the offer, the caller names an order question."
    after_reasoning:
        if @variables.person_offer_made == False:
            set @variables.person_offer_made = True

connection telephony:
    adaptive_response_allowed: True
    outbound_route_type: "OmniChannelFlow"
    outbound_route_name: "flow://Route_To_Agent"
    escalation_message: "I'll put you through to a colleague now. Please stay on the line."
```

Notes on the mechanics:
- **Separate branches, not one line.** The instructions branch on the flag, so the turn after the offer reads only the "already offered" rules. A rule like "if you've already offered, transfer" outside the branches would also transfer an in-scope answer like "my order". Keep the branches flat and combine conditions with `and`: Agent Script rejects a nested `if` (`unsupported-nested-if`).
- **The flag write is unconditional.** Whatever the turn did (offered, transferred, routed), the caller has now been through the gate once, so a second ask goes straight through. An offer the caller cut off still counts as offered. `last_reply` in `after_reasoning` describes the *previous* reply, not this one, so don't gate the write on it (H07, PF-lastreply).
- **Don't write the flag with `@utils.setVariables` plus a transition in one step.** That draws a compiler warning (PF-setvars-transition), and a model-called flag can be forgotten, which is exactly the double deflection.
- **One handover line, and it isn't the model's.** Reuse J01's `to_human: @utils.escalate`. What the caller hears at the transfer is `escalation_message` on `connection telephony:`: one line per connection (keep it static), not a parameter on `@utils.escalate`, and the compiler keeps it only when `outbound_route_name` is set (PF-escalation-message). Write it for the ear. The model's reply on the transfer turn is a bare acknowledgment ("Okay."): not silence, which the model fills with something worse (Z08), and not its own "putting you through", which doubles the announcement. Team-specific wording is a routing decision (its own route and message), not something the model improvises.
- **Carry context in the routing, not the line.** The transcript and collected variables travel with the Omni-Channel route (J01, T-repair-tier-3). Don't have the model promise "I'll pass on what you've told me" unless the route is known to deliver it (A11).
- **J01 counts as the offer.** If the agent has J01, a fired repair ladder means the caller has already been offered help. Set the flag in the handoff subagent's `before_reasoning` so a person request goes straight to the "already offered" branch:

  ```yaml
      before_reasoning:
          if @variables.repair_attempts >= 1:
              set @variables.person_offer_made = True
  ```

  `repair_attempts` is J01's counter. Leave this out if the agent has no J01.
- **Name the act, not the outcome.** `person_offer_made` reads neutrally in session logs. A name like `deflected` reads like a metric someone is gaming.
- **One in-scope transition per job.** After the offer, the caller's answer routes to the job (`to_orders` here; one per in-scope subagent).
- The router's transition description names the intent in any words. Put the example phrasings in the handoff subagent's instructions, as examples rather than a list to match.

## Voice example — alternatives

**Opt-out (policy).** When the program requires an immediate path to a person, set `person_offer_opt_out` to True and transfer at once. The model says only "Sure." and the handover line does the rest. Record the decision in the bundle.

**With a known wait.** "Sure. I can often sort it out right here and save you the wait. What's it about?" Only when a wait variable says the queue is long.

**After hours.** "Our team's closed right now, but I might be able to help. What's it about?" If the caller still wants a person, give the hours or the callback path. Never pretend to transfer.

## Anti-patterns

- **Deflecting twice.** The only harmful failure. Write the flag in `after_reasoning`, not through a tool the model may forget.
- **A capability list.** "I can help with orders, deliveries, returns, account changes…" is a menu read at a caller who asked for a person. It costs ten seconds and reads as stalling.
- **Two questions.** "What's it about, and can I take your name?" The second question turns an offer into an intake form.
- **Claiming a wait you can't see.** "There's a long wait right now" with no queue data is an unscripted commitment (A11).
- **Offering on safety, distress or a complaint.** Those callers go through now (F01, P13).
- **Arguing with an AI objection.** "I'm actually very capable…" One question, then transfer.
- **Gating in the router.** Keeps state in the one place that should do no I/O and never speak. Put the gate in the handoff subagent.
- **Routing a person-plus-topic request silently.** "Someone about my refund", sent to the refund flow with no choice, ignores what the caller asked for. Offer the choice instead.
- **Reading a bare "yes" as a choice.** "Yes" to "a colleague, or I can look into it now?" picks neither. Treat it as a person request and transfer.
- **Announcing the transfer twice.** The model says "Sure, putting you through now," then `escalation_message` says it again. Keep the model to "Sure." or "Okay." and let the handover line announce it.

## Where it lives

- `variables:`: `person_offer_made`, plus the program's `person_offer_opt_out`, and optional availability and queue-wait variables.
- The router: one transition `to_person` with an intent description.
- The handoff subagent: the gated offer in `reasoning.instructions`, `to_human: @utils.escalate`, the unconditional flag write in `after_reasoning`, and (with J01) the `before_reasoning` flag set.
- `connection telephony:`: the one spoken handover line, `escalation_message`, with `outbound_route_name`.
- The rewrite bundle's **Decisions to confirm**: the policy opt-out.
- `references/dialog-design.md`: the "asks for a person first" archetype.

## Mis-applications (optimize mode)

- **Pattern: an offer exists, but the flag is set by a model-called action.** `[changed]`: move the write to `after_reasoning`, unconditional.
- **Pattern: the offer is a capability menu.** `[changed]`: replace it with the single line.
- **Pattern: "someone about my refund" gets the open question ("What's it about?") or is routed to the job silently.** `[changed]`: the caller already named the topic, so use the choice offer (a person, or the fix now). If the topic is out of scope, transfer.
- **Pattern: no skip conditions.** `[changed]`: add safety, distress, complaint, J01-already-fired and opt-out.
- **Pattern: the model announces the transfer, then `escalation_message` plays.** `[changed]`: cut the model's line to a bare acknowledgment.
- **Pattern: the program transfers at once on purpose.** Not a defect. Record it as the opt-out and leave it.
