"""Contract checks with no model calls or upstream network access."""
from copy import deepcopy
import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from services.research_desk import app as desk
from services.research_desk.context import ResultStore, make_snapshot


class GatewayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        transport = httpx.ASGITransport(app=desk.app)
        self.client = await self.enterAsyncContext(httpx.AsyncClient(transport=transport, base_url="http://desk.test"))
        self.enterContext(patch.object(desk, "MODE", "demo"))
        self.enterContext(patch.object(desk, "store", ResultStore()))
        self.proposal = {k: desk.SAMPLE["request"][k] for k in ("address", "proposed_work")}

    async def saved(self):
        response = await self.client.post("/api/analyze", json=self.proposal)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    async def test_sample_source_precision_and_warning_semantics(self):
        config = await self.client.get("/api/config")
        self.assertIn("HttpOnly", config.headers["set-cookie"])
        self.assertEqual(config.json()["mode"], "demo")
        result = await self.saved()
        self.assertEqual(result["probability"], desk.SAMPLE["response"]["prediction"]["commission_probability"])
        self.assertEqual(result["threshold"], desk.SAMPLE["response"]["prediction"]["threshold"])
        self.assertEqual(result["pathway"], "STAFF")
        self.assertEqual([x["id"] for x in result["sources"]], ["R1", "P1", "P2"])
        self.assertIn("§2-14", result["sources"][0]["text"])
        self.assertEqual(result["sources"][1]["title"], "Permit LPC-22-11943")
        self.assertEqual(result["component_status"]["report"], "generated")

    async def test_saved_comparisons_and_chat_share_the_same_evidence(self):
        result = await self.saved()
        provider = self.enterContext(patch.object(desk.council, "answer_question", AsyncMock()))
        response = await self.client.post("/api/chat", json={
            "analysis_id": result["analysis_id"],
            "question": "Which precedents support this proposal?",
            "mode": "council",
        })
        self.assertEqual(response.status_code, 200)
        answer = response.json()
        self.assertEqual(answer["answer_origin"], "precedent_comparison")
        self.assertEqual([item["id"] for item in answer["citations"]], ["P1", "P2"])
        self.assertEqual(answer["source_links"], result["comparison"]["cards"][-1]["links"])
        self.assertTrue(answer["turn_id"])
        self.assertEqual((await self.client.get("/api/results/" + result["analysis_id"])).json(), result)
        provider.assert_not_awaited()

    async def test_archived_example_opens_without_a_live_prediction(self):
        self.enterContext(patch.object(desk, "MODE", "live"))
        upstream = self.enterContext(patch.object(desk, "fetch_analysis", AsyncMock()))
        page = await self.client.get("/precedent-example")
        self.assertEqual(page.status_code, 200)
        self.assertIn("precedent-example.js", page.text)
        response = await self.client.get("/api/examples/walton")
        self.assertEqual(response.status_code, 200)
        example = response.json()
        self.assertEqual(example["cards"][0]["id"], "LPC-19-26494")
        self.assertNotIn("probability", example)
        upstream.assert_not_awaited()

    async def test_demo_edits_cannot_reuse_sample_as_new_prediction(self):
        for field in ("address", "proposed_work"):
            reply = await self.client.post("/api/analyze", json={**self.proposal, field: "a changed proposal"})
            self.assertEqual(reply.status_code, 422)
        self.assertFalse(desk.store.records)

    async def test_cross_session_reads_and_chats_fail(self):
        context = await self.saved()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=desk.app), base_url="http://desk.test") as outsider:
            result = await outsider.get("/api/results/" + context["analysis_id"])
            chat = await outsider.post("/api/chat", json={"analysis_id": context["analysis_id"], "question": "Explain."})
            self.assertEqual([result.status_code, chat.status_code], [404, 404])
        forged = self.client.cookies.get(desk.COOKIE).split(".")[0] + "." + "0"*64
        self.client.cookies.clear()
        self.client.cookies.set(desk.COOKIE, forged)
        reply = await self.client.get("/api/results/" + context["analysis_id"])
        self.assertEqual(reply.status_code, 404)

    async def test_sessions_keep_two_results_addressable_and_chat_gets_original(self):
        self.enterContext(patch.object(desk, "MODE", "live"))
        upstream = self.enterContext(patch.object(desk, "fetch_analysis", AsyncMock(return_value=desk.SAMPLE["response"])))
        a = await self.saved()
        second = await self.client.post("/api/analyze", json={**self.proposal, "proposed_work": "Repair roof"})
        b = second.json()
        self.assertNotEqual(a["analysis_id"], b["analysis_id"])
        provider = self.enterContext(patch.object(desk.council, "answer_question", AsyncMock(return_value={"answer": "Example"})))
        ask = {"analysis_id": a["analysis_id"], "question": "Which evidence?", "mode": "quick"}
        reply = await self.client.post("/api/chat", json=ask)
        self.assertEqual(reply.json()["analysis_id"], a["analysis_id"])
        bound, question, mode, demo = provider.await_args.args
        self.assertEqual((bound, question, mode, demo), ({**a, "history": []}, "Which evidence?", "quick", False))
        self.assertEqual(upstream.await_count, 2)
        self.assertEqual((await self.client.post("/api/chat", json={**ask, "probability": 0.99})).status_code, 422)
        self.assertEqual((await self.client.get("/api/results/" + b["analysis_id"])).json()["proposed_work"], "Repair roof")

    async def test_followups_have_three_accepted_pairs_and_leave_result_immutable(self):
        result = await self.saved()
        snapshots = []
        async def answer(context, question, *args):
            snapshots.append(context)
            return {"answer": question + " response", "status": {
                "unknown": "insufficient_context", "failure": "unavailable", "interrupted": "partial",
            }.get(question, "answered")}
        self.enterContext(patch.object(desk.council, "answer_question", answer))
        previous = None
        for question in ("first", "second", "third", "fourth", "unknown", "failure", "interrupted"):
            reply = await self.client.post("/api/chat", json={
                "analysis_id": result["analysis_id"], "question": question, "previous_turn_id": previous,
            })
            self.assertEqual(reply.status_code, 200)
            next_turn = reply.json()["turn_id"]
            if question in ("failure", "interrupted"):
                self.assertIsNone(next_turn)
            else:
                self.assertTrue(next_turn)
                previous = next_turn
        self.assertEqual(snapshots[-1]["history"], [
            {"question": q, "answer": q + " response"} for q in ("third", "fourth", "unknown")
        ])
        self.assertEqual((await self.client.get("/api/results/" + result["analysis_id"])).json(), result)

    async def test_turn_ids_are_scoped_to_analysis_session_and_capacity(self):
        self.enterContext(patch.object(desk, "store", ResultStore(turn_capacity=1)))
        a, b = await self.saved(), await self.saved()
        async def ask(client, result, turn=None):
            return await client.post("/api/chat", json={"analysis_id": result["analysis_id"], "question": "Which rule?",
                                                       "previous_turn_id": turn})
        old = (await ask(self.client, a)).json()["turn_id"]
        self.assertEqual((await ask(self.client, b, old)).status_code, 404)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=desk.app), base_url="http://desk.test") as other:
            foreign = (await other.post("/api/analyze", json=self.proposal)).json()
            self.assertEqual((await ask(other, a, old)).status_code, 404)
            self.assertEqual((await ask(other, foreign, old)).status_code, 404)
        keep = (await ask(self.client, a, old)).json()["turn_id"]
        self.assertTrue(keep)
        self.assertEqual((await ask(self.client, a, old)).status_code, 404)
        self.assertEqual((await ask(self.client, a, keep)).status_code, 200)

    async def test_concurrent_siblings_branch_and_fresh_questions_are_independent(self):
        result = await self.saved()
        histories = {}
        async def answer(context, question, *args):
            histories[question] = [pair["question"] for pair in context["history"]]
            await asyncio.sleep(0)
            return {"answer": question, "status": "answered"}
        self.enterContext(patch.object(desk.council, "answer_question", answer))
        async def ask(question, parent=None):
            return (await self.client.post("/api/chat", json={"analysis_id": result["analysis_id"],
                           "question": question, "previous_turn_id": parent})).json()["turn_id"]
        root = await ask("root")
        left, right = await asyncio.gather(ask("left", root), ask("right", root))
        await asyncio.gather(ask("one", left), ask("two", right), ask("independent"))
        self.assertEqual(histories, {"root": [], "left": ["root"], "right": ["root"],
                                     "one": ["root", "left"], "two": ["root", "right"], "independent": []})

    async def test_expired_result_rejects_pending_turn(self):
        now = [0]
        self.enterContext(patch.object(desk, "store", ResultStore(ttl=10, clock=lambda: now[0])))
        result = await self.saved()
        async def answer(*args):
            now[0] = 11
            return {"answer": "too late", "status": "answered"}
        self.enterContext(patch.object(desk.council, "answer_question", answer))
        reply = await self.client.post("/api/chat", json={"analysis_id": result["analysis_id"], "question": "Explain"})
        self.assertEqual(reply.status_code, 404)
        self.assertFalse(desk.store.records)

    async def test_provider_error_preserves_analysis_and_excludes_provider_secrets(self):
        context = await self.saved()
        self.enterContext(patch.object(desk.council, "answer_question", AsyncMock(side_effect=RuntimeError("private provider text"))))
        reply = await self.client.post("/api/chat", json={"analysis_id": context["analysis_id"], "question": "Explain"})
        self.assertEqual(reply.status_code, 503)
        self.assertNotIn("private provider", reply.text)
        self.assertEqual((await self.client.get("/api/results/" + context["analysis_id"])).json(), context)

    async def test_live_upstream_payload_and_unavailable_predictor(self):
        self.enterContext(patch.object(desk, "MODE", "live"))
        captured = []
        def respond(request):
            import json
            captured.append((request.url.path, json.loads(request.content)))
            return httpx.Response(200, json={
                "prediction": {"error": "failed"}, "retrieved_evidence": {"matches": {"rule": [
                    {"id": "rule-123", "document": "One rule", "metadata": {"source": "Title 63"}}
                ]}},
                "component_status": {"prediction": "unavailable", "retrieval": "partial", "report": "skipped"},
                "warnings": ["PREDICTION_UNAVAILABLE"],
            })
        upstream = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        self.enterContext(patch.object(desk.httpx, "AsyncClient", return_value=upstream))
        result = await self.saved()
        self.assertEqual(captured, [("/analyze", self.proposal)])
        self.assertIsNone(result["probability"])
        self.assertIsNone(result["pathway"])
        self.assertEqual(result["sources"][0]["upstream_id"], "rule-123")
        self.assertEqual(result["component_status"], {"prediction": "unavailable", "retrieval": "partial", "report": "skipped"})

    async def test_live_error_and_malformed_responses(self):
        self.enterContext(patch.object(desk, "MODE", "live"))
        for kind, status in [("timeout", 504), ("upstream-error", 502), ("bad-shape", 502), ("bad-json", 502)]:
            def respond(request):
                if kind == "timeout":
                    raise httpx.ReadTimeout("private upstream details")
                if kind == "upstream-error":
                    return httpx.Response(500, text="private upstream details")
                if kind == "bad-json":
                    return httpx.Response(200, content=b"incomplete")
                return httpx.Response(200, json=[])
            upstream = httpx.AsyncClient(transport=httpx.MockTransport(respond))
            with patch.object(desk.httpx, "AsyncClient", return_value=upstream):
                reply = await self.client.post("/api/analyze", json=self.proposal)
            self.assertEqual(reply.status_code, status, kind)
            self.assertNotIn("private upstream", reply.text)
        self.assertFalse(desk.store.records)


