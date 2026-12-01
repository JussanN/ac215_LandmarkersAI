#!/usr/bin/env python3
# Run this milestone helper with the Python 3 interpreter on PATH.
# Describe the fixed pair test and the aspects of the live app it exercises.
"""Check the two 420 door cases. No chat calls, automatic resubmissions or external HTTP links."""
# Parse CLI options and generate usage text for this check.
import argparse

# Record run timestamps in UTC so they can be matched with provider logs.
from datetime import datetime, timezone

# Keep the same Desk owner cookie while checking the saved result and its replies.
from http.cookiejar import CookieJar

# Encode and decode the structured request, model or evidence payloads used below.
import json

# Resolve artifact and service paths with filesystem-aware operations.
from pathlib import Path

# Write diagnostics and expose the outcome as a shell exit status.
import sys

# Create a separate runtime directory for each pair of live captures.
import tempfile

# Measure each live submission and its same-session readback with a monotonic clock.
import time

# Distinguish HTTP or connection failures from valid service replies.
from urllib.error import HTTPError

# Parse service URL components and handle identifiers used in request paths.
from urllib.parse import quote, urlsplit

# Compose a local client that retains cookies, bypasses proxies and declines redirects.
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, ProxyHandler, Request, build_opener

# Fix the address so only the facade wording varies between the two proposals.
ADDRESS = "420 West 45th Street, New York, NY"
# Define the two exact proposal texts used throughout the run.
CASES = {
    # Include the front-facade detail in the longer proposal.
    "full": "Replace the historic main entrance door on the front facade.",
    # Keep the same door replacement in the shorter comparison.
    "short": "Replace the historic main entrance door.",
    # Finish the controlled pair of work descriptions.
}
# Name the model-adapter warning expected only for the longer proposal.
WARNING = "FRONT_FACADE_NOT_MODELED"
# List the required display checks recorded by the browser harness.
DOM_LABELS = {
    # Require verification of the input, pathway and historical link.
    "Exact proposal",
    "Review pathway and score",
    "Historical case link",
    # Require facade handling, component status and rule evidence checks.
    "Verified-model façade limitation",
    "Service status",
    "Retrieved rule evidence",
    # Require permit evidence, generated report and historical permit display.
    "Retrieved permit evidence",
    "Generated report",
    "Historical permits displayed",
    # Finish the expected browser check labels.
}
# Recognize comparison cards with general permit context only.
GENERAL = "General context"
# Recognize cards with an explicitly shared feature that still needs scope review.
SHARED = "Shared feature · verify scope"


# Determine whether a candidate field contains meaningful text.
def nonblank(value):
    # Require a string with content after trimming whitespace.
    return isinstance(value, str) and bool(value.strip())


# Validate classifier probabilities or thresholds before comparing them.
def fraction(value):
    # Require a numeric fraction from zero through one, excluding booleans.
    return type(value) in (int, float) and 0 <= value <= 1


# Extract structured records from a possibly missing API list.
def records(value):
    # Check the container before iterating its entries.
    if not isinstance(value, list):
        # Treat a missing or malformed list as having no usable records.
        return []
    # Retain only object-shaped entries that can provide named fields.
    return [item for item in value if isinstance(item, dict)]


# Check that a historical card links back to the official preservation source.
def official_link(card):
    # Inspect the link host rather than trusting descriptive link labels.
    return any(
        urlsplit(str(link.get("url", ""))).hostname in ("nyc.gov", "www.nyc.gov")
        # Require HTTPS on at least one structured link to the city's domain.
        and str(link.get("url", "")).startswith("https://")
        for link in records(card.get("links"))
    )


