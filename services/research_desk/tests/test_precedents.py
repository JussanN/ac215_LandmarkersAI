# Describe the boundary and purpose of this test module for readers and test discovery.
"""Regression cases for the comparison panel and deterministic comparison answers."""

# Encode and decode the JSON exchanged across the service boundary.
import json

# Locate repository fixtures relative to the installed test or service module.
from pathlib import Path

# Provide test discovery, lifecycle hooks and assertions.
import unittest

# Build and store the same immutable analysis snapshots used by the gateway.
from services.research_desk.context import make_snapshot

# Exercise the permit comparison and archived-case logic used by the UI.
from services.research_desk.precedents import (
    # Share the browser comparison builder, fixed prompt, chat reply and historical case with the test.
    QUESTION,
    build_comparison,
    comparison_reply,
    historical_example,
    # Finish the group of production helpers used across these cases.
)


# Build a small saved source, defaulting to the first retrieved permit.
def source(text, id="P1", kind="permit"):
    # Match the saved-source shape expected by the comparison builder.
    return {"id": id, "kind": kind, "text": text}


# Use retrieved and curated records to check the evidence shown for each proposal.
class ComparisonTests(unittest.TestCase):
    # Saved king street records are context only.
    def test_saved_king_street_records_are_context_only(self):
        # Load the checked-in 17 King Street example used by demo mode.
        sample = json.loads(Path(__file__).parents[1].joinpath("sample.json").read_text())
        # Read the original property address and work description from that example.
        req = sample["request"]
        # Apply the same snapshot normalization the gateway uses after an analysis.
        snap = make_snapshot(req["address"], req["proposed_work"], sample["response"])
        # Generate comparison cards from the normalized result.
        comparison = build_comparison(snap)
        # The two retrieved permits are the entire proposal comparison.
        p1, p2 = comparison["cards"]
        # Require a truthy value for all((card["category"] == "General context" for card in [p1, p2])).
        self.assertTrue(all(card["category"] == "General context" for card in [p1, p2]))
        # Look for "2124 ALBEMARLE TERRACE" in p1.title.
        self.assertIn("2124 ALBEMARLE TERRACE", p1["title"])
        # Look for "Albemarle-Kenmore Terraces" in p1.difference.
        self.assertIn("Albemarle-Kenmore Terraces", p1["difference"])
        # Look for "Charlton-King-Vandam" in p1.difference.
        self.assertIn("Charlton-King-Vandam", p1["difference"])
        # Look for "Certificate of No Effect" in p2.outcome.
        self.assertIn("Certificate of No Effect", p2["outcome"])
        self.assertEqual([p1["id"], p2["id"]], ["P1", "P2"])
        self.assertNotIn("Walton", comparison["summary"])

    # No retrieval does not manufacture case for unrelated scope.
    def test_no_retrieval_does_not_manufacture_case_for_unrelated_scope(self):
        # Start with a canopy proposal for which retrieval returned no records.
        result = build_comparison({"proposed_work": "Install a canopy.", "sources": []})
        # Check that result.cards is empty for this case.
        self.assertEqual(result["cards"], [])
        # Look for "No permit" in result.summary.
        self.assertIn("No permit", result["summary"])
        # Ask the chat comparison question against that same empty result.
        reply = comparison_reply({"sources": [], "comparison": result}, QUESTION)
        # Require the returned review status to be "insufficient_context".
        self.assertEqual(reply["status"], "insufficient_context")
        # Check that reply.citations is empty or false.
        self.assertFalse(reply["citations"])
        # Expect comparison_reply({}, "Explain the score") to be absent (None).
        self.assertIsNone(comparison_reply({}, "Explain the score"))

    # Only work field is eligible to match.
    def test_only_work_field_is_eligible_to_match(self):
        # Deliberately place relevant-looking words in unrelated fields to detect false precedents.
        # Put the word windows in the docket and address to tempt a false match.
        record = (
            "Docket Number: Test windows\nAddress: 90 Window Street\n"
            # Make the actual work repointing and supply the recorded disposition.
            "Work Type: Repoint mortar\nRegulation Result: Certificate of No Effect"
        )
        # Add a rule mentioning windows beside the unrelated historical permit.
        snapshot = {"proposed_work": "Repair windows.", "sources": [source(record), source("windows", "R1", "rule")]}
        # Classify relevance using each record's work description.
        result = build_comparison(snapshot)
        # Only the permit supplies a comparison card.
        self.assertEqual(len(result["cards"]), 1)
        # Compare result.cards[0].category with the expected value "General context".
        self.assertEqual(result["cards"][0]["category"], "General context")
        # Check the saved chat response as well as the UI cards for this proposal.
        reply = comparison_reply(snapshot, QUESTION)
        # Compare reply.citations with the expected value [{"id": "P1", "quote": "Repoint mortar"}].
        self.assertEqual(reply["citations"], [{"id": "P1", "quote": "Repoint mortar"}])

    # Overlap is a lead not a decision.
    def test_overlap_is_a_lead_not_a_decision(self):
        # Propose both window and door replacement so one overlap cannot imply an identical scope.
        snapshot = {
            "proposed_work": "Replace windows and doors.",
            # Supply a permit covering windows only with no usable recorded outcome.
            "sources": [source("Work Type: Window replacement\nRegulation Result: N/A")],
        }
        # Examine the card associated with that retrieved permit.
        card = build_comparison(snapshot)["cards"][0]
        # Compare card.category with the expected value "Shared feature · verify scope".
        self.assertEqual(card["category"], "Shared feature · verify scope")
        # Look for "doors" in card.difference.
        self.assertIn("doors", card["difference"])
        # Look for "missing" in card.outcome.
        self.assertIn("missing", card["outcome"])

    # Negative or incidental window mentions do not get window illustration.
    def test_negative_or_incidental_window_mentions_do_not_get_window_illustration(self):
        # Cover negated and explicitly retained windows.
        for work in (
            "Repaint the door; do not alter windows.",
            "Windows to remain; repair doors.",
            # Cover an alternative scope and equipment whose location merely mentions a window.
            "Repair doors instead of windows.",
            "Install window-mounted equipment.",
        ):
            # Attribute each false-match regression to the exact wording.
            with self.subTest(work=work):
                # Check that build_comparison({"proposed_work": work, "sources": []}).cards is empty for this case.
                self.assertEqual(build_comparison({"proposed_work": work, "sources": []})["cards"], [])

    # Historical case keeps primary outcome and secondary account separate.
    def test_historical_case_keeps_primary_outcome_and_secondary_account_separate(self):
        # Read the standalone historical example as served by the archive view.
        case = historical_example()["cards"][0]
        # Look for "Approved in part/No action" in case.outcome.
        self.assertIn("Approved in part/No action", case["outcome"])
        # Ensure lowercased case.outcome omits "metal".
        self.assertNotIn("metal", case["outcome"].lower())
        # Look for "Historic Districts Council" in case.difference.
        self.assertIn("Historic Districts Council", case["difference"])
        # Compare length of case.links with the expected value 2.
        self.assertEqual(len(case["links"]), 2)

    # Specific question reuses curated evidence without model call.
    def test_specific_question_reuses_curated_evidence_without_model_call(self):
        # Ask specifically about vinyl at the front of the archived property.
        question = "Does 711 Walton Avenue support replacing original front windows with vinyl?"
        # Expect comparison_reply({"proposed_work": "Repair doors"}, question) to be absent (None).
        self.assertIsNone(comparison_reply({"proposed_work": "Repair doors"}, question))
        # Evaluate the historical question alongside a separate current window proposal.
        reply = comparison_reply({"proposed_work": "Repair windows"}, question)
        # Require a truthy value for reply["answer"].startswith("No.").
        self.assertTrue(reply["answer"].startswith("No."))
        # Look for "historic front windows" in reply.answer.
        self.assertIn("historic front windows", reply["answer"])
        # Compare reply.source_links with the expected value historical_example().cards[0].links.
        self.assertEqual(reply["source_links"], historical_example()["cards"][0]["links"])

    # Comparison paraphrases stay within the saved proposal.
    def test_comparison_paraphrases_stay_within_the_saved_proposal(self):
        # Use the same saved window proposal for every paraphrase.
        snapshot = {"proposed_work": "Replace windows"}
        # Capture the answer to the built-in comparison button as the reference.
        expected = comparison_reply(snapshot, QUESTION)
        # Ask for similar permits and comparable records in ordinary language.
        for question in (
            "Which past permits are similar?",
            "Which records are comparable?",
            # Also use phrasing that explicitly requests retrieved cases.
            "What retrieved cases are similar to my proposal?",
            "Which permits were retrieved for this proposal?",
        ):
            # Compare each paraphrase independently against the reference reply.
            with self.subTest(question=question):
                # Compare comparison_reply(snapshot, question) with the expected value expected.
                self.assertEqual(comparison_reply(snapshot, question), expected)
        # Expect comparison_reply(snapshot, "Which cases are similar to 35 Park Place?") to be absent (None).
        self.assertIsNone(comparison_reply(snapshot, "Which cases are similar to 35 Park Place?"))

    # Walton paraphrase requires the exact property material and facade.
    def test_walton_paraphrase_requires_the_exact_property_material_and_facade(self):
        # Hold the saved proposal fixed while the historical question changes.
        snapshot = {"proposed_work": "Replace windows"}
        # Use a question grounded in the illustrated address, facade, material and work.
        question = "Did LPC allow vinyl for the front windows at 711 Walton Avenue?"
        # Capture the archive-specific answer before substituting any of those details.
        reply = comparison_reply(snapshot, question)
        # Look for "staff-level repair" in reply.answer.
        self.assertIn("staff-level repair", reply["answer"])
        # Compare 2 with the expected value length of reply.source_links.
        self.assertEqual(2, len(reply["source_links"]))
        # Change only one identifying detail at a time and verify that a specific archive answer cannot be misapplied.
        # Vary one address, facade, material or component at a time.
        for original, replacement in (("711", "710"), ("front", "rear"), ("vinyl", "wood"), ("windows", "doors")):
            # Label failures by the substituted detail to reveal overbroad matching.
            with self.subTest(replacement=replacement):
                # Expect comparison_reply(snapshot, question.replace(original, replacement)) to be absent (None).
                self.assertIsNone(comparison_reply(snapshot, question.replace(original, replacement)))
        # Expect comparison_reply({"proposed_work": "Repoint mortar"}, question) to be absent (None).
        self.assertIsNone(comparison_reply({"proposed_work": "Repoint mortar"}, question))


# Support running this module directly as well as through unittest discovery.
if __name__ == "__main__":
    # Discover the test methods in this module and report any contract failures.
    unittest.main()
