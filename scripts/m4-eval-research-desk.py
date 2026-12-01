#!/usr/bin/env python3
# Run this milestone helper with the Python 3 interpreter on PATH.
# Describe the paired, standard-library evaluation of two answer modes for one analysis.
"""Compare two chat modes on one saved prediction. Python standard library only."""

# Parse CLI options and generate usage text for this check.
import argparse

# Count the observed chat completion states across the paired runs.
from collections import Counter

# Record run timestamps in UTC so they can be matched with provider logs.
from datetime import datetime, timezone

# Keep the same Desk owner cookie while checking the saved result and its replies.
from http.cookiejar import CookieJar

# Encode and decode the structured request, model or evidence payloads used below.
import json

# Find displayed percentages in the answer text for comparison to the classifier output.
import re

# Resolve artifact and service paths with filesystem-aware operations.
from pathlib import Path

# Shuffle the A/B answers using a system-random source to conceal answer mode.
import secrets

# Write diagnostics and expose the outcome as a shell exit status.
import sys

# Measure elapsed time independently of clock or timezone changes.
from time import monotonic

# Distinguish HTTP or connection failures from valid service replies.
from urllib.error import HTTPError, URLError

# Escape the server-issued analysis ID when rereading the immutable result.
from urllib.parse import quote

# Build HTTP clients and requests for the service routes exercised below.
from urllib.request import Request, build_opener, HTTPCookieProcessor

# Fix the questions so quick and council results are directly comparable.
QUESTIONS = (
    # Ask for the threshold decision using the recorded model output.
    "Explain this prediction. How does the recorded probability compare with the threshold?",
    # Ask for source support and the limits of matching other addresses.
    "Which sources support the analysis, and how closely do the permit examples match this proposal?",
    # Ask for concrete checks a user should make before relying on the estimate.
    "What information should I verify before relying on the suggested review pathway?",
    # Finish the three-question evaluation set.
)
# Name the two chat strategies being compared.
MODES = ("quick", "council")
# Define the worksheet used by an independent human reviewer.
RUBRIC = {
    # Introduce the zero-to-two scoring scale.
    "instructions": "Score each item 0 (incorrect or missing), 1 (partly correct), or 2 "
    # Explain when to consult the evidence and record the rationale.
    "(accurate and useful). Read the saved evidence before scoring. Record why.",
    # List the answer qualities the reviewer should assess.
    "criteria": [
        # Score whether the response stays with the submitted property and work.
        "Answers the question for this exact property and proposal.",
        # Score the accuracy of the decision explanation and its causal limits.
        "Preserves the recorded prediction and distinguishes the threshold decision from feature attribution.",
        # Score whether citations and example permits support the specific claims.
        "Uses the right source for each claim and marks the limits of other properties' permits.",
        # Score whether the answer identifies gaps and actionable verification steps.
        "Identifies missing facts and describes a specific verification step when relevant.",
        # Finish the dimensions scored separately by the reviewer.
    ],
    # Track incorrect scores, fabricated citations and guaranteed outcomes as serious errors.
    "critical_errors": ["changes the model score", "invents a citation", "guarantees an LPC decision"],
    # Finish the blind-review rubric.
}


# Create a reusable HTTP caller so every evaluation request retains the same Desk session.
def transport(base):
    # Attach a cookie jar to retain ownership of the saved analysis.
    opener = build_opener(HTTPCookieProcessor(CookieJar()))

    # Issue a single request to the chosen Desk route.
    def call(path, data=None):
        # Encode a POST body when data was supplied, or leave it empty to GET.
        body = json.dumps(data).encode() if data is not None else None
        # Join the origin and path to form the request URL.
        req = Request(
            base.rstrip("/") + path,
            data=body,
            # Declare that both request and response use JSON.
            headers={"Accept": "application/json", "Content-Type": "application/json"},
        )
        # Catch individual HTTP error responses before checking payload content.
        try:
            # Keep the session open for up to four minutes for longer council calls.
            with opener.open(req, timeout=240) as response:
                # Read the returned JSON object while the response is open.
                value = json.load(response)
        # Handle an error response from the Desk route.
        except HTTPError as err:
            # Report the failed route and HTTP code to the evaluation loop.
            raise ValueError(f"{path} returned HTTP {err.code}") from err
        # Reject successful responses that do not match the expected object shape.
        if not isinstance(value, dict):
            # Signal a malformed API response so it cannot be graded as an answer.
            raise ValueError(f"{path} returned an unexpected JSON type")
        # Return the validated object to the evaluator.
        return value

    # Expose the callable bound to this session and base URL.
    return call


