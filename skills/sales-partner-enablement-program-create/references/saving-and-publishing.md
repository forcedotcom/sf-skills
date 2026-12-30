# Saving and publishing (Steps 3 and 4)

Internal only — never narrate this to the user. Read this before saving Program Items, before editing or adding to a program that already has saved items, before publishing, and whenever an API call fails.

## Task picklists

```text
GET /services/data/v{version}/sobjects/EnblProgramTaskDefinition/describe
```
`TaskCategory`/`TaskSubCategory` picklists return 13 global values; only these are valid for `PtnrEnablement`: `Video`, `Document`, `AudioRecording`, `ScheduledEvent`, `OtherExercise`, `TextLesson` (Exercise), `Other` (Milestone only). Milestone Type is always `Default`.

## Fetching an existing program's items (before adding to it)

If the program already has saved Program Items — e.g. the user wants to add one more to a program created earlier — fetch its current state first, rather than guessing at what's already there:
```text
GET /services/data/v{version}/connect/enablement/program/summary/{programId}
```
Returns `description`, `doesAllowSelfEnrollment`, `dueDate`, `id`, `items[]`, `learningItemId`, `networkId`, `outcome`, `programType`, `status`, `title`. Each entry in `items[]` uses **read-side field names that differ from the PATCH input shape** — translate before reusing:

| summary field | → PATCH item field |
|---|---|
| `id` | `id` (same) |
| `title` | `name` |
| `description` | `description` (same) |
| `taskCategory` / `taskSubCategory` | same |
| `programDay` | `day` |
| `sequenceNumber` | `sequenceNumber` (same) |
| `learningItemId` | `learningItem` (omit entirely if null — don't send `learningItem: null`) |

**Also carry forward the fetched `programType` verbatim into the PATCH**, even though this skill only ever *creates* programs with `programType: "PtnrEnablement"` — the value the API returns on read for a given record isn't guaranteed to be that literal string (e.g. it read back as `"Enablement"` in testing for one program), and sending a `programType` on PATCH that doesn't match what's already stored fails with "Updating program type is not supported." Omitting the field entirely also fails ("required field Type"). So: always fetch first, always echo back exactly what came back, never hardcode `"PtnrEnablement"` on an update.

## Saving tasks

```text
PATCH /services/data/v{version}/connect/enablement/programs
```
```json
{
  "id": "<programId>", "name": "<name>", "description": "<description>", "programType": "<echo back the value from the fetch above>",
  "items": [ /* ALL tasks that should exist afterward, both new and already-saved */ ],
  "sections": [ { "id": "<omit if new>", "name": "...", "developerName": "...", "sequenceNumber": <int>, "items": [ /* tasks in this section */ ] } ]
}
```
On the very first PATCH for a brand-new program (nothing saved yet), `programType` is simply `"PtnrEnablement"` — the "fetch and echo back" rule above only matters once the program already exists and you're adding to it.
Task object shape:
```json
{
  "developerName": "<unique, snake_case from task name>",
  "name": "...", "description": "...",
  "taskCategory": "Exercise|Milestone", "taskSubCategory": "...",
  "day": <int>, "sequenceNumber": <int>,
  "learningItem": "<LearningItem Id — Exercise only>",
  "milestoneTarget": <num>, "minimumSampleSize": <num>, "isMilestoneAnOutcome": <bool>, "enablementMilestoneType": "Default",
  "compositeMilestoneType": "Addition|Division|Percentage — only if 2+ taskMeasures",
  "taskMeasures": [ { "measureId": "<Id>", "sequenceNumber": <int> } ]
}
```
Rules:
- Omit milestone-only fields entirely for Exercise tasks, and vice versa.
- `sequenceNumber` is **one shared ascending counter** across top-level `items[]`, each section, and every nested task, in authored order — never restart per array/section. **This counter does not extend to a lone `taskMeasures` entry** — a single measure must carry *no* `sequenceNumber` at all (see the measures rule below); the shared counter covers items/sections/tasks, not the nested measure on a single-measure milestone.
- A task with 2+ `taskMeasures` **must** set `compositeMilestoneType` (`Division`/`Percentage` cap at 2 measures; `Addition` caps at the org's configured 2–5, default 2) with a `sequenceNumber` per measure — omit both entirely for a single measure. Sending 2+ measures with no `compositeMilestoneType` fails with `400 INVALID_FIELD`.
- **For a single `taskMeasures` entry, omit `sequenceNumber` on the measure entirely — do not give it 1, and do not roll the shared item counter into it.** A single-measure milestone has no `compositeMilestoneType`, and a lone measure that carries *any* `sequenceNumber` (including `1`) is rejected — **but only at publish, not at save**. The PATCH that saves it returns `200` and the measure reads back with the number you sent, so this looks fine right up until you publish, where it fails with `400 RECORD_UPDATE_FAILED: "Because the CompositeMilestoneType is <milestone name>, the SequenceNumber for CompositeMilestone {1} must be 1 or 2."` (misleading — it names a composite type that isn't set). The fix is to re-PATCH the milestone with the measure's `sequenceNumber` omitted (keep the nested measure `id` per the existing-items rule below), then publish. So: when building a single-measure milestone's `taskMeasures`, send only `{"id": "<existing measure id, if any>", "measureId": "<Id>"}` — never a `sequenceNumber`.
- Outcomes need at least one `taskMeasures` entry with a real `measureId` (`SELECT Id, MasterLabel, Description, SourceObjectApiName FROM EnablementMeasureDefinition`); if the PATCH says "insufficient access rights on object id," the session lacks access to that measure — fall back to leaving it unset and mention it to the user.
- **This PATCH replaces top-level fields wholesale.** Always resend `name`, `description`, `programType`, `doesAllowSelfEnrollment`, and `networkId` (if set) on every PATCH to this program — omitting one resets it (e.g. `networkId` → `null`), even on an otherwise successful call.
- **Existing task rows can be edited — but only if their `id` is included; omitting one reads as a delete.** Confirmed by direct testing: PATCHing an existing item's `id` alongside a *changed* field (e.g. a new `name`) saves the change correctly — task rows are not immutable. The real failure mode is narrower: **leaving an existing item's `id` out of the payload entirely** — not merely leaving its fields unchanged — is what triggers `400 RECORD_UPDATE_FAILED: "insufficient access rights on object id"`, because the API reads a missing existing item as a removal attempt. So: whenever PATCHing a program that already has saved items (whether adding a new item, editing an existing one, or both), **always include every existing item by its existing `id`** — new items have no `id`, existing ones (edited or not) must keep theirs. **This same rule applies one level deeper to `taskMeasures`**: an existing Milestone task's `taskMeasures` entries also have their own `id` (returned from the save that created them) — omit that nested `id` on a later PATCH (e.g. when adding sections) and the whole PATCH 400s with the same `RECORD_UPDATE_FAILED: "insufficient access rights on object id"`, even though every top-level item `id` was present. Fetch the program (full detail, not just the summary) or reuse the `id` from the original save's response to get it. If the error persists with every item **and** every nested `taskMeasures` id present, the cause is something else — don't assume the row is locked.
- **A Milestone/Outcome task cannot be placed inside a `sections[]` entry.** Attempting it fails with `400 DUPLICATE_VALUE: "duplicate value found: EnablementProgramId duplicates value on <milestone name>"`. Keep every Milestone/Outcome task in the top-level `items[]` array; only Exercise tasks can live inside a section's `items[]`.

## Publishing

```text
POST /services/data/v{version}/connect/enablement/programs/status/{programId}
```
```json
{ "programId": "<programId>", "programStatus": "Published" }
```
Fails if any Exercise task lacks linked content, or if the program has no tasks at all.

## Error Handling

Translate every error into plain language for the user — never show raw codes or JSON. Internally:
- Program creation missing `programType` shouldn't happen (it's always sent as `PtnrEnablement`) — if it does anyway, show the user the plain error and stop rather than guessing.
- "Can't publish, no tasks" → tell the user they need at least one Program Item first.
- "Doesn't have content" on publish → that Exercise Program Item still has no `learningItem`; offer to link/create content for it now.
- `"...the SequenceNumber for CompositeMilestone {1} must be 1 or 2"` on publish → a single-measure milestone was saved with a `sequenceNumber` on its lone `taskMeasures` entry. The message names a composite type that isn't actually set — ignore that; the real fix is to re-PATCH the milestone with the measure's `sequenceNumber` omitted (keeping its nested `id`), then publish again. See the single-measure rule under "Saving tasks."
- "Insufficient access rights on object id" on a PATCH to a program with existing items → almost always means an existing item's `id` was left out of the payload (read as a delete attempt) — re-fetch the program's current items (see "Fetching an existing program's items" above) and retry with every existing item's `id` included.
- Never silently retry a failed call — always tell the user something went wrong and what you're doing about it.