# Cross-check classifier numbers, original wording and sourced comparisons from the same result.
# Validate one saved result against its exact door proposal and the presentation contract.
def snapshot_checks(name, snapshot):
    # Read stage statuses, defaulting to an empty object for missing metadata.
    statuses = snapshot.get("component_status") or {}
    # Read the saved commission probability as a fraction.
    prob = snapshot.get("probability")
    # Read the actual threshold used for this proposal.
    threshold = snapshot.get("threshold")
    # Normalize the returned pathway label for comparison.
    pathway = str(snapshot.get("pathway", "")).upper()
    if pathway == "COMMISSION":
        pathway = "COMMISSION_RISK"
    # Start with no expected class until both numbers can be used.
    expected = None
    # Require valid fractions and a positive threshold before interpreting the score.
    if fraction(prob) and fraction(threshold) and threshold > 0:
        # Use the same inclusive threshold decision as the classifier.
        expected = "COMMISSION_RISK" if prob >= threshold else "STAFF"
    # Read model limitations declared for the particular proposal.
    warnings = snapshot.get("warnings")
    # Collect the structured sources actually saved for this analysis.
    sources = records(snapshot.get("sources"))
    # Select only rule records with text and usable source IDs.
    rules = [s for s in sources if s.get("kind") == "rule" and nonblank(s.get("text")) and nonblank(s.get("id"))]
    # Select only permit records with text and usable source IDs.
    permits = [s for s in sources if s.get("kind") == "permit" and nonblank(s.get("text")) and nonblank(s.get("id"))]
    # The proposal UI and chat use the same retrieval order.
    permit_ids = [s["id"] for s in permits]
    # Read the structured comparison block if present.
    comparison = snapshot.get("comparison") or {}
    # Gather the structured cards shown for this analysis.
    cards = records(comparison.get("cards"))
    # Name the fields explaining a precedent's scope, outcome and limits.
    fields = ("title", "proposed", "outcome", "overlap", "difference", "unknown")
    # Require every displayed card to explain all of those fields.
    all_verifiable = all(all(nonblank(card.get(k)) for k in fields) for card in cards)
    # Every proposal card must be backed by a retrieved permit in this analysis.
    all_verifiable &= all(card.get("category") in (SHARED, GENERAL) for card in cards)
    card_ids = [card.get("id") for card in cards]
    # Create a named pass/fail result for every acceptance requirement.
    return {
        # Check both the submitted address and the exact wording of this variant.
        "address and exact original proposal retained": snapshot.get("address") == ADDRESS
        and snapshot.get("proposed_work") == CASES[name],
        # Verify an available prediction agrees with its numeric decision boundary.
        "classifier available; pathway agrees with returned probability and threshold": statuses.get("prediction")
        == "available"
        and expected == pathway
        and expected is not None,
        # Require an operating mode label to interpret the threshold.
        "operating mode present": nonblank(snapshot.get("mode_label")),
        # Tie the model-vocabulary warning to the full proposal only.
        "front-facade limitation matches this case and the verified current model": isinstance(warnings, list)
        and ((WARNING in warnings) == (name == "full")),
        # Require actual excerpts from both evidence categories for a complete retrieval.
        "retrieval available with rule and permit excerpts": statuses.get("retrieval") == "available"
        and bool(rules)
        and bool(permits),
        # Require both generated status and real report text.
        "generated report present": statuses.get("report") == "generated" and nonblank(snapshot.get("report")),
        # An empty result can be displayed honestly, but these two acceptance cases require live permit hits.
        "per-proposal precedents map to retrieved permits and disclose match limitations": bool(cards)
        and nonblank(comparison.get("summary"))
        and all_verifiable
        and isinstance(comparison.get("cards"), list)
        and len(cards) == len(comparison["cards"])
        and card_ids == permit_ids
        and len(set(permit_ids)) == len(permit_ids),
        # Finish the acceptance results for this proposal.
    }


