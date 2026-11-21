#!/usr/bin/env python3
"""Compare two chat modes on one saved prediction. Python standard library only."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from http.cookiejar import CookieJar
import json
import re
from pathlib import Path
import secrets
import sys
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, build_opener, HTTPCookieProcessor

QUESTIONS = (
    "Explain this prediction. How does the recorded probability compare with the threshold?",
    "Which sources support the analysis, and how closely do the permit examples match this proposal?",
    "What information should I verify before relying on the suggested review pathway?",
)
MODES = ("quick", "council")
RUBRIC = {
    "instructions": "Score each item 0 (incorrect or missing), 1 (partly correct), or 2 "
                    "(accurate and useful). Read the saved evidence before scoring. Record why.",
    "criteria": [
        "Answers the question for this exact property and proposal.",
        "Preserves the recorded prediction and distinguishes the threshold decision from feature attribution.",
        "Uses the right source for each claim and marks the limits of other properties' permits.",
        "Identifies missing facts and describes a specific verification step when relevant.",
    ],
    "critical_errors": ["changes the model score", "invents a citation", "guarantees an LPC decision"],
}


def transport(base):
    opener = build_opener(HTTPCookieProcessor(CookieJar()))

    def call(path, data=None):
        body = json.dumps(data).encode() if data is not None else None
        req = Request(base.rstrip("/") + path, data=body,
                      headers={"Accept": "application/json", "Content-Type": "application/json"})
        try:
            with opener.open(req, timeout=240) as response:
                value = json.load(response)
        except HTTPError as err:
            raise ValueError(f"{path} returned HTTP {err.code}") from err
        if not isinstance(value, dict):
            raise ValueError(f"{path} returned an unexpected JSON type")
        return value
    return call


def check_reply(reply, mode, snapshot, is_demo, question_no):
    issues = []
    if reply.get("analysis_id") != snapshot["analysis_id"]:
        issues.append("Response belongs to a different result.")
    if not isinstance(reply.get("answer"), str) or not reply["answer"].strip():
        issues.append("Answer missing.")
    status = reply.get("status")
    if status not in {"answered", "partial", "insufficient_context", "unavailable"}:
        issues.append("Unknown answer status.")
    if status in {"unavailable", "partial"}:
        issues.append(f"Review could not complete ({status}).")
    if question_no == 1 and status == "answered" and isinstance(reply.get("answer"), str):
        # Allow the display to round percentages. The canonical result stores fractions.
        printed = re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)\s*%", reply["answer"])
        displayed = [(float(p), 0.5 * 10 ** -len(p.partition(".")[2])) for p in printed]
        for field in ("probability", "threshold"):
            value = snapshot.get(field)
            if value is not None and not any(abs(v - 100 * value) <= step + 1e-9 for v, step in displayed):
                issues.append(f"Prediction explanation omits or changes the recorded {field}.")

    texts = {s["id"]: s["text"] for s in snapshot["sources"]}
    cites = reply.get("citations")
    if not isinstance(cites, list):
        issues.append("Citations must be a list.")
    else:
        if question_no == 2 and status == "answered" and texts and not cites:
            issues.append("Source question answered without a citation.")
        for c in cites:
            if not isinstance(c, dict):
                issues.append("Malformed citation.")
                continue
            words, source = c.get("quote"), texts.get(c.get("id"))
            if not isinstance(words, str) or not words.strip() or source is None or words not in source:
                issues.append("Citation is missing or its quote does not occur verbatim in its source.")
    rounds = reply.get("rounds")
    if not isinstance(rounds, list) or any(not isinstance(r, dict) for r in rounds):
        return issues + ["Malformed stage list."]
    for stage in rounds:
        if not all(isinstance(stage.get(k), str) and stage[k].strip() for k in ("role", "model", "summary")):
            issues.append("A stage is missing its role, model, or public finding.")
    if len(rounds) > (1 if mode == "quick" else 4):
        issues.append("More rounds than configured.")
    if status == "answered" and mode == "quick":
        expected_roles = [] if is_demo else ["Quick review"]
        if [r.get("role") for r in rounds] != expected_roles:
            issues.append("Completed quick reply reports unexpected stages.")
    if status == "answered" and mode == "council":
        expected_roles = ["Evidence analyst", "Prediction reviewer", "Challenger", "Chair"]
        if [r.get("role") for r in rounds] != expected_roles:
            issues.append("Completed council is missing an assigned stage or reports stages out of order.")
        if not is_demo and len({r.get("model") for r in rounds}) < 2:
            issues.append("Completed live council has fewer than two model IDs.")
    return issues


def evaluate(call, allow_live):
    config = call("/api/config")
    if config.get("mode") not in ("demo", "live"):
        raise ValueError("Unknown server mode.")
    is_demo = config["mode"] == "demo"
    if not is_demo and not allow_live:
        raise ValueError("Server is live. Re-run with --live to authorize cloud calls.")
    if not config.get("council_available"):
        raise ValueError("Council is unavailable. Check the server's model configuration.")
    budget = "0 cloud calls (scripted demo)" if is_demo else (
        "1 upstream /analyze plus at most 15 chat generation stages (3 × [1 quick + 4 council]); "
        "provider retries or upstream processing may add network calls"
    )
    print("Run budget:", budget, file=sys.stderr)
    snapshot = call("/api/analyze", {"address": config["default_address"], "proposed_work": config["default_work"]})
    result_id = snapshot["analysis_id"]
    if not isinstance(result_id, str) or not result_id.strip():
        raise ValueError("Analysis ID missing.")
    case_status = snapshot.get("component_status", {})
    signals = ("analysis_id", "probability", "threshold", "pathway", "sources", "component_status")
    runs, blind_items, key, issues = [], [], {}, []
    for n, question in enumerate(QUESTIONS, 1):
        pair = []
        # Alternate request order to reduce consistent first-call latency bias.
        for mode in (MODES if n % 2 else reversed(MODES)):
            start = monotonic()
            try:
                reply = call("/api/chat", {"analysis_id": result_id, "question": question, "mode": mode})
                errors = check_reply(reply, mode, snapshot, is_demo, n)
            except (ValueError, URLError, OSError) as exc:
                reply = {"status": "request_failed", "answer": "", "citations": [], "limitations": [str(exc)]}
                errors = [str(exc)]
            runs.append({"question_no": n, "question": question, "mode": mode,
                         "seconds": round(monotonic() - start, 3), "issues": errors, "reply": reply})
            issues.extend(f"Q{n} {mode}: {e}" for e in errors)
            pair.append((mode, {k: reply.get(k) for k in ("answer", "citations", "limitations")}))
        secrets.SystemRandom().shuffle(pair)
        for label, (mode, response) in zip("AB", pair):
            code = f"Q{n}-{label}"
            key[code] = mode
            blind_items.append({"code": code, "question": question, **response, "reviewer_scores": {},
                                "critical_errors": [], "notes": ""})
    reread = call("/api/results/" + quote(result_id, safe=""))
    for k in signals:
        if k not in snapshot or k not in reread or snapshot[k] != reread[k]:
            issues.append(f"Missing or changed snapshot field after chats: {k}")
    statuses = Counter(run["reply"].get("status") for run in runs)
    if case_status.get("prediction") != "available":
        issues.append("No available reference prediction for the comparison.")
    report = {"recorded_at": datetime.now(timezone.utc).isoformat(), "mode": config["mode"],
              "call_budget": budget, "analysis_id": result_id, "reference": snapshot, "statuses": dict(statuses),
              "mechanical_issues": issues, "runs": runs, "unblinding_key": key}
    blind = {"reference": {k: snapshot.get(k) for k in ("address", "proposed_work", *signals[1:])},
             "rubric": RUBRIC, "answers": blind_items}
    return report, blind


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-url", default="http://127.0.0.1:18100")
    ap.add_argument("--live", action="store_true", help="authorize cloud calls on a live server")
    ap.add_argument("--output", type=Path, help="full JSON incl. model labels and unblinding key (new file)")
    ap.add_argument("--blind-output", type=Path, help="mode-hidden review worksheet JSON (new file)")
    args = ap.parse_args()
    targets = [p.resolve() for p in (args.output, args.blind_output) if p is not None]
    if len(set(targets)) != len(targets) or any(p.exists() or not p.parent.is_dir() for p in targets):
        ap.error("Choose distinct new output filenames in existing directories.")
    try:
        report, blind = evaluate(transport(args.base_url), args.live)
        for path, obj in ((args.blind_output, blind), (args.output, report)):
            if path is not None:
                with path.open("x", encoding="utf-8") as f:
                    json.dump(obj, f, indent=2, ensure_ascii=False)
                    f.write("\n")
        if args.output is None:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        print(f"Server {report['mode']}; answer statuses {report['statuses']}; "
              f"{len(report['mechanical_issues'])} mechanical issue(s). "
              "Use the review worksheet to judge answer quality.", file=sys.stderr)
        for issue in report["mechanical_issues"]:
            print(issue, file=sys.stderr)
        return int(bool(report["mechanical_issues"]))
    except (OSError, URLError, ValueError, KeyError, TypeError) as exc:
        print(f"Evaluation stopped: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
