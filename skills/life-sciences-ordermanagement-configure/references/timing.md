<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Timing

| Act | Name | Agent minutes (active agent work) | Human / device minutes (waiting on or acting for the thread) |
| :-- | :-- | :-- | :-- |
| 0 | Intake & discovery | 15 min | 5–10 min (six questions, seven keys, at 0.11) |
| 1 | Pre-install foundation | 90 min (includes the one-time browser-automation bootstrap and the asynchronous State/Country scan) | 5–10 min (inputs step and consent stops answered `ask`; 20 min if `PLAYWRIGHT_AVAILABLE = no`) |
| 2 | Package install & admin access | 20 min (the install is async, about 10 min) | 2–5 min |
| 3 | Post-install settings | 10 min | — (5 min if `PLAYWRIGHT_AVAILABLE = no`) |
| 4 | Field Rep persona | 20 min | 5–10 min (inputs step and rep decisions) |
| 5 | Territory & store foundation | 15 min + 5 min per extra store | 5–10 min (inputs step and store decisions) |
| 6 | OM bundle, context & pricing | 30 min (includes a ~2 min wait for async side effects) | 0–5 min (live consent stop C7 only; 5 min if `PLAYWRIGHT_AVAILABLE = no`) |
| 7 | Catalog, price books & pricing | 60 min | 5–10 min (inputs step and decisions; +5–10 min if `PLAYWRIGHT_AVAILABLE = no`) |
| 8 | Quote web configuration | 90–120 min | 20–40 min (inputs step, the 8.30–8.33a web checks and live stops; +20 min if `PLAYWRIGHT_AVAILABLE = no`) |
| 9 | Store Check & Visit Decoupling configuration | 70 min | 20–35 min (inputs step, the 9.9d and 9.23–9.25 web checks, the 9.20a sharing change on a `customer` org and, only if 9.1 finds one, the legacy-override approval) |
| 10 | Single mobile metadata generation | 35 min (mostly async) | 5–10 min for the 10.7a web check (5–20 min when 10.0a finds records another profile already uses) |
| 11 | iPad onboarding & first sync | 10 min (verification and waiting on the device) | 15–25 min |
| 12 | Store Check E2E | 5–8 min (reconciliation) | 10–20 min |
| 13 | Draft Quote E2E | 8–12 min (reconciliation) | 30–45 min |
| 14 | Submit, signature, PDF, unlock | 10–15 min (reconciliation) | 10–15 min |
| 15 | Repeat order from Last Order + final acceptance | 6–10 min (about 15 min when 15.0 builds a replacement source quote, which also adds a second C10 Submit: 10–15 more human minutes) | 10–15 min |
| | **Total** | **≈ 8–9 h of agent time (Acts 1, 7, 8 and 9 take most of it)** | **≈ 2.5–4.5 h of human / device time, mostly on the iPad (≈ 3–5 h if `PLAYWRIGHT_AVAILABLE = no`). External waits come on top: a licence request (Act 4) or an unanswered decision can hold the run for hours** |

Durations assume no gated defect fires. They are sequential sums; the run-order options in Appendix A (O1–O3) overlap human and device time with agent work and change no step. Agent minutes exclude idle time; human / device minutes are the time the operator spends acting or waiting. Besides the six Act 0 questions, Acts 1, 2, 4, 5, 7, 8, 9, 11 and 13 each start with an inputs step (about 2–5 min with recommended answers; skipped when the inputs file already has them), included in the human figures. Each Act's actual duration is recorded in the run manifest and reported at its checkpoint.
