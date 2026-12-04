# Dependencies

Every dependency this skill loads or runs, with the fields the SkillSentry policy (§1) asks the owner to record. The `semver` ranges in `SKILL.md` frontmatter are the versions the skill allows; "Reviewed version" is the version recorded here.

| Dependency | Purpose | Owner | Audience | Reviewed version | Who uses it |
|---|---|---|---|---|---|
| `sf` (Salesforce CLI) | Inserts and reads the `SignupRequest` record against the host org | Salesforce CLI | Developers and Trialforce admins running the skill against an entitled host org | 2.157.8 | `create_signup_request.sh`, `get_signup_request.sh` |
| `jq` | Builds the create payload and filters the read-back record, dropping `AuthCode` | Headless 360 | Same as above | 1.7.1 | `create_signup_request.sh`, `get_signup_request.sh` |
| `SignupRequest` entity (`udd-*.xml`) | The sObject the scripts create and read; field list in `signup_request_fields.md` | Signup and ISV Tools | Same as above | Not versioned; follows the host org's API version | `create_signup_request.sh`, `get_signup_request.sh` |
