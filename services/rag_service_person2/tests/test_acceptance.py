"""One-command acceptance checks, using explicit synthetic local sources only."""

import hashlib
import json
from dataclasses import replace
from unittest.mock import Mock

import httpx
import pytest
from reportlab.pdfgen.canvas import Canvas

from landmarkers_rag.config import Settings
from landmarkers_rag.pipeline import PipelineError, _wait_for_chroma, run_pipeline


@pytest.fixture
def local_inputs(tmp_path):
    pdf = tmp_path / "SYNTHETIC_TEST_RULES.pdf"
    canvas = Canvas(str(pdf))
    canvas.drawString(60, 740, "Section 2-11 Synthetic windows example")
    canvas.drawString(60, 720, "SYNTHETIC TEST ONLY. Record window material and dimensions for this fictional example.")
    canvas.save()
    config = tmp_path / "sources.json"
    config.write_text(json.dumps({"sources": [{
        "kind": "rule", "path": pdf.name, "source_id": "synthetic-test-not-nyc-law",
        "source_url": "https://example.org/synthetic-test.pdf", "retrieved_at": "2026-10-10T00:00:00Z",
    }]}))
    request = tmp_path / "request.json"
    request.write_text(json.dumps({"query": "What window details are in the synthetic test?", "top_k_rules": 1}))
    settings = Settings(data_dir=tmp_path / "state", embedding_backend="hash", synthesis_backend="extractive")
    return settings, config, request, tmp_path / "results" / "answer.json", pdf


def test_one_command_reads_actual_pdf_indexes_retrieves_and_records_trace(local_inputs):
    settings, config, request, output, pdf = local_inputs
    report = run_pipeline(settings, config, request, output)
    response = json.loads(output.read_text())
    persisted = json.loads(output.with_suffix(".pipeline.json").read_text())
    assert persisted == report
    assert report["schema_version"] == "1.0"
    assert report["status"] == "success"
    assert [stage["name"] for stage in report["stages"]] == ["prepare", "index", "query", "write_response"]
    assert all(stage["status"] == "success" and stage["duration_ms"] >= 0 for stage in report["stages"])
    assert report["backends"] == {"embedding": "hash", "synthesis": "extractive"}
    assert report["llm_called"] is False and response["llm_called"] is False
    assert report["usage"] == {}
    assert report["source_versions"][0]["source_sha256"] == hashlib.sha256(pdf.read_bytes()).hexdigest()
    assert report["corpus_sha256"] == hashlib.sha256((settings.data_dir / "corpus.jsonl").read_bytes()).hexdigest()
    assert response["evidence"][0]["section"] == "2-11"
    assert "SYNTHETIC TEST ONLY" in response["answer"]["claims"][0]["text"]
    assert report["source_review_status"] == "unreviewed"
    traces = list((settings.data_dir / "traces").glob("*.json"))
    assert len(traces) == 1
    assert json.loads(traces[0].read_text())["trace_id"] == report["trace_id"]
    # Repeating the same immutable sources reuses a complete active snapshot.
    repeat = run_pipeline(settings, config, request, output)
    assert repeat["index"]["reused"] is True
    assert repeat["index"]["fingerprint"] == report["index"]["fingerprint"]
    assert repeat["run_id"] != report["run_id"]


@pytest.mark.parametrize("broken", ["missing_config", "missing_request", "invalid_request", "missing_source"])
def test_preflight_failure_has_no_data_or_output_side_effects(local_inputs, monkeypatch, broken):
    settings, config, request, output, pdf = local_inputs
    prepare = Mock()
    monkeypatch.setattr("landmarkers_rag.pipeline.prepare", prepare)
    if broken == "missing_config":
        config.unlink()
    elif broken == "missing_request":
        request.unlink()
    elif broken == "invalid_request":
        request.write_text('{"query":""}')
    else:
        pdf.unlink()
    with pytest.raises(PipelineError) as caught:
        run_pipeline(settings, config, request, output)
    assert caught.value.stage == "preflight"
    assert caught.value.report_path is None
    assert not settings.data_dir.exists()
    assert not output.parent.exists()
    prepare.assert_not_called()


def test_protected_output_is_rejected_before_overwriting_input(local_inputs):
    settings, config, request, _, _ = local_inputs
    original = config.read_bytes()
    with pytest.raises(PipelineError, match="invalid_pipeline_input"):
        run_pipeline(settings, config, request, config)
    assert config.read_bytes() == original
    assert not settings.data_dir.exists()