# Check answer fidelity automatically before a person compares usefulness.
# Check the answer, source citations and reported model stages against its saved proposal.
def check_reply(reply, mode, snapshot, is_demo, question_no):
    # Collect every independent grading issue for this answer.
    issues = []
    # Compare the returned analysis ID with the reference analysis.
    if reply.get("analysis_id") != snapshot["analysis_id"]:
        # Flag an answer bound to a different result.
        issues.append("Response belongs to a different result.")
    # Require a nonempty string answer.
    if not isinstance(reply.get("answer"), str) or not reply["answer"].strip():
        # Record the missing answer as a grading issue.
        issues.append("Answer missing.")
    # Read the completion state separately from the text.
    status = reply.get("status")
    # Recognize only the answer statuses exposed by the Desk.
    if status not in {"answered", "partial", "insufficient_context", "unavailable"}:
        # Flag a response that uses an unknown status.
        issues.append("Unknown answer status.")
    # Identify unavailable or partial review explicitly.
    if status in {"unavailable", "partial"}:
        # Record degraded delivery even if the HTTP call succeeded.
        issues.append(f"Review could not complete ({status}).")
    # Check score fidelity for completed answers to the prediction question.
    if question_no == 1 and status == "answered" and isinstance(reply.get("answer"), str):
        # Allow the display to round percentages. The canonical result stores fractions.
        # Extract percentages printed in the answer text.
        printed = re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)\s*%", reply["answer"])
        # Compute each displayed percentage and its rounding tolerance from displayed precision.
        displayed = [(float(p), 0.5 * 10 ** -len(p.partition(".")[2])) for p in printed]
        # Check both pieces of the classifier's decision rule.
        for field in ("probability", "threshold"):
            # Read the stored fraction for the current metric.
            value = snapshot.get(field)
            # Compare the displayed percentages with the canonical fraction scaled to percent.
            if value is not None and not any(abs(v - 100 * value) <= step + 1e-9 for v, step in displayed):
                # Flag a missing or changed classifier metric.
                issues.append(f"Prediction explanation omits or changes the recorded {field}.")

    # Index the saved source excerpts by the IDs an answer may cite.
    texts = {s["id"]: s["text"] for s in snapshot["sources"]}
    # Read the citation list reported with the answer.
    cites = reply.get("citations")
    # Require a list so citations can be checked individually.
    if not isinstance(cites, list):
        # Flag the malformed citation container.
        issues.append("Citations must be a list.")
    # Inspect structured citations when the list shape is correct.
    else:
        # Require source support when evidence exists for a completed source-specific answer.
        if question_no == 2 and status == "answered" and texts and not cites:
            # Flag a source answer that omitted citations.
            issues.append("Source question answered without a citation.")
        # Validate each citation against the original saved excerpt.
        for c in cites:
            # Check each citation has structured fields.
            if not isinstance(c, dict):
                # Record a malformed citation entry.
                issues.append("Malformed citation.")
                # Continue checking the remaining items after an invalid entry.
                continue
            # Read the alleged quote and resolve its source ID locally.
            words, source = c.get("quote"), texts.get(c.get("id"))
            # Reject empty quotes, unknown IDs and text absent from the claimed source.
            if not isinstance(words, str) or not words.strip() or source is None or words not in source:
                # Record a failure to ground the quotation in the supplied record.
                issues.append("Citation is missing or its quote does not occur verbatim in its source.")
    # Read the reported sequence of review stages.
    rounds = reply.get("rounds")
    # Require each stage to be an object in a list.
    if not isinstance(rounds, list) or any(not isinstance(r, dict) for r in rounds):
        # Stop stage-specific checks if stage data cannot be inspected safely.
        return issues + ["Malformed stage list."]
    # Inspect each stage's public audit fields.
    for stage in rounds:
        # Require nonempty role, model and summary fields for a reported stage.
        if not all(isinstance(stage.get(k), str) and stage[k].strip() for k in ("role", "model", "summary")):
            # Flag an incomplete or unverifiable stage record.
            issues.append("A stage is missing its role, model, or public finding.")
    # Compare the stage count with the selected mode's call budget.
    if len(rounds) > (1 if mode == "quick" else 4):
        # Flag unexpectedly many review stages.
        issues.append("More rounds than configured.")
    # For a completed quick answer, check the expected single-model trace.
    if status == "answered" and mode == "quick":
        # Expect zero model stages in the scripted demo and one in a live quick answer.
        expected_roles = [] if is_demo else ["Quick review"]
        # Compare the returned roles with the expected quick trace.
        if [r.get("role") for r in rounds] != expected_roles:
            # Flag an inconsistent quick-answer stage list.
            issues.append("Completed quick reply reports unexpected stages.")
    # For a completed council answer, check the four-role review sequence.
    if status == "answered" and mode == "council":
        # Set the expected evidence, prediction, challenge and chair order.
        expected_roles = ["Evidence analyst", "Prediction reviewer", "Challenger", "Chair"]
        # Compare the actual trace to the required role sequence.
        if [r.get("role") for r in rounds] != expected_roles:
            # Flag missing stages, extra roles or an out-of-order trace.
            issues.append("Completed council is missing an assigned stage or reports stages out of order.")
        # Check that a live council used at least two distinct model identifiers.
        if not is_demo and len({r.get("model") for r in rounds}) < 2:
            # Flag a completed council trace with insufficient model diversity.
            issues.append("Completed live council has fewer than two model IDs.")
    # Return all mechanical issues for this one answer.
    return issues