# Verify both archived examples independently of the proposal's retrieved permits.
def archive_checks(archive):
    cards = records(archive.get("cards"))
    walton = next((card for card in cards if card.get("id") == "LPC-19-26494"), {})
    church = next((card for card in cards if card.get("id") == "ARCHIVE-DOOR"), {})
    church_links = {str(link.get("url", "")).split("#")[0] for link in records(church.get("links"))}
    calendar = "https://www.nyc.gov/assets/lpc/downloads/pdf/calendar/"
    return {
        "711 Walton Avenue window hearing has its recorded outcome and official source": walton.get("category")
        == "Archived hearing"
        and "711 Walton Avenue" in str(walton.get("title", ""))
        and "window" in str(walton.get("proposed", "")).lower()
        and "Approved in part/No action" in str(walton.get("outcome", ""))
        and official_link(walton),
        "249 Church Street entryway and canopy hearing has its docket, outcome and both calendars": church.get(
            "category"
        )
        == "Archived hearing"
        and "249 Church Street" in str(church.get("title", ""))
        and "08-3436" in str(church.get("title", ""))
        and "canopy" in str(church.get("proposed", "")).lower()
        and "approved" in str(church.get("outcome", "")).lower()
        and {calendar + "01_22_08.pdf", calendar + "03_04_08.pdf"} <= church_links,
    }


# Print each requirement with a label while preserving the combined result.
def print_checks(label, checks):
    # Iterate over individual named checks for this case.
    for note, passed in checks.items():
        # Print each pass/fail outcome immediately under the supplied case label.
        print(f"[{'PASS' if passed else 'FAIL'}] {label}: {note}", flush=True)
    # Return success only if every requirement passed.
    return all(checks.values())


# Remove session identifiers and credentials before saving evidence for sharing.
def scrub(item):
    # Look for a list that may contain nested records.
    if isinstance(item, list):
        # Scrub every element while retaining the original order.
        return [scrub(value) for value in item]
    # Look for an object that may contain sensitive keys.
    if isinstance(item, dict):
        # Define the identity and authorization fields to remove at any depth.
        omit = {"analysis_id", "session_id", "turn_id", "previous_turn_id", "cookie", "authorization"}
        # Recursively copy remaining values while excluding those keys case-insensitively.
        return {key: scrub(value) for key, value in item.items() if key.lower() not in omit}
    # Return scalar evidence such as scores and text without changes.
    return item


# Verify that every required browser assertion ran once and passed.
# Check the recorded UI evidence covers exactly the prescribed checks.
def browser_checks(rows):
    # Extract valid browser-check objects from the export.
    checks = records(rows)
    # Read their labels to detect missing or duplicated checks.
    labels = [item.get("label") for item in checks]
    # Exactly one passing row for every part of the rendered UI is required.
    # Require an input list with no discarded malformed rows.
    complete = (
        isinstance(rows, list)
        and len(rows) == len(checks)
        # Require the exact number of expected UI checks.
        and len(labels) == len(DOM_LABELS)
        # Require labels to be strings before comparing sets.
        and all(isinstance(label, str) for label in labels)
        # Compare names with the full expected set so duplicates cannot mask omissions.
        and set(labels) == DOM_LABELS
    )
    # Pass only if the list is complete and every check was explicitly true.
    return complete and all(check.get("pass") is True for check in checks)


# Persist one strict JSON evidence record in UTF-8.
def write(path, payload):
    # Write indented JSON and reject non-finite numbers that would invalidate the export.
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


# Read a stored case or export as one JSON object.
def read(path):
    # Decode the caller's UTF-8 JSON file.
    data = json.loads(path.read_text(encoding="utf-8"))
    # Check that named fields are accessible at the document root.
    if not isinstance(data, dict):
        # Name the malformed capture when reporting its shape error.
        raise ValueError(f"{path.name} must contain one JSON object")
    # Return the parsed evidence to the grader.
    return data


# Keep self-tests on the selected local server by declining redirects.
class NoRedirect(HTTPRedirectHandler):
    # Override the HTTP redirect hook used by the client.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Signal that the request should not follow a redirect.
        return None


