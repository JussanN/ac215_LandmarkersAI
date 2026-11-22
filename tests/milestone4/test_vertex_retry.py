"""Regression tests for intermittent and persistent prediction failures."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from google.api_core.exceptions import InvalidArgument, PermissionDenied, ServiceUnavailable

from services.orchestrator import app as gateway


class VertexRetryTests(unittest.TestCase):
    def setUp(self):
        self.inputs = {"work_type": "door"}
        self.prepare = self.enterContext(patch.object(gateway, "prepare_proposal", return_value={
            "property": {}, "lookup": {}, "model_inputs": self.inputs,
        }))
        self.endpoint = self.enterContext(patch.object(gateway, "get_vertex_endpoint")).return_value
        self.sleep = self.enterContext(patch.object(gateway, "sleep"))
        self.enterContext(patch.object(gateway, "service_headers", return_value={}))
        self.post = self.enterContext(patch.object(gateway.requests, "post", side_effect=self.service_reply))

    def service_reply(self, url, *, json, **kwargs):
        if url == gateway.PROPERTY_RESOLVER_URL:
            body = {"normalized_address": "420 WEST 45TH STREET"}
        else:
            prediction_failed = "error" in json["prediction"]
            body = {
                "retrieved_rules": "Door rule excerpt", "retrieved_permits": "Door permit excerpt",
                "report": "Prediction unavailable." if prediction_failed else "Generated door report",
                "report_status": "skipped" if prediction_failed else "generated",
            }
        return Mock(ok=True, json=Mock(return_value=body))

    def analyze(self):
        return gateway.execute_pipeline("420 West 45th Street", "Replace the historic entrance door.")

    def test_transient_503_reuses_prepared_inputs_and_preserves_score(self):
        self.endpoint.predict.side_effect = [ServiceUnavailable("transient"), SimpleNamespace(
            predictions=[{"commission_probability": 0.25, "predicted_pathway": "COMMISSION", "threshold": 0.1}],
        )]
        result = self.analyze()
        self.assertEqual(result["prediction"]["commission_probability"], 0.25)
        self.assertEqual(result["component_status"]["report"], "generated")
        self.assertEqual(self.endpoint.predict.call_args_list, [
            call(instances=[self.inputs]), call(instances=[self.inputs], timeout=15),
        ])
        self.sleep.assert_called_once_with(1)
        self.prepare.assert_called_once()
        self.assertEqual(self.post.call_count, 2)

    def test_persistent_503_keeps_evidence_and_skips_report(self):
        self.endpoint.predict.side_effect = ServiceUnavailable("still unavailable")
        result = self.analyze()
        self.assertEqual(self.endpoint.predict.call_count, 2)
        self.sleep.assert_called_once_with(1)
        self.assertEqual(result["component_status"], {
            "prediction": "unavailable", "retrieval": "available", "report": "skipped",
        })
        self.assertIn("still unavailable", result["prediction"]["error"])

    def test_other_statuses_and_invalid_scores_do_not_trigger_retry(self):
        for outcome in (InvalidArgument("bad request"), PermissionDenied("denied"),
                        SimpleNamespace(predictions=[{"commission_probability": None, "predicted_pathway": "STAFF"}])):
            with self.subTest(outcome=outcome):
                self.endpoint.predict.reset_mock()
                self.endpoint.predict.side_effect = [outcome]
                result = self.analyze()
                self.endpoint.predict.assert_called_once_with(instances=[self.inputs])
                self.sleep.assert_not_called()
                self.assertEqual(result["component_status"]["prediction"], "unavailable")
                self.assertNotIn("commission_probability", result["prediction"])
