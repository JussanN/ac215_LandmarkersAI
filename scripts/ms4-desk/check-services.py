#!/usr/bin/env python3
# Run this milestone helper with the Python 3 interpreter on PATH.
# Document this preflight's purpose before the first live prediction.
"""Check the exact localhost services and UI routes before a live prediction."""
# Read identity, mode and archived-case fields from the readiness responses.
import json

# Write diagnostics and expose the outcome as a shell exit status.
import sys

# Build a proxy-free loopback client for GET-only readiness probes.
from urllib.request import build_opener, ProxyHandler

# Build a direct HTTP client that bypasses configured proxies for loopback services.
opener = build_opener(ProxyHandler({}))


# Retrieve one local readiness URL without invoking a prediction.
def get(url):
    # Bound each readiness probe to eight seconds and close its response.
    with opener.open(url, timeout=8) as response:
        # Return raw bytes so each route can use its own validation rule.
        return response.read()


# Probe infrastructure, UI assets and the archived case with read-only requests.
def main():
    # Define each probe by its display name, URL and success condition.
    checks = [
        # Require a healthy resolver on its published localhost port.
        ("Resolver", "http://127.0.0.1:18000/health", lambda raw: json.loads(raw).get("status") == "ok"),
        # Confirm the orchestrator responds with the expected service identity.
        ("Orchestrator", "http://127.0.0.1:18080/health", lambda raw: json.loads(raw).get("service") == "orchestrator"),
        # Require the Desk configuration to identify itself as live.
        ("Research Desk LIVE", "http://127.0.0.1:18100/api/config", lambda raw: json.loads(raw).get("mode") == "live"),
        # Verify the two-door page references its browser test script.
        ("Browser test page", "http://127.0.0.1:18100/assets/door-check.html", lambda raw: b"door-check.js" in raw),
        # Verify the historical case page references its renderer.
        (
            "Historical case page",
            "http://127.0.0.1:18100/precedent-example",
            lambda raw: b"precedent-example.js" in raw,
        ),
        # Verify both independently sourced hearings before submitting a live proposal.
        (
            "Historical examples",
            "http://127.0.0.1:18100/api/examples",
            lambda raw: {"LPC-19-26494", "ARCHIVE-DOOR"}.issubset(
                card.get("id") for card in json.loads(raw).get("cards", []) if card.get("links")
            ),
        ),
        # Finish the routes checked before a live analysis.
    ]
    # Start with a successful overall result and accumulate failures.
    ok = True
    # Run every probe so one failure cannot hide the status of another.
    for label, url, valid in checks:
        # Handle network or content failures per route.
        try:
            # Fetch this route and evaluate its route-specific contract.
            if not valid(get(url)):
                # Report a mismatch even if the service returned HTTP success.
                raise ValueError("unexpected response")
            # Print the passing probe immediately to the launching terminal.
            print(f"OK  {label}", flush=True)
        # Catch connection, JSON and validation errors for this route.
        except (OSError, ValueError) as exc:
            # Report the service, URL and cause on the error stream.
            print(f"FAIL  {label}  {url}  {exc}", file=sys.stderr)
            # Remember that the overall stack has at least one failing probe.
            ok = False
    # Give the shell a nonzero status if any route failed.
    return 0 if ok else 1


# Run the command-line workflow only when invoked as a script.
if __name__ == "__main__":
    # Return the workflow’s final status code to the invoking shell.
    sys.exit(main())
