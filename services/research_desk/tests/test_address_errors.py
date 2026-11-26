"""Exercise address validation and public error translation through the Desk's HTTP API."""

import unittest
from unittest.mock import patch

import httpx

from services.research_desk import app as desk
from services.research_desk.context import ResultStore


class AddressErrorTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.enterContext(patch.object(desk, "MODE", "live"))
        self.enterContext(patch.object(desk, "store", ResultStore()))
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=desk.app), base_url="http://desk.test")
        )
        self.proposal = {key: desk.SAMPLE["request"][key] for key in ("address", "proposed_work")}

    async def submit_with_reply(self, status, body):
        upstream = httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(status, json=body)))
        with patch.object(desk.httpx, "AsyncClient", return_value=upstream):
            return await self.client.post("/api/analyze", json=self.proposal)

    async def test_blank_or_missing_fields_never_call_orchestrator(self):
        with patch.object(desk, "fetch_analysis") as upstream:
            for payload in ({"address": "  ", "proposed_work": ""}, {}):
                with self.subTest(payload=payload):
                    reply = await self.client.post("/api/analyze", json=payload)
                    self.assertEqual(reply.status_code, 422)
                    messages = {e["loc"][-1]: e["msg"] for e in reply.json()["detail"]}
                    self.assertEqual(set(messages), {"address", "proposed_work"})
                    if payload:
                        self.assertIn("New York City", messages["address"])
                        self.assertIn("work", messages["proposed_work"])
            upstream.assert_not_awaited()

    async def test_known_lookup_errors_return_safe_actions_and_allow_retry(self):
        for status, code, fragment in (
            (422, "invalid_address", "street address"),
            (422, "address_not_found", "couldn’t find"),
            (503, "address_lookup_unavailable", "try again"),
        ):
            with self.subTest(code=code):
                upstream_detail = {"code": code, "message": "private resolver diagnostics", "field": "internal"}
                reply = await self.submit_with_reply(status, {"detail": upstream_detail})
                self.assertEqual(reply.status_code, status)
                detail = reply.json()["detail"]
                self.assertEqual(detail["code"], code)
                self.assertIn(fragment, detail["message"])
                self.assertEqual(detail.get("field"), "address" if status == 422 else None)
                self.assertNotIn("private resolver", reply.text)
                self.assertFalse(desk.store.records)

        # Retrying the existing form after an error produces a real, session-owned result.
        reply = await self.submit_with_reply(200, desk.SAMPLE["response"])
        self.assertEqual(reply.status_code, 200)
        saved = await self.client.get("/api/results/" + reply.json()["analysis_id"])
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["address"], self.proposal["address"])

    async def test_unrecognized_errors_keep_the_generic_gateway_response(self):
        for status, detail in (
            (503, {"code": "address_not_found"}),
            (422, {"code": "address_lookup_unavailable"}),
            (422, {"code": ["invalid_address"]}),
            (422, [{"msg": "private resolver diagnostics"}]),
            (500, {"code": "address_not_found"}),
        ):
            with self.subTest(status=status, detail=detail):
                reply = await self.submit_with_reply(status, {"detail": detail})
                self.assertEqual(reply.status_code, 502)
                self.assertIsInstance(reply.json()["detail"], str)
                self.assertNotIn("private resolver", reply.text)
                self.assertFalse(desk.store.records)
