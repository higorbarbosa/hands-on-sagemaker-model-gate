"""Forward completed ModelGate reviews. No deployment or approval privileges."""
import json
import os

import boto3


def lambda_handler(event, context):
    detail = event.get("detail", {})
    status = detail.get("ModelApprovalStatus")
    if (event.get("source") != "aws.sagemaker"
            or event.get("detail-type") != "SageMaker Model Package State Change"
            or detail.get("ModelPackageGroupName") != "ModelGate"
            or detail.get("ModelPackageStatus") != "Completed"
            or status not in ("Approved", "Rejected")):
        print("Ignored: not a completed ModelGate decision")
        return {"published": False}

    message = {
        "group": "ModelGate",
        "version": detail["ModelPackageVersion"],
        "decision": status,
        "next": "READY_FOR_REVIEWED_RELEASE" if status == "Approved" else "HOLD",
        "event": event["id"],
    }
    result = boto3.client("sns").publish(
        TopicArn=os.environ["TOPIC_ARN"],
        Subject=f"ModelGate v{message['version']} - {status}",
        Message=json.dumps(message),
    )
    print(json.dumps({**message, "messageId": result["MessageId"]}))
    return {"published": True, "messageId": result["MessageId"]}