def test_failure_report_is_sanitized_and_preserves_previous_active_index(local_inputs, monkeypatch):
    settings, config, request, output, _ = local_inputs
    previous = run_pipeline(settings, config, request, output)
    active_before = (settings.data_dir / "active_index.json").read_bytes()
    original_response = output.read_bytes()
    monkeypatch.setattr("landmarkers_rag.pipeline.index_corpus", Mock(side_effect=RuntimeError("AIza-secret and Bearer secret")))
    with pytest.raises(PipelineError) as caught:
        run_pipeline(settings, config, request, output)
    assert caught.value.code == "indexing_failed"
    assert caught.value.report_path == output.with_suffix(".pipeline.json")
    report = json.loads(caught.value.report_path.read_text())
    assert report["status"] == "failed" and report["failed_stage"] == "index"
    assert report["stages"][-1]["status"] == "failed"
    assert report["run_id"] != previous["run_id"]
    assert "secret" not in caught.value.report_path.read_text()
    assert "secret" not in str(caught.value)
    assert (settings.data_dir / "active_index.json").read_bytes() == active_before
    assert output.read_bytes() == original_response


def test_unavailable_http_chroma_reports_failure_before_preparing(local_inputs, monkeypatch):
    settings, config, request, output, _ = local_inputs
    settings = replace(settings, chroma_host="chroma.invalid")
    prepare = Mock()
    monkeypatch.setattr("landmarkers_rag.pipeline.prepare", prepare)
    monkeypatch.setattr("landmarkers_rag.pipeline._wait_for_chroma", Mock(side_effect=TimeoutError("secret URL")))
    with pytest.raises(PipelineError) as caught:
        run_pipeline(settings, config, request, output, wait_seconds=0.1)
    assert caught.value.code == "chroma_unavailable"
    assert not settings.data_dir.exists()
    assert not output.exists()
    assert json.loads(caught.value.report_path.read_text())["failed_stage"] == "wait_for_chroma"
    prepare.assert_not_called()


def test_chroma_wait_retries_transient_http_failure_then_accepts_heartbeat(monkeypatch):
    fake = Mock()
    fake.__enter__ = Mock(return_value=fake)
    fake.__exit__ = Mock(return_value=False)
    request = httpx.Request("GET", "http://test/api/v2/heartbeat")
    fake.get.side_effect = [
        httpx.ConnectError("not started", request=request),
        httpx.Response(200, json={"nanosecond heartbeat": 123}, request=request),
    ]
    monkeypatch.setattr("landmarkers_rag.pipeline.httpx.Client", Mock(return_value=fake))
    monkeypatch.setattr("landmarkers_rag.pipeline.time.sleep", lambda _: None)
    ready = _wait_for_chroma(Settings(chroma_host="test"), 1)
    assert ready["status"] == "ready" and ready["attempts"] == 2


def test_chroma_wait_does_not_retry_programming_errors(monkeypatch):
    fake = Mock()
    fake.__enter__ = Mock(return_value=fake)
    fake.__exit__ = Mock(return_value=False)
    fake.get.side_effect = TypeError("implementation mistake")
    monkeypatch.setattr("landmarkers_rag.pipeline.httpx.Client", Mock(return_value=fake))
    with pytest.raises(TypeError, match="implementation mistake"):
        _wait_for_chroma(Settings(chroma_host="test"), 1)
    assert fake.get.call_count == 1


def test_pipeline_cli_arguments_run_the_local_acceptance_flow(local_inputs, monkeypatch, capsys):
    from landmarkers_rag.cli import main

    settings, config, request, output, _ = local_inputs
    monkeypatch.setenv("RAG_DATA_DIR", str(settings.data_dir))
    monkeypatch.setenv("EMBEDDING_BACKEND", "hash")
    monkeypatch.setenv("SYNTHESIS_BACKEND", "extractive")
    monkeypatch.setenv("CHROMA_SERVER_HOST", "")
    code = main(["pipeline", "--config", str(config), "--request", str(request), "--output", str(output)])
    assert code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "success" and report["llm_called"] is False
    assert output.is_file() and output.with_suffix(".pipeline.json").is_file()


def test_failed_query_does_not_claim_gemini_was_never_called(local_inputs, monkeypatch):
    from landmarkers_rag.service import RequestFailed
    settings, config, request, output, _ = local_inputs
    monkeypatch.setattr("landmarkers_rag.pipeline.RAGService.run",
                        Mock(side_effect=RequestFailed("request-trace", "grounding_validation_failed")))
    with pytest.raises(PipelineError, match="query_failed"):
        run_pipeline(settings, config, request, output)
    report = json.loads(output.with_suffix(".pipeline.json").read_text())
    assert report["llm_called"] is None
    assert report["usage_status"] == "consult_request_trace"
    assert report["trace_id"] == "request-trace"
