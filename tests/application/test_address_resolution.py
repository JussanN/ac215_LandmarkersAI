"""Exercise the /analyze boundary without calling NYC GeoSearch, Vertex, or RAG."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
import requests
from fastapi.testclient import TestClient

from data.preparation import prepare_proposal as prep
from services.orchestrator import app as orchestrator


ADDRESS = "17 King Street, New York, NY"
PROPOSAL = {"address": ADDRESS, "proposed_work": "Repair a window."}


def http_reply(status, payload):
    """Build a real requests response, including the invalid-JSON case."""
    reply = requests.Response()
    reply.status_code = status
    reply._content = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    return reply


class AddressResolutionTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(orchestrator.app))
        self.enterContext(patch.object(orchestrator, "PROPERTY_RESOLVER_URL", "http://resolver/resolve"))
        self.enterContext(patch.object(orchestrator, "RAG_SERVICE_URL", "http://rag/query"))
        self.post = self.enterContext(patch.object(orchestrator.requests, "post"))
        self.vertex = self.enterContext(patch.object(orchestrator, "get_vertex_endpoint"))
        # The orchestrator already resolved the address. Preparation must not repeat the lookup.
        self.geosearch = self.enterContext(
            patch.object(
                prep.geosearch, "resolve_address", side_effect=AssertionError("unexpected second GeoSearch lookup")
            )
        )

    def test_blank_fields_skip_all_dependencies(self):
        for field in ("address", "proposed_work"):
            for value in ("", "  "):
                with self.subTest(field=field, value=value):
                    response = self.client.post("/analyze", json={**PROPOSAL, field: value})
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(response.json()["detail"][0]["loc"][-1], field)
        self.post.assert_not_called()
        self.vertex.assert_not_called()

    def test_address_errors_stop_before_prepare_vertex_or_rag(self):
        with patch.object(orchestrator, "prepare_proposal") as prepare:
            for status, resolution, code in (
                (400, "invalid_address", "invalid_address"),
                (404, "not_found", "address_not_found"),
            ):
                with self.subTest(code=code):
                    self.post.reset_mock()
                    self.post.return_value = http_reply(
                        status, {"input_address": ADDRESS, "status": resolution, "message": "private diagnostic"}
                    )
                    response = self.client.post("/analyze", json=PROPOSAL)
                    self.assertEqual(response.status_code, 422)
                    detail = response.json()["detail"]
                    self.assertEqual((detail["code"], detail["field"]), (code, "address"))
                    self.assertNotIn("private diagnostic", detail["message"])
                    self.post.assert_called_once()
            prepare.assert_not_called()
        self.vertex.assert_not_called()

    def test_lookup_failures_and_broken_contracts_are_retryable(self):
        # A route 404, timeout or inconsistent status is never a confirmed unmatched address.
        replies = (
            http_reply(404, {"detail": "Not Found"}),
            http_reply(403, {"detail": "auth error"}),
            http_reply(200, {"input_address": ADDRESS, "status": "resolved"}),
            http_reply(200, {"input_address": ADDRESS, "status": "not_found"}),
            http_reply(200, b"<html>proxy error</html>"),
            http_reply(504, {"input_address": ADDRESS, "status": "error"}),
            requests.Timeout("private diagnostic"),
        )
        with patch.object(orchestrator, "prepare_proposal") as prepare:
            for reply in replies:
                with self.subTest(reply=reply):
                    self.post.reset_mock()
                    self.post.side_effect = [reply]
                    response = self.client.post("/analyze", json=PROPOSAL)
                    self.assertEqual(response.status_code, 503)
                    detail = response.json()["detail"]
                    self.assertEqual(detail["code"], "address_lookup_unavailable")
                    self.assertNotIn("field", detail)
                    self.assertNotIn("private diagnostic", detail["message"])
                    self.post.assert_called_once()
            prepare.assert_not_called()
        self.vertex.assert_not_called()

    def test_resolved_address_missing_from_lpc_table_keeps_its_analysis(self):
        # An address can resolve successfully even when our prepared LPC dataset has no row.
        self.post.side_effect = [
            http_reply(
                200,
                {
                    "input_address": ADDRESS,
                    "normalized_address": "17 KING STREET",
                    "status": "resolved",
                    "bbl": "1005200040",
                    "borough": "MANHATTAN",
                },
            ),
            http_reply(
                200, {"retrieved_rules": "Rule excerpt", "retrieved_permits": "Permit excerpt", "report": "Report text"}
            ),
        ]
        self.vertex.return_value.predict.return_value = SimpleNamespace(
            predictions=[
                {"commission_probability": 0.01, "predicted_pathway": "STAFF", "threshold": 0.03},
            ]
        )
        with patch.object(prep, "load_prepared_buildings", return_value=pd.DataFrame(columns=["bbl_normalized"])):
            response = self.client.post("/analyze", json=PROPOSAL)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertFalse(body["lookup"]["lpc_match_found"])
        self.assertEqual(body["prediction"]["predicted_pathway"], "STAFF")
        self.assertEqual(body["property"]["resolved_address"], "17 KING STREET")
        self.assertEqual(
            [call.args[0] for call in self.post.call_args_list], ["http://resolver/resolve", "http://rag/query"]
        )
        self.geosearch.assert_not_called()