class ContextTests(unittest.TestCase):
    def test_expiry_capacity_and_snapshot_immutability(self):
        now = [100]
        store = ResultStore(2, 30, clock=lambda: now[0])
        first = store.save("A", {"value": [1]})
        first["value"].append(2)
        self.assertEqual(store.load("A", first["analysis_id"])["value"], [1])
        second = store.save("B", {})
        store.save("C", {})
        self.assertIsNone(store.load("A", first["analysis_id"]))
        now[0] = 130
        self.assertIsNone(store.load("B", second["analysis_id"]))

    def test_zero_probability_is_valid_and_fallback_zero_threshold_is_unknown(self):
        raw = deepcopy(desk.SAMPLE["response"])
        raw["prediction"].update(commission_probability=0, threshold=0)
        result = make_snapshot("sample", "sample", raw)
        self.assertEqual(result["probability"], 0)
        self.assertIsNone(result["threshold"])
        self.assertTrue(result["warnings"])
        for invalid in (True, "0", float("nan"), 2):
            raw["prediction"]["commission_probability"] = invalid
            result = make_snapshot("sample", "sample", raw)
            self.assertIsNone(result["pathway"])
            self.assertIsNone(result["probability"])

    def test_unavailable_evidence_and_generation_do_not_create_citations(self):
        result = make_snapshot("address", "work", {
            "prediction": {}, "retrieved_evidence": {"rules": "N/A", "permits": "No permits found."},
            "report": "RAG service offline.", "component_status": {"retrieval": "unavailable", "report": "failed"}
        })
        self.assertEqual(result["sources"], [])
        self.assertIsNone(result["report"])


if __name__ == "__main__":
    unittest.main()