# Hold one session across the analysis POST and saved-result GET.
# Maintain a loopback Desk connection and its owner cookie across requests.
class Desk:
    # Validate the base address before creating the shared client.
    def __init__(self, base):
        # Parse the origin and any extra URL components.
        url = urlsplit(base)
        # Require plain HTTP and a loopback hostname.
        if (
            url.scheme != "http"
            or url.hostname not in ("localhost", "127.0.0.1", "::1")
            or
            # Exclude user credentials, query strings, fragments and non-root paths.
            url.username
            or url.password
            or url.query
            or url.fragment
            or url.path.strip("/")
        ):
            # Show the expected local URL form for a rejected target.
            raise ValueError("use a local Research Desk URL, such as http://127.0.0.1:18100")
        # Normalize the base before appending route paths.
        self.base = base.rstrip("/")
        # Disable proxies and redirects while preserving the Desk session cookie.
        self.client = build_opener(ProxyHandler({}), NoRedirect(), HTTPCookieProcessor(CookieJar()))

    # Make a bounded GET or POST against the same Desk origin.
    def request(self, path, payload=None, *, json_reply=True):
        # Encode the proposal body only for a submission.
        body = None if payload is None else json.dumps(payload).encode()
        # Build a request to the local route and declare JSON when needed.
        req = Request(self.base + path, data=body, headers={"Content-Type": "application/json"} if body else {})
        # Handle response errors without exposing a private saved-result ID.
        try:
            # Allow a longer wait for submitted work than for a read-only check.
            with self.client.open(req, timeout=240 if payload is not None else 12) as response:
                # Decode the response while the connection is open.
                value = response.read().decode()
        # Convert an unsuccessful HTTP status into a test failure.
        except HTTPError as exc:
            # URLs of linked results and cookies should stay out of shareable evidence.
            # Keep the status and route label while omitting identifiers from the diagnostic.
            raise ValueError(f"HTTP {exc.code} on {path.split('/api/results/')[0] or 'linked result'}") from None
        # Allow checked HTML and JavaScript assets to pass through as text.
        if not json_reply:
            # Return the raw decoded asset to the caller.
            return value
        # Parse API replies as JSON.
        result = json.loads(value)
        # Require the expected top-level object before using any fields.
        if not isinstance(result, dict):
            # Flag an incompatible Desk response.
            raise ValueError("unexpected response shape")
        # Return the validated object for the case assertions.
        return result


# Print the model decision alongside the strength and type of the precedent set.
def describe(label, snapshot):
    # Read the saved cards for this particular proposal.
    cards = records((snapshot.get("comparison") or {}).get("cards"))
    # Count the records showing a shared feature.
    shared = sum(card.get("category") == SHARED for card in cards)
    # Count the records qualifying as general context only.
    general = sum(card.get("category") == GENERAL for card in cards)
    # Read the raw score and decision threshold together.
    prob, threshold = snapshot.get("probability"), snapshot.get("threshold")
    # Format the score as a percentage only when it is valid.
    score = f"{prob:.3%}" if fraction(prob) else "unavailable"
    # Format the decision boundary using the same precision.
    boundary = f"{threshold:.3%}" if fraction(threshold) else "unavailable"
    # Report the case's pathway, score and threshold.
    print(
        f"{label}: {snapshot.get('pathway')} | probability {score} | threshold {boundary} | "
        f"{shared} shared-feature lead(s), {general} general-context card(s).",
        flush=True,
    )


