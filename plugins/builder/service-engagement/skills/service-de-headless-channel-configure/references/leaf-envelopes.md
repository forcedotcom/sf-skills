# Leaf failure envelopes — insert and activate

Load this when `service-de-channel-create` (Stage 2) or `service-de-channel-activate` (Stage 4) returns `ok: false`. Every failure stops the run: emit the failure envelope (shapes in `references/output-envelopes.md`) and pass the leaf's `kind`, message and `hint` through verbatim. The rows below add the step label and the resume hint for each kind.

## Stage 2 — `service-de-channel-create`

| Leaf envelope | Orchestrator action |
| --- | --- |
| `{ok: false, kind: "partnership-blocked" \| "user-declined" \| "apple-registration-pending" \| "line-prereq-missing"}` | These come from the per-type prereq stage. Pass through as `failedStep: "insert"`, `failedStepIndex: 1`. |
| `{ok: false, kind: "unified-messaging-required"}` | WhatsApp on a DE Unlimited Access org, which only allows Unified Messaging WhatsApp. Pass through the leaf's `hint` as `failedStep: "insert"` (re-running won't fix it). |
| `{ok: false, kind: "missing-input" \| "unsupported-type"}` | Should have been caught in Stage 0 — emit failure with `failedStep: "insert"` and a note that the caller's inputs were incomplete. |
| `{ok: false, kind: <anything else>}` | Emit failure with `failedStep: "insert"`, `failedStepIndex: 1`. |

## Stage 4 — `service-de-channel-activate`

| Leaf envelope | Orchestrator action |
| --- | --- |
| `{ok: false, kind: "no-routing" \| "no-mcu" \| "channel-missing"}` | Unexpected after Stages 2–3 (race or permissions). Emit failure with the leaf's envelope. |
| `{ok: false, kind: "readiness-failed", errorMessage}` | Missing consent (STOP/HELP keyword record) — Stage 3.5 should have caught it. Emit failure; resume hint: re-run `service-de-channel-settings-configure`. |
| `{ok: false, kind: "provisioning-error", errorReason, errorDetails}` | Third-party side rejected (Meta `/register` failed, etc.). MCU is now in `Error`. Emit failure and pass through `errorReason`/`errorDetails`. |
| `{ok: false, kind: "verification-declined" \| "verification-request-failed" \| "verification-failed"}` | WhatsApp OTP verification didn't complete. Emit failure, pass through `errorDetails`/`message`; resume hint: re-run to retry verification. |
| `{ok: false, kind: "auth" \| "transport"}` | REST call failed at the HTTP layer (401 from `sf` auth, 5xx from the instance). Pass through. |
| `{ok: false, kind: <anything else>}` (including `state-mismatch`) | Emit failure with `failedStep: "activate"`, passing the leaf's envelope through. |
