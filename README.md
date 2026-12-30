# Hands-on | Model versioning and approval events with SageMaker Model Registry and Amazon EventBridge

[Português (Brasil)](README.pt-BR.md) · **ModelGate** · AIP-C01 · Skill 1.2.4

When a customer asks for a refund, a support team needs to route the ticket to someone who can help. An automatic classifier can do that in a fraction of a second. As the team improves its classifier, it needs a way to tell which version is ready to handle real requests.

Suppose the latest candidate makes fewer mistakes but takes almost two seconds to respond. The chat gives the classifier half a second. Would you release it? Where would the next person on call find your decision?

**SageMaker Model Registry** groups related versions and records a separate approval status for each one. We'll review three candidates, then follow a decision all the way to a notification. The same pattern applies when a team reviews a new language model or adapter.

## Meet ModelGate

ModelGate is a release review workflow for the support team. You play the reviewer. For this exercise, a version needs at least **85% accuracy**, **latency at or below 500 ms** and **low cost**. Among candidates that pass, prefer the more accurate one. Two versions can be approved even if only one is your first choice.

The files contain small keyword rules for ticket routing. The scores are fictional and supplied up front. The registry entries, decisions and AWS events are real. No training, GPU, Studio domain or live inference endpoint is required. Approval records eligibility. It does not switch production traffic.

## Architecture | From Model Registry to an SNS notification

