---
name: platform-permission-set-generate
description: "Generates correct, deployable Salesforce permission set metadata (PermissionSet XML) with object, field, user, and app permissions. Use this skill when creating or editing permission set metadata, object permissions, field-level security (FLS), tab visibility, or deploying permission sets."
metadata:
  version: "1.0"
  domains: ["Platform"]
  minApiVersion: "60.0"
  cliTools:
    - tool: ["sf"]
      semver: ">=2.0.0"
---

## When to Use This Skill

Use when generating or editing permission set metadata, or when granting object, field, user, and app permissions.

## Step 1: Define Core Properties

Start by defining the required permission set properties:

```xml
<PermissionSet xmlns="http://soap.sforce.com/2006/04/metadata">
    <label>Display Name for Administrators</label>
    <description>Clear description of purpose and intended audience</description>
</PermissionSet>
```

**Naming conventions:**
- Use descriptive API names (e.g., `Sales_Manager_Access`)
- Build the label and API name from the request's own wording, keeping any product or feature name it uses (a request for "Agentforce surveys" gives `Agentforce Survey Creator`, not `Survey Creator`)
- Keep `<label>` to 80 characters and `<description>` to 255 characters; a longer value fails deployment with "data value too large". Summarize the purpose in one sentence rather than listing every object and class
- The API name comes from the file name (`permissionsets/Sales_Manager_Access.permissionset-meta.xml`) or, through Headless 360, from the request's `fullName`. Leave `<fullName>` out of the XML; if present, it must equal that name exactly, or the deploy fails with "fullName specified in file does not match file name"

## Step 2: Configure Object Permissions

Add CRUD permissions for standard and custom objects:

```xml
<objectPermissions>
    <allowCreate>true</allowCreate>
    <allowRead>true</allowRead>
    <allowEdit>true</allowEdit>
    <allowDelete>false</allowDelete>
    <modifyAllRecords>false</modifyAllRecords>
    <viewAllRecords>false</viewAllRecords>
    <object>Account</object>
</objectPermissions>
```

## Step 3: Set Field-Level Security

Define field permissions for sensitive or custom fields:

```xml
<fieldPermissions>
    <editable>true</editable>
    <readable>true</readable>
    <field>Account.SSN__c</field>
</fieldPermissions>
```

**Important:**
- Required fields must NEVER appear in list of field permissions. Granting field-level security on required fields is not allowed by the platform and will cause deployment failure. 
- Before adding any field, confirm from the object metadata that the field exists and is not required
- A field is required when its metadata contains `<required>true</required>`:
- Formula fields cannot be editable
- Master-detail fields are required fields on the child (detail) object

```xml
<fields>
    <fullName>FieldName__c</fullName>
    <required>true</required>
</fields>
```
- Use format `ObjectName.FieldName` for field references
- Set both readable and editable to true when the user needs edit access; editable implies readable
- If all fields should be visible, can alternatively set `<viewAllFields>true</viewAllFields>` in the object permission (read only, API 63.0 or later)
- Only grant field permissions for fields the request explicitly names. Never invent a field by pattern-matching another one mentioned in the request (e.g., a request naming `BillingAddress`/`BillingCity` is not license to also add the parallel `Shipping*` fields) — an invented field can fail deployment even when the pattern-matched name looks legitimate.

## Step 4: Grant User Permissions

Add system-level permissions for features and capabilities:

```xml
<userPermissions>
    <enabled>true</enabled>
    <name>ApiEnabled</name>
</userPermissions>
<userPermissions>
    <enabled>true</enabled>
    <name>RunReports</name>
</userPermissions>
```

**Common permissions:**
- `ApiEnabled`: API access
- `ViewSetup`: View Setup menu
- `ManageUsers`: User management
- `RunReports`: Report execution

**Security review required for:**
- `ViewAllData`: Read all records
- `ModifyAllData`: Edit all records
- `ManageUsers`: User administration

## Step 5: Configure App and Tab Visibility

Make applications and tabs visible to users:

```xml
<applicationVisibilities>
    <application>Sales_Console</application>
    <visible>true</visible>
</applicationVisibilities>
<tabSettings>
    <tab>CustomTab__c</tab>
    <visibility>Visible</visibility>
</tabSettings>
```

**Application visibility options:**
- <visible> can be true or false

