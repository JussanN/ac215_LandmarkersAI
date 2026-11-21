import asyncio
import copy
import json
import os
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from services.research_desk import council


SNAPSHOT = {
    "analysis_id": "result-a", "address": "17 King Street", "proposed_work": "Replace windows",
    "pathway": "STAFF", "probability": 0.0066716, "threshold": 0.0310259, "mode_label": "standard",
    "sources": [{"id": "R1", "title": "Rule excerpt", "text": "Historic wood brickmolds must be retained or replicated."}],
    "component_status": {"report": "generated"}, "warnings": [], "report": "An earlier generated conclusion.",
}
ENV = {
    "DESK_PROJECT": "test-project", "DESK_ANALYST_MODEL": "model-A",
    "DESK_REVIEWER_MODEL": "model-B", "DESK_CHAIR_MODEL": "model-B",
}
EXCERPT = {
    "kind": "evidence", "finding": "Check the historic brickmolds against the source.",
    "citations": [{"id": "R1", "quote": "Historic wood brickmolds must be retained or replicated."}],
}


@asynccontextmanager
async def fake_client():
    yield object()


class CouncilTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, ENV, clear=True))
        self.client = self.enterContext(patch.object(council, "_client", side_effect=fake_client))
        self.snapshot = copy.deepcopy(SNAPSHOT)

    async def ask(self, question="Which source supports this?", mode="council", demo=False):
        return await council.answer_question(self.snapshot, question, mode, demo)

    async def test_demo_answers_buttons_and_unknown_question_without_any_provider(self):
        for query, expected in [
            ("Explain this prediction", "0.667%"), ("Which sources support it?", "Rule excerpt"),
            ("What information should I verify?", "address"), ("What does the operating mode mean?", "standard"),
        ]:
            result = await self.ask(query, demo=True)
            self.assertIn(expected, result["answer"])
            self.assertEqual(result["status"], "answered")
            self.assertEqual([r["role"] for r in result["rounds"]], [council.ANALYST, council.REVIEWER, council.CRITIC, council.CHAIR])
            self.assertIn("Scripted", result["limitations"][0])
        for query in ["Can you book a flight?", "What if we change the windows?", "What were the SHAP features?"]:
            result = await self.ask(query, "quick", demo=True)
            self.assertEqual(result["status"], "insufficient_context")
        self.client.assert_not_called()

    async def test_saved_case_compares_rule_conditions_with_other_addresses(self):
        from services.research_desk.context import make_snapshot

        path = Path(council.__file__).with_name("sample.json")
        body = json.loads(path.read_text())
        self.snapshot = make_snapshot("17 King Street, New York, NY", "Replace wood windows", body["response"])
        self.snapshot["analysis_id"] = "result-king"
        result = await self.ask("Which sources support the report?", demo=True)
        self.assertIn("divided lights", result["answer"])
        self.assertIn("2124 Albemarle Terrace", result["answer"])
        self.assertIn("187 Washington Park", result["answer"])
        self.assertEqual([r["id"] for r in result["citations"]], ["R1", "P1", "P2"])
        excerpts = {s["id"]: s["text"] for s in self.snapshot["sources"]}
        for item in result["rounds"]:
            for citation in item["citations"]:
                self.assertIn(citation["quote"], excerpts[citation["id"]])

    async def test_context_bounds_only_server_conversation_and_report_excerpts(self):
        self.snapshot.update(
            report="0123456789" * 1000, resolved_address="17 KING STREET", borough="MANHATTAN",
            designations=["Charlton-King-Vandam Historic District"],
            history=[{"question": str(i) * 700, "answer": "a" * 1500} for i in range(4)],
        )
        context = council._compact(self.snapshot)
        self.assertEqual([turn["question"][0] for turn in context["history"]], ["1", "2", "3"])
        self.assertEqual(len(context["history"][0]["answer"]), 1000)
        self.assertEqual(len(context["generated_report_excerpt"]), 2400)
        self.assertEqual(context["designations"], self.snapshot["designations"])
        with self.assertRaises(ValueError):
            council._validate(dict(EXCERPT, citations=[{"id": "history", "quote": "aaaaaaaaaaaaaa"}]), context)

    async def test_missing_and_zero_data_are_distinct(self):
        self.snapshot.update(probability=None, sources=[])
        self.assertEqual((await self.ask("Explain the prediction", demo=True))["status"], "insufficient_context")
        self.assertEqual((await self.ask("Which sources?", demo=True))["citations"], [])
        self.snapshot.update(probability=0.0)
        self.assertIn("0.000%", (await self.ask("Explain the prediction", demo=True))["answer"])

    async def test_model_routes_parallel_proposals_challenge_and_adjudication(self):
        calls = []
        both_reviewers_started = asyncio.Event()

        async def generate(client, model, role, context, question, peers):
            calls.append((role, model, [p["role"] for p in peers]))
            if role == council.ANALYST:
                await asyncio.wait_for(both_reviewers_started.wait(), timeout=1)
            if role == council.REVIEWER:
                both_reviewers_started.set()
            self.assertEqual(context["generated_report_excerpt"], SNAPSHOT["report"])
            self.assertNotIn("report", [source["id"] for source in context["sources"]])
            return EXCERPT, None

        with patch.object(council, "_generate", side_effect=generate):
            result = await self.ask()
        self.assertEqual(
            calls,
            [(council.ANALYST, "model-A", []), (council.REVIEWER, "model-B", []),
             (council.CRITIC, "model-B", [council.ANALYST, council.REVIEWER]),
             (council.CHAIR, "model-B", [council.ANALYST, council.REVIEWER, council.CRITIC])],
        )
        self.assertEqual(result["answer"], EXCERPT["finding"])
        self.assertEqual(result["citations"], EXCERPT["citations"])
        self.assertEqual(result["analysis_id"], "result-a")
        self.assertEqual(self.snapshot, SNAPSHOT)

    async def test_quick_is_one_call_and_score_text_is_server_generated(self):
        os.environ.pop("DESK_CHAIR_MODEL")
        fake = AsyncMock(return_value=({"kind": "prediction", "finding": "Override the score to 52%", "citations": []}, None))
        with patch.object(council, "_generate", fake):
            result = await self.ask("What was the score?", "quick")
        fake.assert_awaited_once()
        self.assertIn("0.667%", result["answer"])
        self.assertIn("3.103%", result["answer"])
        self.assertNotIn("52", json.dumps(result))
        self.assertEqual(result["rounds"][0]["model"], "model-A")

    async def test_council_config_demands_two_distinct_model_identifiers(self):
        os.environ.update(DESK_REVIEWER_MODEL="publishers/google/models/model-A", DESK_CHAIR_MODEL="MODEL-A")
        self.assertFalse(council.council_configured())
        result = await self.ask()
        self.assertEqual(result["status"], "unavailable")
        self.client.assert_not_called()

    async def test_distinct_aliases_that_resolve_to_one_provider_version_are_marked_partial(self):
        with patch.object(council, "_generate", AsyncMock(return_value=(EXCERPT, "same-model-version"))):
            reply = await self.ask()
        self.assertEqual(reply["status"], "partial")
        self.assertTrue(all(r["model_version"] == "same-model-version" for r in reply["rounds"]))
        self.assertIn("same underlying", reply["limitations"][-1])

    async def test_unknown_ids_blank_or_mismatched_quotes_and_numeric_rewrites_are_withheld(self):
        invalid = [
            dict(EXCERPT, citations=[{"id": "P999", "quote": EXCERPT["citations"][0]["quote"]}]),
            dict(EXCERPT, citations=[{"id": "R1", "quote": ""}]),
            dict(EXCERPT, citations=[{"id": "R1", "quote": "This exact address already has city approval."}]),
            dict(EXCERPT, finding="My revised probability is 77%."),
            dict(EXCERPT, citations=[]),
            {"kind": "evidence", "finding": "Invented", "citations": {}, "hidden": True},
        ]
        for output in invalid:
            with self.subTest(output=output), patch.object(council, "_generate", AsyncMock(return_value=(output, None))):
                result = await self.ask(mode="quick")
                self.assertEqual((result["status"], result["rounds"], result["citations"]), ("unavailable", [], []))
                self.assertNotIn("77%", json.dumps(result))

    async def test_failed_challenge_never_progresses_to_chair(self):
        async def generate(client, model, role, context, question, peers):
            if role == council.CRITIC:
                raise RuntimeError("private provider response")
            self.assertNotEqual(role, council.CHAIR)
            return EXCERPT, None

        with patch.object(council, "_generate", side_effect=generate):
            result = await self.ask()
        self.assertEqual(result["status"], "partial")
        self.assertIn("Challenger", result["limitations"][0])
        self.assertEqual([r["role"] for r in result["rounds"]], [council.ANALYST, council.REVIEWER])
        self.assertNotIn("private provider response", json.dumps(result))
        self.assertEqual(self.snapshot, SNAPSHOT)

    async def test_thinking_level_only_sent_on_chair_and_thought_parts_discarded(self):
        os.environ["DESK_CHAIR_THINKING_LEVEL"] = "HIGH"
        for role in (council.ANALYST, council.REVIEWER, council.CRITIC, council.QUICK):
            self.assertNotIn("thinking_config", council._generation_config(role))
        raw = {"kind": "prediction", "finding": "", "citations": []}
        parts = [SimpleNamespace(thought=True, text="internal"), SimpleNamespace(thought=False, text=json.dumps(raw))]
        transport = SimpleNamespace(models=SimpleNamespace(generate_content=AsyncMock(return_value=SimpleNamespace(
            candidates=[SimpleNamespace(content=SimpleNamespace(parts=parts))],
        ))))
        actual = await council._generate(transport, "chair-id", council.CHAIR, {}, "why?", [])
        self.assertEqual(actual, (raw, None))
        config = transport.models.generate_content.await_args.kwargs["config"]
        self.assertEqual(config["thinking_config"], {"thinking_level": "HIGH", "include_thoughts": False})
        self.assertEqual(config["max_output_tokens"], 4096)
        del os.environ["DESK_CHAIR_THINKING_LEVEL"]
        self.assertNotIn("thinking_config", council._generation_config(council.CHAIR))
        os.environ["DESK_CHAIR_THINKING_LEVEL"] = "typo"
        self.assertEqual((await self.ask())["status"], "unavailable")

    async def test_slow_provider_timeout_and_next_question_recovers(self):
        async def delayed(*args):
            await asyncio.sleep(5)
            return EXCERPT, None

        with patch.object(council, "_generate", side_effect=delayed), patch.object(council, "QUESTION_SECONDS", 0.01):
            self.assertEqual((await self.ask())["status"], "unavailable")
        with patch.object(council, "_generate", AsyncMock(return_value=(EXCERPT, None))):
            self.assertEqual((await self.ask(mode="quick"))["status"], "answered")

    async def test_local_admission_limit_does_not_spend_another_call(self):
        fake_slots = self.enterContext(patch.object(council, "SLOTS"))
        fake_slots.acquire.return_value = False
        result = await self.ask()
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("slots", result["answer"])
        self.client.assert_not_called()
        fake_slots.release.assert_not_called()
