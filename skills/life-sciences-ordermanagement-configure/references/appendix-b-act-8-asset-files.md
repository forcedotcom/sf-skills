<!-- Part of the life-sciences-ordermanagement-configure skill. Start at ../SKILL.md. -->

## Appendix B — Act 8 asset files

The six metadata files Act 8 uses. They are copies of platform templates that cannot be read or cloned by API, so they ship inside this runbook. The three flows and `Generate_Quote_Flow` go to the admin as a hand-off (`Flow` is not writable on `/headless/metadata`); the notification type and the FlexiPage are written with `/headless/metadata` (`POST` or `PUT`, one call each). **Do not use them unchanged** and do not retype them: extract them with the script below, then apply the substitution in the table to the copy that is written or handed off.

| File | Step | Before writing or handing off |
| :-- | :-- | :-- |
| `LSC_Quote_Lock_and_Unlock_Approval_Process.flow-meta.xml` | 8.21a | Replace every `<NOTIFY_ADMIN_USER>` (3 places) with the chosen admin username. The hand-off copy must contain no `<NOTIFY_ADMIN_USER>` text |
| `LSC_Quote_Notifications_for_Lock_and_Unlock.flow-meta.xml` | 8.21a | None |
| `LSC_Quote_Set_Status_In_Review.flow-meta.xml` | 8.21a | None |
| `Notification_when_Quote_is_locked_and_Unlocked.notiftype-meta.xml` | 8.21a | None |
| `lsc4ce_Quote_Document.flexipage-meta.xml` | 8.23 | Write only after the 8.22 signature type value exists |
| `Generate_Quote_Flow.flow-meta.xml` | 8.24 | None (same flow logic as the inline copy in 8.24; the asset adds element descriptions and layout coordinates). After the admin imports it, read back the Flow version `Status`: it must be `Draft`, not `InvalidDraft` |

All flows are `Draft`; 8.21b and 8.24 activate them. The approver is resolved from the quote owner's manager, so no other username is needed.

**Extraction script.** Save this block as `<run>/artifacts/a08-extract.py` and run `python3 <run>/artifacts/a08-extract.py "<thread file>" <run>/artifacts/a08`. It finds each `<!-- asset: … -->` marker, writes the XML block that follows it, and checks the SHA-256. Expected output: `extracted 6 files`. Any other result is `ASSETS_MISSING` (Act 8 pre-check). If no shell is available, write each file from its block below byte for byte (the block content plus one trailing newline) and check its SHA-256 in the agent.

```python
import hashlib, pathlib, re, sys
thread, out = sys.argv[1], pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
lines = open(thread, encoding="utf-8").read().split("\n")
pat = re.compile(r"^<!-- asset: (\S+) sha256=([0-9a-f]{64}) -->$"); n = 0
for i, l in enumerate(lines):
    m = pat.match(l)
    if not m: continue
    if lines[i + 1] != "```xml": sys.exit(f"ASSETS_MISSING: no xml block after {m[1]}")
    j = lines.index("```", i + 2)
    data = ("\n".join(lines[i + 2:j]) + "\n").encode("utf-8")
    if hashlib.sha256(data).hexdigest() != m[2]: sys.exit(f"ASSETS_MISSING: checksum mismatch {m[1]}")
    (out / m[1]).write_bytes(data); n += 1
