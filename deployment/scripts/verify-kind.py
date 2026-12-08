#!/usr/bin/env python3
"""Exercise the kind browser/API path and private service routes without logging proposal text."""

import argparse
import http.cookiejar
import json
from pathlib import Path
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener


ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / "var/kubernetes/kind-verify.json"
COOKIES = ROOT / "var/kubernetes/kind-cookies.txt"
BASE = "http://127.0.0.1:18110"
BUILD = "rag-20261101-174719-62c46847"
COUNT = 21127


def client():
    jar = http.cookiejar.MozillaCookieJar(str(COOKIES))
    if COOKIES.exists():
        jar.load(ignore_discard=True, ignore_expires=True)
    return build_opener(ProxyHandler({}), HTTPCookieProcessor(jar)), jar


def request(http, path, payload=None, timeout=150):
    body = None if payload is None else json.dumps(payload).encode()
    headers = {} if body is None else {"Content-Type": "application/json"}
    with http.open(Request(BASE + path, data=body, headers=headers), timeout=timeout) as response:
        data = response.read()
        return response.status, json.loads(data) if response.headers.get_content_type() == "application/json" else data


def internal(url, payload=None):
    code = """
import json, sys
from urllib.request import ProxyHandler, Request, build_opener
body = None if sys.argv[2] == '-' else sys.argv[2].encode()
headers = {} if body is None else {'Content-Type': 'application/json'}
with build_opener(ProxyHandler({})).open(Request(sys.argv[1], data=body, headers=headers), timeout=120) as response:
    result = json.load(response)
    if sys.argv[1].endswith('/health'):
        print(json.dumps({
            'http': response.status,
            'build': result.get('index_build_id'),
            'count': result.get('count'),
            'mode': result.get('connection_mode'),
        }))
    elif sys.argv[1].endswith('/retrieve'):
        matches = result.get('matches', {})
        print(json.dumps({
            'http': response.status,
            'rules': len(matches.get('rule', [])),
            'permits': len(matches.get('permit', [])),
            'generated': result.get('generation_performed'),
        }))
    else:
        print(json.dumps({'http': response.status, 'status': result.get('status')}))
"""
    args = [
        "kubectl",
        "--context",
        "kind-landmarkers",
        "-n",
        "landmarkers",
        "exec",
        "deploy/orchestrator",
        "--",
        "python",
        "-c",
        code,
        url,
        "-" if payload is None else json.dumps(payload),
    ]
    result = subprocess.run(args, text=True, capture_output=True, timeout=150, check=True)
    return json.loads(result.stdout)


def private_checks():
    health = internal("http://rag-service:8001/health")
    assert health == {"http": 200, "build": BUILD, "count": COUNT, "mode": "embedded"}, health
    retrieval = internal(
        "http://rag-service:8001/retrieve", {"query": "Replace the historic main entrance door on the front facade."}
    )
    assert retrieval["http"] == 200 and retrieval["rules"] > 0 and retrieval["permits"] > 0
    assert retrieval["generated"] is False
    resolver = internal("http://property-resolver:8000/resolve", {"address": "17 King Street, New York, NY"})
    assert resolver == {"http": 200, "status": "resolved"}, resolver
    print(
        f"Private services: resolver resolved; RAG {health['build']} with {health['count']} records; "
        f"retrieval {retrieval['rules']} rules and {retrieval['permits']} permits"
    )


def proposal(http):
    sample = json.loads((ROOT / "services/research_desk/sample.json").read_text())["request"]
    body = {key: sample[key] for key in ("address", "proposed_work")}
    status, result = request(http, "/api/analyze", body)
    assert status == 200 and result.get("analysis_id"), "Proposal did not produce a saved analysis"
    analysis_id = result["analysis_id"]
    saved_status, saved = request(http, "/api/results/" + analysis_id)
    assert saved_status == 200 and saved["analysis_id"] == analysis_id
    chat_status, chat = request(
        http,
        "/api/chat",
        {"analysis_id": analysis_id, "question": "Which permits support this proposal?", "mode": "quick"},
    )
    assert chat_status == 200 and chat.get("answer")
    print(
        f"Proposal, saved result, and follow-up chat: HTTP 200; analysis {analysis_id}; "
        f"prediction {result.get('component_status', {}).get('prediction')}"
    )
    return analysis_id


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("baseline", "private", "after-desk"))
    mode = parser.parse_args().mode
    private_checks()
    if mode == "private":
        return
    http, jar = client()
    page_status, page = request(http, "/")
    assert page_status == 200 and b"Landmarkers" in page
    asset_status, _ = request(http, "/assets/main.js")
    assert asset_status == 200
    config_status, config = request(http, "/api/config")
    assert config_status == 200 and config.get("mode") in {"live", "demo"}
    print(f"Browser page and assets: HTTP 200; Desk mode {config['mode']}")
    if mode == "after-desk":
        old_id = json.loads(STATE.read_text())["analysis_id"]
        try:
            request(http, "/api/results/" + old_id)
        except HTTPError as error:
            assert error.code == 404, error.code
        else:
            raise AssertionError("Old Desk result survived pod replacement")
        jar.clear()
        request(http, "/api/config")
        print("Old result after Desk replacement: HTTP 404")
    analysis_id = proposal(http)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"analysis_id": analysis_id, "mode": config["mode"]}) + "\n")
    jar.save(ignore_discard=True, ignore_expires=True)
    COOKIES.chmod(0o600)


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"kind verification failed: {exc}")
