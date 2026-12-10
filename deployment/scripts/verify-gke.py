#!/usr/bin/env python3
"""Check the public application and private routes without printing proposal text."""
import argparse
import http.cookiejar
import ipaddress
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from urllib.parse import urlsplit
from urllib.request import Request, HTTPCookieProcessor, ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[2]
# Use the pinned deployment environment even if a system Python has PyYAML installed.
if __name__ == "__main__" and (
    Path(sys.prefix).resolve() != (ROOT / "deployment/.venv").resolve()
    and os.environ.get("LANDMARKERS_DEPLOYMENT_PYTHON") != "1"
):
    env = os.environ.copy()
    env["LANDMARKERS_DEPLOYMENT_PYTHON"] = "1"
    os.execvpe(
        "uv",
        [
            "uv",
            "run",
            "--project",
            str(ROOT / "deployment"),
            "--locked",
            "python",
            str(Path(__file__).resolve()),
            *sys.argv[1:],
        ],
        env,
    )

from release_inputs import BUNDLE_PATH, load_bundle, load_reviewed  # noqa: E402

LOCK, _, _ = load_reviewed()
TARGET = LOCK["target"]
CONTEXT = f"gke_{LOCK['project']}_{TARGET['zone']}_{TARGET['cluster']}"
NAMESPACE = TARGET["namespace"]


def kubectl(*args):
    return subprocess.run(
        ["kubectl", "--context", CONTEXT, "-n", NAMESPACE, *args], check=True, text=True, capture_output=True
    ).stdout


def inside(url, payload=None):
    code = """import json,sys,urllib.request
data=None if sys.argv[2]=='-' else sys.argv[2].encode()
req=urllib.request.Request(sys.argv[1],data=data,headers={} if data is None else {'Content-Type':'application/json'})
with urllib.request.urlopen(req,timeout=120) as r: print(json.dumps(json.load(r)))"""
    output = kubectl(
        "exec", "deploy/orchestrator", "--", "python", "-c", code, url, "-" if payload is None else json.dumps(payload)
    )
    return json.loads(output)


def verify_release_images(images):
    for service, expected_image in images.items():
        deployment = json.loads(kubectl("get", "deployment", service, "-o", "json"))
        actual_images = [container["image"] for container in deployment["spec"]["template"]["spec"]["containers"]]
        assert actual_images == [expected_image], f"{service} does not use the release image"
    print("All four Deployments use the release bundle's immutable image digests")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("url", help="Gateway URL, e.g. https://landmarkersai.com")
    parser.add_argument("--private-only", action="store_true")
    parser.add_argument("--connect-ip", help="Use this IP while retaining the URL hostname for HTTPS and routing")
    parser.add_argument("--bundle", default=BUNDLE_PATH, help="Validated release bundle")
    args = parser.parse_args()
    bundle = load_bundle(args.bundle)
    lock = bundle["selection"]
    if urlsplit(args.url).scheme != "https" or urlsplit(args.url).hostname != TARGET["hostname"]:
        parser.error("Public URL does not match reviewed hostname")
    verify_release_images(bundle["images"])
    health = inside("http://rag-service:8001/health")
    assert health["index_build_id"] == lock["rag"]["index_build_id"]
    assert health["count"] == lock["rag"]["expected_counts"]["total"]
    resolved = inside("http://property-resolver:8000/resolve", {"address": "17 King Street, New York, NY"})
    assert resolved["status"] == "resolved"
    print(f"Private: RAG build {health['index_build_id']} count {health['count']}; resolver resolved")
    if args.private_only:
        return
    jar = http.cookiejar.CookieJar()
    opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(jar))
    base = args.url.rstrip("/")
    if args.connect_ip:
        if urlsplit(base).scheme != "https":
            parser.error("--connect-ip requires an HTTPS URL")
        ipaddress.ip_address(args.connect_ip)
        hostname = urlsplit(base).hostname
        original_getaddrinfo = socket.getaddrinfo

        def resolve_public_host(host, port, *rest, **kwargs):
            return original_getaddrinfo(args.connect_ip if host == hostname else host, port, *rest, **kwargs)

        socket.getaddrinfo = resolve_public_host

    def request(path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        req = Request(base + path, data=data, headers={} if data is None else {"Content-Type": "application/json"})
        try:
            with opener.open(req, timeout=360) as response:
                body = response.read()
                data = json.loads(body) if response.headers.get_content_type() == "application/json" else body
                return response.status, data, response.headers
        except OSError as exc:
            raise OSError(f"{path}: {exc}") from exc

    status, page, _ = request("/")
    assert status == 200 and b"Landmarkers" in page
    status, config, headers = request("/api/config")
    assert status == 200 and config["mode"] == "live"
    assert "Secure" in headers.get("Set-Cookie", ""), "Public session cookie is missing Secure"
    sample = json.loads((ROOT / "services/research_desk/sample.json").read_text())["request"]
    status, result, _ = request("/api/analyze", {key: sample[key] for key in ("address", "proposed_work")})
    assert status == 200 and result["analysis_id"]
    assert result.get("component_status", {}).get("prediction") == "available", result.get("component_status")
    assert result.get("component_status", {}).get("retrieval") == "available", result.get("component_status")
    assert result.get("component_status", {}).get("report") == "generated", result.get("component_status")
    assert result.get("sources"), "No citations in the analysis"
    assert not result.get("warnings"), "Analysis exposed warnings"
    analysis_id = result["analysis_id"]
    status, saved, _ = request("/api/results/" + analysis_id)
    assert status == 200 and saved["analysis_id"] == analysis_id
    status, chat, _ = request(
        "/api/chat", {"analysis_id": analysis_id, "question": "Which permits support this proposal?", "mode": "quick"}
    )
    assert status == 200 and chat.get("answer")
    print(
        "Public: page, live proposal, saved result, chat all HTTP 200; "
        f"analysis {analysis_id}; prediction available; retrieval available; "
        f"report generated; {len(result['sources'])} sources; no warnings"
    )


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f"GKE verification failed: {exc}")