if n != 6: sys.exit(f"ASSETS_MISSING: found {n} of 6")
print(f"extracted {n} files to {out}")
```

### LSC_Quote_Lock_and_Unlock_Approval_Process.flow-meta.xml

<!-- asset: LSC_Quote_Lock_and_Unlock_Approval_Process.flow-meta.xml sha256=88e6de99b84e60eea77e5f5422425e980ce061181b5c988cd886d62fb92caab5 -->
```xml
<?xml version="1.0" encoding="UTF-8"?>
<Flow xmlns="http://soap.sforce.com/2006/04/metadata" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
    <apiVersion>62.0</apiVersion>
    <areMetricsLoggedToDataCloud>false</areMetricsLoggedToDataCloud>
    <decisions>
        <description>Quote is Approved or Rejected for Unlock</description>
        <name>Quote_Approved_or_Rejected_for_Unlock</name>
        <label>Quote Approved or Rejected for Unlock?</label>
        <locationX>314</locationX>
        <locationY>503</locationY>
        <defaultConnectorLabel>Default Outcome</defaultConnectorLabel>
        <rules>
            <name>is_Quote_Approved_for_Unlock_by_Approver</name>
            <conditionLogic>and</conditionLogic>
            <conditions>
                <leftValueReference>Pending_for_Manager_Approval_for_Unlock.Outputs.approvalDecision</leftValueReference>
                <operator>EqualTo</operator>
                <rightValue>
                    <stringValue>Approve</stringValue>
                </rightValue>
            </conditions>
            <connector>
                <targetReference>Send_Approval_Notifications</targetReference>
            </connector>
            <label>is Quote Approved for Unlock by Approver</label>
        </rules>
        <rules>
            <name>is_Quote_Rejected_for_Unlock_by_Approver</name>
            <conditionLogic>and</conditionLogic>
            <conditions>
                <leftValueReference>Pending_for_Manager_Approval_for_Unlock.Outputs.approvalDecision</leftValueReference>
                <operator>EqualTo</operator>
                <rightValue>
                    <stringValue>Reject</stringValue>
                </rightValue>
            </conditions>
            <connector>
                <targetReference>Send_Rejection_Notification</targetReference>
            </connector>
            <label>is Quote Rejected for Unlock by Approver</label>
        </rules>
    </decisions>
    <decisions>
        <description>Determines whether to trigger the unlock approval process or send a lock notification, based on the quote status</description>
        <name>Route_Lock_or_Unlock_Path</name>
        <label>Route Lock or Unlock Path</label>
        <locationX>710</locationX>
        <locationY>287</locationY>
        <defaultConnectorLabel>Default Outcome</defaultConnectorLabel>
        <rules>
            <name>Is_Quote_Submitted_for_Unlock_and_Approval</name>
            <conditionLogic>and</conditionLogic>
            <conditions>
                <leftValueReference>$Record.Status</leftValueReference>
                <operator>EqualTo</operator>
                <rightValue>
                    <stringValue>Request for Unlock</stringValue>
                </rightValue>
            </conditions>
            <connector>
                <targetReference>Send_for_Manager_approval</targetReference>
            </connector>
            <label>Is Quote Submitted for Unlock and Approval?</label>
        </rules>
        <rules>
            <name>Is_Quote_Submitted_for_Lock</name>
            <conditionLogic>and</conditionLogic>
            <conditions>
                <leftValueReference>$Record.Status</leftValueReference>
                <operator>EqualTo</operator>
                <rightValue>
                    <stringValue>Submitted</stringValue>
                </rightValue>
            </conditions>
            <connector>
                <targetReference>Send_Notifications_When_Quote_is_Locked_Stage</targetReference>
            </connector>
            <label>Is Quote Submitted for Lock?</label>
        </rules>
    </decisions>
    <description>Unlocks locked quotes via the approval process for LSC, including notifications to the quote owner and approver.</description>
    <environments>Default</environments>
    <formulas>
        <name>approver</name>
        <dataType>String</dataType>
        <expression>{!$Record.Owner:User.Manager.Username}</expression>
    </formulas>
    <interviewLabel>LSC Quote Lock and Unlock Approval Process {!$Flow.CurrentDateTime}</interviewLabel>
    <label>LSC Quote Lock and Unlock Approval Process</label>
    <orchestratedStages>
        <name>Send_Approval_Notifications</name>
        <label>Send Approval Notifications</label>
        <locationX>50</locationX>
        <locationY>611</locationY>
        <exitConditionLogic>and</exitConditionLogic>
        <stageSteps>
            <description>Notifications will be sent to the quote owner when Quote is approved by Approver for Unlock</description>
            <name>Send_Approved_Notifications</name>
            <actionName>LSC_Quote_Notifications_for_Lock_and_Unlock</actionName>
            <actionType>stepBackground</actionType>
            <assignees>
                <assignee>
                    <stringValue><NOTIFY_ADMIN_USER></stringValue>
                </assignee>
                <assigneeType>User</assigneeType>
            </assignees>
            <canAssigneeEdit>false</canAssigneeEdit>
            <debugSimulateStep>false</debugSimulateStep>
            <entryConditionLogic>and</entryConditionLogic>
            <exitConditionLogic>and</exitConditionLogic>
            <inputParameters>
                <name>ApprovalDecision</name>
                <value>
                    <elementReference>Pending_for_Manager_Approval_for_Unlock.Outputs.approvalDecision</elementReference>
                </value>
            </inputParameters>
            <inputParameters>
                <name>QuoteApprovedorRejectedReason</name>
                <value>
                    <elementReference>Pending_for_Manager_Approval_for_Unlock.Outputs.approvalComments</elementReference>
                </value>
            </inputParameters>
            <inputParameters>
                <name>QuoteId</name>
                <value>
                    <elementReference>$Record.Id</elementReference>
                </value>
            </inputParameters>
            <label>Send Approved Notifications</label>
            <requiresAsyncProcessing>false</requiresAsyncProcessing>
            <runAsUser>true</runAsUser>
            <shouldLock>false</shouldLock>
            <stepSubtype>BackgroundStep</stepSubtype>
        </stageSteps>
    </orchestratedStages>
    <orchestratedStages>
        <description>Quote will send to the Manager Approval for Unlock</description>
        <name>Send_for_Manager_approval</name>
        <label>Send for Manager approval</label>
        <locationX>314</locationX>
        <locationY>395</locationY>
        <connector>
            <targetReference>Quote_Approved_or_Rejected_for_Unlock</targetReference>
        </connector>
        <exitConditionLogic>and</exitConditionLogic>
        <stageSteps>
            <description>Approval Process for Manager Approval for Quote Unlock</description>
            <name>Pending_for_Manager_Approval_for_Unlock</name>
            <actionName>standard_approvals__EvaluateApproval</actionName>
            <actionType>stepApproval</actionType>
            <assignees>
                <assignee>
                    <elementReference>approver</elementReference>
                </assignee>
                <assigneeType>Resource</assigneeType>
            </assignees>
            <canAssigneeEdit>false</canAssigneeEdit>
            <debugSimulateStep>false</debugSimulateStep>
            <entryConditionLogic>and</entryConditionLogic>
            <exitConditionLogic>and</exitConditionLogic>
            <inputParameters>
                <name>ActionInput__RecordId</name>
                <value>
                    <elementReference>$Record.Id</elementReference>
                </value>
            </inputParameters>
            <label>Pending for Manager Approval for Unlock</label>
            <outputConfigParams>
                <name>approvalComments</name>
                <value xsi:nil="true"/>
            </outputConfigParams>
            <outputConfigParams>
                <name>approvalDecision</name>
                <value xsi:nil="true"/>
            </outputConfigParams>
            <requiresAsyncProcessing>false</requiresAsyncProcessing>
            <runAsUser>false</runAsUser>
            <shouldLock>false</shouldLock>
            <stepSubtype>ApprovalStep</stepSubtype>
        </stageSteps>
        <stageSteps>
            <description>Notifications will be sent to the quote owner and approver about the approval Submission.</description>
            <name>Send_Notifications</name>
            <actionName>LSC_Quote_Notifications_for_Lock_and_Unlock</actionName>
            <actionType>stepBackground</actionType>
            <assignees>
                <assignee>
                    <stringValue><NOTIFY_ADMIN_USER></stringValue>
                </assignee>
                <assigneeType>User</assigneeType>
            </assignees>
            <canAssigneeEdit>false</canAssigneeEdit>
            <debugSimulateStep>false</debugSimulateStep>
            <entryConditionLogic>and</entryConditionLogic>
            <exitConditionLogic>and</exitConditionLogic>
            <inputParameters>
                <name>QuoteId</name>
                <value>
                    <elementReference>$Record.Id</elementReference>
                </value>
            </inputParameters>
            <label>Send Notifications</label>
            <requiresAsyncProcessing>false</requiresAsyncProcessing>
            <runAsUser>true</runAsUser>
            <shouldLock>false</shouldLock>
            <stepSubtype>BackgroundStep</stepSubtype>
        </stageSteps>
        <stageSteps>
            <description>Sets the quote status to In Review after the unlock-request notification has been sent (Steel Thread 8.21, custom In Review stage).</description>
            <name>Set_Status_In_Review</name>
            <actionName>LSC_Quote_Set_Status_In_Review</actionName>
            <actionType>stepBackground</actionType>
            <canAssigneeEdit>false</canAssigneeEdit>
            <debugSimulateStep>false</debugSimulateStep>
            <entryConditionLogic>and</entryConditionLogic>
            <entryConditions>
                <leftValueReference>Send_Notifications.Status</leftValueReference>
                <operator>EqualTo</operator>
                <rightValue>
                    <stringValue>Completed</stringValue>
                </rightValue>
            </entryConditions>
            <exitConditionLogic>and</exitConditionLogic>
            <inputParameters>
                <name>QuoteId</name>
                <value>
                    <elementReference>$Record.Id</elementReference>
                </value>
            </inputParameters>
            <label>Set Status In Review</label>
            <requiresAsyncProcessing>false</requiresAsyncProcessing>
            <runAsUser>false</runAsUser>
            <shouldLock>false</shouldLock>
            <stepSubtype>BackgroundStep</stepSubtype>
        </stageSteps>
    </orchestratedStages>
    <orchestratedStages>
        <description>Notifications will be sent to the quote owner When Quote Locked</description>
        <name>Send_Notifications_When_Quote_is_Locked_Stage</name>
        <label>Send Notifications When Quote is Locked Stage</label>
        <locationX>842</locationX>
        <locationY>395</locationY>
        <exitConditionLogic>and</exitConditionLogic>
        <stageSteps>
            <description>Notifications will be sent to the quote owner When Quote Locked</description>
            <name>Send_Notifications_When_Quote_is_Locked</name>
            <actionName>LSC_Quote_Notifications_for_Lock_and_Unlock</actionName>
            <actionType>stepBackground</actionType>
            <canAssigneeEdit>false</canAssigneeEdit>
            <debugSimulateStep>false</debugSimulateStep>
            <entryConditionLogic>and</entryConditionLogic>
            <exitConditionLogic>and</exitConditionLogic>
            <inputParameters>
                <name>QuoteId</name>
                <value>
                    <elementReference>$Record.Id</elementReference>
                </value>
            </inputParameters>
            <label>Send Notifications When Quote is Locked</label>
            <requiresAsyncProcessing>false</requiresAsyncProcessing>
            <runAsUser>false</runAsUser>
            <shouldLock>false</shouldLock>
            <stepSubtype>BackgroundStep</stepSubtype>
        </stageSteps>
    </orchestratedStages>
    <orchestratedStages>
        <name>Send_Rejection_Notification</name>
        <label>Send Rejection Notification</label>
        <locationX>314</locationX>
        <locationY>611</locationY>
        <exitConditionLogic>and</exitConditionLogic>
        <stageSteps>
            <description>Notifications will be sent to the quote owner when Quote is rejected by Approver for Unlock</description>
            <name>Send_Rejected_Notifications</name>
            <actionName>LSC_Quote_Notifications_for_Lock_and_Unlock</actionName>
            <actionType>stepBackground</actionType>
            <assignees>
                <assignee>
                    <stringValue><NOTIFY_ADMIN_USER></stringValue>
                </assignee>
                <assigneeType>User</assigneeType>
            </assignees>
            <canAssigneeEdit>false</canAssigneeEdit>
            <debugSimulateStep>false</debugSimulateStep>
            <entryConditionLogic>and</entryConditionLogic>
            <exitConditionLogic>and</exitConditionLogic>
            <inputParameters>
                <name>ApprovalDecision</name>
                <value>
                    <elementReference>Pending_for_Manager_Approval_for_Unlock.Outputs.approvalDecision</elementReference>
                </value>
            </inputParameters>
            <inputParameters>
                <name>QuoteApprovedorRejectedReason</name>
                <value>
                    <elementReference>Pending_for_Manager_Approval_for_Unlock.Outputs.approvalComments</elementReference>
                </value>
            </inputParameters>
            <inputParameters>
                <name>QuoteId</name>
                <value>
                    <elementReference>$Record.Id</elementReference>
                </value>
            </inputParameters>
            <label>Send Rejected Notifications</label>
            <requiresAsyncProcessing>false</requiresAsyncProcessing>
            <runAsUser>true</runAsUser>
            <shouldLock>false</shouldLock>
            <stepSubtype>BackgroundStep</stepSubtype>
        </stageSteps>
    </orchestratedStages>
    <processMetadataValues>
        <name>BuilderType</name>
        <value>
            <stringValue>LightningFlowBuilder</stringValue>
        </value>
    </processMetadataValues>
    <processMetadataValues>
        <name>CanvasMode</name>
        <value>
            <stringValue>AUTO_LAYOUT_CANVAS</stringValue>
        </value>
    </processMetadataValues>
    <processMetadataValues>
        <name>OriginBuilderType</name>
        <value>
            <stringValue>LightningFlowBuilder</stringValue>
        </value>
    </processMetadataValues>
    <processType>ApprovalWorkflow</processType>
    <runInMode>SystemModeWithoutSharing</runInMode>
    <start>
        <locationX>584</locationX>
        <locationY>0</locationY>
        <connector>
            <targetReference>Route_Lock_or_Unlock_Path</targetReference>
        </connector>
        <filterFormula>ISCHANGED({!$Record.Status}) || ISNEW()</filterFormula>
        <object>Quote</object>
        <recordTriggerType>CreateAndUpdate</recordTriggerType>
        <triggerType>RecordAfterSave</triggerType>
    </start>
    <status>Draft</status>
