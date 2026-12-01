"""Exercise the same HTTP routes and cookies used by the Research Desk browser."""

import argparse
from datetime import datetime, timezone
from http.cookiejar import CookieJar
import json
import math
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPCookieProcessor, Request, build_opener


class CheckFailed(Exception):
    pass


def require(condition, message):
    if not condition:
        raise CheckFailed(message)


class Browser:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))

    def request(self, path, payload=None, expected=200, html=False):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(self.base + path, data=data, headers={"Content-Type": "application/json"})
        try:
            response = self.opener.open(request, timeout=195)
        except HTTPError as exc:
            response = exc
        with response:
            raw = response.read().decode("utf-8")
            require(
                response.status == expected, f"{path} returned HTTP {response.status}, expected {expected}: {raw[:200]}"
            )
            return raw if html else json.loads(raw)


def check(base, live):
    client = Browser(base)
    require("LandmarkersAI" in client.request("/", html=True), "Research Desk home page missing")
    config = client.request("/api/config")
    require(config["mode"] == "live", "Expected live Research Desk")
    require(client.request("/api/config")["session_ready"], "Session bootstrap failed")
    proposal = {
        "address": "17 King Street, New York, NY",
        "proposed_work": "Replace the existing wood windows with double-hung aluminum windows.",
    }
    # An invalid address reaches the resolver's parser but consumes no model quota.
    error = client.request("/api/analyze", {**proposal, "address": "no house number"}, expected=422)
    require(error["detail"]["code"] == "invalid_address", "Typed resolver failure did not pass through the gateway")
    snapshot = client.request("/api/analyze", proposal)
    require(all(snapshot[k] == v for k, v in proposal.items()), "Returned snapshot belongs to a different proposal")
    stages = snapshot["component_status"]
    require(
        stages == {"prediction": "available", "retrieval": "available", "report": "generated"},
        f"Degraded proposal: {stages}, warnings={snapshot.get('warnings', [])}",
    )
    require(
        "17 KING" in str(snapshot["resolved_address"]).upper() and snapshot["borough"] == "MANHATTAN",
        "17 King Street did not resolve in Manhattan",
    )
    p = snapshot["probability"]
    require(
        type(p) in (int, float) and math.isfinite(p) and 0 <= p <= 1 and snapshot["pathway"],
        "Missing or invalid classifier score",
    )
    require(isinstance(snapshot["report"], str) and snapshot["report"].strip(), "Missing generated report")
    sources = snapshot["sources"]
    require(
        {s["kind"] for s in sources if s.get("upstream_id") and s.get("text")} == {"rule", "permit"},
        "Expected traceable rule and permit records from the index",
    )
    analysis_id = snapshot["analysis_id"]
    saved_path = "/api/results/" + quote(analysis_id, safe="")
    require(client.request(saved_path) == snapshot, "Returning session could not recover the complete result")
    Browser(base).request(saved_path, expected=404)

    if live:
        expected = os.environ.get("EXPECTED_MODEL_VERSION")
        require(snapshot.get("model_version"), "Scored result is missing its deployed model version")
        if expected:
            require(
                snapshot["model_version"] == expected, f"Expected release {expected}, got {snapshot['model_version']}"
            )
        require(config["council_available"], "Research Council model routes are incomplete")
        question = (
            "Using source R1 from my saved analysis, cite one rule passage I should verify for this proposed work."
        )
    else:
        require(
            snapshot.get("model_version") == "prototype-2025-v1"
            and snapshot["designations"] == ["Integration fixture district"],
            "Expected the archived MS4 classifier and the prepared property fixture",
        )
        require({s["upstream_id"] for s in sources} == {"pr-rule", "pr-permit"}, "Expected the PR collection")
        question = "Compare precedents"

    reply = client.request("/api/chat", {"analysis_id": analysis_id, "question": question, "mode": "quick"})
    require(
        reply["analysis_id"] == analysis_id and reply.get("turn_id") and reply.get("answer"),
        "Chat lost its linked analysis, turn ID, or answer",
    )
    require(reply["status"] == "answered", f"Chat returned {reply['status']}: {reply.get('limitations')}")
    if live:
        rounds = reply["rounds"]
        require(
            not reply.get("answer_origin")
            and len(rounds) == 1
            and rounds[0]["role"] == "Quick review"
            and rounds[0].get("model")
            and rounds[0]["model"] != "Scripted demo",
            "Expected a completed live model round, received replay, local answer or fallback",
        )
    else:
        require(reply.get("answer_origin") == "precedent_comparison", "Offline comparison took another review path")
    texts = {s["id"]: s["text"] for s in sources}
    cites = reply["citations"]
    require(
        cites and all(c.get("quote") and c["id"] in texts and c["quote"] in texts[c["id"]] for c in cites),
        "Chat answer did not cite an exact quote from this proposal",
    )
    print(
        json.dumps(
            {
                "checked_at_utc": datetime.now(timezone.utc).isoformat(),
                "test": "live-quick-review" if live else "pr-five-service-http",
                "status": "passed",
                "resolved_address": snapshot["resolved_address"],
                "pathway": snapshot["pathway"],
                "probability": p,
                "model_version": snapshot["model_version"],
                "component_status": stages,
                "source_ids": [s["upstream_id"] for s in sources],
                "chat_citations": [c["id"] for c in cites],
                "chat_model": reply["rounds"][0]["model"] if live else None,
                "new_browser_result_status": 404,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Research Desk origin including http(s)://")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--live", action="store_true", help="Require cloud inference, generation and a cited model review"
    )
    mode.add_argument("--fixture", action="store_true", help="Require the deterministic PR model and index fixtures")
    args = parser.parse_args()
    try:
        check(args.url, args.live)
    except (CheckFailed, URLError, OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"Research Desk acceptance failed: {exc}")
