"""Service boundaries for post-generation review; all provider calls are faked.

The regression distinguishes a valid citation ID from support for a property
designation. It verifies that filtering never alters the upstream model result,
and that full versus metadata traces retain the appropriate evidence trail.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from landmarkers_rag import service as service_module
from landmarkers_rag.api import create_app
from landmarkers_rag.config import Settings
from landmarkers_rag.schemas import Answer, Claim, Evidence, QueryRequest
from landmarkers_rag.service import RAGService


UNSUPPORTED = "The Empire State Building is designated as an Individual Landmark."
SUPPORTED = "Special windows may require matching the original material exactly."


def evidence(text="Special Windows and Special Doors may require matching the original material exactly."):
    return Evidence(
        chunk_id="window-materials", kind="rule", text=text,
        source_id="test-rule-source", source_url="https://example.com/rules",
        source_sha256=hashlib.sha256(text.encode()).hexdigest(),
        retrieved_at="2026-10-12T00:00:00+00:00", section="2-14",
        page_start=72, page_end=73, rank=1, score=0.75,
        score_type="cosine_similarity_not_probability",
    )


class StaticRetriever:
    def __init__(self, hits):
        self.hits = hits
        self.manifest = {"schema_version": "1.0", "counts": {"rule": len(hits), "permit": 0}}

    def search(self, query, top_k_rules, top_k_permits):
        return self.hits


def request_with_producer_result():
    return QueryRequest(
        query="Replace the existing windows at 350 5th Ave, New York, NY.",
        property_context={
            "source": "Person1.prepare_proposal",
            "prepared_proposal": {
                "property": {"resolved_address": "350 5 AVENUE", "bbl": "1008350041"},
                "lookup": {
                    "method": "BBL", "lpc_match_found": True, "matching_record_count": 1,
                    "designation_names": ["Empire State Building"],
                    "designation_types": ["INDIVIDUAL_LANDMARK"],
                },
            },
        },
        prediction={
            "commission_probability": 0.010329865992127138,
            "predicted_pathway": "STAFF", "threshold": 0.031401348693088534,
            "operating_mode": "BALANCED", "operating_mode_definition": "Producer policy",
            "model_version": "prototype-2025-v1", "feature_schema_version": "1.0.0",
            "model_status": "PROTOTYPE",
            "shap_factors": [
                {"feature": "work_interior", "value": 0, "contribution": 0.5235093276157662,
                 "scale": "raw_margin", "source": "catboost_local_shap_all_features"},
                {"feature": "feature_borough_block", "value": "MANHATTAN:835",
                 "contribution": -0.37689411696811737, "scale": "raw_margin",
                 "source": "catboost_local_shap_all_features"},
            ],
        },
    )


def citation_claim(text):
    return Claim(text=text, citations=["window-materials"], kind="rule")


def full_trace(settings, trace_id):
    paths = list((settings.data_dir / "traces").glob(f"{trace_id}_*.json"))
    assert len(paths) == 1
    return json.loads(paths[0].read_text())


def fake_stages(monkeypatch, *, draft, final, report, audit=None, generation_usage=None, review_usage=None):
    calls = {"generation": [], "review": []}
    raw = draft.model_dump_json()
    audit = audit if audit is not None else {"withheld": [{"text": UNSUPPORTED}]}
    generation_usage = generation_usage if generation_usage is not None else {
        "prompt_token_count": 100, "candidates_token_count": 20, "total_token_count": 120,
    }
    review_usage = review_usage if review_usage is not None else {
        "prompt_token_count": 50, "candidates_token_count": 8, "total_token_count": 58,
    }

    def generate(client, model, prompt):
        calls["generation"].append((client, model, json.loads(prompt)))
        return draft.model_copy(deep=True), deepcopy(generation_usage), raw

    def review(client, model, request, received_draft, hits):
        calls["review"].append((client, model, request, received_draft.model_copy(deep=True), hits))
        return final.model_copy(deep=True), deepcopy(report), deepcopy(audit), deepcopy(review_usage)

    monkeypatch.setattr(service_module, "generate_answer", generate)
    monkeypatch.setattr(service_module, "review_answer", review)
    return calls, raw, audit


def make_service(tmp_path, *, hits=None, trace_mode="full", synthesis_backend="gemini"):
    settings = Settings(data_dir=tmp_path, trace_mode=trace_mode, synthesis_backend=synthesis_backend)
    client = SimpleNamespace(close=lambda: None)
    service = RAGService(settings, retriever=StaticRetriever([evidence()] if hits is None else hits), client=client)
    return settings, service


def test_filtered_answer_keeps_producer_output_and_full_draft_audit(tmp_path, monkeypatch):
    request = request_with_producer_result()
    original_request = request.model_dump(mode="json")
    draft = Answer(status="evidence_summary", claims=[citation_claim(UNSUPPORTED), citation_claim(SUPPORTED)])
    final = Answer(status="needs_information", claims=[citation_claim(SUPPORTED)],
                   missing_information=["Confirm the applicable window category."])
    report = {"status": "filtered", "reviewed_count": 2, "retained_count": 1,
              "withheld_count": 1, "reason_codes": ["unsupported_property_citation"]}
    calls, raw, audit = fake_stages(monkeypatch, draft=draft, final=final, report=report)
    settings, service = make_service(tmp_path)

    result = service.run(request)

    assert result["answer"] == final.model_dump(mode="json")
    assert UNSUPPORTED not in json.dumps(result["answer"])
    assert result["status"] == "needs_information"
    assert result["grounding_review"] == report
    assert result["validation"] == "automated_grounding_review_filtered_human_review_required"
    assert result["model_screening"]["prediction"] == original_request["prediction"]
    assert result["model_screening"]["prediction"]["shap_factors"][0]["value"] == 0
    assert result["property_screening"] == {
        "status": "supplied_unverified", "source": "Person1.prepare_proposal",
        "prepared_proposal": original_request["property_context"]["prepared_proposal"],
    }
    assert request.model_dump(mode="json") == original_request
    assert len(calls["generation"]) == len(calls["review"]) == 1
    assert calls["generation"][0][2]["prediction_context"] == original_request["prediction"]
    assert calls["review"][0][3] == draft

    trace = full_trace(settings, result["trace_id"])
    assert trace["request"] == original_request
    assert trace["draft_answer"] == draft.model_dump(mode="json")
    assert trace["raw_response"] == raw
    assert trace["grounding_audit"] == audit
    assert trace["grounding_review"] == report
    assert trace["response"] == result
    assert trace["response"]["answer"] != json.loads(trace["raw_response"])


def test_review_usage_is_added_and_kept_separate_per_stage(tmp_path, monkeypatch):
    answer = Answer(status="evidence_summary", claims=[citation_claim(SUPPORTED)])
    generation = {"prompt_token_count": 100, "candidates_token_count": 20, "total_token_count": 120,
                  "cached_content_token_count": 6}
    review = {"prompt_token_count": 40, "candidates_token_count": 10, "total_token_count": 53,
              "thoughts_token_count": 3}
    expected = {"prompt_token_count": 140, "candidates_token_count": 30, "total_token_count": 173,
                "cached_content_token_count": 6, "thoughts_token_count": 3}
    fake_stages(monkeypatch, draft=answer, final=answer, report={"status": "passed"},
                audit={}, generation_usage=generation, review_usage=review)
    settings, service = make_service(tmp_path)

    result = service.run(QueryRequest(query="What materials do special windows require?"))

    assert result["validation"] == "automated_grounding_review_passed_human_review_required"
    assert result["usage"] == expected
    assert result["usage_by_stage"] == {"generation": generation, "grounding_review": review}
    trace = full_trace(settings, result["trace_id"])
    assert trace["usage"] == expected
    assert trace["usage_by_stage"] == result["usage_by_stage"]


def test_unavailable_review_withholds_draft_but_keeps_screening_and_evidence(tmp_path, monkeypatch):
    draft = Answer(status="evidence_summary", claims=[citation_claim(UNSUPPORTED)])
    final = Answer(status="insufficient_context", limitations=["Automated grounding review was unavailable."])
    report = {"status": "unavailable", "reviewed_count": 0, "retained_count": 0,
              "withheld_count": 1, "reason_codes": ["review_unavailable"]}
    fake_stages(monkeypatch, draft=draft, final=final, report=report, review_usage={})
    settings, service = make_service(tmp_path)
    request = request_with_producer_result()

    result = service.run(request)

    assert result["status"] == "insufficient_context"
    assert result["answer"]["claims"] == result["answer"]["recommendations"] == []
    assert result["validation"] == "automated_grounding_review_unavailable_claims_withheld"
    assert result["grounding_review"] == report
    assert result["model_screening"]["prediction"] == request.prediction.model_dump(mode="json")
    assert [item["chunk_id"] for item in result["evidence"]] == ["window-materials"]
    assert result["usage"]["total_token_count"] == 120
    trace = full_trace(settings, result["trace_id"])
    assert trace["draft_answer"]["claims"][0]["text"] == UNSUPPORTED
    assert trace["grounding_review"]["status"] == "unavailable"


def test_metadata_trace_does_not_leak_review_audit_draft_or_property(tmp_path, monkeypatch):
    private_query = "PRIVATE_QUERY_SENTINEL"
    private_property = "PRIVATE_PROPERTY_SENTINEL"
    private_draft = "PRIVATE_DRAFT_SENTINEL"
    private_audit = "PRIVATE_REVIEW_AUDIT_SENTINEL"
    private_source = "PRIVATE_SOURCE_EXCERPT_SENTINEL"
    draft = Answer(status="evidence_summary", claims=[citation_claim(private_draft)])
    final = Answer(status="insufficient_context", limitations=["Claims withheld pending review."])
    report = {"status": "filtered", "reviewed_count": 1, "retained_count": 0,
              "withheld_count": 1, "reason_codes": ["insufficient_support"]}
    fake_stages(monkeypatch, draft=draft, final=final, report=report,
                audit={"prompt": private_audit, "claim_text": private_draft})
    settings, service = make_service(tmp_path, hits=[evidence(private_source)], trace_mode="metadata")
    request = QueryRequest(query=private_query, property_context={
        "source": "user_supplied", "prepared_proposal": {"property": {"address": private_property}},
    })

    result = service.run(request)
    trace = full_trace(settings, result["trace_id"])
    encoded = json.dumps(trace)

    for sensitive in (private_query, private_property, private_draft, private_audit, private_source):
        assert sensitive not in encoded
    assert not {"request", "retrieved_evidence", "prompt", "raw_response", "draft_answer",
                "grounding_audit", "response"}.intersection(trace)
    assert trace["grounding_review"] == report
    assert trace["usage_by_stage"] == result["usage_by_stage"]
    assert trace["query_sha256"] == hashlib.sha256(private_query.encode()).hexdigest()


@pytest.mark.parametrize("path", ["retrieve", "extractive", "no_rules"])
def test_non_generation_paths_do_not_run_review(tmp_path, monkeypatch, path):
    def unexpected(*args, **kwargs):
        pytest.fail("This path must not call generation or grounding review")

    monkeypatch.setattr(service_module, "generate_answer", unexpected)
    monkeypatch.setattr(service_module, "review_answer", unexpected)
    _, service = make_service(tmp_path, hits=[] if path == "no_rules" else None,
                              synthesis_backend="extractive" if path == "extractive" else "gemini")
    result = service.run(QueryRequest(query="windows"), retrieve_only=path == "retrieve")

    assert result["grounding_review"]["status"] == "not_run"
    assert result["llm_called"] is False
    if path == "retrieve":
        assert result["answer"] is None and result["status"] == "retrieved"
        assert result["validation"] == "not_run_retrieval_only"
    elif path == "extractive":
        assert result["validation"] == "exact_quotes_only_no_generated_answer"
        assert result["answer"]["claims"][0]["text"] == evidence().text
    else:
        assert result["status"] == "insufficient_context"
        assert result["validation"] == "abstained_no_rules"


def test_property_screening_copies_nested_context_instead_of_aliasing_request(tmp_path):
    _, service = make_service(tmp_path)
    request = request_with_producer_result()
    before = request.model_dump(mode="json")
    result = service.run(request, retrieve_only=True)

    result["property_screening"]["prepared_proposal"]["property"]["bbl"] = "modified"
    result["property_screening"]["prepared_proposal"]["lookup"]["designation_names"].append("modified")

    assert request.model_dump(mode="json") == before


@pytest.mark.parametrize("context,expected", [
    ({}, {"status": "unavailable", "source": None, "prepared_proposal": None}),
    ({"source": "Person1.prepare_proposal"},
     {"status": "unavailable", "source": None, "prepared_proposal": None}),
    ({"prepared_proposal": {"property": {"bbl": None}}},
     {"status": "supplied_unverified", "source": "user_supplied",
      "prepared_proposal": {"property": {"bbl": None}}}),
])
def test_property_screening_handles_absent_context_and_default_source(tmp_path, context, expected):
    _, service = make_service(tmp_path)
    result = service.run(QueryRequest(query="windows", property_context=context), retrieve_only=True)
    assert result["property_screening"] == expected


def test_existing_query_request_remains_http_compatible_with_additive_fields(tmp_path, monkeypatch):
    answer = Answer(status="evidence_summary", claims=[citation_claim(SUPPORTED)])
    fake_stages(monkeypatch, draft=answer, final=answer, report={"status": "passed"}, audit={})
    settings, service = make_service(tmp_path)
    request = request_with_producer_result()

    with TestClient(create_app(settings, service=service)) as client:
        result = client.post("/query", json=request.model_dump(mode="json"))

    assert result.status_code == 200
    body = result.json()
    existing_keys = {"trace_id", "status", "answer", "model_screening", "evidence", "validation",
                     "warnings", "usage", "llm_called", "latency_ms", "versions"}
    assert existing_keys.issubset(body)
    assert body["grounding_review"]["status"] == "passed"
    assert body["property_screening"]["prepared_proposal"] == request.property_context["prepared_proposal"]
    assert body["model_screening"]["prediction"] == request.prediction.model_dump(mode="json")
