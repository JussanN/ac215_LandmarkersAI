"""Check the type counts that identify a usable rules-and-permits index."""

import unittest
from unittest.mock import Mock

from src.rag_index import collection_counts


class IndexCompositionTests(unittest.TestCase):
    def test_total_must_be_explained_by_rules_and_permits(self):
        records = {"rule": ["rule-1"], "permit": ["permit-1", "permit-2"]}
        collection = Mock()
        collection.get.side_effect = lambda *, where, include: {"ids": records[where["type"]]}
        collection.count.return_value = 3

        self.assertEqual(collection_counts(collection), {"rule": 1, "permit": 2, "total": 3})

        # An unclassified fourth record should invalidate the same two source counts.
        collection.count.return_value = 4
        with self.assertRaisesRegex(ValueError, "unexpected record types"):
            collection_counts(collection)

    def test_rule_records_alone_cannot_supply_permit_precedents(self):
        collection = Mock()
        collection.get.side_effect = lambda *, where, include: {
            "ids": ["rule-1"] if where["type"] == "rule" else []
        }
        collection.count.return_value = 1
        with self.assertRaisesRegex(ValueError, "both rule chunks and permit records"):
            collection_counts(collection)