</Flow>
```

### LSC_Quote_Notifications_for_Lock_and_Unlock.flow-meta.xml

<!-- asset: LSC_Quote_Notifications_for_Lock_and_Unlock.flow-meta.xml sha256=44f4e1504166cc726cb42363d9f1edb83969f635e567e2e0b1bace471757fc5a -->
```xml
<?xml version="1.0" encoding="UTF-8"?>
<Flow xmlns="http://soap.sforce.com/2006/04/metadata">
    <actionCalls>
        <description>Sends a custom web notification to the Approver when the quote is submitted for the &quot;Unlock&quot; via Approval Process</description>
        <name>Notify_Approver_via_Custom_Notification_When_Quote_is_Submitted_for_Unlock</name>
        <label>Notify Approver via Custom Notification When Quote is Submitted for Unlock</label>
        <locationX>842</locationX>
        <locationY>890</locationY>
        <actionName>customNotificationAction</actionName>
        <actionType>customNotificationAction</actionType>
        <connector>
            <targetReference>Send_Email_Notification_to_Approver_When_Quote_is_submitted_for_Unlock</targetReference>
        </connector>
        <flowTransactionModel>CurrentTransaction</flowTransactionModel>
        <inputParameters>
            <name>customNotifTypeId</name>
            <value>
                <elementReference>get_custom_Notification.Id</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <inputParameters>
            <name>recipientIds</name>
            <value>
                <elementReference>approversToReceiveNotifications</elementReference>
            </value>
        </inputParameters>
        <inputParameters>
            <name>title</name>
            <value>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
                <stringValue>Hi, {!getQuotes.Owner:User.Manager.LastName},</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>body</name>
            <value>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
                <stringValue>You have an approval request for quote {!getQuotes.Name}. Open the record and approve or reject it from the Work Guide.</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>targetId</name>
            <value>
                <elementReference>getQuotes.Id</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <nameSegment>customNotificationAction</nameSegment>
        <offset>0</offset>
    </actionCalls>
    <actionCalls>
        <description>Sends a custom web notification to the quote owner when the quote is approved by the Approver for Unlock</description>
        <name>Notify_Quote_Owner_via_Custom_Notification_Alert_When_Quote_is_Approved</name>
        <label>Notify Quote Owner via Custom Notification Alert When Quote is Approved</label>
        <locationX>314</locationX>
        <locationY>890</locationY>
        <actionName>customNotificationAction</actionName>
        <actionType>customNotificationAction</actionType>
        <connector>
            <targetReference>Send_Email_Notification_to_Quote_Owner_When_Quote_is_Approved</targetReference>
        </connector>
        <flowTransactionModel>CurrentTransaction</flowTransactionModel>
        <inputParameters>
            <name>customNotifTypeId</name>
            <value>
                <elementReference>get_custom_Notification.Id</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <inputParameters>
            <name>recipientIds</name>
            <value>
                <elementReference>ownersToReceiveNotifications</elementReference>
            </value>
        </inputParameters>
        <inputParameters>
            <name>title</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>Hi {!getQuotes.Owner:User.LastName}</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>body</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>  Your quote {!getQuotes.Name} has been approved by {!getQuotes.Owner:User.Manager.FirstName} {!getQuotes.Owner:User.Manager.LastName}.      Approver note: {!QuoteApprovedorRejectedReason}</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>targetId</name>
            <value>
                <elementReference>getQuotes.Id</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <nameSegment>customNotificationAction</nameSegment>
        <offset>0</offset>
    </actionCalls>
    <actionCalls>
        <description>Sends a custom web notification to the quote owner when the quote is locked.</description>
        <name>Notify_Quote_Owner_via_Custom_Notification_Alert_When_Quote_is_Locked</name>
        <label>Notify Quote Owner via Custom Notification Alert When Quote is Locked</label>
        <locationX>50</locationX>
        <locationY>782</locationY>
        <actionName>customNotificationAction</actionName>
        <actionType>customNotificationAction</actionType>
        <connector>
            <targetReference>Send_Email_Notification_to_Quote_Owner_When_Quote_is_Locked</targetReference>
        </connector>
        <flowTransactionModel>CurrentTransaction</flowTransactionModel>
        <inputParameters>
            <name>customNotifTypeId</name>
            <value>
                <elementReference>get_custom_Notification.Id</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <inputParameters>
            <name>recipientIds</name>
            <value>
                <elementReference>ownersToReceiveNotifications</elementReference>
            </value>
        </inputParameters>
        <inputParameters>
            <name>title</name>
            <value>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
                <stringValue>Hi {!getQuotes.Owner:User.LastName}</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>body</name>
            <value>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
                <stringValue>The submitted quote {!getQuotes.Name} is currently locked and cannot be edited. To unlock it, click &quot;Request for Unlock&quot;.</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>targetId</name>
            <value>
                <elementReference>getQuotes.Id</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <nameSegment>customNotificationAction</nameSegment>
        <offset>0</offset>
    </actionCalls>
    <actionCalls>
        <description>Sends a custom web notification to the quote owner when the quote is rejected by the Approver for Unlock</description>
        <name>Notify_Quote_Owner_via_Custom_Notification_Alert_When_Quote_Is_Rejected</name>
        <label>Notify Quote Owner via Custom Notification Alert When Quote Is Rejected</label>
        <locationX>578</locationX>
        <locationY>890</locationY>
        <actionName>customNotificationAction</actionName>
        <actionType>customNotificationAction</actionType>
        <connector>
            <targetReference>Send_Email_Notification_to_Quote_Owner_When_Quote_is_Rejected</targetReference>
        </connector>
        <flowTransactionModel>CurrentTransaction</flowTransactionModel>
        <inputParameters>
            <name>customNotifTypeId</name>
            <value>
                <elementReference>get_custom_Notification.Id</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <inputParameters>
            <name>recipientIds</name>
            <value>
                <elementReference>ownersToReceiveNotifications</elementReference>
            </value>
        </inputParameters>
        <inputParameters>
            <name>title</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>Hi {!getQuotes.Owner:User.LastName}</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>body</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>Your quote {!getQuotes.Name} has been rejected by {!getQuotes.Owner:User.Manager.FirstName} {!getQuotes.Owner:User.Manager.LastName}.  Reason: {!QuoteApprovedorRejectedReason}</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>targetId</name>
            <value>
                <elementReference>getQuotes.Id</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <nameSegment>customNotificationAction</nameSegment>
        <offset>0</offset>
    </actionCalls>
    <actionCalls>
        <description>Sends a custom web notification to the quote owner when the quote is submitted for &quot;Unlock&quot; Approval Process</description>
        <name>Notify_Quote_Owner_via_Custom_Notification_When_Quote_Is_Submitted_for_Unlock</name>
        <label>Notify Quote Owner via Custom Notification When Quote Is Submitted for Unlock</label>
        <locationX>842</locationX>
        <locationY>782</locationY>
        <actionName>customNotificationAction</actionName>
        <actionType>customNotificationAction</actionType>
        <connector>
            <targetReference>Notify_Approver_via_Custom_Notification_When_Quote_is_Submitted_for_Unlock</targetReference>
        </connector>
        <flowTransactionModel>CurrentTransaction</flowTransactionModel>
        <inputParameters>
            <name>customNotifTypeId</name>
            <value>
                <elementReference>get_custom_Notification.Id</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <inputParameters>
            <name>recipientIds</name>
            <value>
                <elementReference>ownersToReceiveNotifications</elementReference>
            </value>
        </inputParameters>
        <inputParameters>
            <name>title</name>
            <value>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
                <stringValue>Hi {!getQuotes.Owner:User.LastName}</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>body</name>
            <value>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
                <stringValue>You have submitted quote {!getQuotes.Name} for approval. It is now pending with {!getQuotes.Owner:User.Manager.FirstName} {!getQuotes.Owner:User.Manager.LastName}.</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>targetId</name>
            <value>
                <elementReference>getQuotes.Id</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <nameSegment>customNotificationAction</nameSegment>
        <offset>0</offset>
    </actionCalls>
    <actionCalls>
        <description>Sends an approval email notification to the Approver when the quote is submitted for Unlock via Approval process.</description>
        <name>Send_Email_Notification_to_Approver_When_Quote_is_submitted_for_Unlock</name>
        <label>Send Email Notification to Approver When Quote is submitted for Unlock</label>
        <locationX>842</locationX>
        <locationY>998</locationY>
        <actionName>emailSimple</actionName>
        <actionType>emailSimple</actionType>
        <connector>
            <targetReference>Send_Email_Notification_to_Quote_Owner_When_Quote_is_Submitted_for_Unlock</targetReference>
        </connector>
        <flowTransactionModel>CurrentTransaction</flowTransactionModel>
        <inputParameters>
            <name>recipientAddresses</name>
            <value>
                <collectionElements>
                    <elementReference>approverEmailAddresses</elementReference>
                </collectionElements>
            </value>
        </inputParameters>
        <inputParameters>
            <name>senderType</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>CurrentUser</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>composeEmailContent</name>
            <value>
                <stringValue>True</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>emailSubject</name>
            <value>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
                <stringValue>Approval needed: Quote {!getQuotes.Name}</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>emailBody</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>Hello {!getQuotes.Owner:User.Manager.FirstName}{!getQuotes.Owner:User.Manager.LastName},



A new approval request has been submitted by {!getQuotes.Owner:User.FirstName} {!getQuotes.Owner:User.LastName} for quote {!getQuotes.Name}. Please review the record and approve or reject the request from the Work Guide.



  Regards,

  Salesforce</stringValue>
            </value>
        </inputParameters>
        <nameSegment>emailSimple</nameSegment>
        <offset>0</offset>
        <versionString>3.0.1</versionString>
    </actionCalls>
    <actionCalls>
        <description>Sends an email notification to the quote owner when the quote is Approved by Approver.</description>
        <name>Send_Email_Notification_to_Quote_Owner_When_Quote_is_Approved</name>
        <label>Send Email Notification to Quote Owner When Quote is Approved</label>
        <locationX>314</locationX>
        <locationY>998</locationY>
        <actionName>emailSimple</actionName>
        <actionType>emailSimple</actionType>
        <connector>
            <targetReference>Create_App_Alert</targetReference>
        </connector>
        <flowTransactionModel>CurrentTransaction</flowTransactionModel>
        <inputParameters>
            <name>recipientAddresses</name>
            <value>
                <collectionElements>
                    <elementReference>ownersEmails</elementReference>
                </collectionElements>
            </value>
        </inputParameters>
        <inputParameters>
            <name>senderType</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>CurrentUser</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>composeEmailContent</name>
            <value>
                <stringValue>True</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>emailSubject</name>
            <value>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
                <stringValue>Quote {!getQuotes.Name} approved</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>emailBody</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>Hi {!getQuotes.Owner:User.LastName},

Your submitted quote {!getQuotes.Name} has been approved by {!getQuotes.Owner:User.Manager.FirstName} {!getQuotes.Owner:User.Manager.LastName}.

Approval comment:{!QuoteApprovedorRejectedReason}



Regards,

