"""Run offline with python3 code/test_gate.py. No credentials required."""
import io
import json
import os
import sys
import tarfile
import unittest
from unittest.mock import Mock, patch

sdk = Mock()
sys.modules["boto3"] = sdk
import lambda_function as gate
import registry


class Review(unittest.TestCase):
    def setUp(self):
        sdk.reset_mock()
        self.event = {"id": "example", "source": "aws.sagemaker",
                      "detail-type": "SageMaker Model Package State Change",
                      "detail": {"ModelPackageStatus": "Completed",
                                 "ModelPackageGroupName": "ModelGate",
                                 "ModelPackageVersion": 2,
                                 "ModelApprovalStatus": "Approved"}}

    def test_ignored(self):
        for key, value in [("ModelPackageGroupName", "Other"),
                           ("ModelPackageStatus", "Failed"),
                           ("ModelApprovalStatus", "PendingManualApproval")]:
            event = dict(self.event, detail={**self.event["detail"], key: value})
            self.assertFalse(gate.lambda_handler(event, None)["published"])
        sdk.client.assert_not_called()

    @patch.dict(os.environ, {"TOPIC_ARN": "example"})
    def test_decisions(self):
        publish = sdk.client.return_value.publish
        publish.return_value = {"MessageId": "example"}
        for status, expected in [("Approved", "READY_FOR_REVIEWED_RELEASE"), ("Rejected", "HOLD")]:
            self.event["detail"]["ModelApprovalStatus"] = status
            self.assertTrue(gate.lambda_handler(self.event, None)["published"])
            self.assertEqual(json.loads(publish.call_args.kwargs["Message"])["next"], expected)

    def test_artifacts(self):
        for _, _, _, rules in registry.DATA:
            with tarfile.open(fileobj=io.BytesIO(registry.artifact(rules)), mode="r:gz") as archive:
                self.assertEqual(json.load(archive.extractfile("rules.json")), rules)


if __name__ == "__main__":
    unittest.main()
