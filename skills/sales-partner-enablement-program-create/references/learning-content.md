# Learning content (Step 3)

Internal only — never narrate this to the user. Read this before finding, creating, or editing content for an Exercise Program Item. The **Selector Pattern** named here is in SKILL.md.

## Linking learning content

Map sub-category → CMS content type FQN: `Video` → `sfdc_enablement__videoLesson`; `Document`/`AudioRecording`/`ScheduledEvent`/`OtherExercise` → `sfdc_enablement__link`; `TextLesson` → `sfdc_enablement__textLesson`.

**Resolve the Enablement content space first — never hardcode its id.** The CMS content space id (`AuthoredManagedContentSpaceId` / `contentSpaceOrFolderId`) is org-specific; a literal id from one org points at the wrong space (or nothing) in another, which can read from or write content into an unintended space. Resolve it dynamically at the start of any content step with `dispatch_readonly`:
```text
SELECT Id, Name, ApiName FROM ManagedContentSpace
```
If the org has exactly one content space, use its `Id`. If there are several, match the Enablement/partner space by `Name`/`ApiName`, and if the match is ambiguous, show the candidates and let the user confirm which space to use. Use that resolved id — written `<contentSpaceId>` below — everywhere a content space is referenced.

**Existing content** — always query with a keyword filter, a content-type filter, and a bounded `LIMIT`; never fetch the whole space. In a real partner site this content library can hold thousands of rows, so an unfiltered `... ORDER BY CreatedDate DESC` with no `LIMIT` is both slow and liable to overflow the MCP output cap (the payload gets truncated and you may silently never see the match). Filter server-side instead:
```text
SELECT Id, Name, ContentKey, ContentTypeFullyQualifiedName, CreatedDate
FROM ManagedContent
WHERE AuthoredManagedContentSpaceId = '<contentSpaceId>'
  AND ContentTypeFullyQualifiedName = '<fqn>'          -- always scope to the item's type
  AND Name LIKE '%<keyword>%'                           -- derive keyword(s) from the Program Item's name/topic
ORDER BY CreatedDate DESC
LIMIT 25
```
Derive `<keyword>` from the Program Item you're linking (e.g. for "Watch: What are Market Development Funds?" try `%MDF%` or `%Market Development%`). If the keyword filter returns nothing, widen it (drop to a shorter/stem term, or drop the `Name` filter but keep the type filter and `LIMIT`) and tell the user you broadened the search — don't silently fall back to dumping the entire space. **Paginate with a keyset cursor, never `OFFSET`** (`OFFSET` caps at 2000 and degrades): to fetch the next page, add `AND CreatedDate < <the last row's CreatedDate>` and keep the same `LIMIT`. Wire this into the **Selector Pattern**'s "Show more" — each "Show more" runs the next keyset page. (A native CMS keyword endpoint, `GET /connect/cms/items/search`, exists but only returns results when the org has a built CMS search index — it returns `count: 0` with HTTP 200 when unindexed, so it is **not** a reliable substitute for this SOQL and must not be used as the primary path.)

To resolve the matching `LearningItem` Id for a pick: no direct API maps `ManagedContent` → `LearningItem` (the `LearningItem.LearningContentId` field exists but is not populated for these lessons — confirmed empty for every `LearningLesson` in testing — so you cannot join on it). Match by creation-time proximity instead, but **bound the query to a narrow time window in the `WHERE` clause** rather than fetching every learning item and scanning in memory (that list also grows without limit):
```text
SELECT Id, Type, LearningContentId, CreatedDate
FROM LearningItem
WHERE Type = 'LearningLesson'
  AND CreatedDate >= <content.CreatedDate minus ~3 minutes>
  AND CreatedDate <= <content.CreatedDate plus ~3 minutes>
ORDER BY CreatedDate DESC
```
The learning item is created within ~1s of its content, so a ±3-minute window (padded well past the observed gap to absorb clock skew or occasional async lag) returns just the handful of candidates (usually exactly one). Match the closest `CreatedDate` to the content's. If exactly one candidate falls in the window, use it. If more than one does — i.e. the association is ambiguous — do **not** silently pick one: present the candidates (their `Id` and `CreatedDate`) to the user and let them confirm which learning item belongs to this content before you associate it. Associating the wrong `LearningItem` wires unrelated content into the program, so a verified association is required whenever the match isn't unambiguous. Only widen the window further (beyond ±3 minutes) if it returns nothing.