Salesforce</stringValue>
            </value>
        </inputParameters>
        <nameSegment>emailSimple</nameSegment>
        <offset>0</offset>
        <versionString>3.0.1</versionString>
    </actionCalls>
    <actionCalls>
        <description>Sends a custom web notification to the quote owner when the quote is Locked</description>
        <name>Send_Email_Notification_to_Quote_Owner_When_Quote_is_Locked</name>
        <label>Send Email Notification to Quote Owner When Quote is Locked</label>
        <locationX>50</locationX>
        <locationY>890</locationY>
        <actionName>emailSimple</actionName>
        <actionType>emailSimple</actionType>
        <connector>
            <targetReference>Create_App_Alert_5</targetReference>
        </connector>
        <flowTransactionModel>CurrentTransaction</flowTransactionModel>
        <inputParameters>
            <name>recipientAddresses</name>
            <value>
                <collectionElements>
                    <elementReference>ownersEmails</elementReference>
                </collectionElements>
            </value>
        </inputParameters>
        <inputParameters>
            <name>senderType</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>CurrentUser</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>composeEmailContent</name>
            <value>
                <stringValue>True</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>emailSubject</name>
            <value>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
                <stringValue>Quote {!getQuotes.Name} is locked</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>emailBody</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>Hello {!getQuotes.Owner:User.LastName},

Quote {!getQuotes.Name} is currently locked. To make changes, click &quot;Request for Unlock&quot; on the quote record.

Thank you,
Salesforce</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>sendRichBody</name>
        </inputParameters>
        <nameSegment>emailSimple</nameSegment>
        <offset>0</offset>
        <versionString>3.0.1</versionString>
    </actionCalls>
    <actionCalls>
        <description>Sends an email notification to the quote owner when the quote is rejected by Approver.</description>
        <name>Send_Email_Notification_to_Quote_Owner_When_Quote_is_Rejected</name>
        <label>Send Email Notification to Quote Owner When Quote is Rejected</label>
        <locationX>578</locationX>
        <locationY>998</locationY>
        <actionName>emailSimple</actionName>
        <actionType>emailSimple</actionType>
        <connector>
            <targetReference>Create_App_Alert_2</targetReference>
        </connector>
        <flowTransactionModel>CurrentTransaction</flowTransactionModel>
        <inputParameters>
            <name>recipientAddresses</name>
            <value>
                <collectionElements>
                    <elementReference>ownersEmails</elementReference>
                </collectionElements>
            </value>
        </inputParameters>
        <inputParameters>
            <name>senderType</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>CurrentUser</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>composeEmailContent</name>
            <value>
                <stringValue>True</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>emailSubject</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>Quote {!getQuotes.Name} rejected</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>emailBody</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>Hi {!getQuotes.Owner:User.LastName},



Your submitted quote {!getQuotes.Name} has been rejected by {!getQuotes.Owner:User.Manager.FirstName} {!getQuotes.Owner:User.Manager.LastName}.



Comments: {!QuoteApprovedorRejectedReason}



 Please review the feedback and resubmit  the quote if needed.



Regards,

Salesforce</stringValue>
            </value>
        </inputParameters>
        <nameSegment>emailSimple</nameSegment>
        <offset>0</offset>
        <versionString>3.0.1</versionString>
    </actionCalls>
    <actionCalls>
        <description>Sends an approval email notification to the quote owner when the quote is submitted for Unlock via Approval process.</description>
        <name>Send_Email_Notification_to_Quote_Owner_When_Quote_is_Submitted_for_Unlock</name>
        <label>Send Email Notification to Quote Owner When Quote is Submitted for Unlock</label>
        <locationX>842</locationX>
        <locationY>1106</locationY>
        <actionName>emailSimple</actionName>
        <actionType>emailSimple</actionType>
        <connector>
            <targetReference>Create_App_Alert_3</targetReference>
        </connector>
        <flowTransactionModel>CurrentTransaction</flowTransactionModel>
        <inputParameters>
            <name>recipientAddresses</name>
            <value>
                <collectionElements>
                    <elementReference>ownersEmails</elementReference>
                </collectionElements>
            </value>
        </inputParameters>
        <inputParameters>
            <name>senderType</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>CurrentUser</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>composeEmailContent</name>
            <value>
                <stringValue>True</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>emailSubject</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>Quote {!getQuotes.Name} submitted for approval</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>emailBody</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue> Hi {!getQuotes.Owner:User.LastName},



