"""One-command local source preparation, indexing, retrieval and synthesis.

Each run writes a service response plus a versioned pipeline report. No stage
silently switches to a cheaper/offline backend when a real provider fails.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import httpx

from . import __version__
from .config import Settings
from .corpus import atomic_json, prepare
from .schemas import QueryRequest
from .service import RAGService, RequestFailed
from .vector_store import index_corpus


class PipelineError(RuntimeError):
    """Safe CLI/API failure metadata; provider exception text is never included."""

    def __init__(self, code: str, stage: str, run_id: str, report_path: Path | None = None):
        self.code = code
        self.stage = stage
        self.run_id = run_id
        self.report_path = report_path
        super().__init__(f"{code}; stage={stage}; run_id={run_id}")


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _heartbeat_url(settings: Settings) -> str:
    host = settings.chroma_host.strip()
    scheme = "https" if settings.chroma_ssl else "http"
    parsed = urlsplit(host if "://" in host else f"{scheme}://{host}")
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username or parsed.password or parsed.query or parsed.fragment):
        raise ValueError("Invalid Chroma server address")
    hostname = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
    port = parsed.port if parsed.port is not None else settings.chroma_port
    return urlunsplit((parsed.scheme, f"{hostname}:{port}",
                       parsed.path.rstrip("/") + "/api/v2/heartbeat", "", ""))


def _wait_for_chroma(settings: Settings, wait_seconds: float) -> dict:
    """Retry only transport/status/response problems within an explicit deadline."""
    deadline = time.monotonic() + wait_seconds
    attempts = 0
    url = _heartbeat_url(settings)
    with httpx.Client(follow_redirects=False, trust_env=False) as client:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Chroma readiness deadline exceeded")
            attempts += 1
            try:
                # Timeout each HTTP operation as well as limiting the retry loop.
                response = client.get(url, timeout=min(1.0, remaining))
                response.raise_for_status()
                try:
                    body = response.json()
                except (json.JSONDecodeError, UnicodeDecodeError):
                    body = None
                heartbeat = body.get("nanosecond heartbeat") if isinstance(body, dict) else None
                if isinstance(heartbeat, int) and not isinstance(heartbeat, bool) and heartbeat > 0:
                    return {"mode": "http", "attempts": attempts, "status": "ready"}
            except (httpx.TransportError, httpx.HTTPStatusError):
                # A programming error, invalid host or unexpected client interface
                # is not a transient health failure and must not be retried here.
                pass
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Chroma readiness deadline exceeded")
            time.sleep(min(0.25, remaining))


def _preflight(settings: Settings, config_path: Path, request_path: Path,
               output_path: Path, report_path: Path, wait_seconds: float):
    if isinstance(wait_seconds, bool) or not math.isfinite(wait_seconds) or not 0 < wait_seconds <= 300:
        raise ValueError("wait_seconds must be greater than zero and at most 300")
    if not config_path.is_file() or not request_path.is_file():
        raise FileNotFoundError("Both source configuration and request files must exist")
    config_bytes, request_bytes = config_path.read_bytes(), request_path.read_bytes()
    spec = json.loads(config_bytes)
    request = QueryRequest.model_validate_json(request_bytes)
    if (not isinstance(spec, dict) or set(spec) != {"sources"}
            or not isinstance(spec["sources"], list) or not spec["sources"]):
        raise ValueError("Source configuration requires a nonempty sources list")
    protected = {config_path.resolve(), request_path.resolve()}
    for source in spec["sources"]:
        if not isinstance(source, dict) or not isinstance(source.get("path"), str):
            raise ValueError("Each source requires a local path")
        source_path = (config_path.parent / source["path"]).resolve()
        if not source_path.is_file():
            raise FileNotFoundError("A configured source file is unavailable")
        protected.add(source_path)
    protected.update((settings.data_dir / filename).resolve() for filename in (
        "corpus.jsonl", "coverage.json", "active_index.json", "embedding_cache.sqlite3",
    ))
    if output_path.resolve() in protected or report_path.resolve() in protected:
        raise ValueError("Output paths must not overwrite inputs or index state")
    if output_path.resolve() == report_path.resolve():
        raise ValueError("Response and pipeline report paths must differ")
    return request, {
        "config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "request_sha256": hashlib.sha256(request_bytes).hexdigest(),
    }


def run_pipeline(settings: Settings, config_path: Path, request_path: Path,
                 output_path: Path, *, wait_seconds: float = 30) -> dict:
    """Run configured backends end to end and return the pipeline report.

    The service response is saved to ``output_path``; the report is saved to
    ``output_path.with_suffix('.pipeline.json')``. Preflight failures create no
    files or network calls. Later failures write a safe report when storage is
    available, then raise PipelineError. Existing indexes follow index_corpus's
    immutable-snapshot activation behavior and are never deleted by this module.
    """
    config_path, request_path, output_path = map(Path, (config_path, request_path, output_path))
    report_path = output_path.with_suffix(".pipeline.json")
    run_id, started_at, started_clock = uuid4().hex, _utc(), time.perf_counter()
    try:
        request, input_hashes = _preflight(
            settings, config_path, request_path, output_path, report_path, wait_seconds,
        )
    except (OSError, ValueError, TypeError) as exc:
        code = "input_files_unavailable" if isinstance(exc, OSError) else "invalid_pipeline_input"
        raise PipelineError(code, "preflight", run_id) from None

    report = {
        "schema_version": "1.0", "service_version": __version__,
        "run_id": run_id, "status": "running", "started_at": started_at,
        "output_file": str(output_path), "report_file": str(report_path),
        "input_versions": input_hashes, "stages": [],
        "backends": {"embedding": settings.embedding_backend, "synthesis": settings.synthesis_backend},
        "llm_called": False, "usage": {}, "trace_id": None,
        "validation_scope": (
            "Offline workflow validation: hash retrieval and exact source excerpts; no Gemini quality claim."
            if settings.embedding_backend == "hash" and settings.synthesis_backend == "extractive"
            else "Configured provider workflow; review evidence and report separate answer-quality measurements."
        ),
    }
    current_stage = "preflight"

    def stage(name, operation):
        nonlocal current_stage
        current_stage = name
        clock = time.perf_counter()
        entry = {"name": name, "started_at": _utc(), "status": "running"}
        report["stages"].append(entry)
        try:
            result = operation()
        except Exception:
            entry["status"] = "failed"
            raise
        else:
            entry["status"] = "success"
            return result
        finally:
            entry["finished_at"] = _utc()
            entry["duration_ms"] = round((time.perf_counter() - clock) * 1000, 3)

    def query():
        service = RAGService(settings)
        try:
            return service.run(request)
        finally:
            service.close()

    try:
        if settings.chroma_host:
            report["chroma_readiness"] = stage("wait_for_chroma", lambda: _wait_for_chroma(settings, wait_seconds))
        else:
            report["chroma_readiness"] = {"mode": "embedded", "status": "checked_during_index"}
        coverage = stage("prepare", lambda: prepare(config_path, settings.data_dir))
        report["corpus_sha256"] = coverage["corpus_sha256"]
        report["total_chunks"] = coverage["total_chunks"]
        report["source_versions"] = sorted([
            {"source_id": source["source_id"], "source_sha256": source["source_sha256"]}
            for source in coverage["sources"]
        ], key=lambda source: source["source_id"])
        report["source_review_status"] = coverage["review_status"]
        manifest = stage("index", lambda: index_corpus(settings))
        report["index"] = manifest
        response = stage("query", query)
        report.update({"trace_id": response["trace_id"], "llm_called": response["llm_called"],
                       "usage": response["usage"], "answer_status": response["status"],
                       "answer_validation": response["validation"]})
        stage("write_response", lambda: atomic_json(output_path, response))
        report.update({"status": "success", "finished_at": _utc(),
                       "duration_ms": round((time.perf_counter() - started_clock) * 1000, 3)})
        current_stage = "write_report"
        atomic_json(report_path, report)
    except Exception as exc:
        codes = {
            "wait_for_chroma": "chroma_unavailable", "prepare": "source_preparation_failed",
            "index": "indexing_failed", "query": "query_failed",
            "write_response": "response_write_failed", "write_report": "report_write_failed",
        }
        code = codes.get(current_stage, "pipeline_failed")
        if isinstance(exc, RequestFailed):
            report["trace_id"] = exc.trace_id
            report["request_error_code"] = exc.code
            # The request may have reached Gemini before failing. Its trace is
            # authoritative; do not claim a provider was never called.
            report["llm_called"] = None
            report["usage_status"] = "consult_request_trace"
        report.update({"status": "failed", "error_code": code, "failed_stage": current_stage,
                       "error_type": type(exc).__name__, "finished_at": _utc(),
                       "duration_ms": round((time.perf_counter() - started_clock) * 1000, 3)})
        saved_report = None
        try:
            atomic_json(report_path, report)
            saved_report = report_path
        except (OSError, ValueError, TypeError):
            # Do not conceal the original failed stage with a storage exception.
            pass
        raise PipelineError(code, current_stage, run_id, saved_report) from None
    return report