**New content — user-facing fields to show and confirm for every type** (title always applies; the rest are as listed):
- **Video**: title, `videoUrl` (link, required), `description`, estimated watch time in minutes (`time`).
- **Document / AudioRecording / ScheduledEvent / OtherExercise**: title, `externalLink` (required), `description`, estimated time to complete in minutes (`time`).
- **TextLesson**: title, one or more sections each with body `content` (required) and optionally a short `keyConcept` (≤150 chars) and its own estimated time in minutes (`sectionTime`); overall `description` optional. Total time is auto-computed from the sections — don't ask for it separately.

Always auto-populate a reasonable estimated time (`time`/`sectionTime`) yourself rather than asking cold — a short document/note is ~1-2 min, a typical short video is ~5 min, a getting-started guide or lesson is ~10-15 min, an event/webinar matches its actual scheduled duration if known; adjust based on any cues in the title/description/link. Still surface it alongside the other fields in the per-item confirmation so the user can correct it — don't hide it just because it's auto-filled.

1. `POST /services/data/v{version}/connect/cms/contents` (full versioned path — the unversioned path 404s). Flat body, not wrapped:
   ```json
   { "contentSpaceOrFolderId": "<contentSpaceId>", "contentType": "<fqn>", "title": "<title>", "urlName": "<slug>", "contentBody": { ... } }
   ```
   - Video: `contentBody.videoUrl` (required), `description`, `time` (minutes). `videoUrl` only accepts embed/player URLs: `youtube.com/embed/<id>`, `youtube-nocookie.com/embed/<id>`, `play.vidyard.com/<id>`, `player.vimeo.com/video/<id>` — silently convert a plain watch-page URL to embed form.
   - Document/AudioRecording/ScheduledEvent/OtherExercise: `contentBody.externalLink` (required, not `externalLinkUrl`), `description`, `time`.
   - TextLesson: `contentBody.sections[]` (required array, each with `content` required, `keyConcept` optional ≤150 chars, `sectionTime` optional). Top-level `description` optional; `totalTime` is auto-computed, never ask for it.
   - `time`/`sectionTime` must be a bare number, never a quoted string.
2. `POST /connect/cms/contents/publish` with `{"contentIds": ["<managedContentId>"], "description": "<short note>"}` — not `contentKeyOrId`.
3. Resolve the new `LearningItem`: `SELECT Id, Type, LearningContentId, CreatedDate FROM LearningItem WHERE Type = 'LearningLesson' ORDER BY CreatedDate DESC LIMIT 5`, matching `CreatedDate` to the publish call's `publishDate` (exact match right after create+publish in the same flow).

**Editing content you (or the flow) already created** — e.g. filling in a field the user asked to add after the fact: `PATCH /connect/cms/contents/{id}` doesn't exist (405s — GET/HEAD only). Instead: `PUT /services/data/v{version}/connect/cms/contents/variants/{managedContentVariantId}` (the variant id from the original create/publish response, not the `managedContentId`), body is flat (`title`, `urlName`, `contentBody`) — do **not** wrap in `ManagedContentVariantInputParam` or add a `language` key at the top level, both 400 with `JSON_PARSER_ERROR`. If the content was already published, this PUT sets its status to `Revised`; re-run the publish step (step 2 above) to make the edit live.

Direct `LearningItem` creation via REST/Tooling/Apex DML is blocked (`createable: false`) — this create+publish flow is the only programmatic path.