You have submitted quote {!getQuotes.Name} for approval. It is currently pending with {!getQuotes.Owner:User.Manager.FirstName} {!getQuotes.Owner:User.Manager.LastName}.



  Regards,

  Salesforce</stringValue>
            </value>
        </inputParameters>
        <nameSegment>emailSimple</nameSegment>
        <offset>0</offset>
        <versionString>3.0.1</versionString>
    </actionCalls>
    <apiVersion>62.0</apiVersion>
    <areMetricsLoggedToDataCloud>false</areMetricsLoggedToDataCloud>
    <assignments>
        <description>Gathering the Email address and Users Ids of the both owners and Approvers for sending the email and custom notifications</description>
        <name>Get_Email_and_User_Ids</name>
        <label>Get Email and User Ids</label>
        <locationX>578</locationX>
        <locationY>350</locationY>
        <assignmentItems>
            <assignToReference>ownersEmails</assignToReference>
            <operator>Add</operator>
            <value>
                <elementReference>getQuotes.Owner:User.Email</elementReference>
            </value>
        </assignmentItems>
        <assignmentItems>
            <assignToReference>ownersToReceiveNotifications</assignToReference>
            <operator>Add</operator>
            <value>
                <elementReference>getQuotes.Owner:User.Id</elementReference>
            </value>
        </assignmentItems>
        <assignmentItems>
            <assignToReference>approversToReceiveNotifications</assignToReference>
            <operator>Add</operator>
            <value>
                <elementReference>getQuotes.Owner:User.ManagerId</elementReference>
            </value>
        </assignmentItems>
        <assignmentItems>
            <assignToReference>approverEmailAddresses</assignToReference>
            <operator>Add</operator>
            <value>
                <elementReference>getQuotes.Owner:User.Manager.Email</elementReference>
            </value>
        </assignmentItems>
        <connector>
            <targetReference>User_Territory_Association_for_Quote_Owner</targetReference>
        </connector>
    </assignments>
    <decisions>
        <description>Determines which notification should be sent based on either the Quote Status or the Approval Status.</description>
        <name>Route_notification_based_on_Quote_or_Approval_Status</name>
        <label>Route notification based on Quote or Approval Status</label>
        <locationX>578</locationX>
        <locationY>674</locationY>
        <defaultConnectorLabel>Default Outcome</defaultConnectorLabel>
        <rules>
            <name>Is_Quote_Locked_And_Submitted</name>
            <conditionLogic>and</conditionLogic>
            <conditions>
                <leftValueReference>getQuotes.Status</leftValueReference>
                <operator>EqualTo</operator>
                <rightValue>
                    <stringValue>Submitted</stringValue>
                </rightValue>
            </conditions>
            <connector>
                <targetReference>Notify_Quote_Owner_via_Custom_Notification_Alert_When_Quote_is_Locked</targetReference>
            </connector>
            <label>Is Quote Locked And Submitted</label>
        </rules>
        <rules>
            <name>Send_Notifications_when_Quote_is_Approved</name>
            <conditionLogic>and</conditionLogic>
            <conditions>
                <leftValueReference>ApprovalDecision</leftValueReference>
                <operator>EqualTo</operator>
                <rightValue>
                    <stringValue>Approve</stringValue>
                </rightValue>
            </conditions>
            <connector>
                <targetReference>Update_Quote_Status_to_Draft</targetReference>
            </connector>
            <label>Send Notifications when Quote is Approved</label>
        </rules>
        <rules>
            <name>Send_Notifications_when_Quote_is_Rejected</name>
            <conditionLogic>and</conditionLogic>
            <conditions>
                <leftValueReference>ApprovalDecision</leftValueReference>
                <operator>EqualTo</operator>
                <rightValue>
                    <stringValue>Reject</stringValue>
                </rightValue>
            </conditions>
            <connector>
                <targetReference>Update_Quote_Status_to_Rejected</targetReference>
            </connector>
            <label>Send Notifications when Quote is Rejected</label>
        </rules>
        <rules>
            <name>Is_Quote_Locked_And_Pending_Unlock</name>
            <conditionLogic>and</conditionLogic>
            <conditions>
                <leftValueReference>getQuotes.Status</leftValueReference>
                <operator>EqualTo</operator>
                <rightValue>
                    <stringValue>Request for Unlock</stringValue>
                </rightValue>
            </conditions>
            <connector>
                <targetReference>Notify_Quote_Owner_via_Custom_Notification_When_Quote_Is_Submitted_for_Unlock</targetReference>
            </connector>
            <label>Is Quote Locked And Pending Unlock</label>
        </rules>
    </decisions>
    <description>Send the notifications to the quote owner and approver.</description>
    <environments>Default</environments>
    <interviewLabel>LSC Quote Notifications {!$Flow.CurrentDateTime}</interviewLabel>
    <label>LSC Quote Notifications for Lock and Unlock</label>
    <processMetadataValues>
        <name>BuilderType</name>
        <value>
            <stringValue>LightningFlowBuilder</stringValue>
        </value>
    </processMetadataValues>
    <processMetadataValues>
        <name>CanvasMode</name>
        <value>
            <stringValue>AUTO_LAYOUT_CANVAS</stringValue>
        </value>
    </processMetadataValues>
    <processMetadataValues>
        <name>OriginBuilderType</name>
        <value>
            <stringValue>LightningFlowBuilder</stringValue>
        </value>
    </processMetadataValues>
    <processType>AutoLaunchedFlow</processType>
    <recordCreates>
        <name>App_Alert_Territory</name>
        <label>App Alert Territory for Quote owners</label>
        <locationX>50</locationX>
        <locationY>1106</locationY>
        <inputAssignments>
            <field>AlertReferenceRecordId</field>
            <value>
                <elementReference>Create_App_Alert_5</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>TerritoryId</field>
            <value>
                <elementReference>User_Territory_Association_for_Quote_Owner.Territory2Id</elementReference>
            </value>
        </inputAssignments>
        <object>AppAlertTerritory</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordCreates>
    <recordCreates>
        <name>App_Alert_Territory_for_Quote_owners_when_Approved</name>
        <label>App Alert Territory for Quote owners when Approved</label>
        <locationX>314</locationX>
        <locationY>1214</locationY>
        <inputAssignments>
            <field>AlertReferenceRecordId</field>
            <value>
                <elementReference>Create_App_Alert</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>TerritoryId</field>
            <value>
                <elementReference>User_Territory_Association_for_Quote_Owner.Territory2Id</elementReference>
            </value>
        </inputAssignments>
        <object>AppAlertTerritory</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordCreates>
    <recordCreates>
        <name>App_Alert_Territory_for_Quote_owners_when_Rejected</name>
        <label>App Alert Territory for Quote owners when Rejected</label>
        <locationX>578</locationX>
        <locationY>1214</locationY>
        <inputAssignments>
            <field>AlertReferenceRecordId</field>
            <value>
                <elementReference>Create_App_Alert_2</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>TerritoryId</field>
            <value>
                <elementReference>User_Territory_Association_for_Quote_Owner.Territory2Id</elementReference>
            </value>
        </inputAssignments>
        <object>AppAlertTerritory</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordCreates>
    <recordCreates>
        <name>App_Alert_Territory_for_Quote_owners_when_Request_for_Unlock</name>
        <label>App Alert Territory for Quote owners when Request for Unlock</label>
        <locationX>842</locationX>
        <locationY>1322</locationY>
        <connector>
            <targetReference>Create_App_Alert_4</targetReference>
        </connector>
        <inputAssignments>
            <field>AlertReferenceRecordId</field>
            <value>
                <elementReference>Create_App_Alert_3</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>TerritoryId</field>
            <value>
                <elementReference>User_Territory_Association_for_Quote_Owner.Territory2Id</elementReference>
            </value>
        </inputAssignments>
        <object>AppAlertTerritory</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordCreates>
    <recordCreates>
        <name>Copy_2_of_App_Alert_Territory_for_Quote_owners_when_Approved</name>
        <label>Copy 2 of App Alert Territory for Quote owners when Approved</label>
        <locationX>842</locationX>
        <locationY>1538</locationY>
        <inputAssignments>
            <field>AlertReferenceRecordId</field>
            <value>
                <elementReference>Create_App_Alert_4</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>TerritoryId</field>
            <value>
                <elementReference>get_User_Territory_Association_for_Manager.Territory2Id</elementReference>
            </value>
        </inputAssignments>
        <object>AppAlertTerritory</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordCreates>
    <recordCreates>
        <description>Sends an iPad app alert notification to the quote owner when the quote is Approved by Approver.</description>
        <name>Create_App_Alert</name>
        <label>Create App Alert</label>
        <locationX>314</locationX>
        <locationY>1106</locationY>
        <connector>
            <targetReference>App_Alert_Territory_for_Quote_owners_when_Approved</targetReference>
        </connector>
        <inputAssignments>
            <field>AdditionalMessage</field>
            <value>
                <elementReference>OwnerAppAlertOnQuoteApproved</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>DisplayContextName</field>
            <value>
                <stringValue>Quote</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>DisplayContextType</field>
            <value>
                <stringValue>Object</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>EffectiveDate</field>
            <value>
                <elementReference>$Flow.CurrentDateTime</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>Subject</field>
            <value>
                <stringValue>Hi {!getQuotes.Owner:User.LastName} Quote is Unlocked</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>Type</field>
            <value>
                <stringValue>Notification</stringValue>
            </value>
        </inputAssignments>
        <object>AppAlert</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordCreates>
    <recordCreates>
        <description>Sends an iPad app alert notification to the quote owner when the quote is rejected by Approver.</description>
        <name>Create_App_Alert_2</name>
        <label>Create App Alert 2</label>
        <locationX>578</locationX>
        <locationY>1106</locationY>
        <connector>
            <targetReference>App_Alert_Territory_for_Quote_owners_when_Rejected</targetReference>
        </connector>
        <inputAssignments>
            <field>AdditionalMessage</field>
            <value>
                <elementReference>OwnerAppAlertOnQuoteRejected</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>DisplayContextName</field>
            <value>
                <stringValue>Quote</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>DisplayContextType</field>
            <value>
                <stringValue>Object</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>EffectiveDate</field>
            <value>
                <elementReference>$Flow.CurrentDateTime</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>Subject</field>
            <value>
                <stringValue>Quote is Rejected</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>Type</field>
            <value>
                <stringValue>Notification</stringValue>
            </value>
        </inputAssignments>
        <object>AppAlert</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordCreates>
    <recordCreates>
        <description>Sends an iPad app alert notification to the quote owner when the quote is submitted for Unlock</description>
        <name>Create_App_Alert_3</name>
        <label>Create App Alert 3</label>
        <locationX>842</locationX>
        <locationY>1214</locationY>
        <connector>
            <targetReference>App_Alert_Territory_for_Quote_owners_when_Request_for_Unlock</targetReference>
        </connector>
        <inputAssignments>
            <field>AdditionalMessage</field>
            <value>
                <elementReference>OwnerAppAlertOnApprovalSubmission</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>DisplayContextName</field>
            <value>
                <stringValue>Quote</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>DisplayContextType</field>
            <value>
                <stringValue>Object</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>EffectiveDate</field>
            <value>
                <elementReference>$Flow.CurrentDateTime</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>Subject</field>
            <value>
                <stringValue>Quote is Submitted for Unlock</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>Type</field>
            <value>
                <stringValue>Notification</stringValue>
            </value>
        </inputAssignments>
        <object>AppAlert</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordCreates>
    <recordCreates>
        <description>Sends  an iPad app alert notification to Approver when the quote is submitted for Unlock.</description>
        <name>Create_App_Alert_4</name>
        <label>Create App Alert 4</label>
        <locationX>842</locationX>
        <locationY>1430</locationY>
        <connector>
            <targetReference>Copy_2_of_App_Alert_Territory_for_Quote_owners_when_Approved</targetReference>
        </connector>
        <inputAssignments>
            <field>AdditionalMessage</field>
            <value>
                <elementReference>ApproverAppAlertOnApprovalRequest</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>DisplayContextName</field>
            <value>
                <stringValue>Quote</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>DisplayContextType</field>
            <value>
                <stringValue>Object</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>EffectiveDate</field>
            <value>
                <elementReference>$Flow.CurrentDateTime</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>Subject</field>
            <value>
                <stringValue>Quote is Submitted for Unlock</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>Type</field>
            <value>
                <stringValue>Notification</stringValue>
            </value>
        </inputAssignments>
        <object>AppAlert</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordCreates>
    <recordCreates>
        <description>Sends an iPad app alert notification to the quote owner when the quote is locked.</description>
        <name>Create_App_Alert_5</name>
        <label>Create App Alert 5</label>
        <locationX>50</locationX>
        <locationY>998</locationY>
        <connector>
            <targetReference>App_Alert_Territory</targetReference>
        </connector>
        <inputAssignments>
            <field>AdditionalMessage</field>
            <value>
                <elementReference>OwnerAppAlertOnQuoteLock</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>DisplayContextName</field>
            <value>
                <stringValue>Quote</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>DisplayContextType</field>
            <value>
                <stringValue>Object</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>EffectiveDate</field>
            <value>
                <elementReference>$Flow.CurrentDateTime</elementReference>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>Subject</field>
            <value>
                <stringValue>Hi {!getQuotes.Owner:User.LastName} Quote is Locked</stringValue>
            </value>
        </inputAssignments>
        <inputAssignments>
            <field>Type</field>
            <value>
                <stringValue>Notification</stringValue>
            </value>
        </inputAssignments>
        <object>AppAlert</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordCreates>
    <recordLookups>
        <name>get_custom_Notification</name>
        <label>Get Custom Notifications</label>
        <locationX>578</locationX>
        <locationY>242</locationY>
        <assignNullValuesIfNoRecordsFound>false</assignNullValuesIfNoRecordsFound>
        <connector>
            <targetReference>Get_Email_and_User_Ids</targetReference>
        </connector>
        <filterLogic>and</filterLogic>
        <filters>
            <field>DeveloperName</field>
            <operator>EqualTo</operator>
            <value>
                <stringValue>Notification_when_Quote_is_locked_and_Unlocked</stringValue>
            </value>
        </filters>
        <getFirstRecordOnly>true</getFirstRecordOnly>
        <object>CustomNotificationType</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordLookups>
    <recordLookups>
        <name>get_User_Territory_Association_for_Manager</name>
        <label>Get User Territory Association for Manager</label>
        <locationX>578</locationX>
        <locationY>566</locationY>
        <assignNullValuesIfNoRecordsFound>false</assignNullValuesIfNoRecordsFound>
        <connector>
            <targetReference>Route_notification_based_on_Quote_or_Approval_Status</targetReference>
        </connector>
        <filterLogic>and</filterLogic>
        <filters>
            <field>UserId</field>
            <operator>EqualTo</operator>
            <value>
                <elementReference>getQuotes.Owner:User.Manager.Id</elementReference>
            </value>
        </filters>
        <filters>
            <field>IsActive</field>
            <operator>EqualTo</operator>
            <value>
                <booleanValue>true</booleanValue>
            </value>
        </filters>
        <getFirstRecordOnly>true</getFirstRecordOnly>
        <object>UserTerritory2Association</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordLookups>
    <recordLookups>
        <name>getQuotes</name>
        <label>Get Quote</label>
        <locationX>578</locationX>
        <locationY>134</locationY>
        <assignNullValuesIfNoRecordsFound>false</assignNullValuesIfNoRecordsFound>
        <connector>
            <targetReference>get_custom_Notification</targetReference>
        </connector>
        <filterLogic>and</filterLogic>
        <filters>
            <field>Id</field>
            <operator>EqualTo</operator>
            <value>
                <elementReference>QuoteId</elementReference>
            </value>
        </filters>
        <getFirstRecordOnly>true</getFirstRecordOnly>
        <object>Quote</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordLookups>
    <recordLookups>
        <name>User_Territory_Association_for_Quote_Owner</name>
        <label>Get User Territory Association for Quote Owner</label>
        <locationX>578</locationX>
        <locationY>458</locationY>
        <assignNullValuesIfNoRecordsFound>false</assignNullValuesIfNoRecordsFound>
        <connector>
            <targetReference>get_User_Territory_Association_for_Manager</targetReference>
        </connector>
        <filterLogic>and</filterLogic>
        <filters>
            <field>UserId</field>
            <operator>EqualTo</operator>
            <value>
                <elementReference>getQuotes.OwnerId</elementReference>
            </value>
        </filters>
        <filters>
            <field>IsActive</field>
            <operator>EqualTo</operator>
            <value>
                <booleanValue>true</booleanValue>
            </value>
        </filters>
        <getFirstRecordOnly>true</getFirstRecordOnly>
        <object>UserTerritory2Association</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordLookups>
    <recordUpdates>
        <description>Update the Quote status to &quot;Draft&quot; when the quote is Approved by the Approver for Unlock</description>
        <name>Update_Quote_Status_to_Draft</name>
        <label>Update Quote Status to Draft</label>
        <locationX>314</locationX>
        <locationY>782</locationY>
        <connector>
            <targetReference>Notify_Quote_Owner_via_Custom_Notification_Alert_When_Quote_is_Approved</targetReference>
        </connector>
        <filterLogic>and</filterLogic>
        <filters>
            <field>Id</field>
            <operator>EqualTo</operator>
            <value>
                <elementReference>getQuotes.Id</elementReference>
            </value>
        </filters>
        <inputAssignments>
            <field>Status</field>
            <value>
                <stringValue>Draft</stringValue>
            </value>
        </inputAssignments>
        <object>Quote</object>
    </recordUpdates>
    <recordUpdates>
        <description>Update the Quote status to &quot;Rejected&quot; when the quote is rejected by the Approver for Unlock</description>
        <name>Update_Quote_Status_to_Rejected</name>
        <label>Update Quote Status to Rejected</label>
        <locationX>578</locationX>
        <locationY>782</locationY>
        <connector>
            <targetReference>Notify_Quote_Owner_via_Custom_Notification_Alert_When_Quote_Is_Rejected</targetReference>
        </connector>
        <filterLogic>and</filterLogic>
        <filters>
            <field>Id</field>
            <operator>EqualTo</operator>
            <value>
                <elementReference>getQuotes.Id</elementReference>
            </value>
        </filters>
        <inputAssignments>
            <field>Status</field>
            <value>
                <stringValue>Rejected</stringValue>
            </value>
        </inputAssignments>
        <object>Quote</object>
    </recordUpdates>
    <start>
        <locationX>452</locationX>
        <locationY>0</locationY>
        <connector>
            <targetReference>getQuotes</targetReference>
        </connector>
    </start>
    <status>Draft</status>
    <textTemplates>
        <description>Holds the template message sent to the approver when a quote is submitted as approval request for unlock.</description>
        <name>ApproverAppAlertOnApprovalRequest</name>
        <isViewedAsPlainText>true</isViewedAsPlainText>
        <text>{
  &quot;message&quot;: &quot;Hello {!getQuotes.Owner:User.Manager.LastName}, You have an approval request for quote {!getQuotes.Name}. Open the record and approve or reject it from the Work Guide.\nThank you,\nSalesforce&quot;
}</text>
    </textTemplates>
    <textTemplates>
        <description>Holds the template message sent to the Owner when a quote is submitted as approval request for unlock.</description>
        <name>OwnerAppAlertOnApprovalSubmission</name>
        <isViewedAsPlainText>true</isViewedAsPlainText>
        <text>{
  &quot;message&quot;: &quot;Hello {!getQuotes.Owner:User.LastName},  You have submitted a quote {!getQuotes.Name} for approval. It is now pending with {!getQuotes.Owner:User.Manager.FirstName} {!getQuotes.Owner:User.Manager.LastName}.\nThank you,\nSalesforce&quot;
}</text>
    </textTemplates>
    <textTemplates>
        <description>Holds the template message sent to the Owner when a quote is submitted as approval request for unlock is approved by the approver.</description>
        <name>OwnerAppAlertOnQuoteApproved</name>
        <isViewedAsPlainText>true</isViewedAsPlainText>
        <text>{
  &quot;message&quot;: &quot;Hello {!getQuotes.Owner:User.LastName},  Quote {!getQuotes.Name} is Approved by {!getQuotes.Owner:User.Manager.LastName}\nComments: {!QuoteApprovedorRejectedReason}\nThank you,\nSalesforce&quot;
}</text>
    </textTemplates>
    <textTemplates>
        <description>Holds the template message sent to the Owner when a quote is locked.</description>
        <name>OwnerAppAlertOnQuoteLock</name>
        <isViewedAsPlainText>true</isViewedAsPlainText>
        <text>{&quot;message&quot;: &quot;Hello {!getQuotes.Owner:User.LastName},  Quote {!getQuotes.Name} is currently locked. To make changes, click \&quot;Request for Unlock\&quot; on the quote record.\nThank you,\nSalesforce&quot;}</text>
    </textTemplates>
    <textTemplates>
        <description>Holds the template message sent to the Owner when a quote is submitted as approval request for unlock is rejected by the approver.</description>
        <name>OwnerAppAlertOnQuoteRejected</name>
        <isViewedAsPlainText>true</isViewedAsPlainText>
        <text>{&quot;message&quot;: &quot;Hello {!getQuotes.Owner:User.LastName},  Quote {!getQuotes.Name} is Rejected by {!getQuotes.Owner:User.Manager.LastName}\nComments: {!QuoteApprovedorRejectedReason}\nThank you,\nSalesforce&quot;}</text>
    </textTemplates>
    <variables>
        <description>Holds either &apos;Approve&apos; or &apos;Reject&apos; from the Approval Screen while review the Approval Request.</description>
        <name>ApprovalDecision</name>
        <dataType>String</dataType>
        <isCollection>false</isCollection>
        <isInput>true</isInput>
        <isOutput>false</isOutput>
    </variables>
    <variables>
        <description>Holds the approver&apos;s email address for sending notifications.</description>
        <name>approverEmailAddresses</name>
        <dataType>String</dataType>
        <isCollection>true</isCollection>
        <isInput>false</isInput>
        <isOutput>false</isOutput>
    </variables>
    <variables>
        <description>Holds the user IDs of those who should receive the Custom Notification on the web.</description>
        <name>approversToReceiveNotifications</name>
        <dataType>String</dataType>
        <isCollection>true</isCollection>
        <isInput>false</isInput>
        <isOutput>false</isOutput>
    </variables>
    <variables>
        <description>Holds the owner&apos;s email address for sending notifications.</description>
        <name>ownersEmails</name>
        <dataType>String</dataType>
        <isCollection>true</isCollection>
        <isInput>false</isInput>
        <isOutput>false</isOutput>
    </variables>
    <variables>
        <description>Holds the user IDs of those who should receive the Custom Notification on the web.</description>
        <name>ownersToReceiveNotifications</name>
        <dataType>String</dataType>
        <isCollection>true</isCollection>
        <isInput>false</isInput>
        <isOutput>false</isOutput>
    </variables>
    <variables>
        <description>Holds Approval Reason from the Approval Screen while review the Approval Request.</description>
        <name>QuoteApprovedorRejectedReason</name>
        <dataType>String</dataType>
        <isCollection>false</isCollection>
        <isInput>true</isInput>
        <isOutput>false</isOutput>
    </variables>
    <variables>
        <description>Quote Id</description>
        <name>QuoteId</name>
        <dataType>String</dataType>
        <isCollection>false</isCollection>
        <isInput>true</isInput>
        <isOutput>false</isOutput>
    </variables>
