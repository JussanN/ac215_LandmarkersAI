"""Regression cases for the comparison panel and deterministic comparison answers."""
import json
from pathlib import Path
import unittest

from services.research_desk.context import make_snapshot
from services.research_desk.precedents import (
    QUESTION, build_comparison, comparison_reply, historical_example,
)


def source(text, id="P1", kind="permit"):
    return {"id": id, "kind": kind, "text": text}


class ComparisonTests(unittest.TestCase):
    def test_saved_king_street_records_are_context_only(self):
        sample = json.loads(Path(__file__).parents[1].joinpath("sample.json").read_text())
        req = sample["request"]
        snap = make_snapshot(req["address"], req["proposed_work"], sample["response"])
        comparison = build_comparison(snap)
        p1, p2, case = comparison["cards"]
        self.assertTrue(all(card["category"] == "General context" for card in [p1, p2]))
        self.assertIn("2124 ALBEMARLE TERRACE", p1["title"])
        self.assertIn("Albemarle-Kenmore Terraces", p1["difference"])
        self.assertIn("Charlton-King-Vandam", p1["difference"])
        self.assertIn("Certificate of No Effect", p2["outcome"])
        self.assertIn("Walton", case["title"])
        self.assertIn("curated", comparison["summary"])

    def test_no_retrieval_does_not_manufacture_case_for_unrelated_scope(self):
        result = build_comparison({"proposed_work": "Install a canopy.", "sources": []})
        self.assertEqual(result["cards"], [])
        self.assertIn("No permit", result["summary"])
        reply = comparison_reply({"sources": [], "comparison": result}, QUESTION)
        self.assertEqual(reply["status"], "insufficient_context")
        self.assertFalse(reply["citations"])
        self.assertIsNone(comparison_reply({}, "Explain the score"))

    def test_only_work_field_is_eligible_to_match(self):
        record = ("Docket Number: Test windows\nAddress: 90 Window Street\n"
                  "Work Type: Repoint mortar\nRegulation Result: Certificate of No Effect")
        snapshot = {"proposed_work": "Repair windows.", "sources": [source(record), source("windows", "R1", "rule")]}
        result = build_comparison(snapshot)
        self.assertEqual(len(result["cards"]), 2)
        self.assertEqual(result["cards"][0]["category"], "General context")
        reply = comparison_reply(snapshot, QUESTION)
        self.assertEqual(reply["citations"], [{"id": "P1", "quote": "Repoint mortar"}])

    def test_overlap_is_a_lead_not_a_decision(self):
        snapshot = {"proposed_work": "Replace windows and doors.",
                    "sources": [source("Work Type: Window replacement\nRegulation Result: N/A")]}
        card = build_comparison(snapshot)["cards"][0]
        self.assertEqual(card["category"], "Shared feature · verify scope")
        self.assertIn("doors", card["difference"])
        self.assertIn("missing", card["outcome"])

    def test_negative_or_incidental_window_mentions_do_not_get_window_illustration(self):
        for work in ("Repaint the door; do not alter windows.", "Windows to remain; repair doors.",
                     "Repair doors instead of windows.", "Install window-mounted equipment."):
            with self.subTest(work=work):
                self.assertEqual(build_comparison({"proposed_work": work, "sources": []})["cards"], [])

    def test_historical_case_keeps_primary_outcome_and_secondary_account_separate(self):
        case = historical_example()["cards"][0]
        self.assertIn("Approved in part/No action", case["outcome"])
        self.assertNotIn("metal", case["outcome"].lower())
        self.assertIn("Historic Districts Council", case["difference"])
        self.assertEqual(len(case["links"]), 2)

    def test_specific_question_reuses_curated_evidence_without_model_call(self):
        question = "Does 711 Walton Avenue support replacing original front windows with vinyl?"
        self.assertIsNone(comparison_reply({"proposed_work": "Repair doors"}, question))
        reply = comparison_reply({"proposed_work": "Repair windows"}, question)
        self.assertTrue(reply["answer"].startswith("No."))
        self.assertIn("historic front windows", reply["answer"])
        self.assertEqual(reply["source_links"], historical_example()["cards"][0]["links"])


    def test_comparison_paraphrases_stay_within_the_saved_proposal(self):
        snapshot = {"proposed_work": "Replace windows"}
        expected = comparison_reply(snapshot, QUESTION)
        for question in ("Which past permits are similar?", "Which records are comparable?",
                         "What retrieved cases are similar to my proposal?"):
            with self.subTest(question=question):
                self.assertEqual(comparison_reply(snapshot, question), expected)
        self.assertIsNone(comparison_reply(snapshot, "Which cases are similar to 35 Park Place?"))

    def test_walton_paraphrase_requires_the_exact_property_material_and_facade(self):
        snapshot = {"proposed_work": "Replace windows"}
        question = "Did LPC allow vinyl for the front windows at 711 Walton Avenue?"
        reply = comparison_reply(snapshot, question)
        self.assertIn("staff-level repair", reply["answer"])
        self.assertEqual(2, len(reply["source_links"]))
        for original, replacement in (("711", "710"), ("front", "rear"), ("vinyl", "wood"), ("windows", "doors")):
            with self.subTest(replacement=replacement):
                self.assertIsNone(comparison_reply(snapshot, question.replace(original, replacement)))
        self.assertIsNone(comparison_reply({"proposed_work": "Repoint mortar"}, question))


if __name__ == "__main__":
    unittest.main()
