"""Replay a failed live review offline without turning its verdicts into truth.

The fixture records a real reviewer protocol failure, not a semantic benchmark.
All generation/embedding/provider boundaries are mocked; no paid calls occur.
"""

from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from landmarkers_rag import service as service_module
from landmarkers_rag.config import Settings
from landmarkers_rag.grounding import review_answer
from landmarkers_rag.schemas import Answer, Evidence, QueryRequest
from landmarkers_rag.service import RAGService


FIXTURE = Path(__file__).parent / "fixtures" / "permit_review_protocol_failure.json"
MISSING_QUOTE_CHUNK = "rule_6e667170f6088bf3d4d518c2f32f6fbd"
SPLICED_QUOTE_CHUNK = "rule_4184d413ca219bb5fd1a2022792559f5"


@pytest.fixture
def saved_review():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def replay_inputs(saved):
    return (
        QueryRequest.model_validate(saved["request"]),
        Answer.model_validate(saved["draft_answer"]),
        [Evidence.model_validate(value) for value in saved["retrieved_evidence"]],
    )


def replay_client(saved, *, mode="protocol"):
    if mode == "provider":
        generate = Mock(side_effect=RuntimeError("private-provider-detail-do-not-return"))
    else:
        raw = saved["raw_review"] if mode == "protocol" else "{invalid JSON"
        generate = Mock(return_value=SimpleNamespace(
            text=raw, usage_metadata=deepcopy(saved["review_usage"]),
        ))
    return SimpleNamespace(models=SimpleNamespace(generate_content=generate), close=lambda: None)


def test_saved_live_review_reports_both_failures_and_preserves_closed_answer(saved_review):
    request, draft, hits = replay_inputs(saved_review)
    before = deepcopy((request.model_dump(), draft.model_dump(), [hit.model_dump() for hit in hits]))
    client = replay_client(saved_review)

    final, public, audit, usage = review_answer(client, "offline-model", request, draft, hits)

    assert final.model_dump(mode="json") == saved_review["expected_closed_answer"]
    assert public["status"] == "unavailable"
    assert public["counts"] == {
        "candidate_items": 6, "published_items": 0, "withheld_items": 6,
        "claims_published": 0, "recommendations_published": 0,
    }
    assert public["manual_review_required"] is True
    assert public["semantic_verification"] is False
    failure = public["failure"]
    assert failure == audit["failure"]
    assert failure["category"] == "protocol_invalid"
    assert failure["stage"] == "review_protocol"
    assert set(failure["codes"]) == {"citation_quote_missing", "quote_not_in_cited_text"}
    assert {
        (item["array"], item["index"], item["chunk_id"], item["code"])
        for item in failure["items"]
    } == {
        ("claims", 1, MISSING_QUOTE_CHUNK, "citation_quote_missing"),
        ("recommendations", 0, SPLICED_QUOTE_CHUNK, "quote_not_in_cited_text"),
    }
    assert len(failure["items"]) == 2
    assert audit["approved_indexes"] == {"claims": [], "recommendations": []}
    assert audit["check_results"] == []
    assert audit["raw_response"] == saved_review["raw_review"]
    assert usage == saved_review["review_usage"]
    assert client.models.generate_content.call_count == 1
    assert before == (request.model_dump(), draft.model_dump(), [hit.model_dump() for hit in hits])
    # Diagnostics use identifiers and stable codes, not document/claim text.
    assert all(set(item) <= {"array", "index", "chunk_id", "code"} for item in failure["items"])
    encoded_failure = json.dumps(failure)
    assert draft.claims[0].text not in encoded_failure
    assert hits[0].text not in encoded_failure


@pytest.mark.parametrize("mode,category,stage", [
    ("provider", "provider_error", "provider_call"),
    ("parse", "response_invalid", "review_parse"),
])
def test_provider_and_malformed_response_have_distinct_sanitized_diagnostics(saved_review, mode, category, stage):
    request, draft, hits = replay_inputs(saved_review)
    client = replay_client(saved_review, mode=mode)

    final, public, audit, usage = review_answer(client, "offline-model", request, draft, hits)

    assert final.model_dump(mode="json") == saved_review["expected_closed_answer"]
    assert public["status"] == "unavailable"
    assert public["failure"] == audit["failure"]
    assert public["failure"]["category"] == category
    assert public["failure"]["stage"] == stage
    assert public["failure"]["items"] == []
    assert public["failure"]["codes"]
    assert "private-provider-detail-do-not-return" not in json.dumps((final.model_dump(), public, audit, usage))
    assert client.models.generate_content.call_count == 1
    assert usage == ({} if mode == "provider" else saved_review["review_usage"])


class _SavedRetriever:
    def __init__(self, hits):
        self.hits = hits
        self.manifest = {"schema_version": "1.0", "counts": {"rule": 349, "permit": 100}}

    def search(self, query, top_k_rules, top_k_permits):
        return self.hits


@pytest.mark.parametrize("mode,category,validation", [
    ("protocol", "protocol_invalid", "automated_grounding_review_invalid_claims_withheld"),
    ("parse", "response_invalid", "automated_grounding_review_invalid_claims_withheld"),
    ("provider", "provider_error", "automated_grounding_review_unavailable_claims_withheld"),
])
def test_service_exposes_failure_type_without_publishing_draft(saved_review, tmp_path, monkeypatch,
                                                             mode, category, validation):
    request, draft, hits = replay_inputs(saved_review)
    client = replay_client(saved_review, mode=mode)
    generation = Mock(return_value=(
        draft.model_copy(deep=True), deepcopy(saved_review["generation_usage"]), draft.model_dump_json(),
    ))
    monkeypatch.setattr(service_module, "generate_answer", generation)
    settings = Settings(data_dir=tmp_path, synthesis_backend="gemini", trace_mode="full")
    service = RAGService(settings, retriever=_SavedRetriever(hits), client=client)

    result = service.run(request)

    assert result["validation"] == validation
    assert result["grounding_review"]["status"] == "unavailable"
    assert result["grounding_review"]["failure"]["category"] == category
    assert result["answer"] == saved_review["expected_closed_answer"]
    assert result["llm_called"] is True
    assert result["evidence"] == [hit.model_dump(mode="json") for hit in hits]
    assert result["model_screening"]["prediction"] is None
    generation.assert_called_once()
    client.models.generate_content.assert_called_once()
    traces = list((tmp_path / "traces").glob(f"{result['trace_id']}_*.json"))
    assert len(traces) == 1
    trace = json.loads(traces[0].read_text())
    assert trace["draft_answer"] == saved_review["draft_answer"]
    assert trace["grounding_audit"]["failure"] == result["grounding_review"]["failure"]
    assert trace["response"] == result
    service.close()