</Flow>
```

### LSC_Quote_Set_Status_In_Review.flow-meta.xml

<!-- asset: LSC_Quote_Set_Status_In_Review.flow-meta.xml sha256=9e57076d9df6d3fd0fc41e0080c26d8aebeaaf7855e3099c7ab04ae1846a7315 -->
```xml
<?xml version="1.0" encoding="UTF-8"?>
<Flow xmlns="http://soap.sforce.com/2006/04/metadata">
    <apiVersion>62.0</apiVersion>
    <areMetricsLoggedToDataCloud>false</areMetricsLoggedToDataCloud>
    <description>Sets a Quote&apos;s Status to In Review. Called by LSC_Quote_Lock_and_Unlock_Approval_Process while the unlock request waits for manager approval.</description>
    <interviewLabel>LSC Quote Set Status In Review {!$Flow.CurrentDateTime}</interviewLabel>
    <label>LSC Quote Set Status In Review</label>
    <processMetadataValues>
        <name>BuilderType</name>
        <value>
            <stringValue>LightningFlowBuilder</stringValue>
        </value>
    </processMetadataValues>
    <processMetadataValues>
        <name>CanvasMode</name>
        <value>
            <stringValue>AUTO_LAYOUT_CANVAS</stringValue>
        </value>
    </processMetadataValues>
    <processType>AutoLaunchedFlow</processType>
    <recordUpdates>
        <name>Update_Quote_Status_to_In_Review</name>
        <label>Update Quote Status to In Review</label>
        <locationX>176</locationX>
        <locationY>134</locationY>
        <filterLogic>and</filterLogic>
        <filters>
            <field>Id</field>
            <operator>EqualTo</operator>
            <value>
                <elementReference>QuoteId</elementReference>
            </value>
        </filters>
        <inputAssignments>
            <field>Status</field>
            <value>
                <stringValue>In Review</stringValue>
            </value>
        </inputAssignments>
        <object>Quote</object>
    </recordUpdates>
    <start>
        <locationX>50</locationX>
        <locationY>0</locationY>
        <connector>
            <targetReference>Update_Quote_Status_to_In_Review</targetReference>
        </connector>
    </start>
    <status>Draft</status>
    <variables>
        <name>QuoteId</name>
        <dataType>String</dataType>
        <isCollection>false</isCollection>
        <isInput>true</isInput>
        <isOutput>false</isOutput>
    </variables>
