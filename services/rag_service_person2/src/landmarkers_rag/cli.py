"""Commands work from the independent service directory; see README."""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path

from .config import Settings
from .corpus import atomic_json, prepare, write_corpus
from .schemas import Chunk, QueryRequest
from .service import RAGService, RequestFailed
from .pipeline import PipelineError
from .vector_store import index_corpus


def demo(settings):
    # Use separate state so an offline demo never switches the live active index.
    settings = replace(settings, data_dir=settings.data_dir / "demo", embedding_backend="hash",
                       synthesis_backend="extractive", allow_fixture=True, chroma_host="")
    statements = [
        ("2-11", "Windows — SYNTHETIC TEST ONLY", "SYNTHETIC TEST ONLY: A fictional example asks the reviewer to record window material and dimensions."),
        ("2-12", "Roofs — SYNTHETIC TEST ONLY", "SYNTHETIC TEST ONLY: A fictional roof example asks for a drawing and a visibility photograph."),
    ]
    chunks = [Chunk(chunk_id=f"fixture-{section}", kind="rule", section=section, section_title=title,
                    text=text, source_id="synthetic-demo", source_url="https://example.com/synthetic-fixture",
                    source_sha256=hashlib.sha256(text.encode()).hexdigest(),
                    retrieved_at="2026-10-10T00:00:00+00:00", page_start=i, page_end=i, is_fixture=True)
              for i, (section, title, text) in enumerate(statements, 1)]
    write_corpus(settings.data_dir / "corpus.jsonl", chunks)
    index_corpus(settings)
    service = RAGService(settings)
    try:
        response = service.run(QueryRequest(query="What window information does the fictional example request?", top_k_rules=1))
    finally:
        service.close()
    atomic_json(settings.data_dir / "response.json", response)
    return {"mode": "offline_fixture", "llm_called": False, "response_file": str(settings.data_dir / "response.json"),
            "trace_directory": str(settings.data_dir / "traces"), "trace_id": response["trace_id"]}


def main(argv=None):
    p = argparse.ArgumentParser(description="Landmarkers Person 2 Milestone 2 RAG")
    sub = p.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--config", type=Path, required=True)
    index = sub.add_parser("index")
    index.add_argument("--corpus", type=Path)
    for name in ("query", "retrieve"):
        q = sub.add_parser(name)
        q.add_argument("--request", type=Path, required=True)
        q.add_argument("--output", type=Path)
    serve = sub.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8002)
    sub.add_parser("demo")
    pipeline = sub.add_parser("pipeline", help="Prepare, index and query in one run")
    pipeline.add_argument("--config", type=Path, required=True)
    pipeline.add_argument("--request", type=Path, required=True)
    pipeline.add_argument("--output", type=Path, default=Path("var/pipeline-response.json"))
    ev = sub.add_parser("evaluate")
    ev.add_argument("--benchmark", type=Path, required=True)
    ev.add_argument("--output", type=Path, required=True)
    pred = sub.add_parser("predict")
    pred.add_argument("--repo-root", type=Path, required=True)
    pred.add_argument("--bundle", type=Path, required=True)
    pred.add_argument("--address", required=True)
    pred.add_argument("--work", required=True)
    pred.add_argument("--operating-mode")
    pred.add_argument("--include-shap", action="store_true")
    pred.add_argument("--output", type=Path, required=True)
    args = p.parse_args(argv)
    settings = Settings.from_env()
    try:
        if args.command == "prepare":
            result = prepare(args.config, settings.data_dir)
        elif args.command == "index":
            result = index_corpus(settings, args.corpus)
        elif args.command == "demo":
            result = demo(settings)
        elif args.command == "pipeline":
            from .pipeline import run_pipeline
            result = run_pipeline(settings, args.config, args.request, args.output)
        elif args.command in {"query", "retrieve"}:
            request = QueryRequest.model_validate_json(args.request.read_text())
            service = RAGService(settings)
            try:
                result = service.run(request, retrieve_only=args.command == "retrieve")
            finally:
                service.close()
            if args.output:
                atomic_json(args.output, result)
        elif args.command == "evaluate":
            from .evaluation import evaluate
            result = evaluate(settings, args.benchmark)
            atomic_json(args.output, result)
        elif args.command == "predict":
            from .integration import create_prediction
            result = create_prediction(args.repo_root, args.bundle, args.address, args.work,
                                       args.operating_mode, args.include_shap)
            atomic_json(args.output, result)
        else:
            import uvicorn
            from .api import create_app
            uvicorn.run(create_app(settings), host=args.host, port=args.port)
            return 0
    except PipelineError as exc:
        print(json.dumps({"error": exc.code, "stage": exc.stage, "run_id": exc.run_id,
                          "report_file": str(exc.report_path) if exc.report_path else None}), file=sys.stderr)
        return 1
    except RequestFailed as exc:
        print(json.dumps({"error": exc.code, "trace_id": exc.trace_id}), file=sys.stderr)
        return 1
    except (ValueError, FileNotFoundError) as exc:
        print(f"Input/configuration error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        # Do not dump provider URLs or credentials into the terminal.
        print(f"Operation failed ({type(exc).__name__}). Check credentials, input files and service configuration.", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0
