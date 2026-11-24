# Describe the boundary and purpose of this test module for readers and test discovery.
"""A dated LPC comparison stays distinct from retrieved records and current predictions."""
# Provide test discovery, lifecycle hooks and assertions.
import unittest
# Exercise the permit comparison and archived-case logic used by the UI.
from services.research_desk.precedents import QUESTION, build_comparison, comparison_reply


# Build a minimal analysis with a rule and, optionally, a retrieved historical permit.
def snapshot(work, permits=True):
    # Give every case one rule so a missing permit can be distinguished from empty retrieval.
    sources = [{"id": "R1", "kind": "rule", "text": "Example rule"}]
    # Include permit evidence only for the scenarios testing a usable comparison.
    if permits:
        # Supply an intentionally unrelated repointing permit as the live retrieval result.
        sources.append({"id": "P1", "kind": "permit", "text": "Work Type: Repoint mortar"})
    # Pass exactly the proposal and source fields read by the comparison builder.
    return {"proposed_work": work, "sources": sources}


# Check when the archive door case is eligible and how its recorded outcome is attributed.
class CuratedDoorTests(unittest.TestCase):
    # Both door cases get archival decision with full scope.
    def test_both_door_cases_get_archival_decision_with_full_scope(self):
        # Exercise a door proposal with no explicit facade location.
        for work in ("Replace the historic main entrance door.",
                     # Repeat with the front-facade wording that previously affected classification.
                     "Replace the historic main entrance door on the front facade."):
            # Label failures with the precise proposal that triggered them.
            with self.subTest(work=work):
                # Build independent evidence for this wording.
                snap = snapshot(work)
                # Apply the same comparison builder that populates the browser cards.
                comparison = build_comparison(snap)
                # Look for "1 retrieved permit excerpt(s). 0 with" in comparison.summary.
                self.assertIn("1 retrieved permit excerpt(s). 0 with", comparison["summary"])
                # Check live retrieval and historical illustration independently before asking chat about the same case.
                # Unpack the retrieved permit separately from the curated historical illustration.
                permit, door = comparison["cards"]
                # Compare (permit["id"], permit["category"]) with the expected value ("P1", "General context").
                self.assertEqual((permit["id"], permit["category"]), ("P1", "General context"))
                # Compare (door["id"], door["category"]) with the expected value ("ARCHIVE-DOOR", "Curated door comparison").
                self.assertEqual((door["id"], door["category"]), ("ARCHIVE-DOOR", "Curated door comparison"))
                # Look for "08-3436" in door.title.
                self.assertIn("08-3436", door["title"])
                # Look for "combined entryway and canopy" in door.outcome.
                self.assertIn("combined entryway and canopy", door["outcome"])
                # Look for "7–0–0" in door.outcome.
                self.assertIn("7–0–0", door["outcome"])
                # Look for "door-only" in door.unknown.
                self.assertIn("door-only", door["unknown"])
                # Compare door.links[0].url with the expected value "https://www.nyc.gov/assets/lpc/downloads/pdf/calendar/01_22_08.pdf#page=2".
                self.assertEqual(door["links"][0]["url"], "https://www.nyc.gov/assets/lpc/downloads/pdf/calendar/01_22_08.pdf#page=2")
                # Compare door.links[1].url with the expected value "https://www.nyc.gov/assets/lpc/downloads/pdf/calendar/03_04_08.pdf#page=4".
                self.assertEqual(door["links"][1]["url"], "https://www.nyc.gov/assets/lpc/downloads/pdf/calendar/03_04_08.pdf#page=4")
                # Ask the saved-analysis chat to explain these same comparisons.
                answer = comparison_reply(snap, QUESTION)
                # Compare answer.source_links with the expected value door.links.
                self.assertEqual(answer["source_links"], door["links"])
                # Compare id values from answer.citations with the expected value ["P1"].
                self.assertEqual([c["id"] for c in answer["citations"]], ["P1"])

    # Missing permits and unrelated or negated work.
    def test_missing_permits_and_unrelated_or_negated_work(self):
        # Remove permit retrieval and check whether the archived example can still appear.
        missing = snapshot("Replace the front door.", permits=False)
        # Check that build_comparison(missing).cards is empty for this case.
        self.assertEqual(build_comparison(missing)["cards"], [])
        # Require the returned review status to be "insufficient_context".
        self.assertEqual(comparison_reply(missing, QUESTION)["status"], "insufficient_context")
        # Challenge the inclusion rule with near matches that have different work or scope.
        # Test negated replacement and an entrance door explicitly retained.
        for work in ("Do not replace the front door.", "Replace the canopy and retain the entrance door.",
                     # Include work that replaces windows instead, and a replacement aimed at a garage.
                     "Replace windows instead of replacing the front door.", "Replace the garage door.",
                     # Distinguish hardware, frames, repairs and interior doors from an exterior entrance-door replacement.
                     "Replace the front door hardware.", "Replace the entrance door frame.", "Repair the entrance door.", "Replace an interior door."):
            # Keep each exclusion independently identifiable in unittest output.
            with self.subTest(work=work):
                # Ensure id values from build_comparison(snapshot(work)).cards omits "ARCHIVE-DOOR".
                self.assertNotIn("ARCHIVE-DOOR", [card["id"] for card in build_comparison(snapshot(work))["cards"]])