</Flow>
```

### Notification_when_Quote_is_locked_and_Unlocked.notiftype-meta.xml

<!-- asset: Notification_when_Quote_is_locked_and_Unlocked.notiftype-meta.xml sha256=36312b5d799be07e0e1846d929173d45e690e7bf030430c75bae2e20df27eb38 -->
```xml
<?xml version="1.0" encoding="UTF-8"?>
<CustomNotificationType xmlns="http://soap.sforce.com/2006/04/metadata">
    <customNotifTypeName>Notification when Quote is locked and Unlocked</customNotifTypeName>
    <desktop>true</desktop>
    <masterLabel>Notification when Quote is locked and Unlocked</masterLabel>
    <mobile>true</mobile>
    <slack>false</slack>
</CustomNotificationType>
```

### lsc4ce_Quote_Document.flexipage-meta.xml

<!-- asset: lsc4ce_Quote_Document.flexipage-meta.xml sha256=51ef4c20379957f3ffd63ee6a3622e1693f9f95aa991225fc988f110c62f4f57 -->
```xml
<?xml version="1.0" encoding="UTF-8"?>
<FlexiPage xmlns="http://soap.sforce.com/2006/04/metadata">
    <flexiPageRegions>
        <mode>Replace</mode>
        <name>prepareForLeftColumn</name>
        <type>Facet</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <mode>Replace</mode>
        <name>prepareForMiddleColumn</name>
        <type>Facet</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <itemInstances>
            <componentInstance>
                <componentName>runtime_service_fieldservice:userOrgDetail</componentName>
                <identifier>userOrgDetail_section</identifier>
            </componentInstance>
        </itemInstances>
        <mode>Replace</mode>
        <name>prepareForRightColumn</name>
        <type>Facet</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>body</name>
                    <value>prepareForLeftColumn</value>
                </componentInstanceProperties>
                <componentInstanceProperties>
                    <name>colWidth</name>
                    <value>3</value>
                </componentInstanceProperties>
                <componentName>flexipage:gridColumn</componentName>
                <identifier>gridColumn_left</identifier>
            </componentInstance>
        </itemInstances>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>body</name>
                    <value>prepareForMiddleColumn</value>
                </componentInstanceProperties>
                <componentInstanceProperties>
                    <name>colWidth</name>
                    <value>2</value>
                </componentInstanceProperties>
                <componentName>flexipage:gridColumn</componentName>
                <identifier>gridColumn_middle</identifier>
            </componentInstance>
        </itemInstances>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>body</name>
                    <value>prepareForRightColumn</value>
                </componentInstanceProperties>
                <componentInstanceProperties>
                    <name>colWidth</name>
                    <value>7</value>
                </componentInstanceProperties>
                <componentName>flexipage:gridColumn</componentName>
                <identifier>gridColumn_right</identifier>
            </componentInstance>
        </itemInstances>
        <mode>Replace</mode>
        <name>prepareFor</name>
        <type>Facet</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>columns</name>
                    <value>prepareFor</value>
                </componentInstanceProperties>
                <componentName>flexipage:grid</componentName>
                <identifier>grid_prepareFor</identifier>
            </componentInstance>
        </itemInstances>
        <mode>Replace</mode>
        <name>header</name>
        <type>Region</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <itemInstances>
            <fieldInstance>
                <fieldItem>Record.QuoteNumber</fieldItem>
                <identifier>quoteNumber</identifier>
            </fieldInstance>
        </itemInstances>
        <itemInstances>
            <fieldInstance>
                <fieldItem>Record.BillingName</fieldItem>
                <identifier>billingName</identifier>
            </fieldInstance>
        </itemInstances>
        <itemInstances>
            <fieldInstance>
                <fieldItem>Record.BillingAddress</fieldItem>
                <identifier>billingAddress</identifier>
            </fieldInstance>
        </itemInstances>
        <mode>Replace</mode>
        <name>summaryLeftColumn</name>
        <type>Facet</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <itemInstances>
            <fieldInstance>
                <fieldItem>Record.LastModifiedDate</fieldItem>
                <identifier>lastModifiedDate</identifier>
            </fieldInstance>
        </itemInstances>
        <itemInstances>
            <fieldInstance>
                <fieldItem>Record.ShippingName</fieldItem>
                <identifier>shippingName</identifier>
            </fieldInstance>
        </itemInstances>
        <itemInstances>
            <fieldInstance>
                <fieldItem>Record.ShippingAddress</fieldItem>
                <identifier>shippingAddress</identifier>
            </fieldInstance>
        </itemInstances>
        <mode>Replace</mode>
        <name>summaryRightColumn</name>
        <type>Facet</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>body</name>
                    <value>summaryLeftColumn</value>
                </componentInstanceProperties>
                <componentInstanceProperties>
                    <name>colWidth</name>
                    <value>6</value>
                </componentInstanceProperties>
                <componentName>flexipage:gridColumn</componentName>
                <identifier>summary_left</identifier>
            </componentInstance>
        </itemInstances>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>body</name>
                    <value>summaryRightColumn</value>
                </componentInstanceProperties>
                <componentInstanceProperties>
                    <name>colWidth</name>
                    <value>6</value>
                </componentInstanceProperties>
                <componentName>flexipage:gridColumn</componentName>
                <identifier>summary_right</identifier>
            </componentInstance>
        </itemInstances>
        <mode>Replace</mode>
        <name>summaryInfo</name>
        <type>Facet</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <itemInstances>
            <componentInstance>
                <componentName>runtime_revenue_foundation:docTreeGrid</componentName>
                <identifier>runtime_revenue_foundation_docTreeGrid</identifier>
            </componentInstance>
        </itemInstances>
        <mode>Replace</mode>
        <name>quoteLineItems</name>
        <type>Facet</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>body</name>
                    <value>quoteLineItems</value>
                </componentInstanceProperties>
                <componentInstanceProperties>
                    <name>colWidth</name>
                    <value>12</value>
                </componentInstanceProperties>
                <componentName>flexipage:gridColumn</componentName>
                <identifier>quoteLineGrid</identifier>
            </componentInstance>
        </itemInstances>
        <mode>Replace</mode>
        <name>quoteLineGrid</name>
        <type>Facet</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <mode>Replace</mode>
        <name>additionalInfoLeftColumn</name>
        <type>Facet</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <itemInstances>
            <fieldInstance>
                <fieldItem>Record.Subtotal</fieldItem>
                <identifier>subtotal</identifier>
            </fieldInstance>
        </itemInstances>
        <itemInstances>
            <fieldInstance>
                <fieldItem>Record.Discount</fieldItem>
                <identifier>discount</identifier>
            </fieldInstance>
        </itemInstances>
        <itemInstances>
            <fieldInstance>
                <fieldItem>Record.TotalPrice</fieldItem>
                <identifier>totalPrice</identifier>
            </fieldInstance>
        </itemInstances>
        <itemInstances>
            <fieldInstance>
                <fieldItem>Record.Tax</fieldItem>
                <identifier>tax</identifier>
            </fieldInstance>
        </itemInstances>
        <itemInstances>
            <fieldInstance>
                <fieldItem>Record.ShippingHandling</fieldItem>
                <identifier>shippingAndHandling</identifier>
            </fieldInstance>
        </itemInstances>
        <itemInstances>
            <fieldInstance>
                <fieldItem>Record.GrandTotal</fieldItem>
                <identifier>grandTotal</identifier>
            </fieldInstance>
        </itemInstances>
        <mode>Replace</mode>
        <name>additionalInfoRightColumn</name>
        <type>Facet</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>body</name>
                    <value>additionalInfoLeftColumn</value>
                </componentInstanceProperties>
                <componentInstanceProperties>
                    <name>colWidth</name>
                    <value>6</value>
                </componentInstanceProperties>
                <componentName>flexipage:gridColumn</componentName>
                <identifier>additionalInfo_left</identifier>
            </componentInstance>
        </itemInstances>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>body</name>
                    <value>additionalInfoRightColumn</value>
                </componentInstanceProperties>
                <componentInstanceProperties>
                    <name>colWidth</name>
                    <value>6</value>
                </componentInstanceProperties>
                <componentName>flexipage:gridColumn</componentName>
                <identifier>additionalInfo_right</identifier>
            </componentInstance>
        </itemInstances>
        <mode>Replace</mode>
        <name>additionalInfo</name>
        <type>Facet</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>richTextValue</name>
                    <value>&lt;p&gt;&lt;strong style=&quot;font-size: 14px;&quot;&gt;Quote Details &lt;/strong&gt;&lt;/p&gt;</value>
                </componentInstanceProperties>
                <componentName>runtime_service_fieldservice:serviceDocumentRichText</componentName>
                <identifier>quote_details_header</identifier>
            </componentInstance>
        </itemInstances>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>columns</name>
                    <value>summaryInfo</value>
                </componentInstanceProperties>
                <componentName>flexipage:grid</componentName>
                <identifier>summary_info</identifier>
            </componentInstance>
        </itemInstances>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>columns</name>
                    <value>quoteLineGrid</value>
                </componentInstanceProperties>
                <componentName>flexipage:grid</componentName>
                <identifier>quote_line_info</identifier>
            </componentInstance>
        </itemInstances>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>columns</name>
                    <value>additionalInfo</value>
                </componentInstanceProperties>
                <componentName>flexipage:grid</componentName>
                <identifier>additional_info</identifier>
            </componentInstance>
        </itemInstances>
        <mode>Replace</mode>
        <name>main</name>
        <type>Region</type>
    </flexiPageRegions>
    <flexiPageRegions>
        <itemInstances>
            <componentInstance>
                <componentInstanceProperties>
                    <name>signatureFields</name>
                    <value>Signature,true,SignedDate,false,SignedBy,false,SignatureType,false</value>
                </componentInstanceProperties>
                <componentInstanceProperties>
                    <name>signatureIdentifier</name>
                    <value>1ae3a97a-120f-4a6d-860f-0f8a2e9d81bf__1790925032535</value>
                </componentInstanceProperties>
                <componentInstanceProperties>
                    <name>signatureType</name>
                    <value>Default</value>
                </componentInstanceProperties>
                <componentName>ls_ordermgmt:lsFlexiSignature</componentName>
                <identifier>ls_ordermgmt_lsFlexiSignature</identifier>
            </componentInstance>
        </itemInstances>
        <mode>Replace</mode>
        <name>footer</name>
        <type>Region</type>
    </flexiPageRegions>
    <masterLabel>lsc4ce Quote Document</masterLabel>
    <parentFlexiPage>runtime_sales_quotes__Quote_sd_L_default</parentFlexiPage>
    <sobjectType>Quote</sobjectType>
    <template>
        <name>runtime_service_fieldservice:headerBodyFooterDocumentTemplate</name>
        <properties>
            <name>includeFooter</name>
            <value>true</value>
        </properties>
        <properties>
            <name>includeHeader</name>
            <value>true</value>
        </properties>
        <properties>
            <name>orientation</name>
            <value>portrait</value>
        </properties>
        <properties>
            <name>pageSize</name>
            <value>letter</value>
        </properties>
    </template>
    <type>ServiceDocument</type>
