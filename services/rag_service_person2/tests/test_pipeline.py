"""Real Chroma tests and provider-contract fakes; no downloaded models or API keys."""
import hashlib
import json
import math
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from landmarkers_rag.api import create_app
from landmarkers_rag.cli import main
from landmarkers_rag.config import Settings
from landmarkers_rag.corpus import write_corpus
from landmarkers_rag.embeddings import Embedder, EmbeddingCache, ProviderError, normalize
from landmarkers_rag.evaluation import evaluate
from landmarkers_rag.schemas import Chunk, QueryRequest, Prediction
from landmarkers_rag.service import RAGService, RequestFailed
from landmarkers_rag.vector_store import IndexErrorBase, Retriever, index_corpus


def chunk(identifier, text, kind="rule"):
    return Chunk(chunk_id=identifier, text=text, kind=kind,
                 source_id="unit-test", source_url="https://example.com/test",
                 source_sha256=hashlib.sha256(text.encode()).hexdigest(),
                 retrieved_at="2026-10-10T00:00:00+00:00", section="2-11" if kind=="rule" else None,
                 page_start=2 if kind=="rule" else None, page_end=2 if kind=="rule" else None,
                 docket="TEST-123" if kind=="permit" else None)


@pytest.fixture
def indexed(tmp_path):
    settings = Settings(data_dir=tmp_path, embedding_backend="hash", synthesis_backend="extractive")
    rows = [chunk("windows", "Test window material windows dimensions"),
            chunk("roof", "Test rooftop roof drawings"), chunk("permit", "Test windows permit example", "permit")]
    write_corpus(tmp_path / "corpus.jsonl", rows)
    manifest = index_corpus(settings)
    return settings, rows, manifest


def test_real_chroma_kind_separation_and_no_default_model(indexed):
    settings, _, manifest = indexed
    r = Retriever(settings)
    hits = r.search("window windows material", 1, 1)
    assert hits[0].chunk_id == "windows"
    assert [h.kind for h in hits] == ["rule", "permit"]
    assert manifest["counts"] == {"rule":2,"permit":1}
    assert all(h.score_type.endswith("not_probability") for h in hits)


def test_index_idempotent_and_replacement_removes_stale_active_rows(indexed):
    settings, rows, old = indexed
    assert index_corpus(settings)["reused"] is True
    write_corpus(settings.data_dir / "corpus.jsonl", rows[:1])
    new = index_corpus(settings)
    assert new["collection"] != old["collection"]
    assert {h.chunk_id for h in Retriever(settings).search("windows", 10, 10)} == {"windows"}


def test_failed_embedding_build_keeps_active_snapshot(indexed):
    settings, rows, manifest = indexed
    rows.append(chunk("new", "Completely new vocabulary"))
    write_corpus(settings.data_dir / "corpus.jsonl", rows)
    class Broken(Embedder):
        def embed(self, texts, task):
            raise RuntimeError("injected failure")
    with pytest.raises(RuntimeError):
        index_corpus(settings, embedder=Broken(settings))
    assert json.loads((settings.data_dir / "active_index.json").read_text())["collection"] == manifest["collection"]
    assert len(Retriever(settings).search("window", 10, 10)) == 3


def test_mismatched_embeddings_and_fixtures_refused(indexed):
    settings, rows, _ = indexed
    with pytest.raises(IndexErrorBase, match="differs"):
        Retriever(replace(settings, embedding_dimensions=256))
    rows[0].is_fixture = True
    write_corpus(settings.data_dir / "corpus.jsonl", rows)
    with pytest.raises(ValueError, match="Fixture"):
        index_corpus(settings)
    index_corpus(replace(settings, allow_fixture=True))
    with pytest.raises(IndexErrorBase, match="Fixture"):
        Retriever(settings)


