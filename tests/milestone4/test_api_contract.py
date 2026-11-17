"""Exercise the real gateway route and RAG HTTP handler with provider doubles.

The resolver reply, prepared data, Chroma collection, Vertex result, and Gemini
answer are synthetic test fixtures. FastAPI validation, gateway logic, HTTP
requests, RAG request handling, and JSON serialization use production code.
"""

from copy import deepcopy
from http.server import HTTPServer
import json
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import requests

from services.orchestrator import app as gateway
from src import app as rag


PROPOSAL = {
    "property": {
        "input_address": "17 King Street, New York, NY",
        "resolved_address": "17 KING STREET",
        "borough": "MANHATTAN",
        "block": "520",
        "lot": "40",
        "bbl": "1005200040",
    },
    "lookup": {
        "method": "BBL",
        "lpc_match_found": True,
        "matching_record_count": 1,
        "designation_types": ["HISTORIC_DISTRICT"],
        "designation_names": ["Fixture historic district"],
    },
    "model_inputs": {"feature_work_tokens": "WINDOW_REPLACEMENT"},
}
REQUEST = {
    "address": "17 King Street, New York, NY",
    "proposed_work": "Replace existing wood windows with aluminum windows",
    "operating_mode": "standard",
}
PREDICTION = {
    "commission_probability": 0.006671603612091908,
    "predicted_pathway": "STAFF",
    "threshold": 0.03102590674256369,
}


class QuietHandler(rag.RagHandler):
    """Keep RAG handling real and supply only a synthetic resolver boundary."""

    def log_message(self, format, *args):
        pass

    def do_POST(self):
        if self.path == "/resolve":
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_json(200, {
                **PROPOSAL["property"],
                "normalized_address": "17 KING STREET",
            })
            return
        if self.server.rag_override is not None:
            self.rfile.read(int(self.headers["Content-Length"]))
            status, body = self.server.rag_override
            self.send_json(status, body)
            return
        super().do_POST()


