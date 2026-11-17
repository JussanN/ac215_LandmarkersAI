#!/usr/bin/env python3
"""Capture real RAG readiness, retrieval, and report generation with a saved M3 prediction."""

import argparse
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from urllib.error import URLError
from urllib.parse import urlsplit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:18001")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    url = urlsplit(args.base_url)
    if url.scheme not in {"http", "https"} or not url.netloc or url.username or url.password or url.query or url.fragment:
        parser.error("Use an HTTP(S) service URL without credentials, query, or fragment")
    repo = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("m4_capture", repo / "scripts/m4-capture-liam.py")
    capture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(capture)
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        parser.error("Use a new output directory for each capture")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    historical = repo / "docs/evidence/milestone3/orchestrator-17-king"
    original_request = json.loads((historical / "request.json").read_text())
    saved_response = json.loads((historical / "response.json").read_text())
    request = {
        "query": original_request["proposed_work"],
        "property_context": {**saved_response["property"], "designation_types": saved_response["lookup"]["designation_types"]},
        "prediction": saved_response["prediction"],
    }
    capture.write_json(args.output_dir, "request.json", request)
    summary = {
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_kind": "live_rag_with_saved_m3_prediction",
        "prediction_source": "docs/evidence/milestone3/orchestrator-17-king/response.json",
        "base_url": args.base_url.rstrip("/"),
        "accepted": False,
    }
    revision = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    summary["git_commit"] = revision.stdout.strip() if revision.returncode == 0 else None
    status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=no"],
                            capture_output=True, text=True, check=False)
    summary["tracked_changes_present"] = bool(status.stdout.strip()) if status.returncode == 0 else None
    try:
        health_status, health = capture.request_json(summary["base_url"] + "/health", None, "")
        capture.write_json(args.output_dir, "health.json", health)
        retrieve_status, retrieved = capture.request_json(summary["base_url"] + "/retrieve", request, "")
        capture.write_json(args.output_dir, "retrieval.json", retrieved)
        query_status, report = capture.request_json(summary["base_url"] + "/query", request, "")
        capture.write_json(args.output_dir, "response.json", report)
        summary["http_status"] = {"health": health_status, "retrieve": retrieve_status, "query": query_status}
        matches = retrieved.get("matches", {})
        health_ok = health_status == 200 and health.get("status") == "ok" and health.get("count", 0) > 0
        retrieval_ok = retrieve_status == 200 and retrieved.get("generation_performed") is False and bool(matches.get("rule")) and bool(matches.get("permit"))
        report_ok = query_status == 200 and report.get("report_status") == "generated" and report.get("generation_performed") is True and bool(report.get("report", "").strip())
        summary["accepted"] = health_ok and retrieval_ok and report_ok
        summary["index"] = retrieved.get("index")
        summary["report_status"] = report.get("report_status")
        if not summary["accepted"]:
            summary["failure"] = "Inspect captured responses and RAG container logs for the failed stage"
    except (URLError, OSError, ValueError, TimeoutError, AttributeError, TypeError) as error:
        summary["failure"] = f"{type(error).__name__}: {error}"
    capture.write_json(args.output_dir, "summary.json", summary)
    print(json.dumps(summary, indent=2))
    return 0 if summary["accepted"] else 1


if __name__ == "__main__":
    sys.exit(main())
