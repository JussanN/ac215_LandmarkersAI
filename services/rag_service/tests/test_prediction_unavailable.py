import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src import app


class PredictionUnavailableTests(unittest.TestCase):
    def setUp(self):
        self.index = {"status": "ok", "count": 21127}
        self.collection = Mock()
        self.collection.query.side_effect = [
            {"documents": [["Fixture rule"]]},
            {"documents": [["Fixture permit"]]},
        ]

    def request(self, path, prediction, generator):
        handler = object.__new__(app.RagHandler)
        body = json.dumps({"query": "Replace historic windows", "prediction": prediction}).encode()
        handler.path = path
        handler.headers = {"Content-Length": str(len(body))}
        handler.rfile = io.BytesIO(body)
        handler.server = SimpleNamespace(server_address=("", 8001))
        handler.client_address = ("127.0.0.1", 12345)
        handler.send_json = Mock()

        with (
            patch.object(app, "ready_collection", return_value=(self.collection, self.index)),
            patch.object(app, "generate_report", generator),
        ):
            handler.do_POST()

        handler.send_json.assert_called_once()
        return handler.send_json.call_args.args

    def assert_unavailable(self, prediction, path="/query"):
        generator = Mock()
        status, reply = self.request(path, prediction, generator)

        self.assertEqual(status, 200)
        self.assertEqual(reply["retrieved_rules"], "Fixture rule")
        self.assertEqual(reply["retrieved_permits"], "Fixture permit")
        self.assertEqual(reply["index"], self.index)
        self.assertEqual(
            reply["report"],
            "Prediction unavailable. See the retrieved LPC rules and permit precedents.",
        )
        generator.assert_not_called()

    def test_empty_prediction_keeps_evidence(self):
        self.assert_unavailable({})

    def test_failed_prediction_ignores_stale_model_fields(self):
        self.assert_unavailable(
            {"model_status": "FAILED", "predicted_pathway": "STAFF", "commission_probability": 0.0},
        )

    def test_error_prediction_on_root_alias(self):
        self.assert_unavailable(
            {"error": "Vertex endpoint unavailable", "predicted_pathway": "STAFF", "commission_probability": 0.0},
            path="/",
        )

    def test_incomplete_prediction_keeps_evidence(self):
        self.assert_unavailable({"commission_probability": 0.0})

    def test_valid_zero_probability_reaches_generator(self):
        generator = Mock(return_value="Generated report")
        status, reply = self.request(
            "/query",
            {"model_status": "LOCAL", "predicted_pathway": "STAFF", "commission_probability": 0.0},
            generator,
        )

        self.assertEqual(status, 200)
        self.assertEqual(reply["report"], "Generated report")
        generator.assert_called_once()
        prompt, = generator.call_args.args
        self.assertIn("Predicted Review Pathway: STAFF", prompt)
        self.assertIn("Commission Hearing Probability: 0.0%", prompt)

    def test_retrieve_stays_retrieval_only(self):
        generator = Mock()
        status, reply = self.request("/retrieve", {}, generator)

        self.assertEqual(status, 200)
        self.assertIs(reply["generation_performed"], False)
        self.assertNotIn("report", reply)
        generator.assert_not_called()
