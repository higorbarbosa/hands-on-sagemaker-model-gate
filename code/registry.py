"""ModelGate: register synthetic artifacts, inspect versions and record decisions."""
import argparse
import io
import json
import tarfile
import time

import boto3

GROUP = "ModelGate"
REGION = "us-east-1"
# Training is out of scope. These small rule sets illustrate three artifacts.
DATA = [
    (87, 420, "low", {"invoice": "billing", "parcel": "shipping"}),
    (94, 380, "low", {"invoice": "billing", "parcel": "shipping", "refund": "billing"}),
    (96, 1850, "high", {"invoice": "billing", "parcel": "shipping", "refund": "billing", "tracking": "shipping"}),
]


def artifact(rules):
    buffer = io.BytesIO()
    raw = json.dumps(rules).encode()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        info = tarfile.TarInfo("rules.json")
        info.size = len(raw)
        tar.addfile(info, io.BytesIO(raw))
    return buffer.getvalue()


def register(sm, bucket):
    if not bucket.startswith("modelgate-"):
        raise SystemExit("Use a new dedicated modelgate- bucket")
    s3 = boto3.client("s3", region_name=REGION)
    s3.head_bucket(Bucket=bucket)
    sm.create_model_package_group(ModelPackageGroupName=GROUP,
                                  ModelPackageGroupDescription="ModelGate - synthetic ticket routing")
    for version, (accuracy, latency, cost, rules) in enumerate(DATA, 1):
        key = f"v{version}/model.tar.gz"
        s3.put_object(Bucket=bucket, Key=key, Body=artifact(rules), IfNoneMatch="*")
        uri = f"s3://{bucket}/{key}"
        response = sm.create_model_package(
            ModelPackageGroupName=GROUP,
            ModelPackageDescription=f"Demo v{version} | synthetic metrics | {accuracy}% | {latency} ms | {cost}",
            ModelApprovalStatus="PendingManualApproval",
            CustomerMetadataProperties={"accuracy_pct": str(accuracy), "latency_ms": str(latency),
                                        "cost_tier": cost, "artifact_uri": uri, "metrics": "synthetic"},
        )
        arn = response["ModelPackageArn"]
        for _ in range(45):
            state = sm.describe_model_package(ModelPackageName=arn)["ModelPackageStatus"]
            if state in ("Completed", "Failed"):
                break
            time.sleep(2)
        print(f"v{version}  {key}  {state}", flush=True)
        if state != "Completed":
            raise SystemExit("Inspect this version before proceeding")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["register", "list", "approve", "reject", "delete"])
    parser.add_argument("value", nargs="?")
    args = parser.parse_args()
    sm = boto3.client("sagemaker", region_name=REGION)
    if args.action == "register":
        register(sm, args.value or "")
    group = sm.describe_model_package_group(ModelPackageGroupName=GROUP)
    if group.get("ModelPackageGroupDescription") != "ModelGate - synthetic ticket routing":
        raise SystemExit("Not this lab's group")
    versions = sm.list_model_packages(ModelPackageGroupName=GROUP)["ModelPackageSummaryList"]
    if args.action == "delete":
        if args.value != "ModelGate" or len(versions) > 3:
            raise SystemExit("Check the group before deletion")
        for item in versions:
            sm.delete_model_package(ModelPackageName=item["ModelPackageArn"])
        sm.delete_model_package_group(ModelPackageGroupName=GROUP)
        print("Deleted ModelGate versions and group. Remove S3 objects separately.")
        return
    for item in sorted(versions, key=lambda v: v["ModelPackageVersion"]):
        arn = item["ModelPackageArn"]
        v = item["ModelPackageVersion"]
        if args.action in ("approve", "reject") and args.value == str(v):
            decision = "Approved" if args.action == "approve" else "Rejected"
            sm.update_model_package(ModelPackageArn=arn, ModelApprovalStatus=decision,
                                    ApprovalDescription="Manual ModelGate lab review")
        obj = sm.describe_model_package(ModelPackageName=arn)
        m = obj["CustomerMetadataProperties"]
        print(f"v{v}   {m['accuracy_pct']}%   {m['latency_ms']:>4} ms   {m['cost_tier']:5}   {obj['ModelApprovalStatus']}")


if __name__ == "__main__":
    main()
