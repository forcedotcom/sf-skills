# Northwind phone assistant: requirements (fictitious)

Northwind is a home-goods retailer. It wants an AI assistant on its customer phone line, built in Agentforce. Nothing has been built yet; there is no chat agent to migrate.

## Channel

- Voice-only telephony. An IVR plays a recording notice before the agent answers.
- The agent can send SMS to the caller's number on file. No screen.
- English only.

## Persona

- Name: Ava. Warm, brisk, plain-spoken. Discloses that it's an AI assistant.
- No persona handoff file yet.

## Use cases

1. **Order status.** The caller gives an order number (eight digits) and hears where the order is and when it will arrive.
2. **Start a return.** The caller says which order and why. The agent creates the return and gets a return label to the caller.
3. **Reschedule a delivery.** The caller picks a new delivery day from the slots the carrier offers.
4. **Report a missing parcel.** Delivered but not received. Goes to a person.
5. **Compare loyalty tiers.** Marketing wants the agent to explain the four tiers and their benefits.

## Systems

- `get_order` (order lookup), `create_return`, `send_sms`, `get_delivery_slots` (carrier API, can be slow), `book_delivery_slot`, `transfer_to_agent`.
- No latency figures yet.

## Open

- Return window, human-agent hours, and the reschedule cutoff aren't confirmed.
- No call transcripts supplied.
