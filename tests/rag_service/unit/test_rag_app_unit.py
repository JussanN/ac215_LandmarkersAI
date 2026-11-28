"""Unit tests for RAG application helpers and response formatting."""
from src import app


class TestRagAppUnit:
    """Test result parsing and match formatting logic in isolation."""

    def test_result_matches_formatting(self):
        query_result = {
            "ids": [["doc-1", "doc-2"]],
            "documents": [["Title 63 Section 2", "Permit LPC-1985"]],
            "metadatas": [[{"type": "rule"}, {"type": "permit"}]],
            "distances": [[0.12, 0.35]],
        }

        matches = app.result_matches(query_result)
        assert len(matches) == 2
        assert matches[0]["id"] == "doc-1"
        assert matches[0]["document"] == "Title 63 Section 2"
        assert matches[0]["metadata"] == {"type": "rule"}
        assert matches[0]["distance"] == 0.12