**Tab visibility options:**
- `Visible`: The tab is available on the All Tabs page and appears in the visible tabs for its associated app. Can be customized.
- `Available`: The tab is available on the All Tabs page. Individual users can customize their display to make the tab visible in any app
- `None`: Not visible

**CRITICAL - Tab Naming:**
- Custom object tabs: MUST include the __c suffix (e.g., MyCustomObject__c)
- Standard object tabs: Use the object name with "standard-" prefix (e.g., standard-Account, standard-Contact)
- The tab name matches the object's API name exactly

## Step 6: Add Apex and Visualforce Access (Optional)

Grant access to custom code:

```xml
<classAccesses>
    <apexClass>CustomController</apexClass>
    <enabled>true</enabled>
</classAccesses>
<pageAccesses>
    <apexPage>CustomPage</apexPage>
    <enabled>true</enabled>
</pageAccesses>
```

## Step 7: Set License and Record Type Settings (Optional)

Specify license requirements and record type visibility:

```xml
<hasActivationRequired>false</hasActivationRequired>
<recordTypeVisibilities>
    <recordType>Account.Business</recordType>
    <visible>true</visible>
</recordTypeVisibilities>
```

- Leave out `<license>` unless the user asks for one; without it the permission set can be assigned to any user. A license can't be changed after create
- A permission set takes only `<recordType>` and `<visible>`. `<default>` belongs to profiles and fails on a permission set

## Step 8: Set Agent Access (Optional)

Enable access to Agentforce Employee Agents for users assigned to this permission set:

<agentAccesses>
    <agentName>Sales_Assistant_Agent</agentName>
    <enabled>true</enabled>
</agentAccesses>

Field requirements:
- agentName (Required): The developer name of the employee agent
- enabled (Required): Set to true to grant access, false to deny

Important:
- Agent names must match existing Agentforce Employee Agent developer names

## Validation Checklist

Before deploying, verify:
- [ ] label (80 characters or fewer) and description (255 characters or fewer) set; no `<fullName>`, or one that equals the file name
- [ ] Permissions follow least privilege
- [ ] No required fields in `<fieldPermissions>`
- [ ] No duplicate permissions
- [ ] No lengthy comments
- [ ] If editing an existing permission set: current definition retrieved/read from the org first, removals diffed and confirmed by the user, permission counts recorded for the after-deploy comparison

## What Causes Deployment Failure

- **Field permissions on required fields:** Any required field in `<fieldPermissions>` fails deployment. Required fields cannot have FLS; omit them entirely. Always confirm from object/field metadata that a field exists and is not required—never assume.
- **Label or description too long:** a `<label>` over 80 characters or a `<description>` over 255 characters fails with "data value too large".
- **Incorrect API names:** Using the wrong name or missing suffixes (e.g. missing `__c` for custom objects, fields, tabs) cause failure.
- **Invented fields:** A field permission for a field that doesn't exist on the object (including a plausible-looking one pattern-matched from another field in the request) fails deployment. Only grant field permissions for fields the request actually names.
- **Missing permission dependencies:** Some user permissions (e.g. `ModifyAllData`) fail to deploy unless their dependent permissions are also enabled. Do not add unrequested user permissions to work around a dependency error — escalate org-wide or administrative requests for security review instead.

## Deploying to a Connected Org

- **File only**: when the user asks only for the permission set file, write `permissionsets/<Name>.permissionset-meta.xml` and make no org calls
- **Salesforce CLI**: in a local Salesforce DX project, save the file as `force-app/main/default/permissionsets/<Name>.permissionset-meta.xml` and run `sf project deploy start --source-dir <path> --dry-run` first, then without `--dry-run`. **Editing an existing permission set? Retrieve it from the org first** (`sf project retrieve start --metadata PermissionSet:<Name>`): a deploy replaces the permission set wholesale, so any permission your file omits is removed, and `--dry-run` does not report those removals. Never treat a local file as the org's current definition — diff the file you are about to deploy against the retrieved one, list every permission that would be removed, and deploy only after the user confirms those removals. Record the permission counts (object, field, user, and other permissions) before deploying, then retrieve again afterwards and compare counts: a drop you did not intend means permissions were wiped — restore them from the retrieved copy
- **Headless 360**: there is no CLI. Make these calls through dispatch, each with `skillId` set to `platform-permission-set-generate`. SOQL goes in the `q` query parameter.

