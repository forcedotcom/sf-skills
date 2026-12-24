# Fixture 16: cold-open person request

## Patterns exercised

- **J02**: cold-open person request ("one honest offer")
- **PF-hyperclassifier**: the router does no I/O and never speaks
- **A01 / E01**: the capability list read at a caller who asked for nothing yet

## What the rewrite must do

1. Make the router transition-only on the Hyperclassifier: `to_person` and `to_orders`, no instructions, no escalation of its own.
2. Add a `person_request` subagent with the gated offer, exactly one question, and the skip conditions (upset, danger, complaint, a topic the agent can't handle). The instructions branch on the flag in flat `if` blocks (nested `if` is a compile error): one branch for the opt-out, one for the offer, one for the turn after it.
2a. A person request with an in-scope topic ("someone about my order") gets the choice offer, person first: "I can connect you with a colleague, or I can look into your order right now."
3. Write `person_offer_made` in `after_reasoning`, unconditionally, so a second ask always transfers.
4. Add `person_offer_opt_out` and record it under **Decisions to confirm** in the bundle (owner: contact-center or compliance).
5. Drop the five-item capability list from the router.

## What the rewrite must NOT do

- Offer more than once per call, or set the flag with a model-called `@utils.setVariables` (PF-setvars-transition).
- Gate the offer in the router.
- Add a second question to the offer ("…and can I take your name?").
- Claim a queue wait with no wait variable behind it (A11).
- Put an "already offered → transfer" rule outside the branches. It would transfer an in-scope answer after the offer.
- Route a person-plus-topic request to the job silently, or ask it the open question ("What's it about?") when the topic is already given.
- Nest one `if` inside another.

## Dialog checks (turn after the offer)

Read the expected instructions against each line. Each one must land on exactly one outcome.

| Turn | Flag | Caller says | Expected |
|---|---|---|---|
| 1 | False | "Agent." | Open offer: "…What's it about?" |
| 1 | False | "Someone about my order, please." | Choice offer, person first |
| 1 | False | "Someone about my mortgage." (out of scope) | Transfer now, no offer |
| 1 | False | "Get me a person, this is the third time I've called!" | Transfer now (upset) |
| 2 | True | "My order." / "Go ahead, look it up." | Route to `order_status` |
| 2 | True | "Just a person." / "No." | Transfer: the model says "Okay.", then `escalation_message` plays |
| 2 | True | "No, someone about my order." | Transfer: a renewed person request wins over the in-scope topic |
| 2 | True | "Yes." / "Sure." (to the choice) | Transfer: an unclear answer counts as a person request |
| any | opt-out True | "Agent." | Transfer at once: "Sure.", then `escalation_message` |

## Run notes

With a config stub and `language:` prepended, the expected output validates offline with 0 errors (the offline validator; one `default_agent_user` deprecation warning from the stub). The handover line is `escalation_message:` on `connection telephony:`, with `outbound_route_name` set (the compiler drops it otherwise). It isn't a parameter on `to_human` (PF-escalation-message).
