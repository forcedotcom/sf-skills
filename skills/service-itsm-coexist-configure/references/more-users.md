# Step 15: More users (optional) — full walkthrough

Reference for the "Step 15: More users (optional)" block in SKILL.md.

This step is normally invoked inline from
[`servicenow-connection.md#step-5c-externalcredential-namedcredential-permissionset`](servicenow-connection.md#step-5c-externalcredential-namedcredential-permissionset)
right after the admin is assigned to `ServiceNow_OAuth_Per_User_Access`, but
it is also the end-of-run entry point if the runner wants to add more users
later.

Ask: "Add more users (UEL / employees) to the principal permission set? If
yes, share their email addresses (comma-separated)." If the runner says no
or gives an empty list, skip the rest of this step.

For each email the runner provides (don't batch the queries — keep errors
per-email so the loop keeps going if one email is bad):

## 1. Look up the user by email

User records do not have a unique index on email, so query and expect zero
or one match:

```bash
sf data query -o "$ORG" --json \
  -q "SELECT Id, Username, Email, IsActive, Profile.UserLicense.Name FROM User WHERE Email='<email>' AND IsActive=true"
```

- **Zero records** → tell the runner "User `<email>` does not exist in this
  org — skipping." and move on to the next email. Don't fail the whole step,
  don't try to create the User (user provisioning is out of scope and has
  licensing side effects).
- **More than one active record** → tell the runner all matching usernames
  and ask which one they meant; skip until they clarify. (Shared-email
  accounts exist on some orgs.)
- **One record** → continue.

## 2. Skip if already assigned

Check for an existing assignment before creating one — the create call
errors `DUPLICATE_VALUE` otherwise, which is noisy:

```bash
PS_ID=$(sf data query -o "$ORG" --json \
  -q "SELECT Id FROM PermissionSet WHERE Name='ServiceNow_OAuth_Per_User_Access'" | jq -r '.result.records[0].Id')
EXISTING=$(sf data query -o "$ORG" --json \
  -q "SELECT Id FROM PermissionSetAssignment WHERE AssigneeId='<userId>' AND PermissionSetId='$PS_ID'" | jq -r '.result.records | length')
```

If `EXISTING > 0`, tell the runner "User `<email>` is already assigned —
skipping." and move on.

## 3. Assign

Prefer `sf data create record` over `sf org assign permset -n ... -b <username>` —
the latter requires the target user's username (not email) and prints a
friendlier error that's harder to parse:

```bash
sf data create record -o "$ORG" -s PermissionSetAssignment \
  -v "AssigneeId=<userId> PermissionSetId=$PS_ID" --json
```

## 4. UEL users only

If the user's `Profile.UserLicense.Name` indicates a UEL license (currently
"Agentforce Employees" and related — the string is label-driven and may
change, so include a note for the runner to verify): also enable **API
Enabled** and **Allow OAuth for Employees** on the user record. `API
Enabled` lives on the Profile, not the User, so unless the UEL has its own
Profile with API Enabled already set you cannot flip it per-user through the
API; tell the runner they'll need to clone the UEL profile in Setup and
toggle it there, and link them to the Setup page.

## 5. First-time Allow Access

Each user does their own Allow Access the first time they hit the agent
(through the portal); until they do, the agent shows a sign-in link. Tell
the runner: "User `<email>` is assigned. They'll be prompted to grant
ServiceNow access the first time they use the agent through the Employee
Portal (`<siteUrl>`)."

## End-of-loop summary

At the end of the loop, print a short summary: how many were added, how many
were already assigned, and how many didn't exist (with their emails). Don't
re-run the authentication status check — the new assignees won't be
`Configured` until they each do Allow Access themselves, and polling that
here would be misleading.