</FlexiPage>
```

### Generate_Quote_Flow.flow-meta.xml

<!-- asset: Generate_Quote_Flow.flow-meta.xml sha256=be60ed376291de102753684c51a4843a127adff041da24c83ba831efdd856a37 -->
```xml
<?xml version="1.0" encoding="UTF-8"?>
<Flow xmlns="http://soap.sforce.com/2006/04/metadata">
    <actionCalls>
        <description>Creates the quote document record and triggers PDF generation. This initiates the document creation workflow for Agentforce Life Sciences quotes.</description>
        <name>CreateQuoteDocument</name>
        <label>Create Quote Document</label>
        <locationX>0</locationX>
        <locationY>0</locationY>
        <actionName>createServiceDocument</actionName>
        <actionType>createServiceDocument</actionType>
        <connector>
            <targetReference>END_ELEMENT_3</targetReference>
        </connector>
        <faultConnector>
            <targetReference>SendErrorEmail</targetReference>
        </faultConnector>
        <flowTransactionModel>CurrentTransaction</flowTransactionModel>
        <inputParameters>
            <name>recordId</name>
            <value>
                <elementReference>GetQuoteDocumentDetails.QuoteId</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <inputParameters>
            <name>templateId</name>
            <value>
                <elementReference>GetQuoteDocumentDetails.DocumentTemplate</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <inputParameters>
            <name>documentType</name>
            <value>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
                <stringValue>QUOTE_DOCUMENT</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>pdfReportId</name>
            <value>
                <elementReference>GetQuoteDocumentDetails.Id</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <nameSegment>createServiceDocument</nameSegment>
        <offset>0</offset>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </actionCalls>
    <actionCalls>
        <description>Sends an email notification to the user when quote document creation fails. Includes the quote name for troubleshooting.</description>
        <name>SendErrorEmail</name>
        <label>Send Error Email</label>
        <locationX>0</locationX>
        <locationY>0</locationY>
        <actionName>emailSimple</actionName>
        <actionType>emailSimple</actionType>
        <connector>
            <targetReference>END_ELEMENT_4</targetReference>
        </connector>
        <flowTransactionModel>CurrentTransaction</flowTransactionModel>
        <inputParameters>
            <name>recipientAddresses</name>
            <value>
                <collectionElements>
                    <elementReference>$User.Email</elementReference>
                </collectionElements>
            </value>
        </inputParameters>
        <inputParameters>
            <name>senderType</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>CurrentUser</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>composeEmailContent</name>
            <value>
                <stringValue>True</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>emailSubject</name>
            <value>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
                <stringValue>We couldn&apos;t create the quote document</stringValue>
            </value>
        </inputParameters>
        <inputParameters>
            <name>emailBody</name>
            <value>
                <inputConfiguratorMode>Custom</inputConfiguratorMode>
                <stringValue>We couldn&apos;t create the quote document for quote &quot;{!GetQuoteDocumentDetails.Quote.Name}&quot;. Contact your Salesforce admin for help.</stringValue>
            </value>
        </inputParameters>
        <nameSegment>emailSimple</nameSegment>
        <offset>0</offset>
        <versionString>3.0.1</versionString>
    </actionCalls>
    <actionCalls>
        <description>Sets the default signature ID for the signature component for Agentforce Life Sciences. Used to pre-populate the signature field on the quote document.</description>
        <name>SetQuoteDocumentDefaults</name>
        <label>Set Quote Document Defaults</label>
        <locationX>0</locationX>
        <locationY>0</locationY>
        <actionName>setLsQuoteDocumentDefaults</actionName>
        <actionType>setLsQuoteDocumentDefaults</actionType>
        <connector>
            <targetReference>CreateQuoteDocument</targetReference>
        </connector>
        <faultConnector>
            <isGoTo>true</isGoTo>
            <targetReference>SendErrorEmail</targetReference>
        </faultConnector>
        <flowTransactionModel>CurrentTransaction</flowTransactionModel>
        <inputParameters>
            <name>quoteDocumentId</name>
            <value>
                <elementReference>$Record.QuoteDocumentId</elementReference>
                <inputConfiguratorMode>Resource</inputConfiguratorMode>
            </value>
        </inputParameters>
        <nameSegment>setLsQuoteDocumentDefaults</nameSegment>
        <offset>0</offset>
    </actionCalls>
    <apiVersion>68.0</apiVersion>
    <areMetricsLoggedToDataCloud>false</areMetricsLoggedToDataCloud>
    <ends>
        <name>END_ELEMENT_3</name>
        <locationX>0</locationX>
        <locationY>0</locationY>
    </ends>
    <ends>
        <name>END_ELEMENT_4</name>
        <locationX>0</locationX>
        <locationY>0</locationY>
    </ends>
    <environments>Default</environments>
    <interviewLabel>Generate Quote Flow {!$Flow.CurrentDateTime}</interviewLabel>
    <label>Generate Quote Flow</label>
    <processMetadataValues>
        <name>BuilderType</name>
        <value>
            <stringValue>LightningFlowBuilder</stringValue>
        </value>
    </processMetadataValues>
    <processMetadataValues>
        <name>CanvasMode</name>
        <value>
            <stringValue>AUTO_LAYOUT_CANVAS</stringValue>
        </value>
    </processMetadataValues>
    <processMetadataValues>
        <name>OriginBuilderType</name>
        <value>
            <stringValue>LightningFlowBuilder</stringValue>
        </value>
    </processMetadataValues>
    <processType>AutoLaunchedFlow</processType>
    <recordLookups>
        <description>Retrieves quote document details including the quote name and document ID. Used to populate the error email and track the document creation request.</description>
        <name>GetQuoteDocumentDetails</name>
        <label>Get Quote PDF</label>
        <locationX>0</locationX>
        <locationY>0</locationY>
        <assignNullValuesIfNoRecordsFound>false</assignNullValuesIfNoRecordsFound>
        <connector>
            <targetReference>SetQuoteDocumentDefaults</targetReference>
        </connector>
        <faultConnector>
            <isGoTo>true</isGoTo>
            <targetReference>SendErrorEmail</targetReference>
        </faultConnector>
        <filterLogic>and</filterLogic>
        <filters>
            <field>Id</field>
            <operator>EqualTo</operator>
            <value>
                <elementReference>$Record.QuoteDocumentId</elementReference>
            </value>
        </filters>
        <getFirstRecordOnly>true</getFirstRecordOnly>
        <object>QuoteDocument</object>
        <storeOutputAutomatically>true</storeOutputAutomatically>
    </recordLookups>
    <sourceTemplate>ls_ordermgmt__GenerateLsQuoteDoc</sourceTemplate>
    <start>
        <locationX>0</locationX>
        <locationY>0</locationY>
        <connector>
            <targetReference>GetQuoteDocumentDetails</targetReference>
        </connector>
        <flowRunAsUser>TriggeringUser</flowRunAsUser>
        <object>QuoteDocumentCreationEvent</object>
        <triggerType>PlatformEvent</triggerType>
    </start>
    <status>Draft</status>
</Flow>
```
