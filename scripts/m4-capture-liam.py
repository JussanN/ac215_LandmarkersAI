#!/usr/bin/env python3
"""Record a real /analyze run, including a useful result when a dependency fails."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def request_json(url, payload, token):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode("utf-8")
    request = Request(url, data=body, headers=headers)
    try:
        response = urlopen(request, timeout=150)
    except HTTPError as error:
        response = error
    with response:
        content = response.read()
        try:
            decoded = json.loads(content)
        except (UnicodeError, ValueError):
            decoded = {"error": "NON_JSON_RESPONSE", "body": content.decode("utf-8", errors="replace")}
        return response.status, decoded


def write_json(directory, name, value):
    (directory / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--request", type=Path,
                        default=Path("docs/milestone4/examples/analyze-request.json"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--token-env", help="Environment variable containing a short-lived bearer token")
    parser.add_argument("--allow-partial", action="store_true",
                        help="Accept documented partial states when collecting failure-case evidence")
    args = parser.parse_args()
    parts = urlsplit(args.base_url)
    if parts.scheme not in {"http", "https"} or not parts.netloc or parts.username or parts.password or parts.query or parts.fragment:
        parser.error("base-url must be an HTTP(S) service URL without credentials, query, or fragment")
    token = os.environ.get(args.token_env, "") if args.token_env else ""
    if args.token_env and not token:
        parser.error("The selected token environment variable is empty")
    payload = json.loads(args.request.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not payload.get("address") or not payload.get("proposed_work"):
        parser.error("request must contain address and proposed_work")
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        parser.error("Use a new output directory so earlier evidence stays identifiable")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_json(args.output_dir, "request.json", payload)
    summary = {
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "base_url": args.base_url.rstrip("/"),
        "evidence_kind": "live_http_capture",
        "accepted": False,
    }
    revision = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    summary["git_commit"] = revision.stdout.strip() if revision.returncode == 0 else None
    dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                           capture_output=True, text=True, check=False)
    summary["tracked_changes_present"] = bool(dirty.stdout.strip()) if dirty.returncode == 0 else None
    try:
        status, body = request_json(summary["base_url"] + "/health", None, token)
        summary["health_http_status"] = status
        write_json(args.output_dir, "health.json", body)
        health_ok = status == 200 and isinstance(body, dict) and body.get("status") == "ok"
        status, body = request_json(summary["base_url"] + "/analyze", payload, token)
        summary["analyze_http_status"] = status
        write_json(args.output_dir, "response.json", body)
        states = body.get("component_status", {}) if isinstance(body, dict) else {}
        if not isinstance(states, dict):
            states = {}
        summary["component_status"] = states
        summary["warnings"] = body.get("warnings", []) if isinstance(body, dict) else []
        valid_states = (
            isinstance(states, dict)
            and states.get("prediction") in {"available", "unavailable"}
            and states.get("retrieval") in {"available", "partial", "unavailable"}
            and states.get("report") in {"generated", "skipped", "failed"}
        )
        complete = states == {"prediction": "available", "retrieval": "available", "report": "generated"}
        report = body.get("report") if isinstance(body, dict) else None
        valid_report = states.get("report") != "generated" or (isinstance(report, str) and bool(report.strip()))
        summary["accepted"] = health_ok and status == 200 and valid_states and valid_report and (complete or args.allow_partial)
        if not valid_states:
            summary["failure"] = "Response does not contain the M4 component status contract"
        elif not summary["accepted"]:
            summary["failure"] = "The complete live flow did not pass. Inspect response.json and service logs."
    except (URLError, OSError, ValueError, TimeoutError) as error:
        summary["failure"] = f"{type(error).__name__}: {error}"
    write_json(args.output_dir, "summary.json", summary)
    print(json.dumps(summary, indent=2))
    return 0 if summary["accepted"] else 1


if __name__ == "__main__":
    sys.exit(main())
