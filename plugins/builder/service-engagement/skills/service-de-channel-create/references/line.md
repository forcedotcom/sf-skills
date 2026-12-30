# LINE — credentials file, token verify, request body, gotchas

`MESSAGE_TYPE=Line`. Platform key is the **LINE channel id** (numeric, from the LINE Developers
Console — not the LINE user id). Channel secret + access token go in `authDetails`.

## Keep the LINE secret and token out of the conversation

The LINE channel secret and access token are live credentials for the customer's LINE channel.
They must never pass through the conversation:

- **Don't ask the user to type or paste them**, and don't accept them if offered. Ask for the path
  to a credentials file instead (below).
- **Never print them.** Don't `cat`, `echo`, `jq .` or otherwise display the credentials file, the
  request body built from it, or any variable that holds either value.
- **Never put them on a command line.** Command-line arguments are visible to other processes and
  in shell history; pass them through files only.
- **If the user pastes either value into chat anyway**, don't repeat or use it. Tell them to
  reissue that credential in the LINE Developers Console, put the new value in the file, and
  re-run.

The Connect insert has to receive both values in `authDetails`, so the skill reads them from the
file at the moment it builds the request and deletes the request body right after the POST.

## Inputs

- `{LINE_CHANNEL_ID}` — LINE channel id. Numeric string (`^[0-9]{5,20}$`, checked in Stage 0.1).
  Sent as `messagingPlatformKey`.
- `{LINE_CREDENTIALS_FILE}` — path to a local JSON file the user creates themselves, readable only
  by them:
  ```json
  {"client_secret": "<LINE channel secret>", "access_token": "<long-lived channel access token>"}
  ```
  Tell the user how to create it, without the values ever passing through you:
  ```text
  Create a file only you can read, e.g. ~/.line-channel.json, containing:
    {"client_secret": "<channel secret>", "access_token": "<channel access token>"}
  Both values are in the LINE Developers Console → your Messaging API channel.
  Then run: chmod 600 ~/.line-channel.json
  and tell me the file path (not its contents).
  ```
- `{CHANNEL_NAME}` — optional. Defaults to `LINE_{LINE_CHANNEL_ID}` if not provided.
- `{VERIFY_TOKEN_FIRST}` — optional boolean, default `true`. When `true`, validate the token against
  LINE's public API before insert.

**Check the file without reading it out.** Before Stage 2-3, confirm it exists, isn't readable by
group or others, and has both keys as non-empty strings — printing only a yes/no:

```bash
LINE_CREDS="{LINE_CREDENTIALS_FILE}"
case "$LINE_CREDS" in "~/"*) LINE_CREDS="$HOME/${LINE_CREDS#\~/}" ;; esac  # quoted ~ does not expand
[ -f "$LINE_CREDS" ] || { echo "missing"; exit 1; }
case "$(ls -l "$LINE_CREDS" | cut -c5-10)" in ------) ;; *) echo "permissions-too-open"; exit 1 ;; esac
jq -e '(.client_secret|type=="string" and length>0) and (.access_token|type=="string" and length>0)' \
  "$LINE_CREDS" > /dev/null && echo "ok" || echo "malformed"
```

- `missing` / `malformed` → `{ok:false, kind:"line-prereq-missing", hint:"LINE credentials file not found or missing client_secret/access_token — create it as described, then re-run"}`.
- `permissions-too-open` → same kind, `hint:"LINE credentials file is readable by other users — run chmod 600 on it, then re-run"}`.

**No shell available** (for example, the skill is being run through hosted dispatch with no local
file access): don't fall back to collecting the values in chat. Emit
`{ok:false, kind:"line-prereq-missing", hint:"LINE channels need the channel secret and access token, which this skill only reads from a local file. Run it where it can read local files, or add the LINE channel in Setup → Messaging Settings."}`
and return.

## Stage 2-3: optional token preflight

If `{VERIFY_TOKEN_FIRST}` is `true`, validate the token before paying the full insert cost. This is
a **third-party** call to LINE, so it uses `curl` (not `sf api request rest`) — the LINE token is
not a Salesforce credential. Write the `Authorization` header to a private scratch file and hand
it to curl with `-H @file`, so the token never appears on the command line:

```bash
umask 077
jq -r '"Authorization: Bearer \(.access_token)"' "$LINE_CREDS" > "${SCRATCH_DIR}/line-auth-header"
HTTP_CODE=$(curl -sS -o /dev/null -w '%{http_code}' \
  -H @"${SCRATCH_DIR}/line-auth-header" \
  "https://api.line.me/v2/bot/info")
rm -f "${SCRATCH_DIR}/line-auth-header"
echo "$HTTP_CODE"
```

- HTTP 200 → token valid, proceed.
- HTTP 401 / non-200 → `{ok:false, kind:"line-token-invalid", hint:"LINE access token rejected — regenerate in LINE Developers Console, update the credentials file, and retry"}`.

Only the status code is read; the response body (bot profile) isn't needed and isn't saved.

If `VERIFY_TOKEN_FIRST=false`, skip — the Connect POST will surface a token error later, with less
clear signal.

(`${SCRATCH_DIR}` is the per-run scratch dir established in SKILL.md Stage 0.2 — under
`${outputDir}`/`${TMPDIR}`, never a bare `/tmp` path.)

## Stage 4.2: request body

Build the body with `jq`, reading the two credentials from the file, into a scratch file only the
user can read. Don't display it:

```bash
umask 077
jq -n --arg key "{LINE_CHANNEL_ID}" --arg name "{CHANNEL_NAME}" --slurpfile c "$LINE_CREDS" \
  '{messageType:"Line", platformType:"Enhanced",
    messagingPlatformKey:$key, messagingChannelName:$name,
    authDetails:{client_secret:$c[0].client_secret, access_token:$c[0].access_token}}' \
  > "${SCRATCH_DIR}/body.json"
```

Run the shared POST (SKILL.md Stage 4.2), then delete the body straight away, whatever the result:

```bash
rm -f "${SCRATCH_DIR}/body.json"
```

The body has this shape (values shown as placeholders — never render the real ones):

```json
{"messageType":"Line","platformType":"Enhanced",
 "messagingPlatformKey":"{LINE_CHANNEL_ID}",
 "messagingChannelName":"{CHANNEL_NAME}",
 "authDetails":{"client_secret":"<from file>","access_token":"<from file>"}}
```

Response classification: same as the shared table (see `connect-insert.md`), plus — on `400` whose
message contains "access token" / "channel secret" / "Line" — emit
`{ok:false, kind:"line-token-invalid", errorCode, message, hint:"LINE creds rejected — verify channel secret + access token in LINE Developers Console and update the credentials file"}`.
Report only `errorCode` and `message`; never include the request body.

## Gotchas

1. **`messagingPlatformKey` is the LINE channel id**, not the LINE user id — the numeric id shown in
   the Developers Console for the Messaging API channel.
2. **`authDetails` keys are exactly `client_secret` + `access_token`.** Don't rename them;
   `LiveMessageSetupServiceImpl.addChannel` looks for exactly those strings. The credentials file
   uses the same two key names so the `jq` mapping stays one-to-one.
3. **Long-lived vs short-lived tokens.** The Setup wizard assumes long-lived (Developers Console).
   Short-lived tokens (Channel Access Token v2.1 API) insert fine but expire, silently stopping the
   channel. Use long-lived for production.
4. **No third-party registration at activation.** Unlike WhatsApp, LINE has no `/register` call —
   `service-de-channel-activate` transitions MCU→Active without any external callout, so
   `Provisioning` is essentially invisible (~1s).
5. **`sf api request rest` manages the SF OAuth session** — no `ACCESS_TOKEN`/`INSTANCE_URL` shell
   variables. The LINE token is read from the credentials file only: into a header file for the
   Stage 2-3 verify, and into the request body for the insert. Both files are deleted after use.
6. **The credentials file is the user's to keep or delete.** The skill never writes to, copies, or
   deletes it. Suggest the user delete it once the channel is active if they don't need it again.
