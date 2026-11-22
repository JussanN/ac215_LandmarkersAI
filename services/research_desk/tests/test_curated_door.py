"""A dated LPC comparison stays distinct from retrieved records and current predictions."""
import unittest
from services.research_desk.precedents import QUESTION, build_comparison, comparison_reply


def snapshot(work, permits=True):
    sources = [{"id": "R1", "kind": "rule", "text": "Example rule"}]
    if permits:
        sources.append({"id": "P1", "kind": "permit", "text": "Work Type: Repoint mortar"})
    return {"proposed_work": work, "sources": sources}


class CuratedDoorTests(unittest.TestCase):
    def test_both_door_cases_get_archival_decision_with_full_scope(self):
        for work in ("Replace the historic main entrance door.",
                     "Replace the historic main entrance door on the front facade."):
            with self.subTest(work=work):
                snap = snapshot(work)
                comparison = build_comparison(snap)
                self.assertIn("1 retrieved permit excerpt(s). 0 with", comparison["summary"])
                permit, door = comparison["cards"]
                self.assertEqual((permit["id"], permit["category"]), ("P1", "General context"))
                self.assertEqual((door["id"], door["category"]), ("ARCHIVE-DOOR", "Curated door comparison"))
                self.assertIn("08-3436", door["title"])
                self.assertIn("combined entryway and canopy", door["outcome"])
                self.assertIn("7–0–0", door["outcome"])
                self.assertIn("door-only", door["unknown"])
                self.assertEqual(door["links"][0]["url"], "https://www.nyc.gov/assets/lpc/downloads/pdf/calendar/01_22_08.pdf#page=2")
                self.assertEqual(door["links"][1]["url"], "https://www.nyc.gov/assets/lpc/downloads/pdf/calendar/03_04_08.pdf#page=4")
                answer = comparison_reply(snap, QUESTION)
                self.assertEqual(answer["source_links"], door["links"])
                self.assertEqual([c["id"] for c in answer["citations"]], ["P1"])

    def test_missing_permits_and_unrelated_or_negated_work(self):
        missing = snapshot("Replace the front door.", permits=False)
        self.assertEqual(build_comparison(missing)["cards"], [])
        self.assertEqual(comparison_reply(missing, QUESTION)["status"], "insufficient_context")
        for work in ("Do not replace the front door.", "Replace the canopy and retain the entrance door.",
                     "Replace windows instead of replacing the front door.", "Replace the garage door.",
                     "Replace the front door hardware.", "Replace the entrance door frame.", "Repair the entrance door.", "Replace an interior door."):
            with self.subTest(work=work):
                self.assertNotIn("ARCHIVE-DOOR", [card["id"] for card in build_comparison(snapshot(work))["cards"]])
