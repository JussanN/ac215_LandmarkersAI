"""Record a retrieval-only check against the RAG service forwarded from GKE."""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import URLError

from check_rag_serving import request_json

ROOT = Path(__file__).resolve().parents[1]
MS4_RECEIPT = (
    ROOT / "docs/evidence/milestone3/rag-handoff/nick-20261108-085522-051225/restore-receipt.json"
)
QUERY = "Replace existing wood windows with double-hung aluminum windows."


def check(base_url, receipt):
    expected = {
        "status": "ok",
        "connection_mode": "embedded",
        "index_build_id": receipt["index_build_id"],
        "data_version": receipt["data_version"],
        "count": receipt["expected_counts"]["total"],
    }
    base = base_url.rstrip("/")
    status, health = request_json(f"{base}/health", timeout=20)
    if status != 200 or any(health.get(k) != v for k, v in expected.items()):
        raise ValueError(f"RAG health does not match the selected restore receipt. HTTP {status}: {health}")

    status, result = request_json(f"{base}/retrieve", {"query": QUERY}, timeout=180)
    if status != 200 or result.get("retrieval_status") != "available":
        raise ValueError(f"RAG retrieval failed. HTTP {status}, status {result.get('retrieval_status')}")
    if result.get("generation_performed") is not False or result.get("report_status") != "skipped":
        raise ValueError("Expected a retrieval-only response.")
    if any(result.get("index", {}).get(k) != v for k, v in expected.items()):
        raise ValueError("The retrieval response refers to a different index.")

    sources = {}
    for kind, source_key in (("rule", "source"), ("permit", "docket")):
        rows = result.get("matches", {}).get(kind) or []
        sources[kind] = [
            {"id": row["id"], source_key: row["metadata"][source_key]}
            for row in rows
            if row.get("id") and str(row.get("document") or "").strip()
            and isinstance(row.get("metadata"), dict)
            and row["metadata"].get("type") == kind and row["metadata"].get(source_key)
        ]
        if not sources[kind]:
            raise ValueError(f"No traceable {kind} record with a {source_key} was returned.")
    return {"index": expected, "query": QUERY, "sources": sources, "generation_performed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:18001")
    parser.add_argument("--receipt", type=Path, default=MS4_RECEIPT)
    parser.add_argument("--output", type=Path, help="New evidence JSON file")
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error(f"Output exists: {args.output}. Choose a new filename.")
    try:
        receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
        result = check(args.base_url, receipt)
    except (OSError, URLError, KeyError, ValueError) as exc:
        sys.exit(f"RAG check failed: {exc}")
    result.update(checked_at_utc=datetime.now(UTC).isoformat(), base_url=args.base_url)
    report = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(report)
    print(report, end="")


if __name__ == "__main__":
    main()