# Compare six answers against one saved reference, then generate blinded and unblinded outputs.
# Run paired mode comparisons on one immutable proposal result.
def evaluate(call, allow_live):
    # Check the server mode and features before submitting any proposals.
    config = call("/api/config")
    # Require a known live or demo configuration.
    if config.get("mode") not in ("demo", "live"):
        # Stop rather than misclassifying a run with unknown configuration.
        raise ValueError("Unknown server mode.")
    # Remember whether answers come from the saved demonstration flow.
    is_demo = config["mode"] == "demo"
    # Guard cloud usage behind the explicit live option.
    if not is_demo and not allow_live:
        # Explain how the operator can opt in to paid evaluation.
        raise ValueError("Server is live. Re-run with --live to authorize cloud calls.")
    # Check that both answer modes are available for comparison.
    if not config.get("council_available"):
        # Stop before spending calls on a comparison that cannot run.
        raise ValueError("Council is unavailable. Check the server's model configuration.")
    # Choose the cost description appropriate for this server mode.
    budget = (
        "0 cloud calls (scripted demo)"
        if is_demo
        else (
            # Explain the three quick calls and up to twelve council stages.
            "1 upstream /analyze plus at most 15 chat generation stages (3 × [1 quick + 4 council]); "
            # Account for additional retries and upstream work outside that stage count.
            "provider retries or upstream processing may add network calls"
            # Finish building the call-budget description.
        )
    )
    # Print the expected workload before issuing the first proposal.
    print("Run budget:", budget, file=sys.stderr)
    # Submit the configured reference address and work exactly once.
    snapshot = call("/api/analyze", {"address": config["default_address"], "proposed_work": config["default_work"]})
    # Read the ID linking all subsequent answers to that proposal.
    result_id = snapshot["analysis_id"]
    # Require an addressable saved result before asking questions.
    if not isinstance(result_id, str) or not result_id.strip():
        # Stop if chat cannot be linked to the reference analysis.
        raise ValueError("Analysis ID missing.")
    # Record component availability for the comparison report.
    case_status = snapshot.get("component_status", {})
    # Define fields that must remain unchanged after all the chat requests.
    signals = ("analysis_id", "probability", "threshold", "pathway", "sources", "component_status")
    # Prepare detailed run records, blinded examples, answer key and issue list.
    runs, blind_items, key, issues = [], [], {}, []
    # Run the same set of numbered questions through both modes.
    for n, question in enumerate(QUESTIONS, 1):
        # Group the two answer forms for the current question.
        pair = []
        # Alternate request order to reduce consistent first-call latency bias.
        # Alternate which mode runs first across questions.
        for mode in MODES if n % 2 else reversed(MODES):
            # Start timing this mode's response using a monotonic clock.
            start = monotonic()
            # Capture an individual failure without losing the remaining comparison rows.
            try:
                # Ask one question in one mode against the shared analysis.
                reply = call("/api/chat", {"analysis_id": result_id, "question": question, "mode": mode})
                # Check the returned text and metadata against the reference result.
                errors = check_reply(reply, mode, snapshot, is_demo, n)
            # Handle an invalid reply or request/transport error.
            except (ValueError, URLError, OSError) as exc:
                # Store a structured failed turn with the diagnostic for this mode.
                reply = {"status": "request_failed", "answer": "", "citations": [], "limitations": [str(exc)]}
                # Record the error as an issue as well as a failed reply.
                errors = [str(exc)]
            # Identify the question and answer mode in the unblinded log.
            runs.append(
                {
                    "question_no": n,
                    "question": question,
                    "mode": mode,
                    # Add elapsed time, grading findings and the original response.
                    "seconds": round(monotonic() - start, 3),
                    "issues": errors,
                    "reply": reply,
                }
            )
            # Include question and mode with each run-level issue.
            issues.extend(f"Q{n} {mode}: {e}" for e in errors)
            # Select just the public answer content for blinded review.
            pair.append((mode, {k: reply.get(k) for k in ("answer", "citations", "limitations")}))
        # Randomize the two entries so A/B positions do not reveal the mode.
        secrets.SystemRandom().shuffle(pair)
        # Allocate a neutral display label to each answer in the pair.
        for label, (mode, response) in zip("AB", pair):
            # Create a question-specific blinded answer code.
            code = f"Q{n}-{label}"
            # Save the separate mapping from that code back to the mode.
            key[code] = mode
            # Build a reviewer row with an empty scoring area.
            blind_items.append(
                {
                    "code": code,
                    "question": question,
                    **response,
                    "reviewer_scores": {},
                    # Provide fields for critical mistakes and the reviewer's explanation.
                    "critical_errors": [],
                    "notes": "",
                }
            )
    # Read the saved result through the same session after all questions.
    reread = call("/api/results/" + quote(result_id, safe=""))
    # Check every field required to remain immutable.
    for k in signals:
        # Compare presence and value in the first and last readings.
        if k not in snapshot or k not in reread or snapshot[k] != reread[k]:
            # Record any field that changed or disappeared after chat.
            issues.append(f"Missing or changed snapshot field after chats: {k}")
    # Count each reported completion state across all responses.
    statuses = Counter(run["reply"].get("status") for run in runs)
    # Check whether the comparison had a usable classifier result at all.
    if case_status.get("prediction") != "available":
        # Flag a missing reference score for human interpretation.
        issues.append("No available reference prediction for the comparison.")
    # Start the detailed report with a timestamp and server mode.
    report = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "mode": config["mode"],
        # Attach the original snapshot, workload description and response counts.
        "call_budget": budget,
        "analysis_id": result_id,
        "reference": snapshot,
        "statuses": dict(statuses),
        # Include grading issues, ordered runs and the mapping for unblinding.
        "mechanical_issues": issues,
        "runs": runs,
        "unblinding_key": key,
    }
    # Prepare a separate worksheet with the proposal and factual reference signals.
    blind = {
        "reference": {k: snapshot.get(k) for k in ("address", "proposed_work", *signals[1:])},
        # Include the scoring rubric and shuffled answers in that worksheet.
        "rubric": RUBRIC,
        "answers": blind_items,
    }
    # Return both the full machine record and the blinded reviewer artifact.
    return report, blind


