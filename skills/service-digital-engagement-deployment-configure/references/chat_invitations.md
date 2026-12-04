# Chat Invitations Reference (Web deployments only)

Proactive chat invitations invite a visitor to chat when rules on the page match. They live in `<embeddedServiceMessagingChannel>` of the `EmbeddedServiceConfig`. **Web deployments only.** Beyond that the server enforces nothing, so the checks below are the skill's job. Settings, condition fields, operators and the formula format are in `references/deployment_settings.md`.

---

## Contextual invitations

**Contextual invitations are not available through the Metadata API.** The field is not in the `EmbeddedServiceConfig` type. Point the admin to Setup → the deployment's Invitations page; the toggle appears there only when the org has the feature.

---

## Checks Before Deploying

Setup enforces some of these in its own page, but a Metadata API deploy accepts all of them, so run them here.

1. **Web only.** Refuse to enable invitations, or set `isChatInvitationCustomizable`, `isSendInvtAllowedAfterAccept`, `isSendInvtAllowedAfterReject` or `formula`, on API or Mobile; the platform rejects them there.
2. **At least one valid condition when `isInvitationEnabled` is `true`**: in the document when creating, or already stored when updating (the update omits stored conditions, see below). Setup rejects a save with the switch on and no condition; a deploy does not. A valid condition has `conditionType`, `operand` and `value`.
3. **Dependent flags.** If `isChatInvitationCustomizable`, `isSendInvtAllowedAfterAccept` or `isSendInvtAllowedAfterReject` is `true` while `isInvitationEnabled` is `false`, warn the admin and ask whether that is intended. Setup does not block it and neither does the platform: the flags simply take effect when the switch is turned on. Do not block or auto-change them.
4. **Formula.** Required whenever conditions exist. Run every check in "Formula" below before deploying; the platform does not check a formula sent without condition blocks, and its error for a bad formula is the same text for every cause.
5. **Conditions.** Every condition you write must satisfy "Condition rules" below.

---

## Enabling

Set `isInvitationEnabled` to `true`, add the conditions and a matching `formula` in `<embeddedServiceMessagingChannel>`. Example: `examples/esd_web_invitation.xml`.

## Disabling

Set `isInvitationEnabled` to `false` and nothing else about invitations. **Keep the conditions and the formula**: Setup does the same, so the admin can switch back on without re-entering rules. Do not clear them. Tell the admin the conditions stay stored.

## Condition rules

Setup enforces these on its page; the platform does not, so check them before writing a block.

| `conditionType` | Allowed `operand` | `value` |
|---|---|---|
| `SecondsOnPage`, `SecondsOnSite` | `LessThan`, `GreaterThan` | Integer 1 to 99999 |
| `NumberOfPageViews` | `Equals`, `NotEqual`, `LessThan`, `GreaterThan`, `LessOrEqual`, `GreaterOrEqual` | Integer 1 to 99999 |
| `UrlMatch` | `Equals`, `NotEqual`, `Contains`, `NotContain`, `StartWith` | Required, at most 200 characters, only URL characters (letters, digits, `-._~:/?#[]@!$&'()*+,;=%`) |
| `CustomVariable` | All nine operands | Required, at most 200 characters; also needs `customVariableName` |

- `customVariableName` is only for `CustomVariable`. It starts with a letter, then letters, digits or `_`, and is unique among the deployment's CustomVariable conditions (case-sensitive).
- `sequence` is unique per deployment. Number new conditions upward from the highest stored sequence, with no gaps in the numbers you add.
- **At most 10 conditions per deployment**, stored plus new. The platform rejects the 11th with a misleading "invalid token" error.
- Refuse a condition that breaks a rule and say which rule; do not adjust it silently.

## Formula

`formula` combines condition `sequence` numbers. Allowed tokens: sequence numbers, `AND`, `OR`, `NOT`, `(` and `)`. Case does not matter. `NOT` comes before its operand; precedence is `NOT`, then `AND`, then `OR`. At most 255 characters. Examples: `1`, `1 AND 2`, `1 AND (2 OR 3)`, `NOT 2 AND 1`.

Check before deploying (the platform reports every failure below as "Add all the required conditions to the formula", or not at all):

1. **Every stored and new sequence appears at least once.** A condition missing from the formula is rejected.
2. **Every number in it is a stored or new sequence.** `1 AND 9` with no sequence 9 is invalid, though a deploy without condition blocks accepts it.
3. **Syntax.** Balanced parentheses, no empty `()`, operators between operands (`1 2`, `1 AND AND 2`, a trailing `AND` are invalid).
4. **No formula with an empty condition set,** and no condition without a formula.

When the admin gives no logic, use `1` for one condition, else all stored and new sequences joined by `AND` (all must match) after asking all or any. Show the formula you will write.

## Updating a deployment that already has conditions

The update is still a full document (see Rules), with one exception:

- **Omit every stored `<embdMsgChannelInvitationConditions>` block.** Sending a stored condition back, changed or not, fails with `invitation conditions upsert failed. null`. Omitted conditions are preserved.
- **Always resend `<formula>`.** Unlike conditions, an omitted `formula` is cleared.

Retrieving writes the stored conditions into the file, so remove them from the document explicitly before deploying.

| Admin wants | Write |
|---|---|
| Change how conditions combine (`1 AND 2` to `1 OR 2`) | No condition blocks, the new formula (checked as above) |
| Add a condition | Only the new block, with the next free `sequence` and the rule checks above; the formula must include every stored sequence and the new one. Stay within 10 conditions |
| Edit or remove a stored condition | Not possible through the Metadata API: sending its `sequence` fails, and omitting it keeps it. Send the admin to the deployment's Invitations page in Setup. Do not try a workaround |

After a Setup edit or removal, retrieve again before the next update, because sequences may be renumbered.

The deploy is a draft: invitations do not show to visitors until the deployment is published (publish only when the admin asks).