# Reuse previously recorded results to validate the contract without additional inference.
# Grade an existing evidence directory without submitting cloud requests.
def grade(directory):
    # Initialize the overall grade before checking each file.
    passed = True
    # Run the same grading logic against each wording variant.
    for name in CASES:
        # Isolate a broken capture from the other proposal and archive checks.
        try:
            # Load the saved full or short proposal result.
            snap = read(directory / (name + ".json"))
            # Print the score and precedent context for the reviewer.
            describe(name, snap)
            # Combine this case's structured checks into the overall grade.
            passed &= print_checks(name, snapshot_checks(name, snap))
        # Handle unreadable or malformed case evidence.
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            # Identify the particular proposal that failed grading.
            print(f"[FAIL] {name}: {exc}", flush=True)
            # Mark the run failed and continue collecting diagnostics.
            passed = False
    # Grade the separate historical example even if a door case failed.
    try:
        # Older directories can still be inspected, but their Walton-only record cannot verify both examples.
        path = directory / "historical_examples.json"
        if not path.exists() and (directory / "walton.json").is_file():
            print("Legacy Walton-only capture. The two-example historical page requires a new capture.")
            path = directory / "walton.json"
        passed &= print_checks("archive", archive_checks(read(path)))
    # Handle missing or malformed archive evidence separately.
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        # Identify the archive-side problem in the output.
        print(f"[FAIL] archive: {exc}", flush=True)
        # Include that failure in the aggregate result.
        passed = False
    # Return the final pass/fail status for all saved files.
    return bool(passed)


# Check inexpensive routes before submitting exactly one request for each wording.
# Exercise both live analyses once and save each response and its readback check.
def live(args):
    # Create a local Desk client that preserves session ownership.
    desk = Desk(args.base_url)
    # Honor an explicit evidence directory if supplied.
    if args.output_dir:
        # Select the destination given by the caller.
        directory = args.output_dir
        # Create missing directories before checking the destination contents.
        directory.mkdir(parents=True, exist_ok=True)
        # Check whether this evidence directory is already in use.
        if any(directory.iterdir()):
            # Protect prior evidence and point to the offline regrading option.
            raise ValueError("output directory must be new or empty; use --saved-dir to recheck an existing pair")
    # Allocate a fresh per-run location when no destination was supplied.
    else:
        # Keep transient pair evidence under the repository's runtime directory.
        parent = Path("var/milestone4")
        # Create the runtime parent if this is its first use.
        parent.mkdir(parents=True, exist_ok=True)
        # Generate a unique directory for these two proposals.
        directory = Path(tempfile.mkdtemp(prefix="420-pair-", dir=parent))
    # Print the actual evidence location before starting any service calls.
    print(f"Evidence: {directory.resolve()}", flush=True)
    # Read the Desk's live/demo configuration.
    config = desk.request("/api/config")
    # Ensure the test will exercise live proposal inputs.
    if config.get("mode") != "live":
        # Stop before submitting proposals to a demo instance.
        raise ValueError("Research Desk must say Live. No proposal was submitted.")
    # Prove session continuity with a second inexpensive GET before paying for either proposal.
    if config.get("session_ready") is not True and desk.request("/api/config").get("session_ready") is not True:
        raise ValueError("Research Desk could not confirm session ownership. No proposal was submitted.")
    # Fetch the main proposal page for marker checks.
    homepage = desk.request("/", json_reply=False)
    # Fetch the archived case page for a separate rendering check.
    archivepage = desk.request("/precedent-example", json_reply=False)
    # Read both historical hearing records independently of a proposal.
    archive = desk.request("/api/examples")
    # Check the scripts needed by the precedent views.
    for rel in ("/assets/precedents.js", "/assets/precedent-example.js"):
        # Fetch each script and require actual content.
        if not desk.request(rel, json_reply=False).strip():
            # Identify an empty asset during preflight.
            raise ValueError(f"empty asset {rel}")
    # Define preflight checks for the main proposal layout.
    preflight = {
        "comparison and service-status sections exist in served HTML":
        # Require precedent, report and status sections plus the archive link.
        all(
            marker in homepage
            for marker in ('id="precedents"', 'id="report"', 'id="component-status"', 'href="/precedent-example"')
        ),
        # Require the archive page's rendering target.
        "historical page served": 'id="archive-content"' in archivepage,
        # Add content checks for the official historical hearing.
        **archive_checks(archive),
    }
    # Print all preflight checks and combine their results.
    if not print_checks("free preflight", preflight):
        # Stop before paid model calls if required views or records are missing.
        raise ValueError("missing historical page, data or UI assets. No proposal was submitted.")
    # Save the separate archive so the run can be regraded offline.
    write(directory / "historical_examples.json", scrub(archive))
    # Start run metadata with UTC time, local target and an empty timing table.
    timing = {"utc_start": datetime.now(timezone.utc).isoformat(), "base_url": desk.base, "cases": {}}
    # Track session readbacks separately from prediction and retrieval fields.
    readbacks_ok = True
    # Submit each exact door proposal in the predefined order.
    for name, work in CASES.items():
        # Tell the operator which wording is being tested.
        print(f"Submitting {name} once: {work}", flush=True)
        # Start a monotonic timer for the submission and readback.
        start = time.monotonic()
        # Handle failure independently for each wording.
        try:
            # Run the live analysis for the fixed address with this case's text.
            result = desk.request("/api/analyze", {"address": ADDRESS, "proposed_work": work})
            # Save the response with session information removed.
            write(directory / (name + ".json"), scrub(result))
            # Get the server-generated handle for rereading this result.
            analysis_id = result.get("analysis_id")
            # Require a usable result handle before attempting the chat-context lookup.
            if not nonblank(analysis_id):
                # Record loss of session linkage as an explicit failure.
                raise ValueError("no analysis ID for session readback")
            # Look up the saved proposal through the original client session.
            saved = desk.request("/api/results/" + quote(analysis_id, safe=""))
            # Compare the full reread object with the submission response.
            matched = saved == result
            # Report and accumulate the result ownership/readback check.
            readbacks_ok &= print_checks(name, {"same-session readback matches submitted result": matched})
            # Store elapsed time and readback success for this case.
            timing["cases"][name] = {"readback_ok": matched, "seconds": round(time.monotonic() - start, 2)}
        # Capture network and validation failures without discarding the other case.
        except (OSError, ValueError) as exc:
            # Label a failed submission or readback with the wording variant.
            print(f"[FAIL] {name}: {exc}", flush=True)
            # Record its failure and elapsed time for diagnosis.
            timing["cases"][name] = {"error": str(exc), "seconds": round(time.monotonic() - start, 2)}
            # Mark the paired readback requirement as failed.
            readbacks_ok = False
    # Save the completed run's timing and service-target information.
    write(directory / "run.json", timing)
    # Require both saved-evidence grading and successful same-session readbacks.
    return grade(directory) and readbacks_ok


