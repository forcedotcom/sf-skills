# Voice Readiness — Overview

Background for the `agentforce-voice-readiness-audit` skill: what it checks, how an org audit works,
what it cannot see, and how to extend it.

## Table of Contents

- [Design](#design)
- [How an org audit works](#how-an-org-audit-works)
- [Live probes](#live-probes)
- [What the audit cannot see](#what-the-audit-cannot-see)
- [Extending the skill](#extending-the-skill)

## Design

125 checks in 11 families: ENT 13, TTS 9, TURN 19, DATA 8, SAFE 11, APEX 20, FLOW 14, PERM 9, LAT
11, TEST 7, OPS 4. Each check has an id, a severity (CRITICAL, HIGH, MEDIUM, LOW, INFO), a kind and
a scope.

| Field    | Values                                                                                          |
| -------- | ----------------------------------------------------------------------------------------------- |
| Kind     | `auto` (a scanner detects it), `review` (a human reads the prompt), `live` (needs the org/call) |
| Scope    | `any` (every voice agent) or `sf` (Agentforce / Salesforce only)                                |
| Severity | CRITICAL, HIGH, MEDIUM, LOW, INFO                                                               |

The registry lives in `scripts/catalog_core.py` and `scripts/checks_*.py`. The scanners
(`scan_agent.py`, `scan_apex.py`, `scan_flow.py`, `scan_permsets.py`, `scan_prompt.py`) emit
findings keyed by check id. `references/checks-catalog.md` is generated from the registry, so the
two cannot drift.

The core rule is **no plain `=` or `LIKE` on a caller-spoken entity**. The tiered alternative is in
`references/entity-matching-pattern.md`: narrow by caller context, then a normalized key, then Apex
fuzzy scoring, then SOSL; never an LLM in the loop. Score bands: act at 0.90 or above with a margin
of 0.10 over the runner-up, confirm 0.75 to 0.90, ask 0.50 to 0.75, recover below 0.50.

## How an org audit works

1. `org-audit.py` matches `--org` against the orgs `sf org list` already knows (alias, username or
   URL). It never asks for credentials.
2. It finds the agent in `BotDefinition` by `DeveloperName`, `MasterLabel` or `Id`, and stops with
   the candidate list if the name is ambiguous.
3. It picks the Active `BotVersion` and maps it to the bundle `<DeveloperName>_<n>` from
   `sf org list metadata -m AiAuthoringBundle`. `BotVersion` does not list drafts, so a newer bundle
   is reported as a note and audited only with `--latest`.
4. It retrieves the bundle, every bound Apex class plus a 3-hop helper closure (cap 500), test
   classes by name prefix (cap 250), and the bound Flows into a scratch sfdx project.
5. It runs the live probes, writes `live-org-facts.json`, and calls `audit.py` with `--live`.

## Live probes

All read-only SOQL (data API or Tooling API).

| Probe                                   | Source objects                                                   | Check ids        |
| --------------------------------------- | ---------------------------------------------------------------- | ---------------- |
| Bot user and permission sets            | `User`, `PermissionSetAssignment`, `PermissionSetGroupComponent` | PERM-05          |
| Bound Apex grants and stale grants      | `SetupEntityAccess` (ApexClass)                                  | PERM-01, PERM-04 |
| Bound Flow exists, active, granted      | `FlowDefinitionView`, `SetupEntityAccess` (FlowDefinition)       | FLOW-08, PERM-02 |
| `VoiceCall` object access               | `ObjectPermissions`                                              | APEX-02/03 note  |
| Logging                                 | Tooling `TraceFlag`, Tooling `ApexLog` (sum of `LogLength`)      | PERM-06, TEST-07 |
| Newer `_Vn` of a bound class in the org | `ApexClass` names                                                | APEX-09          |

A failed query becomes a "could not read" row and raises no finding. A missing answer is never
reported as a missing grant. Managed-package `Ns__Name` classes and flows are matched by namespace
and are not grant-checked. A `VoiceCall` object grant of NONE is only a "check" (fine when the Apex
uses `SYSTEM_MODE`); if Read is granted, APEX-02 and APEX-03 drop one severity.

## What the audit cannot see

- ASR behaviour, barge-in, silence handling, moderation redaction of spoken words, real latency.
- Field-level security and sharing on `VoiceCall`; field lengths; Bot context variables (PERM-08).
- Test coverage and whether a golden set exists outside the retrieved files.
- Whether the Active version is what callers actually reach (routing, phone-number mapping).

The report states these under "What this audit cannot see". Prove them live with the steps in
`references/live-verification.md`.

## Extending the skill

Add a check in the `checks_*.py` registry (id, severity, kind, scope, why, fix, accept, tradeoff,
src), implement the detector in the relevant `scan_*.py`, then regenerate the catalog:

```bash
python3 -I "scripts/gen-catalog.py"
```

Run the audit on a known-bad and a known-good sample to confirm the new check fires on one and stays
quiet on the other. Every real failed call that no check caught is a new check. All scripts are
Python standard library only and must be run with `python3 -I`.
