"""Reproduce the two incomplete council answers with a local ASGI app and fake model calls."""
from contextlib import asynccontextmanager
from copy import deepcopy
import json
import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from services.research_desk import app as desk
from services.research_desk import council
from services.research_desk.context import ResultStore


@asynccontextmanager
async def offline_client():
    yield object()


class LiveChatFallbackTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.enterContext(patch.object(desk, "MODE", "live"))
        self.enterContext(patch.object(desk, "store", ResultStore()))
        self.enterContext(patch.object(council, "_client", offline_client))
        self.enterContext(patch.dict(os.environ, {
            "DESK_PROJECT": "offline-test",
            "DESK_ANALYST_MODEL": "analyst-model",
            "DESK_REVIEWER_MODEL": "reviewer-model",
            "DESK_CHAIR_MODEL": "reviewer-model",
        }, clear=True))
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=desk.app), base_url="http://desk.test",
        ))
        self.body = deepcopy(desk.SAMPLE["response"])
        self.enterContext(patch.object(desk, "fetch_analysis", AsyncMock(return_value=self.body)))
        self.proposal = {name: desk.SAMPLE["request"][name] for name in ("address", "proposed_work")}

    async def ask(self, question, generate, mode="council"):
        capture = await self.client.post("/api/analyze", json=self.proposal)
        self.assertEqual(capture.status_code, 200)
        snapshot = capture.json()
        with patch.object(council, "_generate", side_effect=generate):
            chat = await self.client.post("/api/chat", json={
                "analysis_id": snapshot["analysis_id"], "question": question, "mode": mode,
            })
        self.assertEqual(chat.status_code, 200)
        self.assertEqual((await self.client.get("/api/results/" + snapshot["analysis_id"])).json(), snapshot)
        return snapshot, chat.json()

    def assert_original_quotes(self, snapshot, reply):
        texts = {s["id"]: s["text"] for s in snapshot["sources"]}
        for citation in reply["citations"]:
            self.assertTrue(citation["quote"].strip())
            self.assertIn(citation["quote"], texts[citation["id"]])

    async def test_source_question_when_neither_reviewer_returns(self):
        snap, reply = await self.ask("Which sources support the analysis?", RuntimeError("offline"))
        self.assertEqual(reply["status"], "unavailable")
        self.assertEqual(reply["answer_origin"], "saved_analysis")
        self.assertEqual(reply["rounds"], [])
        kinds = {source["id"]: source["kind"] for source in snap["sources"]}
        self.assertEqual({kinds[c["id"]] for c in reply["citations"]}, {"rule", "permit"})
        self.assert_original_quotes(snap, reply)
        self.assertIn("permit", reply["answer"].lower())

    async def test_next_steps_when_only_abstaining_reviewer_returns(self):
        async def generate(client, model, role, context, question, peers):
            if role == council.REVIEWER:
                return {"kind": "insufficient", "finding": "", "citations": []}, model
            raise RuntimeError("offline")

        snap, reply = await self.ask("Based on the predicted result, what should I do next?", generate)
        self.assertEqual(reply["status"], "partial")
        self.assertEqual(reply["answer_origin"], "saved_analysis")
        self.assertEqual([r["role"] for r in reply["rounds"]], [council.REVIEWER])
        self.assertRegex(reply["answer"].lower(), r"brickmold|divided lights|muntins|historic finish")
        self.assertTrue(reply["citations"])
        self.assert_original_quotes(snap, reply)

    async def test_no_evidence_fallback_never_cites_generated_report_or_model_score(self):
        self.body["component_status"] = {"retrieval": "unavailable", "report": "generated"}
        self.body["report"] = "Incorrect unverified excerpt in generated text"
        snap, reply = await self.ask("Which sources support the analysis?", RuntimeError("offline"), mode="quick")
        self.assertEqual(snap["sources"], [])
        self.assertEqual(reply["status"], "unavailable")
        self.assertEqual(reply["citations"], [])
        self.assertNotIn("Incorrect unverified excerpt", reply["answer"])
        self.assertRegex(reply["answer"].lower(), r"no |missing|unavailable|without|could not|does not")

    async def test_completed_grounded_review_keeps_the_model_answer(self):
        def generate(client, model, role, context, question, peers):
            # Return a valid finding for a model that did complete.
            return {"kind": "evidence", "finding": "Compare the proposed windows to the historic divided lights.",
                    "citations": [{"id": "R1", "quote": "historic condition had no divided lights"}]}, model

        snap, reply = await self.ask("Which rule supports this?", generate, mode="quick")
        self.assertEqual(reply["status"], "answered")
        self.assertEqual(reply["answer"], "Compare the proposed windows to the historic divided lights.")
        self.assert_original_quotes(snap, reply)

    async def test_score_only_final_answer_to_source_question_is_marked_insufficient(self):
        def only_prediction(client, model, role, context, question, peers):
            return {"kind": "prediction", "finding": "", "citations": []}, model

        snap, reply = await self.ask("Which sources support the analysis?", only_prediction)
        self.assertEqual(reply["rounds"][-1]["role"], council.CHAIR)
        self.assertEqual(reply["status"], "insufficient_context")
        self.assertEqual(reply["answer_origin"], "saved_analysis")
        self.assertTrue(reply["citations"])
        self.assert_original_quotes(snap, reply)


class LivePassageAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_provider_can_select_only_offered_passages(self):
        from types import SimpleNamespace
        from services.research_desk.context import make_snapshot

        sample = desk.SAMPLE
        snapshot = make_snapshot(sample["request"]["address"], sample["request"]["proposed_work"],
                                 sample["response"])
        snapshot["analysis_id"] = "adapter-quality-test"
        first_source = snapshot["sources"][0]
        for selection in ("offered", "invented", "generated_quote"):
            with self.subTest(selection=selection):
                expected_citations = []

                async def provider(*, model, contents, config):
                    offered = json.loads(contents)["saved_analysis"]["sources"][0]
                    passage = offered["passages"][0]
                    expected_citations.append({"id": offered["id"], "quote": passage["text"]})
                    key = {
                        "offered": passage["key"],
                        "invented": "R999.999",
                        "generated_quote": {"id": offered["id"], "quote": passage["text"]},
                    }[selection]
                    raw = {"kind": "evidence", "finding": "Review the cited passage for its scope.", "citations": [key]}
                    part = SimpleNamespace(text=json.dumps(raw), thought=False)
                    candidate = SimpleNamespace(content=SimpleNamespace(parts=[part]), finish_reason="STOP")
                    return SimpleNamespace(candidates=[candidate], model_version=model)

                @asynccontextmanager
                async def transport():
                    yield SimpleNamespace(models=SimpleNamespace(generate_content=provider))

                with patch.dict(os.environ, {"DESK_PROJECT": "test", "DESK_ANALYST_MODEL": "test-fast"}, clear=True), \
                        patch.object(council, "_client", transport):
                    reply = await council.answer_question(snapshot, "Which source supports this?", "quick", False)

                self.assertTrue(expected_citations, "The generation request must expose fetchable saved passages")
                self.assertIn(expected_citations[0]["quote"], first_source["text"])
                if selection == "offered":
                    self.assertEqual(reply["status"], "answered", reply)
                    self.assertEqual(reply["citations"], expected_citations)
                else:
                    self.assertEqual(reply["status"], "unavailable", reply)
                    self.assertEqual(reply["rounds"], [])
                    self.assertEqual(reply["citations"], [])
