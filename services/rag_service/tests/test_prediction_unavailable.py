# Load io for this operation.
import io

# Load json for this operation.
import json

# Load unittest for this operation.
import unittest

# Use SimpleNamespace from types.
from types import SimpleNamespace

# Use Mock, patch from unittest.mock.
from unittest.mock import Mock, patch

# Use app from src.
from src import app


# Exercise the RAG HTTP boundary with missing, failed and valid classifier results.
class PredictionUnavailableTests(unittest.TestCase):
    # Prepare the local test handler and its controlled retrieval data.
    def setUp(self):
        # For self.index, assemble fields status, count.
        self.index = {"status": "ok", "count": 21127}
        # For self.collection, call Mock to complete this step.
        self.collection = Mock()
        # For self.collection.query.side_effect, group {'documents': [['Fixture rule']]}, {'documents': [['Fixture….
        self.collection.query.side_effect = [
            # Supply {"documents": [["Fixture rule"]]} when constructing self.collection.query.side_effect.
            {"documents": [["Fixture rule"]]},
            # Supply {"documents": [["Fixture permit"]]} when constructing self.collection.query.side_effect.
            {"documents": [["Fixture permit"]]},
            # Finish constructing self.collection.query.side_effect.
        ]

    # Exercise the HTTP handler with a controlled generator and the specified prediction.
    def request(self, path, prediction, generator):
        # For handler, call object.__new__ with app.RagHandler.
        handler = object.__new__(app.RagHandler)
        # For body, call json.dumps({'query': 'Replace historic windows',
        # 'prediction': prediction}).encode to complete this step.
        body = json.dumps({"query": "Replace historic windows", "prediction": prediction}).encode()
        # For handler.path, use path.
        handler.path = path
        # For handler.headers, assemble fields Content-Length.
        handler.headers = {"Content-Length": str(len(body))}
        # For handler.rfile, call io.BytesIO with body.
        handler.rfile = io.BytesIO(body)
        # For handler.server, call SimpleNamespace to complete this step.
        handler.server = SimpleNamespace(server_address=("", 8001))
        # For handler.client_address, group '127.0.0.1', 12345.
        handler.client_address = ("127.0.0.1", 12345)
        # For handler.send_json, call Mock to complete this step.
        handler.send_json = Mock()

        # Scope resource cleanup to patch.object(app, 'ready_collection',
        # return_value=(self.collection, self.index)), patch.object(app,
        # 'generate_report', generator).
        with (
            # Supply patch.object(app, "ready_collection",
            # return_value=(self.collection, self.index)) in the surrounding with
            # statement.
            patch.object(app, "ready_collection", return_value=(self.collection, self.index)),
            # Supply patch.object(app, "generate_report", generator) in the surrounding with statement.
            patch.object(app, "generate_report", generator),
            # Finish the with statement opened above.
        ):
            # Call handler.do_POST to complete this step.
            handler.do_POST()

        # Check that handler was called exactly once.
        handler.send_json.assert_called_once()
        # Return the result of handler.send_json.call_args.args.
        return handler.send_json.call_args.args

    # Check the report and evidence contract for a missing classifier prediction.
    def assert_unavailable(self, prediction, path="/query"):
        # For generator, call Mock to complete this step.
        generator = Mock()
        # For (status, reply), call self.request with path.
        status, reply = self.request(path, prediction, generator)

        # Check that status matches 200.
        self.assertEqual(status, 200)
        # Check that reply['retrieved_rules'] matches 'Fixture rule'.
        self.assertEqual(reply["retrieved_rules"], "Fixture rule")
        # Check that reply['retrieved_permits'] matches 'Fixture permit'.
        self.assertEqual(reply["retrieved_permits"], "Fixture permit")
        # Check that reply['index'] matches self.index.
        self.assertEqual(reply["index"], self.index)
        # Check that reply['report'] matches 'Prediction unavailable. See the retrieved LPC….
        self.assertEqual(
            # Supply reply["report"] in the surrounding expr statement.
            reply["report"],
            # Supply "Prediction unavailable. See the retrieved LPC rules and permit
            # precedents." in the surrounding expr statement.
            "Prediction unavailable. See the retrieved LPC rules and permit precedents.",
            # Finish the expr statement opened above.
        )
        # Verify that generator was never invoked.
        generator.assert_not_called()

    # Verify that empty prediction keeps evidence.
    def test_empty_prediction_keeps_evidence(self):
        # Check that {} assert_unavailable.
        self.assert_unavailable({})

    # Verify that failed prediction ignores stale model fields.
    def test_failed_prediction_ignores_stale_model_fields(self):
        # Check that {'model_status': 'FAILED', 'predicted_pathway': 'STAFF',… assert_unavailable.
        self.assert_unavailable(
            # Supply {"model_status": "FAILED", "predicted_pathway": "STAFF",
            # "commission_probability": 0.0} in the surrounding expr statement.
            {"model_status": "FAILED", "predicted_pathway": "STAFF", "commission_probability": 0.0},
            # Finish the expr statement opened above.
        )

    # Verify that error prediction on root alias.
    def test_error_prediction_on_root_alias(self):
        # Check that {'error': 'Vertex endpoint unavailable', 'predicted_pathway': 'STAFF',… assert_unavailable.
        self.assert_unavailable(
            # Supply {"error": "Vertex endpoint unavailable", "predicted_pathway":
            # "STAFF", "commission_probability":… in the surrounding expr statement.
            {"error": "Vertex endpoint unavailable", "predicted_pathway": "STAFF", "commission_probability": 0.0},
            # Supply path="/" in the surrounding expr statement.
            path="/",
            # Finish the expr statement opened above.
        )

    # Verify that incomplete prediction keeps evidence.
    def test_incomplete_prediction_keeps_evidence(self):
        # Check that {'commission_probability': 0.0} assert_unavailable.
        self.assert_unavailable({"commission_probability": 0.0})

    # Verify that valid zero probability reaches generator.
    def test_valid_zero_probability_reaches_generator(self):
        # For generator, call Mock to complete this step.
        generator = Mock(return_value="Generated report")
        # For (status, reply), call self.request with '/query'.
        status, reply = self.request(
            # Supply "/query" when constructing (status, reply).
            "/query",
            # Supply {"model_status": "LOCAL", "predicted_pathway": "STAFF",
            # "commission_probability": 0.0} when constructing (status, reply).
            {"model_status": "LOCAL", "predicted_pathway": "STAFF", "commission_probability": 0.0},
            # Supply generator when constructing (status, reply).
            generator,
            # Finish constructing (status, reply).
        )

        # Check that status matches 200.
        self.assertEqual(status, 200)
        # Check that reply['report'] matches 'Generated report'.
        self.assertEqual(reply["report"], "Generated report")
        # Check that generator was called exactly once.
        generator.assert_called_once()
        # For (prompt,), use generator.call_args.args.
        (prompt,) = generator.call_args.args
        # Check that 'Predicted Review Pathway: STAFF' is present in prompt.
        self.assertIn("Predicted Review Pathway: STAFF", prompt)
        # Check that 'Commission Hearing Probability: 0.0%' is present in prompt.
        self.assertIn("Commission Hearing Probability: 0.0%", prompt)

    # Verify that retrieve stays retrieval only.
    def test_retrieve_stays_retrieval_only(self):
        # For generator, call Mock to complete this step.
        generator = Mock()
        # For (status, reply), call self.request with '/retrieve'.
        status, reply = self.request("/retrieve", {}, generator)

        # Check that status matches 200.
        self.assertEqual(status, 200)
        # Check that reply['generation_performed'] is identical to False.
        self.assertIs(reply["generation_performed"], False)
        # Check that 'report' is absent from reply.
        self.assertNotIn("report", reply)
        # Verify that generator was never invoked.
        generator.assert_not_called()
