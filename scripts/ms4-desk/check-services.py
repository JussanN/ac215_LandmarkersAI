#!/usr/bin/env python3
"""Check the exact localhost services and UI routes before a live prediction."""
import json
import sys
from urllib.request import build_opener, ProxyHandler

opener = build_opener(ProxyHandler({}))

def get(url):
    with opener.open(url, timeout=8) as response:
        return response.read()

def main():
    checks = [
        ("Resolver", "http://127.0.0.1:18000/health", lambda raw: json.loads(raw).get("status") == "ok"),
        ("Orchestrator", "http://127.0.0.1:18080/health", lambda raw: json.loads(raw).get("service") == "orchestrator"),
        ("Research Desk LIVE", "http://127.0.0.1:18100/api/config", lambda raw: json.loads(raw).get("mode") == "live"),
        ("Browser test page", "http://127.0.0.1:18100/assets/door-check.html", lambda raw: b"door-check.js" in raw),
        ("Historical case page", "http://127.0.0.1:18100/precedent-example", lambda raw: b"precedent-example.js" in raw),
        ("Historical case data", "http://127.0.0.1:18100/api/examples/walton", lambda raw: bool(json.loads(raw).get("cards"))),
    ]
    ok = True
    for label, url, valid in checks:
        try:
            if not valid(get(url)):
                raise ValueError("unexpected response")
            print(f"OK  {label}", flush=True)
        except (OSError, ValueError) as exc:
            print(f"FAIL  {label}  {url}  {exc}", file=sys.stderr)
            ok = False
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
