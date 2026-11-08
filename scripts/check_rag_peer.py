"""Test the RAG API from an explicitly selected orchestrator container."""

import argparse  # Require the actual caller container rather than guessing its name.
from datetime import datetime, timezone  # Keep the cross-container evidence distinct from host checks.
import json  # Pass a small non-secret probe specification over stdin.
from pathlib import Path  # Write evidence under the checkout's ignored runtime directory.
import re  # Accept ordinary Docker container names and IDs, not command options.
import subprocess  # Run one process inside the named caller container without invoking a shell.

import rag_handoff  # Reuse the selected artifact and image identities.

PROBE = r'''
import json, os, sys
from urllib.request import Request, urlopen
from urllib.error import HTTPError
settings = json.loads(sys.stdin.readline())
base = settings.get("base_url") or "http://%s:%s" % (
    os.environ.get("RAG_SERVICE_HOST", "rag_service"),
    os.environ.get("RAG_SERVICE_PORT", "8001"),
)
record = {"base_url": base, "url_source": "explicit_probe_override" if settings.get("base_url") else "caller_HOST_PORT_environment"}
def request(path, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    req = Request(base.rstrip("/") + path, data=body, headers={"Content-Type": "application/json"})
    try:
        response = urlopen(req, timeout=180 if payload is not None else 15)
    except HTTPError as error:
        response = error
    with response:
        return {"http_status": response.status, "body": json.loads(response.read())}
try:
    record["readiness"] = request("/health")
    ready = record["readiness"]
    if ready["http_status"] != 200 or ready["body"].get("status") != "ok":
        raise RuntimeError("The configured RAG service is not ready")
    for key, value in settings["expected"].items():
        if ready["body"].get(key) != value:
            raise RuntimeError("The caller reached a different index: " + key)
    if settings["generate"]:
        payload = {"query": "Window repairs: summarize the retrieved LPC rules and historical permit examples. State when context is insufficient.", "property_context": {"test_purpose": "Cross-container RAG-only check; no real property or model prediction."}, "prediction": {}}
        record["request"] = payload
        record["response"] = request("/query", payload)
        response = record["response"]
        if response["http_status"] != 200 or response["body"].get("error"):
            raise RuntimeError("The cross-container RAG query failed")
        for key in ("retrieved_rules", "retrieved_permits", "report"):
            if not isinstance(response["body"].get(key), str) or not response["body"][key].strip():
                raise RuntimeError("The RAG response is missing " + key)
        if any(response["body"].get("index", {}).get(key) != value for key, value in settings["expected"].items()):
            raise RuntimeError("The query used another index")
        record["status"] = "PEER_RAG_QUERY_PASSED"
    else:
        record["status"] = "PEER_RAG_READY"
except Exception as error:
    record.update(status="FAILED", error=str(error))
print(json.dumps(record))
sys.exit(1 if record["status"] == "FAILED" else 0)
'''


def main():  # Probe a real service from the peer network without changing its application code.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--container", required=True)
    parser.add_argument("--base-url", help="Optional explicit probe URL; this does not change the caller's application settings")
    parser.add_argument("--generate", action="store_true", help="Make one real Gemini-backed query from the peer")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.container):
        raise SystemExit("Use the actual Docker container name or ID.")
    state = rag_handoff.load_state(args.repo.resolve())
    receipt = rag_handoff.read_json(state["restore_receipt"])
    settings = {
        "base_url": args.base_url,
        "generate": args.generate,
        "expected": {"data_version": receipt["data_version"], "index_build_id": receipt["index_build_id"], "count": receipt["expected_counts"]["total"]},
    }
    # Python -c leaves stdin available for the small probe specification; no auth token is passed.
    result = subprocess.run(["docker", "exec", "-i", args.container, "python", "-c", PROBE], input=json.dumps(settings) + "\n", text=True, capture_output=True)
    record = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "caller_container": args.container,
        "manifest": receipt["manifest"], "snapshot": receipt["snapshot"],
        "scope": "caller-container to RAG HTTP boundary; not a complete /analyze request",
    }
    try:
        record["probe"] = json.loads(result.stdout)
    except json.JSONDecodeError:
        record["probe"] = {"status": "FAILED", "error": "The caller could not execute the Python HTTP probe; inspect the local diagnostic log."}
    directory = args.repo.resolve() / "var/rag-handoff/evidence" / rag_handoff.stamp("peer")
    directory.mkdir(parents=True)
    rag_handoff.write_json(directory / "peer-check.json", record)
    (directory / "peer-stderr.log").write_text(result.stderr, encoding="utf-8")
    print(json.dumps({"status": record["probe"]["status"], "evidence": str(directory / "peer-check.json"), "base_url": record["probe"].get("base_url")}, indent=2))
    if result.returncode or record["probe"]["status"] == "FAILED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