class ApiContractTests(unittest.TestCase):
    def setUp(self):
        self.documents = {
            "rule": ["Synthetic rule excerpt used only by automated tests."],
            "permit": ["Synthetic permit excerpt used only by automated tests."],
        }
        self.collection = Mock()
        self.collection.query.side_effect = self.query
        self.index = {
            "status": "ok",
            "collection": "nyc_landmarks",
            "count": 2,
            "data_version": "fixture-m4",
            "index_build_id": "fixture-build",
        }
        self.ready = self.enterContext(patch.object(
            rag, "ready_collection", return_value=(self.collection, self.index),
        ))
        self.generate = self.enterContext(patch.object(
            rag, "generate_report", return_value="Synthetic generated report.",
        ))
        self.prepare = self.enterContext(patch.object(
            gateway, "prepare_proposal", return_value=deepcopy(PROPOSAL),
        ))
        self.endpoint = Mock()
        self.endpoint.predict.return_value = SimpleNamespace(
            predictions=[deepcopy(PREDICTION)],
        )
        self.vertex = self.enterContext(patch.object(
            gateway, "get_vertex_endpoint", return_value=self.endpoint,
        ))
        self.token = self.enterContext(patch.object(
            gateway, "get_id_token", side_effect=AssertionError("Local HTTP needs no token"),
        ))
        self.server = HTTPServer(("127.0.0.1", 0), QuietHandler)
        self.server.rag_override = None
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"
        self.enterContext(patch.object(gateway, "PROPERTY_RESOLVER_URL", self.base_url + "/resolve"))
        self.enterContext(patch.object(gateway, "RAG_SERVICE_URL", self.base_url + "/query"))
        self.client = self.enterContext(TestClient(gateway.app))

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def query(self, **kwargs):
        kind = kwargs["where"]["type"]
        documents = self.documents[kind]
        return {
            "documents": [documents],
            "ids": [[f"fixture-{kind}-{i}" for i in range(len(documents))]],
            "metadatas": [[{"type": kind, "source": "synthetic-test"} for _ in documents]],
            "distances": [[0.25 for _ in documents]],
        }

    def analyze(self):
        response = self.client.post("/analyze", json=REQUEST)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_success_runs_gateway_to_rag_over_http_and_preserves_citations(self):
        body = self.analyze()
        self.assertEqual(body["component_status"], {
            "prediction": "available", "retrieval": "available", "report": "generated",
        })
        self.assertEqual(body["warnings"], [])
        self.assertEqual(body["report"], "Synthetic generated report.")
        evidence = body["retrieved_evidence"]
        self.assertEqual(evidence["rules"], self.documents["rule"][0])
        self.assertEqual(evidence["matches"]["permit"][0]["id"], "fixture-permit-0")
        self.assertEqual(evidence["index"], self.index)
        self.endpoint.predict.assert_called_once_with(instances=[PROPOSAL["model_inputs"]])
        self.token.assert_not_called()
        self.generate.assert_called_once()
        prompt = self.generate.call_args.args[0]
        self.assertIn("17 KING STREET", prompt)
        self.assertIn("0.7%", prompt)
        self.assertIn(self.documents["rule"][0], prompt)

    def test_vertex_failure_keeps_evidence_and_skips_generation(self):
        self.endpoint.predict.side_effect = RuntimeError("Synthetic endpoint outage")
        body = self.analyze()
        self.assertEqual(body["component_status"], {
            "prediction": "unavailable", "retrieval": "available", "report": "skipped",
        })
        self.assertEqual(set(body["warnings"]), {"PREDICTION_UNAVAILABLE", "REPORT_SKIPPED"})
        self.assertTrue(body["retrieved_evidence"]["matches"]["rule"])
        self.assertNotIn("commission_probability", body["prediction"])
        self.assertTrue(body["report"].startswith("Prediction unavailable."))
        self.generate.assert_not_called()

    def test_retrieval_failure_does_not_generate_a_report(self):
        self.ready.side_effect = RuntimeError("Synthetic index outage")
        body = self.analyze()
        self.assertEqual(body["component_status"], {
            "prediction": "available", "retrieval": "unavailable", "report": "failed",
        })
        self.assertEqual(set(body["warnings"]), {"RAG_EVIDENCE_UNAVAILABLE", "REPORT_UNAVAILABLE"})
        self.assertIsNone(body["report"])
        self.generate.assert_not_called()

    def test_generation_failure_retains_rules_permits_and_source_metadata(self):
        self.generate.side_effect = RuntimeError("Synthetic Gemini outage")
        body = self.analyze()
        self.assertEqual(body["component_status"], {
            "prediction": "available", "retrieval": "available", "report": "failed",
        })
        self.assertEqual(body["warnings"], ["REPORT_UNAVAILABLE"])
        self.assertIsNone(body["report"])
        self.assertEqual(body["retrieved_evidence"]["rules"], self.documents["rule"][0])
        self.assertEqual(body["retrieved_evidence"]["index"], self.index)

    def test_one_missing_source_type_is_explicitly_partial(self):
        for kind in ("rule", "permit"):
            with self.subTest(missing=kind):
                previous = self.documents[kind]
                self.documents[kind] = []
                body = self.analyze()
                self.assertEqual(body["component_status"]["retrieval"], "partial")
                self.assertEqual(body["warnings"], ["RAG_EVIDENCE_PARTIAL"])
                self.assertEqual(body["retrieved_evidence"]["matches"][kind], [])
                self.documents[kind] = previous

    def test_no_evidence_is_unavailable(self):
        self.documents = {"rule": [], "permit": []}
        body = self.analyze()
        self.assertEqual(body["component_status"]["retrieval"], "unavailable")
        self.assertIsNone(body["report"])
        self.generate.assert_not_called()

    def test_zero_probability_is_a_usable_prediction(self):
        self.endpoint.predict.return_value.predictions[0]["commission_probability"] = 0.0
        body = self.analyze()
        self.assertEqual(body["prediction"]["commission_probability"], 0.0)
        self.assertEqual(body["component_status"]["prediction"], "available")
        self.assertIn("0.0%", self.generate.call_args.args[0])

    def test_missing_or_invalid_probability_never_becomes_zero(self):
        for score in (None, True, "0.2", -0.1, 1.1, float("nan"), float("inf")):
            with self.subTest(score=score):
                self.endpoint.predict.return_value.predictions[0]["commission_probability"] = score
                body = self.analyze()
                self.assertEqual(body["component_status"]["prediction"], "unavailable")
                self.assertNotIn("commission_probability", body["prediction"])
        self.generate.assert_not_called()

    def test_unknown_or_missing_pathway_skips_generation(self):
        for pathway in (None, "", " ", "UNKNOWN"):
            with self.subTest(pathway=pathway):
                self.endpoint.predict.return_value.predictions[0]["predicted_pathway"] = pathway
                body = self.analyze()
                self.assertEqual(body["component_status"]["prediction"], "unavailable")
        self.generate.assert_not_called()

    def test_empty_inputs_use_fastapi_validation_before_dependencies(self):
        for payload in ({}, {**REQUEST, "address": ""}, {**REQUEST, "proposed_work": ""}):
            with self.subTest(payload=payload):
                response = self.client.post("/analyze", json=payload)
                self.assertEqual(response.status_code, 422)
        self.prepare.assert_not_called()
        self.vertex.assert_not_called()

    def test_preparation_failure_is_an_http_error(self):
        self.prepare.side_effect = RuntimeError("Synthetic prepared data missing")
        response = self.client.post("/analyze", json=REQUEST)
        self.assertEqual(response.status_code, 500)
        self.vertex.assert_not_called()
        self.generate.assert_not_called()

    def test_both_dependency_outages_do_not_claim_model_success(self):
        self.endpoint.predict.side_effect = RuntimeError("Synthetic endpoint outage")
        with patch.object(gateway.requests, "post", side_effect=requests.ConnectionError("Synthetic network outage")):
            body = self.analyze()
        self.assertEqual(body["component_status"], {
            "prediction": "unavailable", "retrieval": "unavailable", "report": "failed",
        })
        self.assertIsNone(body["report"])
        self.assertIn("PREDICTION_UNAVAILABLE", body["warnings"])

    def test_legacy_m3_response_keeps_its_text_fields(self):
        self.server.rag_override = (200, {
            "retrieved_rules": "Legacy rule excerpt",
            "retrieved_permits": "Legacy permit excerpt",
            "report": "Legacy generated report",
        })
        body = self.analyze()
        self.assertEqual(body["component_status"]["report"], "generated")
        self.assertEqual(body["report"], "Legacy generated report")
        self.assertEqual(body["retrieved_evidence"]["matches"], {"rule": [], "permit": []})
        self.assertIsNone(body["retrieved_evidence"]["index"])

    def test_legacy_error_text_never_counts_as_retrieved_evidence(self):
        self.server.rag_override = (200, {
            "retrieved_rules": "Service unreachable over network.",
            "retrieved_permits": "Service unreachable over network.",
            "report": "RAG service offline. Review pathway model completed successfully.",
        })
        body = self.analyze()
        self.assertEqual(body["component_status"]["retrieval"], "unavailable")
        self.assertEqual(body["component_status"]["report"], "failed")
        self.assertIsNone(body["report"])

    def test_non_json_rag_failure_is_an_explicit_partial_result(self):
        actual_post = requests.post

        def post(url, **kwargs):
            if url.endswith("/query"):
                response = requests.Response()
                response.status_code = 502
                response._content = b"<html>Synthetic proxy error</html>"
                return response
            return actual_post(url, **kwargs)

        with patch.object(gateway.requests, "post", side_effect=post):
            body = self.analyze()
        self.assertEqual(body["component_status"]["report"], "failed")
        self.assertIsNone(body["report"])


class AuthenticationTests(unittest.TestCase):
    def test_local_http_does_not_request_a_google_token(self):
        with patch.object(gateway, "get_id_token") as token:
            headers = gateway.service_headers("http://rag_service:8001/query")
        self.assertEqual(headers, {"Content-Type": "application/json"})
        token.assert_not_called()

    def test_https_call_sends_a_bearer_token(self):
        with patch.object(gateway, "get_id_token", return_value="synthetic-token"):
            headers = gateway.service_headers("https://example.run.app/query")
        self.assertEqual(headers["Authorization"], "Bearer synthetic-token")

    def test_cloud_run_token_audience_is_the_service_origin(self):
        with patch.object(gateway.id_token, "fetch_id_token", return_value="synthetic-token") as fetch:
            token = gateway.get_id_token("https://example.run.app/query?ignored=1")
        self.assertEqual(token, "synthetic-token")
        self.assertEqual(fetch.call_args.args[1], "https://example.run.app")


if __name__ == "__main__":
    unittest.main()