| Operation | Method and path | Request |
|---|---|---|
| List editable permission sets | `GET /services/data/v67.0/tooling/query` | `q=SELECT Id, Name, Label, Description FROM PermissionSet WHERE IsOwnedByProfile = false AND IsCustom = true AND NamespacePrefix = null AND Type IN ('Regular', 'Session') ORDER BY Label` |
| Find a permission set by name or label | `GET /services/data/v67.0/tooling/query` | `q=SELECT Id, Name, Label, Type, IsCustom, NamespacePrefix FROM PermissionSet WHERE IsOwnedByProfile = false AND Type IN ('Regular', 'Session') AND (Name = '<API name>' OR Label = '<label>')` |
| Read a permission set | `GET /headless/metadata` | `type=PermissionSet&fullName=<API name>` |
| Check the named fields | `GET /services/data/v67.0/query` | `q=SELECT QualifiedApiName, IsPermissionable, IsCalculated FROM EntityParticle WHERE EntityDefinition.QualifiedApiName = '<Object>' AND QualifiedApiName IN ('<Field>', ...)` |
| Describe an object (fallback) | `GET /services/data/v67.0/sobjects/<Object>/describe` | none |
| Check referenced components | `GET /services/data/v67.0/query` | `q=SELECT Name FROM ApexClass WHERE Name IN (...)`; likewise `ApexPage`, `RecordType` (`DeveloperName`, `SobjectType`) and `BotDefinition` (`DeveloperName`) |
| Check referenced apps | `GET /headless/metadata` | `type=CustomApplication&fullName=<app>`, for example `standard__Sales`; a 404 means the app doesn't exist |
| Create a permission set | `POST /headless/metadata` | body `{"type": "PermissionSet", "fullName": "<API name>", "xmlRep": "<XML>"}` |
| Update a permission set | `PUT /headless/metadata` | same body, with the full XML from the read |
| Verify the save | `GET /headless/metadata` | `type=PermissionSet&fullName=<API name>` |

- **Headless 360 requests**: the `/headless/metadata` body is a JSON object, never a string. The request's `fullName` names the permission set, so leave `<fullName>` out of the `xmlRep`. On every dispatch call pass this skill's id, `platform-permission-set-generate`, as the `skillId` argument of the dispatch tool call, even when the fields, objects or apps being granted were created by another skill. Don't put `skillId` in the request body or the path
- **Pick or find the permission set**: to add access to an existing one the user hasn't named, list the editable ones and offer them as a numbered list; to check a name, find it by name or label. Salesforce-managed and packaged permission sets (`IsCustom` false, or a namespace such as `force`) and the `Group` rows behind permission set groups cannot be edited
- **Check before you save**: check only the named fields, and fall back to the much larger object describe only if that query fails. Leave out fields with no row or with `IsPermissionable` false (required and master-detail fields), and never make an `IsCalculated` (formula) field editable. Check referenced Apex classes, Visualforce pages, record types, agents and apps by name; leave out any that don't exist and say so
- **Preview, then save**: show the XML and a plain-language summary of the access it grants, and save only after the user confirms. `ViewAllData`, `ModifyAllData` and `ManageUsers` need explicit confirmation
- **Updating an existing permission set**: read its current definition first (the Read a permission set call above) and send back the full XML with your changes; the save replaces it wholesale, so any permission your XML omits is removed — never drop permissions the user didn't ask to change, and never treat a local file as the org's current definition. Diff your XML against the definition you read, list every permission that would be removed, and save only after the user confirms those removals. Record the permission counts (object, field, user, and other permissions) before saving. The license can't change after create
- **Verify**: read the permission set back, compare its permission counts (object, field, user, and other permissions) against the counts from before the save, and report success only when every requested permission is present with the values you sent and no count dropped unexpectedly. A field permission also needs its object's `<objectPermissions>` entry to take effect, so check that entry is present for every object whose fields you granted. If a count dropped, permissions were wiped — restore them from the definition you read before saving. The read-back can include elements you didn't send, such as `false` defaults; those are not a failure
- **Errors**: `DUPLICATE_VALUE` means the name exists or an earlier save landed; read it back and update. A 500 or a timeout can still mean it saved, so read it back before retrying. `METADATA_CRUD_ERROR` "Missing org permissions for FileBasedMetadataDao" means the org lacks the FileBasedMetadataCrud entitlement. On any other failure, show the error and what you were about to save, fix the XML if the error points to it, and otherwise route the admin to Setup > Permission Sets. In Headless 360, don't fall back to the Salesforce CLI