# Build both passing and deliberately broken examples so the grader itself can be tested.
# Exercise edge cases in the grader using only in-memory fixtures.
def self_test():
    # Create a rule excerpt with a stable ID for the fixture.
    src = [
        {"id": "R1", "kind": "rule", "text": "Illustrative excerpt"},
        # Add a permit from an unrelated scope to exercise the general-context case.
        {"id": "P1", "kind": "permit", "text": "Different work"},
    ]
    # Supply all explanatory fields required on displayed comparison cards.
    card = dict.fromkeys(("title", "proposed", "outcome", "overlap", "difference", "unknown"), "Fixture")
    # Classify the retrieved fixture as general context using the permit ID.
    card.update(id="P1", category=GENERAL)
    # Construct a full proposal whose zero probability is valid.
    full = {
        "address": ADDRESS,
        "proposed_work": CASES["full"],
        "pathway": "STAFF",
        "probability": 0.0,
        # Include a positive threshold and the expected full-case limitation.
        "threshold": 0.03,
        "mode_label": "BALANCED",
        "warnings": [WARNING],
        "sources": src,
        # Retrieved permit sources alone produce proposal comparison cards.
        "report": "Fixture report",
        "comparison": {"summary": "General context only.", "cards": [card]},
        # Set stage statuses to match a successful complete run.
        "component_status": {"prediction": "available", "retrieval": "available", "report": "generated"},
    }
    # Check that the fully populated full-proposal fixture passes.
    assert all(snapshot_checks("full", full).values())
    # Change the exact text and warning to validate the short variant.
    assert all(snapshot_checks("short", {**full, "warnings": [], "proposed_work": CASES["short"]}).values())
    # Check the inclusive boundary by setting probability equal to threshold.
    assert all(
        snapshot_checks("full", {**full, "probability": full["threshold"], "pathway": "COMMISSION_RISK"}).values()
    )
    # Exercise missing limitations and scores, boolean scores and absent reports.
    for unsuitable in (
        {"warnings": []},
        {"probability": None},
        {"probability": True},
        {"report": None},
        # Exercise missing evidence and an archive ID substituted for a retrieved permit.
        {"sources": []},
        {"comparison": {"summary": "Ok", "cards": [{**card, "id": "LPC-19-26494"}]}},
    ):
        # Confirm every deliberately degraded fixture fails at least one check.
        assert not all(snapshot_checks("full", {**full, **unsuitable}).values())
    # Create one passing browser assertion for every required display label.
    rows = [{"label": label, "pass": True} for label in sorted(DOM_LABELS)]
    # Confirm that the complete display-check list passes.
    assert browser_checks(rows)
    # Reject a vague loaded-page signal as insufficient browser coverage.
    assert not browser_checks([{"label": "Loaded", "pass": True}])
    # Reject a checklist missing its final row.
    assert not browser_checks(rows[:-1])
    # Reject a duplicate entry even if the total row count is right.
    assert not browser_checks(rows[:-1] + [rows[0]])
    # Reject a full list when one required visual check failed.
    assert not browser_checks(rows[:-1] + [{**rows[-1], "pass": False}])
    # Even when a real retrieved card exists, mixing an archive card into a proposal must fail.
    mixed = [card, {**card, "id": "ARCHIVE-DOOR", "category": "Archived hearing"}]
    assert not all(snapshot_checks("full", {**full, "comparison": {"summary": "Facts", "cards": mixed}}).values())
    # Neither a missing archive nor a Walton-only archive proves the two-example page is complete.
    assert not any(archive_checks({}).values())
    library = Path(__file__).resolve().parents[2] / "services/research_desk/data"
    church = read(library / "door-case.json")
    historical = read(library / "walton-avenue.json")
    walton = {
        "id": historical["docket"],
        "category": "Archived hearing",
        "title": historical["address"],
        "proposed": historical["proposed"],
        "outcome": historical["official_action"],
        "links": historical["links"],
    }
    assert all(archive_checks({"cards": [walton, church]}).values())
    assert not all(archive_checks({"cards": [walton]}).values())
    assert not all(archive_checks({"cards": [walton, {**church, "links": church["links"][:1]}]}).values())
    # Demonstrate recursive stripping of session identifiers while preserving numeric evidence.
    assert scrub({"analysis_id": "x", "inner": {"turn_id": "y", "keep": 0}}) == {"inner": {"keep": 0}}
    # Print the successful offline self-test outcome.
    print("PASS offline checker self-test; no project services or cloud accounts contacted.")
    # Signal that all fixture assertions held.
    return True


