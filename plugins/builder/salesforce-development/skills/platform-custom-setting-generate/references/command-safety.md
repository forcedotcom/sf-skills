# Value-command safety rules

Apply every rule below before presenting any `sf data create record` command. `SKILL.md` carries the core
rule (never interpolate user-provided values into shell arguments); this file holds the detail.

## Quoting

- Put the whole `--values` argument in **single** quotes, and double-quote any inner value that has a space
  (`--values 'Environment_Label__c="org default"'`).
- Reject (do not escape) any value containing `'`, `"`, a backtick, `$`, `\`, or a newline, and ask the user
  for a different value or to run the write themselves in the org.
- Plain numbers, booleans, and Ids need no inner quotes.

## Identifiers

- Check that `--sobject` and every field name match `^[A-Za-z][A-Za-z0-9_]*__c$` (or `Name` /
  `SetupOwnerId`); otherwise stop.
- In the Profile lookup, the name sits inside a SOQL string literal inside a double-quoted shell argument:
  reject any name containing `"`, a backtick, `$`, `\`, or a newline, and escape each `'` as `\'`. Use an Id
  only if it matches `^[A-Za-z0-9]{15}([A-Za-z0-9]{3})?$`.

## Production check

Before presenting any write command, check whether the org is production with
`sf data query --query "SELECT IsSandbox, OrganizationType FROM Organization" --target-org <alias> --json`
(`IsSandbox` false and not a Developer Edition means production). If it is, say so and get explicit user
confirmation before presenting the command as ready to run. Never run `sf org display` for this: its output
includes the access token. With no org connected, label the command unverified and tell the user to confirm
the target org before running it.