def test_embedding_document_query_tasks_dimensions_normalized(tmp_path):
    calls = []
    class Models:
        def embed_content(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(embeddings=[SimpleNamespace(values=[2.0]*128, statistics=None)])
    embedder = Embedder(Settings(data_dir=tmp_path, embedding_dimensions=128), SimpleNamespace(models=Models()))
    docs = embedder.embed(["one", "two"], "RETRIEVAL_DOCUMENT")
    embedder.embed(["question"], "RETRIEVAL_QUERY")
    assert [c["config"].task_type for c in calls] == ["RETRIEVAL_DOCUMENT", "RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]
    assert all(c["config"].output_dimensionality == 128 for c in calls)
    assert math.isclose(sum(v*v for v in docs[0]), 1)


def test_truncated_embedding_refused(tmp_path):
    class Models:
        def embed_content(self, **kwargs):
            return SimpleNamespace(embeddings=[SimpleNamespace(values=[1.0]*128, statistics=SimpleNamespace(truncated=True))])
    embedder=Embedder(Settings(data_dir=tmp_path,embedding_dimensions=128),SimpleNamespace(models=Models()))
    with pytest.raises(ProviderError,match="truncated"):
        embedder.embed(["x"],"RETRIEVAL_DOCUMENT")


@pytest.mark.parametrize("vector", [[0]*128, [float('nan')]*128, [1,2]])
def test_invalid_vectors_rejected(vector):
    with pytest.raises(ProviderError):
        normalize(vector,128)


def test_embedding_cache_avoids_repeat_paid_calls(tmp_path):
    class Counting(Embedder):
        count=0
        def embed(self,texts,task):
            self.count += len(texts)
            return super().embed(texts,task)
    embedder=Counting(Settings(embedding_backend="hash"))
    cache=EmbeddingCache(tmp_path/"cache.sqlite")
    assert cache.documents(embedder,["windows"])==cache.documents(embedder,["windows"])
    assert embedder.count==1


def prediction():
    return dict(commission_probability=.08, predicted_pathway="COMMISSION_RISK",
                threshold=.031401348693088534, operating_mode="BALANCED",
                operating_mode_definition="Producer supplied policy", model_version="prototype-2025-v1",
                feature_schema_version="1.0.0",model_status="PROTOTYPE")


def test_request_rejects_invalid_model_inputs():
    p=prediction()
    assert Prediction(**p).predicted_pathway=="COMMISSION_RISK"
    p["predicted_pathway"]="STAFF"
    with pytest.raises(ValidationError):
        Prediction(**p)
    with pytest.raises(ValidationError):
        QueryRequest(query="   ")
    with pytest.raises(ValidationError):
        QueryRequest(query="hi", property_context={"x":float('nan')})


def test_api_offline_contract_and_full_trace(indexed):
    settings,_,_=indexed
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code==200
        assert client.get("/ready").status_code==200
        response=client.post("/query",json={"query":"windows","prediction":prediction()})
        assert response.status_code==200
        payload=response.json()
        assert not payload["llm_called"]
        assert payload["model_screening"]["prediction"]["commission_probability"]==.08
        assert payload["model_screening"]["shap_status"]=="unavailable"
        assert client.post("/query",json={"query":" "}).status_code==422
        assert client.post("/query",json={"query":"x","top_k_rules":100}).status_code==422
    traces=list((settings.data_dir/"traces").glob('*.json'))
    trace=json.loads(traces[0].read_text())
    assert trace["request"]["query"]=="windows"
    assert trace["retrieved_evidence"]
    assert trace["response"]["trace_id"]==payload["trace_id"]


def test_metadata_trace_has_no_bodies(indexed):
    settings,_,_=indexed
    svc=RAGService(replace(settings,trace_mode="metadata"))
    result=svc.run(QueryRequest(query="private-window-text"))
    path=list((settings.data_dir/"traces").glob('*.json'))[0]
    assert "private-window-text" not in path.read_text()
    trace=json.loads(path.read_text())
    assert "request" not in trace and "response" not in trace and "retrieved_evidence" not in trace
    assert result["trace_id"]==trace["trace_id"]


def test_no_index_is_logged_and_api_returns_503(tmp_path):
    settings=Settings(data_dir=tmp_path,embedding_backend="hash",synthesis_backend="extractive")
    with TestClient(create_app(settings)) as client:
        assert client.get('/health').status_code==200
        assert client.get('/ready').status_code==503
        result=client.post('/query',json={"query":"windows"})
        assert result.status_code==503
        assert result.json()["detail"]["trace_id"]
    assert json.loads(next((tmp_path/'traces').glob('*.json')).read_text())["status"]=="failed"


def test_gemini_valid_json_and_unknown_citation_rejected(indexed):
    settings,_,_=indexed
    settings=replace(settings,synthesis_backend="gemini")
    class Models:
        bad=False
        reviews=0
        def generate_content(self, **kwargs):
            packet=json.loads(kwargs['contents'])
            if 'items' in packet:
                self.reviews += 1
                item=packet['items'][0]
                evidence=item['cited_evidence'][0]
                return SimpleNamespace(text=json.dumps({"items":[{
                    "array":"claims", "index":0, "verdict":"supported", "reason_code":"supported",
                    "quotes":[{"chunk_id":evidence['chunk_id'],"text":evidence['text']}],
                }],"ancillary_supported":True}), usage_metadata={"total_token_count":45})
            assert 'retrieved_evidence' in kwargs['contents']
            return SimpleNamespace(text=json.dumps({"status":"evidence_summary","claims":[
                {"text":"Test window evidence exists.","citations":["invented" if self.bad else "windows"],"kind":"rule"}]}),
                parsed=None,usage_metadata={"total_token_count":123})
    model=Models()
    svc=RAGService(settings,client=SimpleNamespace(models=model))
    result=svc.run(QueryRequest(query="windows"))
    assert result["llm_called"] and result["usage"]["total_token_count"]==168
    assert result["grounding_review"]["status"]=="passed"
    assert result["answer"]["claims"][0]["text"]=="Test window evidence exists."
    model.bad=True
    with pytest.raises(RequestFailed,match="grounding_validation_failed"):
        svc.run(QueryRequest(query="windows"))
    assert model.reviews==1
    traces=[json.loads(p.read_text()) for p in (settings.data_dir/'traces').glob('*.json')]
    assert any(t["status"]=="failed" and "raw_response" in t and t["usage"]["total_token_count"]==123 for t in traces)


def test_empty_rule_retrieval_abstains_without_gemini(tmp_path):
    class Empty:
        manifest={}
        def search(self,*args): return []
    result=RAGService(Settings(data_dir=tmp_path),retriever=Empty()).run(QueryRequest(query="windows"))
    assert not result["llm_called"] and result["status"]=="insufficient_context"


def test_evaluation_rejects_unreviewed_then_measures_known_fixture(indexed):
    settings,_,_=indexed
    p=settings.data_dir/'bench.jsonl'
    item={"id":"q1","query":"windows material", "reviewed":False,"reviewer":"test fixture author",
          "expected_chunk_ids":["windows"],"top_k_rules":1,"top_k_permits":0}
    p.write_text(json.dumps(item))
    with pytest.raises(ValueError,match="reviewed"):
        evaluate(settings,p)
    item['reviewed']=True
    p.write_text(json.dumps(item))
    assert evaluate(settings,p)['hit_rate']==1


def test_offline_cli_uses_isolated_state(tmp_path,monkeypatch):
    monkeypatch.setenv("RAG_DATA_DIR",str(tmp_path))
    assert main(["demo"])==0
    assert (tmp_path/'demo/response.json').exists()
    assert not (tmp_path/'active_index.json').exists()


def test_index_recovers_deleted_collection(indexed):
    from landmarkers_rag.vector_store import chroma_client
    settings, _, manifest = indexed
    chroma_client(settings).delete_collection(manifest["collection"])
    rebuilt = index_corpus(settings)
    assert rebuilt["collection"] != manifest["collection"]
    assert rebuilt["reused"] is False
    assert Retriever(settings).search("windows")[0].chunk_id == "windows"