![One review, from the versioned artifact to the team's inbox.](architecture/1-en.png)

*One review, from the versioned artifact to the team's inbox.*

1. **Amazon S3** stores a small archive per version. A separate key keeps the three files apart.
2. **SageMaker Model Registry** stores the S3 reference and sample metrics. You decide whether to approve each version.
3. **Amazon EventBridge** matches completed packages in the ModelGate group whose status is Approved or Rejected.
4. **AWS Lambda** checks the event and builds a short message. Its role can publish to the lab topic and write logs.
5. **Amazon SNS** distributes the message to subscribers.
6. **Amazon SQS** holds the notification so you can inspect it without using a personal email address.

<details>
<summary>Flow / Fluxo</summary>

```mermaid
flowchart LR
 subgraph AWS[us-east-1]
 S3 -->|URI| Registry --> EventBridge --> Lambda --> SNS --> SQS
 Lambda --> CloudWatch
 end
 Reviewer -->|Manual| Registry
```
</details>

## Prerequisites

- [ ] Sign in to the [AWS console](https://console.aws.amazon.com/) with a lab identity and choose **US East (N. Virginia)**. Use a sandbox where the names below are free.
- [ ] Check access to CloudShell, S3, SageMaker model packages and groups, Lambda, EventBridge rules, SNS, SQS and CloudWatch Logs. Ask an administrator to prepare the execution role if you cannot create IAM roles. Your user needs permission to pass that role to Lambda.
- [ ] Allow 40–60 minutes. Use the standard browser-based CloudShell with Python 3 and Boto3. No local installation or access keys are needed.

**Estimated spend** under US$1 for one short run in us-east-1 with three tiny files and prompt cleanup. No training job, Studio domain or endpoint is required. Check pricing in your account before starting.

## Explore the project

📂 **code/** — Open these files in another tab. The first script runs in CloudShell. The function runs only when invoked. The JSON files configure permissions, routing and a negative test.

- 📄 [registry.py](code/registry.py) — S3 artifacts, registration and manual review.
- 📄 [lambda_function.py](code/lambda_function.py) — notification handler.
- 📄 [publish.json](code/publish.json) · [pattern.json](code/pattern.json) — IAM permission and event pattern.
- 📄 [pending.json](code/pending.json) — test input for Lambda.

## What will you create?

| Resource | Name | Purpose |
|---|---|---|
| IAM role | ModelGateExecution | Grants Lambda access to logs and the topic. |
| S3 bucket | modelgate-… | Keeps each version’s files separate. |
| SageMaker package group | ModelGate | Keeps three review records together. |
| SNS topic + SQS queue | ModelGate | Publish decisions and keep them available for inspection. |
| Lambda function | ModelGate | Checks each event and formats the notification. |
| EventBridge rule | ModelGate | Routes decisions to Lambda. |
| CloudWatch log group | /aws/lambda/ModelGate | Records what the function sent. |

## Walkthrough

### 1. Give Lambda permission to send notifications

In **IAM → Roles → Create role**, choose **AWS service** and **Lambda** for both service and use case. This lets the function assume the role.

![Lambda is the trusted service.](images/infra-console-01.png)

*Lambda is the trusted service.*

Choose **Next** and select the exact policy **AWSLambdaBasicExecutionRole**. It lets you follow the function in CloudWatch Logs.

![Basic logging permissions.](images/infra-console-02.png)

*Basic logging permissions.*

Choose **Next**, enter `ModelGateExecution` and select **Create role**.

![Check the role name before saving.](images/infra-console-03.png)

*Check the role name before saving.*

Open the role and select **Add permissions → Create inline policy**. The function still needs permission to publish.

![Add a policy directly to this role.](images/infra-console-04.png)

*Add a policy directly to this role.*

In **JSON**, replace the editor contents with [publish.json](code/publish.json). Replace `ACCOUNT_ID` with your 12-digit AWS account ID. We already know the future topic’s name and Region.

![Only the ModelGate topic can receive publications under this policy.](images/infra-console-05.png)

*Only the ModelGate topic can receive publications under this policy.*

Choose **Next**, name it `ModelGatePublish` and choose **Create policy**.

![Review the SNS permission.](images/infra-console-06.png)

*Review the SNS permission.*

### 2. Prepare a private S3 bucket

In **S3 → Create bucket**, choose **General purpose**. Start with `modelgate-` and add a unique lowercase suffix. Use your own name throughout.

![Each learner needs a unique bucket name.](images/infra-create-07.png)

*Each learner needs a unique bucket name.*

Keep **ACLs disabled** and **Block all public access** enabled. Leave versioning disabled. We’ll use three separate object keys so you can see each version directly.

![The artifacts stay private.](images/infra-create-08.png)

*The artifacts stay private.*

Select **SSE-S3** and **Create bucket**. If you see an encryption warning, check the actual setting before uploading.

![S3 manages the encryption keys.](images/infra-create-09.png)

*S3 manages the encryption keys.*

### 3. Register three versions from the console

Open **CloudShell** in the top bar in `us-east-1`. Replace the example bucket name below. Look for `AES256` before continuing. If the check fails, confirm the name and your permissions.

```bash
export B=modelgate-your-unique-suffix
aws s3api get-bucket-encryption --bucket "$B"
python3 -c 'import boto3; print(boto3.__version__)'
```

![Confirm encryption and the Python SDK.](images/infra-create-10.png)

*Confirm encryption and the Python SDK.*

Download and review the script. Run `register` once. It builds three small archives containing `rules.json`, uploads them and records each S3 URI and sample score as package metadata.

```bash
mkdir modelgate124 && cd modelgate124
curl -fsSLO https://raw.githubusercontent.com/higorbarbosa/hands-on-sagemaker-model-gate/main/code/registry.py
cat registry.py
python3 registry.py register "$B"
```

![Completed means registration finished.](images/infra-create-11.png)

*Completed means registration finished.*

Has anyone approved the versions yet? Compare the registry with the bucket.

```bash
python3 registry.py list
aws s3 ls "s3://$B/" --recursive
```

![All three packages still await manual approval.](images/infra-create-12.png)

*All three packages still await manual approval.*

In **S3 → Buckets**, open your bucket’s **Objects** tab.

![One prefix per version.](images/infra-create-13.png)

*One prefix per version.*

Open `v2/`. Even though every archive has the same filename, the prefix identifies which rules you reviewed.

![The second artifact lives at v2/model.tar.gz.](images/infra-create-14.png)

*The second artifact lives at v2/model.tar.gz.*

### 4. Create an inbox for decisions

In **Amazon SNS → Topics → Create topic**, choose **Standard**, name it `ModelGate` and click **Create topic**. We’ll identify messages by version, so their delivery order won’t matter.

![A Standard topic distributes the decisions.](images/infra-create-15.png)

*A Standard topic distributes the decisions.*

Copy the topic **ARN**, the full identifier starting with `arn:aws:sns:`. Keep it for the queue and the function.

![The topic ARN includes the Region, account and name.](images/infra-create-16.png)

*The topic ARN includes the Region, account and name.*

Open **Amazon SQS → Create queue**. Choose **Standard** and enter `ModelGate`. A queue lets you inspect the messages without using a personal email address.

![The queue and topic are separate resources.](images/infra-create-17.png)

*The queue and topic are separate resources.*

Keep **SSE-SQS** and the default **Basic** access policy. Select **Create queue**.

![SQS manages encryption.](images/infra-create-18.png)

*SQS manages encryption.*

Open the queue. At this point SNS still has no destination.

![Queue details before subscription.](images/infra-create-19.png)

*Queue details before subscription.*

In **SNS subscriptions**, choose **Subscribe to Amazon SNS topic**, select or paste the topic ARN and save.

![Choose the SNS ARN, not the queue URL.](images/infra-create-20.png)

*Choose the SNS ARN, not the queue URL.*

Confirm the subscription appears and check **Access policy** for permission for SNS to send messages from this topic. Keep default message wrapping so you can inspect the SNS message ID.

![The subscription connects the two services.](images/infra-create-21.png)

*The subscription connects the two services.*

### 5. Teach Lambda which events to ignore

In **Lambda → Functions → Create function**, choose **Event Function**, start from scratch, name it `ModelGate` and select **Python 3.13**.

![Function name and runtime.](images/infra-create-22.png)

*Function name and runtime.*

Expand **Additional settings** and enable **Custom execution role**. Otherwise the wizard may create another role without the SNS permission.

![Enable role selection.](images/infra-create-23.png)

*Enable role selection.*

Choose **Use an existing role → ModelGateExecution** and create the function.

![Reuse the role from step 1.](images/infra-create-24.png)

*Reuse the role from step 1.*

Open **Configuration → Environment variables → Edit**. Keeping the destination here lets you change it without editing Python.

![Where to configure the destination.](images/infra-verify-25.png)

*Where to configure the destination.*

Choose **Add environment variable**, enter `TOPIC_ARN` as the key, paste the SNS ARN as the value and save.

![The key is case-sensitive.](images/infra-verify-26.png)

*The key is case-sensitive.*

In **Code**, open `lambda_function.py`. Replace the entire starter example with [this file](code/lambda_function.py).

![The handler receives an event and reads its detail field.](images/infra-verify-27.png)

*The handler receives an event and reads its detail field.*

Find the first `if`. Even if someone invokes the function directly, a pending package should produce no notification.

![The handler checks the source, group, status and decision.](images/infra-verify-28.png)

*The handler checks the source, group, status and decision.*

Scroll to `publish`. SNS returns an ID that the function logs. Choose **Deploy** so the next test runs this code.

![The log entry links a decision to its notification.](images/infra-verify-29.png)

*The log entry links a decision to its notification.*

Open **Test → Create new event**, replace **Event JSON** with [pending.json](code/pending.json) and click **Test**. This simulates a pending review without changing the registry.

![A pending event is our negative test.](images/infra-verify-30.png)

*A pending event is our negative test.*

Expand **Details** and look for `{"published": false}`. A green banner confirms execution. The return value tells you whether anything was sent.

![The function ran successfully while ignoring the event.](images/infra-verify-31.png)

*The function ran successfully while ignoring the event.*

### 6. Connect SageMaker to Lambda

In **EventBridge → Rules → Create rule**, choose the step-by-step **Advanced builder**. Name the rule `ModelGate`, select **default**, leave it enabled and continue.

![AWS service events arrive on the default bus.](images/infra-verify-32.png)

*AWS service events arrive on the default bus.*

In **Custom pattern (JSON editor)** paste [pattern.json](code/pattern.json). The rule matches completed ModelGate packages marked Approved or Rejected. An update with the same status can match again.

![Pending reviews stay outside the rule.](images/infra-verify-33.png)

*Pending reviews stay outside the rule.*

Select **AWS service → Lambda function → ModelGate**. Clear **Use execution role** for this target. Allow the console to grant EventBridge permission through the function’s resource policy.

![This permission controls who can invoke Lambda.](images/infra-verify-34.png)

*This permission controls who can invoke Lambda.*

Keep the full matched event as input and choose **Skip to Review and create**. The handler needs both `id` and `detail`.

![Check the destination before creating the rule.](images/infra-verify-35.png)

*Check the destination before creating the rule.*

Choose **Create rule**, confirm **Enabled** and give the rule a moment to propagate.

![The route is ready for real decisions.](images/infra-verify-36.png)

*The route is ready for real decisions.*

### 7. Decide which version to release

Return to CloudShell. If you reopened the session, enter `cd ~/modelgate124` and export `B` again with your bucket name. Run `python3 registry.py list`. Try to decide before looking at the diagram.

![Compare each row against the same three criteria.](images/infra-verify-37.png)

*Compare each row against the same three criteria.*

Start with latency. At 1,850 ms, v3 exceeds the 500 ms limit by 1,350 ms. Of the two remaining candidates, v2 makes fewer mistakes and responds faster.

![Review outcome for each version using the simulated scores.](architecture/2-en.png)

*Review outcome for each version using the simulated scores.*

**1.** Run `python3 registry.py approve 1`. At 87% and 420 ms with low cost, v1 qualifies as a fallback.

![Only the first row changes to Approved.](images/infra-verify-38.png)

*Only the first row changes to Approved.*

**2.** Run `python3 registry.py approve 2`. At 94% and 380 ms with low cost, v2 is our preferred candidate. Approving it leaves v1 approved too.

![Two versions can qualify at the same time.](images/infra-verify-39.png)

*Two versions can qualify at the same time.*

**3.** Run `python3 registry.py reject 3`. Even at 96% accuracy, v3 fails both latency and cost requirements. You made all three decisions manually. Lambda only reports them.

![The newest version remains available for audit as Rejected.](images/infra-verify-40.png)

*The newest version remains available for audit as Rejected.*

### 8. Follow a decision to the queue

Open **SQS → ModelGate → Send and receive messages**. Our run produced three notifications. The count can take time to refresh.

![Three messages were available in this run.](images/infra-verify-41.png)

*Three messages were available in this run.*

Choose **Poll for messages**, stop polling and open a message ID. Under **Body**, read the SNS envelope. Check `Subject` and the JSON string in `Message`. Expect `READY_FOR_REVIEWED_RELEASE` for versions 1 and 2 and `HOLD` for 3.

![Inspect by version because Standard queues can deliver out of order or more than once.](images/infra-verify-42.png)

*Inspect by version because Standard queues can deliver out of order or more than once.*

Copy the **SNS MessageId inside Body**. The outer SQS ID belongs to a different service. Run this in CloudShell and find the matching `messageId`.

```bash
aws logs filter-log-events --log-group-name /aws/lambda/ModelGate \
  --filter-pattern '{ $.group = "ModelGate" }' --query 'events[].message' --output text
```

![The logs link each version, decision and SNS message ID.](images/infra-verify-43.png)

*The logs link each version, decision and SNS message ID.*

**Missing a message?** Polling temporarily hides received messages until the visibility timeout expires. If there is no log entry, check EventBridge matched events and Lambda errors. If the ID appears in the logs, check the subscription and queue policy before repeating any decision.

### 9. Remove the lab resources

Only proceed if these names belong to this run. Check the target and the three versions first.

```bash
aws events list-targets-by-rule --rule ModelGate --query 'Targets[].[Id,Arn]' --output table
python3 registry.py list
```

Replace `TARGET_ID` with the ID from the first column. Stop if `FailedEntryCount` is not zero.

```bash
aws events remove-targets --rule ModelGate --ids TARGET_ID
```

```bash
aws events delete-rule --name ModelGate
python3 registry.py delete ModelGate
```

![Remove the route before deleting the versions and group.](images/infra-cleanup-44.png)

*Remove the route before deleting the versions and group.*

Verify `echo "$B"` against your dedicated bucket. Remove the function, logs, messaging resources and only the three lab objects. The final bucket command requires an empty bucket.

```bash
aws lambda delete-function --function-name ModelGate
aws logs delete-log-group --log-group-name /aws/lambda/ModelGate
Q=$(aws sqs get-queue-url --queue-name ModelGate --query QueueUrl --output text)
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
aws sns delete-topic --topic-arn "arn:aws:sns:us-east-1:$ACCOUNT:ModelGate"
aws sqs delete-queue --queue-url "$Q"
for v in v1 v2 v3; do aws s3 rm "s3://$B/$v/model.tar.gz"; done
aws s3 rb "s3://$B"
```

![Removing the registry entries leaves the S3 objects for separate cleanup.](images/infra-cleanup-45.png)

*Removing the registry entries leaves the S3 objects for separate cleanup.*

Refresh the registry, rules, functions, log groups, topics, queues and buckets. Search for the names in the resource table. Wait for deletion to finish if a service still lists a resource.

![Our inventory found zero matching resources in all seven checks.](images/infra-cleanup-46.png)

*Our inventory found zero matching resources in all seven checks.*

For an audit trail, open **CloudTrail → Event history**, select **Event name** and search for `UpdateModelPackage`. Inspect the package and approval status under `requestParameters`. Events may take several minutes to appear.

![CloudTrail retained the three decisions after cleanup, shown here via CloudShell.](images/infra-cleanup-47.png)

*CloudTrail retained the three decisions after cleanup, shown here via CloudShell.*

Remove the downloaded file from CloudShell. In **IAM → Roles**, delete `ModelGateExecution` if you created it for this lab. Type the name to confirm. The inline policy goes with the role.

```bash
test "$PWD" = "$HOME/modelgate124" && rm registry.py && cd .. && rmdir modelgate124
```

![Confirm deletion and verify the role no longer appears.](images/infra-cleanup-48.png)

*Confirm deletion and verify the role no longer appears.*

## What would change in production?

![Optional release architecture outside the lab.](architecture/3-en.png)

*Optional release architecture outside the lab.*

1. Register a deployable SageMaker package with a real inference image and artifacts. Select the approved candidate explicitly.
2. Filter for approvals in EventBridge. Deduplicate repeated events by package and release.
3. Have CodePipeline recheck status, run tests and authorize release.
4. Send a small share of endpoint traffic to the new fleet using a canary deployment.
5. Configure rollback on CloudWatch alarms for errors or latency during the observation window.

## Exam tips · AIP-C01

- For a version’s current approval, inspect Model Registry. For who changed it and when, inspect CloudTrail.
- EventBridge filters events. SNS distributes notifications. SQS lets a consumer read them later.

## Summary and conclusion

The support team can explain why it would choose v2. Compared with v1, it gains seven percentage points in accuracy and saves 40 ms at the same cost tier. The extra two points from v3 would break the chat’s response budget.

You can now trace a review from the registry to the queue. No endpoint changed. Before releasing v2, the team still needs to validate those simulated scores on representative traffic.

[AWS · Model package events](https://docs.aws.amazon.com/sagemaker/latest/dg/automating-sagemaker-with-eventbridge.html) · [CreateModelPackage](https://docs.aws.amazon.com/sagemaker/latest/APIReference/API_CreateModelPackage.html) · [SageMaker pricing](https://aws.amazon.com/sagemaker/pricing/)

