# Describe the boundary and purpose of this test module for readers and test discovery.
"""Regression tests for intermittent and persistent prediction failures."""

# Represent SDK objects using lightweight attributes without contacting a provider.
from types import SimpleNamespace

# Provide test discovery, lifecycle hooks and assertions.
import unittest

# Replace provider calls or configuration temporarily and record how the service uses them.
from unittest.mock import Mock, call, patch

# Use actual Vertex exception types to exercise retry classification.
from google.api_core.exceptions import InvalidArgument, PermissionDenied, ServiceUnavailable

# Test orchestration through the actual service module.
from services.orchestrator import app as gateway


# Verify when a scoring request can safely be retried without repeating unrelated service work.
class VertexRetryTests(unittest.TestCase):
    # Isolate model inference, backoff, resolution and retrieval before each failure scenario.
    def setUp(self):
        # Reuse one identifiable prepared model row throughout a retry.
        self.inputs = {"work_type": "door"}
        # Record preparation, inference attempts and service calls to detect duplicate work during retry.
        # Record preparation calls and return that same row on every requested preparation.
        self.prepare = self.enterContext(
            patch.object(
                gateway,
                "prepare_proposal",
                return_value={
                    # Give the pipeline the prepared inputs and empty lookup metadata.
                    "property": {},
                    "lookup": {},
                    "model_inputs": self.inputs,
                    # Keep the patched preparation function active until test cleanup.
                },
            )
        )
        # Hold the fake endpoint so prediction attempts and timeouts are observable.
        self.endpoint = self.enterContext(patch.object(gateway, "get_vertex_endpoint")).return_value
        # Replace the backoff sleep with a recorder to keep the test fast.
        self.sleep = self.enterContext(patch.object(gateway, "sleep"))
        # Bypass remote service authentication while exercising the local pipeline.
        self.enterContext(patch.object(gateway, "service_headers", return_value={}))
        # Route resolver and retrieval requests through a controlled HTTP responder.
        self.post = self.enterContext(patch.object(gateway.requests, "post", side_effect=self.service_reply))

    # Emulate the two downstream HTTP services used by the gateway.
    def service_reply(self, url, *, json, **kwargs):
        # Recognize address lookup by its configured destination.
        if url == gateway.PROPERTY_RESOLVER_URL:
            # Return a normalized address for the constant door case.
            body = {
                "input_address": json["address"],
                "normalized_address": "420 WEST 45TH STREET",
                "status": "resolved",
            }
        # Construct a RAG response for all other service calls in this fixture.
        else:
            # Read the prediction error carried into the RAG request.
            prediction_failed = "error" in json["prediction"]
            # Shape the result like the real retrieval and report response.
            body = {
                # Keep evidence available even when model inference failed.
                "retrieved_rules": "Door rule excerpt",
                "retrieved_permits": "Door permit excerpt",
                # Vary the report text according to whether the classifier supplied a score.
                "report": "Prediction unavailable." if prediction_failed else "Generated door report",
                # Distinguish a skipped report from a generated one in component status.
                "report_status": "skipped" if prediction_failed else "generated",
                # Finish the synthetic retrieval response.
            }
        # Wrap the fields in the successful HTTP response interface used by the gateway.
        return Mock(status_code=200, ok=True, json=Mock(return_value=body))

    # Submit the same door analysis through the real orchestration entry point.
    def analyze(self):
        # Keep address and proposal fixed while only the model response changes.
        return gateway.execute_pipeline("420 West 45th Street", "Replace the historic entrance door.")

    # Transient 503 reuses prepared inputs and preserves score.
    def test_transient_503_reuses_prepared_inputs_and_preserves_score(self):
        # Return a transient 503 on the first prediction, then a genuine-shaped score.
        self.endpoint.predict.side_effect = [
            ServiceUnavailable("transient"),
            SimpleNamespace(
                # Give the successful retry a COMMISSION prediction and its matching threshold.
                predictions=[{"commission_probability": 0.25, "predicted_pathway": "COMMISSION", "threshold": 0.1}],
                # Complete the ordered pair of endpoint outcomes.
            ),
        ]
        # Exercise the pipeline once so only its internal retry causes another prediction.
        result = self.analyze()
        # Compare result.prediction.commission_probability with the expected value 0.25.
        self.assertEqual(result["prediction"]["commission_probability"], 0.25)
        # Compare result.component_status.report with the expected value "generated".
        self.assertEqual(result["component_status"]["report"], "generated")
        # Check how often the model runs, which inputs it receives and where the backoff occurs.
        # Compare the full sequence of prediction call arguments.
        self.assertEqual(
            self.endpoint.predict.call_args_list,
            [
                # Require identical inputs on retry and the shorter explicit retry timeout.
                call(instances=[self.inputs]),
                call(instances=[self.inputs], timeout=15),
                # Finish the ordered call-count and argument check.
            ],
        )
        # Require exactly one invocation of retry delay with 1.
        self.sleep.assert_called_once_with(1)
        # Check that the feature preparation ran exactly once.
        self.prepare.assert_called_once()
        # Compare number of calls to service POST with the expected value 2.
        self.assertEqual(self.post.call_count, 2)

    # Persistent 503 keeps evidence and skips report.
    def test_persistent_503_keeps_evidence_and_skips_report(self):
        # Keep the model unavailable for the initial call and its retry.
        self.endpoint.predict.side_effect = ServiceUnavailable("still unavailable")
        # Run the normal gateway path and retain its degraded result.
        result = self.analyze()
        # Compare number of calls to model endpoint.predict with the expected value 2.
        self.assertEqual(self.endpoint.predict.call_count, 2)
        # Require exactly one invocation of retry delay with 1.
        self.sleep.assert_called_once_with(1)
        # Inspect the three independently reported service outcomes.
        self.assertEqual(
            result["component_status"],
            {
                # Require retrieval to survive while the classifier and dependent report are unavailable.
                "prediction": "unavailable",
                "retrieval": "available",
                "report": "skipped",
                # Finish checking partial-service status for a persistent 503.
            },
        )
        # Look for "still unavailable" in result.prediction.error.
        self.assertIn("still unavailable", result["prediction"]["error"])

    # Other statuses and invalid scores do not trigger retry.
    def test_other_statuses_and_invalid_scores_do_not_trigger_retry(self):
        # Exercise bad input and permission denial in addition to an unusable result.
        for outcome in (
            InvalidArgument("bad request"),
            PermissionDenied("denied"),
            # Simulate a response naming a pathway while omitting its numeric score.
            SimpleNamespace(predictions=[{"commission_probability": None, "predicted_pathway": "STAFF"}]),
        ):
            # Keep each non-retryable outcome visible as a separate subtest.
            with self.subTest(outcome=outcome):
                # Clear previous call history so each outcome gets its own retry-count check.
                self.endpoint.predict.reset_mock()
                # Supply exactly one outcome for this prediction attempt.
                self.endpoint.predict.side_effect = [outcome]
                # Drive failure handling through the same pipeline used in successful cases.
                result = self.analyze()
                # Require exactly one invocation of model endpoint.predict with instances=[self.inputs].
                self.endpoint.predict.assert_called_once_with(instances=[self.inputs])
                # Verify the retry delay was never invoked in this path.
                self.sleep.assert_not_called()
                # Compare result.component_status.prediction with the expected value "unavailable".
                self.assertEqual(result["component_status"]["prediction"], "unavailable")
                # Ensure result.prediction omits "commission_probability".
                self.assertNotIn("commission_probability", result["prediction"])