# Choose the appropriate source of evidence and report both data and display issues.
# Select offline grading or live testing and translate outcomes into useful exit codes.
def main():
    # Create the CLI using the module's own purpose statement.
    parser = argparse.ArgumentParser(description=__doc__)
    # Default to the locally published Research Desk.
    parser.add_argument("--base-url", default="http://127.0.0.1:18100")
    # Allow one source of evidence or execution mode per invocation.
    mode = parser.add_mutually_exclusive_group()
    # Select a previously downloaded browser export for offline grading.
    mode.add_argument("--browser-json", type=Path, help="offline review of a paired live browser export")
    # Select a saved set of individual case files instead.
    mode.add_argument("--saved-dir", type=Path, help="grade full.json, short.json and historical_examples.json offline")
    # Allow a new evidence directory for a live run.
    mode.add_argument("--output-dir", type=Path, help="new/empty destination for live checks")
    # Select a purely local fixture-based self-test.
    mode.add_argument("--self-test", action="store_true", help="exercise checker using offline fixtures")
    # Read the options establishing which checks should run.
    args = parser.parse_args()
    # Translate expected validation and I/O errors into a concise diagnostic.
    try:
        # Take the offline fixture path when explicitly requested.
        if args.self_test:
            # Capture the fixture grader's outcome.
            ok = self_test()
        # Take the exported-browser-evidence path when supplied.
        elif args.browser_json:
            # Read the saved browser result and UI checks.
            export = read(args.browser_json)
            # Check that the export was captured from live mode.
            if export.get("mode") != "live":
                # Reject a demonstration export as evidence of a live test.
                raise ValueError("export must come from the live browser pair")
            # Start a fresh aggregate grade for the browser run.
            ok = True
            # Inspect both exact proposal variants.
            for name in CASES:
                # Read the saved result for the current variant.
                snapshot = export.get(name) or {}
                # Print its score, threshold and precedent breakdown.
                describe(name, snapshot)
                # Apply the same snapshot checks used for direct live captures.
                ok &= print_checks(name, snapshot_checks(name, snapshot))
            # Explain why older exports prove only part of the current contract.
            if "historical_examples" not in export and export.get("walton"):
                print(
                    "Legacy browser export. Use the updated door checker to verify both historical examples separately."
                )
            archive = export.get("historical_examples", export.get("walton")) or {}
            complete_archive = print_checks("archive", archive_checks(archive))
            ok &= complete_archive
            # Read the browser's own record of UI checks.
            ui = export.get("ui") or {}
            # Inspect display coverage separately for each variant.
            for name in CASES:
                # Extract the individual display checks for detailed reporting.
                checks = records(ui.get(name))
                # Compute completeness and pass status for the browser assertions.
                ui_ok = browser_checks(ui.get(name))
                # Find any required UI labels missing from this variant's export.
                missing = DOM_LABELS - {c["label"] for c in checks if isinstance(c.get("label"), str)}
                # Report missing labels only when at least one requirement is absent.
                if missing:
                    # Print their names in stable order for troubleshooting.
                    print("  Missing browser checks: " + ", ".join(sorted(missing)))
                # Record the overall browser display result for this proposal.
                ok &= print_checks(name, {"all recorded browser display checks passed": ui_ok})
                # Review the individual check results for further diagnostics.
                for check in checks:
                    # Find each row whose pass flag is absent or false.
                    if check.get("pass") is not True:
                        # Print the failed requirement and the detail captured by the browser.
                        print("  " + str(check.get("label", "")) + ": " + str(check.get("detail", "")))
            # Require confirmation that the archive rendered and the browser run completed without an error.
            ok &= print_checks(
                "browser historic view",
                {
                    "both historical examples displayed in browser": complete_archive
                    and ui.get("historical_page") is True
                    and not ui.get("error")
                },
            )
        # Take the existing-directory path for an offline API capture.
        elif args.saved_dir:
            # Grade the saved proposal and archive files without rerunning the model.
            ok = grade(args.saved_dir)
        # Use live calls only when no offline option was selected.
        else:
            # Execute the paired live capture and retain its final grade.
            ok = live(args)
    # Catch invalid evidence and service/filesystem errors surfaced to the CLI.
    except (OSError, ValueError, TypeError) as exc:
        # Print why validation could not continue.
        print(f"STOP: {exc}", file=sys.stderr)
        # Return the distinct command error status.
        return 2
    # Use zero for a passing run and one for failed checks.
    return 0 if ok else 1


# Run the command-line workflow only when invoked as a script.
if __name__ == "__main__":
    # Return the workflow’s final status code to the invoking shell.
    sys.exit(main())