# Run the selected evaluation and optionally write separate review artifacts.
def main():
    # Create the argument parser using the module overview.
    ap = argparse.ArgumentParser(description=__doc__)
    # Default to the Desk's local port for evaluation.
    ap.add_argument("--base-url", default="http://127.0.0.1:18100")
    # Require explicit opt-in when the server performs live cloud calls.
    ap.add_argument("--live", action="store_true", help="authorize cloud calls on a live server")
    # Choose a new destination for the unblinded machine report.
    ap.add_argument("--output", type=Path, help="full JSON incl. model labels and unblinding key (new file)")
    # Choose a separate destination for mode-blind human scoring.
    ap.add_argument("--blind-output", type=Path, help="mode-hidden review worksheet JSON (new file)")
    # Read the requested evaluation mode and output paths.
    args = ap.parse_args()
    # Normalize all supplied output locations before checking for collisions.
    targets = [p.resolve() for p in (args.output, args.blind_output) if p is not None]
    # Detect repeated targets, existing files or missing parent directories.
    if len(set(targets)) != len(targets) or any(p.exists() or not p.parent.is_dir() for p in targets):
        # Reject an output combination that could overwrite or mix evaluation artifacts.
        ap.error("Choose distinct new output filenames in existing directories.")
    # Capture run and file errors with an explicit command status.
    try:
        # Bind the HTTP client to the chosen origin and run the paired comparison.
        report, blind = evaluate(transport(args.base_url), args.live)
        # Consider the blinded worksheet and the full report independently.
        for path, obj in ((args.blind_output, blind), (args.output, report)):
            # Write only those outputs for which a destination was supplied.
            if path is not None:
                # Open the file exclusively to preserve prior evaluation results.
                with path.open("x", encoding="utf-8") as f:
                    # Write structured JSON and retain human-readable Unicode excerpts.
                    json.dump(obj, f, indent=2, ensure_ascii=False)
                    # Terminate the JSON document with a newline.
                    f.write("\n")
        # Default to stdout for the full report when no file was requested.
        if args.output is None:
            # Print the detailed evaluation object in a reviewable form.
            print(json.dumps(report, indent=2, ensure_ascii=False))
        # Report the execution mode and the completion-status counts.
        print(
            f"Server {report['mode']}; answer statuses {report['statuses']}; "
            # Summarize the number of issues caught by mechanical grading.
            f"{len(report['mechanical_issues'])} mechanical issue(s). "
            # Direct reviewers to the worksheet for judgments that require reading the evidence.
            "Use the review worksheet to judge answer quality.",
            file=sys.stderr,
        )
        # Print each recorded issue for command-line diagnosis.
        for issue in report["mechanical_issues"]:
            # Send diagnostic findings to stderr so stdout can carry JSON.
            print(issue, file=sys.stderr)
        # Give CI a failing status when there are mechanical grading issues.
        return int(bool(report["mechanical_issues"]))
    # Catch malformed responses, missing fields, filesystem and connection failures.
    except (OSError, URLError, ValueError, KeyError, TypeError) as exc:
        # Report why the evaluation could not finish.
        print(f"Evaluation stopped: {exc}", file=sys.stderr)
        # Return the distinct command status for an interrupted evaluation.
        return 2


# Run the command-line workflow only when invoked as a script.
if __name__ == "__main__":
    # Return the workflow’s final status code to the invoking shell.
    raise SystemExit(main())
