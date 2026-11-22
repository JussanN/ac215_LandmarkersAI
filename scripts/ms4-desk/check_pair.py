#!/usr/bin/env python3
"""Check the two 420 door cases. No chat calls, automatic resubmissions or external HTTP links."""
import argparse
from datetime import datetime, timezone
from http.cookiejar import CookieJar
import json
from pathlib import Path
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, ProxyHandler, Request, build_opener

ADDRESS = "420 West 45th Street, New York, NY"
CASES = {
    "full": "Replace the historic main entrance door on the front facade.",
    "short": "Replace the historic main entrance door.",
}
WARNING = "FRONT_FACADE_NOT_MODELED"
DOM_LABELS = {
    "Exact proposal", "Review pathway and score", "Historical case link",
    "Verified-model façade limitation", "Service status", "Retrieved rule evidence",
    "Retrieved permit evidence", "Generated report", "Historical permits displayed",
    "Curated door case",
}
GENERAL = "General context"
SHARED = "Shared feature · verify scope"


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def fraction(value):
    return type(value) in (int, float) and 0 <= value <= 1


def records(value):
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def official_link(card):
    return any(urlsplit(str(link.get("url", ""))).hostname in ("nyc.gov", "www.nyc.gov")
               and str(link.get("url", "")).startswith("https://") for link in records(card.get("links")))


def snapshot_checks(name, snapshot):
    statuses = snapshot.get("component_status") or {}
    prob = snapshot.get("probability")
    threshold = snapshot.get("threshold")
    pathway = str(snapshot.get("pathway", "")).upper()
    expected = None
    if fraction(prob) and fraction(threshold) and threshold > 0:
        expected = "COMMISSION_RISK" if prob >= threshold else "STAFF"
    warnings = snapshot.get("warnings")
    sources = records(snapshot.get("sources"))
    rules = [s for s in sources if s.get("kind") == "rule" and nonblank(s.get("text")) and nonblank(s.get("id"))]
    permits = [s for s in sources if s.get("kind") == "permit" and nonblank(s.get("text")) and nonblank(s.get("id"))]
    permit_ids = {s["id"] for s in permits}
    comparison = snapshot.get("comparison") or {}
    cards = records(comparison.get("cards"))
    # A similar-case search may legitimately return only general context.
    # The separate Walton window hearing must never be counted as a door precedent.
    fields = ("title", "proposed", "outcome", "overlap", "difference", "unknown")
    all_verifiable = all(all(nonblank(card.get(k)) for k in fields) for card in cards)
    indexed = [card for card in cards if card.get("category") in (SHARED, GENERAL)]
    curated = [card for card in cards if card.get("category") == "Curated door comparison"]
    all_verifiable &= len(indexed) + len(curated) == len(cards)
    all_verifiable &= all(official_link(card) and card.get("id") not in permit_ids for card in curated)
    card_ids = [card.get("id") for card in indexed]
    return {
        "address and exact original proposal retained": snapshot.get("address") == ADDRESS and snapshot.get("proposed_work") == CASES[name],
        "classifier available; pathway agrees with returned probability and threshold": statuses.get("prediction") == "available" and expected == pathway and expected is not None,
        "operating mode present": nonblank(snapshot.get("mode_label")),
        "front-facade limitation matches this case and the verified current model": isinstance(warnings, list) and ((WARNING in warnings) == (name == "full")),
        "retrieval available with rule and permit excerpts": statuses.get("retrieval") == "available" and bool(rules) and bool(permits),
        "generated report present": statuses.get("report") == "generated" and nonblank(snapshot.get("report")),
        "distinct curated door case includes the separately sourced 249 Church Street record":
            any(card.get("id") == "ARCHIVE-DOOR" and "249 Church Street" in str(card.get("title", ""))
                and "08-3436" in str(card.get("title", "")) and official_link(card) for card in curated),
        "per-proposal precedents map to retrieved permits and disclose match limitations":
            bool(cards) and nonblank(comparison.get("summary")) and all_verifiable and set(card_ids) == permit_ids and len(card_ids) == len(permit_ids),
    }


def walton_checks(archive):
    cards = records(archive.get("cards"))
    found = next((c for c in cards if c.get("id") == "LPC-19-26494"), {})
    official = official_link(found)
    return {
        "711 Walton archived hearing includes official source, scope and recorded outcome":
            found.get("category") == "Archived hearing" and "711 Walton Avenue" in str(found.get("title", ""))
            and "window" in str(found.get("proposed", "")).lower() and nonblank(found.get("outcome")) and official
    }


def print_checks(label, checks):
    for note, passed in checks.items():
        print(f"[{'PASS' if passed else 'FAIL'}] {label}: {note}", flush=True)
    return all(checks.values())


def scrub(item):
    if isinstance(item, list):
        return [scrub(value) for value in item]
    if isinstance(item, dict):
        omit = {"analysis_id", "session_id", "turn_id", "previous_turn_id", "cookie", "authorization"}
        return {key: scrub(value) for key, value in item.items() if key.lower() not in omit}
    return item


def browser_checks(rows):
    checks = records(rows)
    labels = [item.get("label") for item in checks]
    # Exactly one passing row for every part of the rendered UI is required.
    complete = (isinstance(rows, list) and len(rows) == len(checks)
                and len(labels) == len(DOM_LABELS)
                and all(isinstance(label, str) for label in labels)
                and set(labels) == DOM_LABELS)
    return complete and all(check.get("pass") is True for check in checks)


def write(path, payload):
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def read(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} must contain one JSON object")
    return data


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Desk:
    def __init__(self, base):
        url = urlsplit(base)
        if (url.scheme != "http" or url.hostname not in ("localhost", "127.0.0.1", "::1") or
                url.username or url.password or url.query or url.fragment or url.path.strip("/")):
            raise ValueError("use a local Research Desk URL, such as http://127.0.0.1:18100")
        self.base = base.rstrip("/")
        self.client = build_opener(ProxyHandler({}), NoRedirect(), HTTPCookieProcessor(CookieJar()))

    def request(self, path, payload=None, *, json_reply=True):
        body = None if payload is None else json.dumps(payload).encode()
        req = Request(self.base + path, data=body, headers={"Content-Type": "application/json"} if body else {})
        try:
            with self.client.open(req, timeout=240 if payload is not None else 12) as response:
                value = response.read().decode()
        except HTTPError as exc:
            # URLs of linked results and cookies should stay out of shareable evidence.
            raise ValueError(f"HTTP {exc.code} on {path.split('/api/results/')[0] or 'linked result'}") from None
        if not json_reply:
            return value
        result = json.loads(value)
        if not isinstance(result, dict):
            raise ValueError("unexpected response shape")
        return result


def describe(label, snapshot):
    cards = records((snapshot.get("comparison") or {}).get("cards"))
    shared = sum(card.get("category") == SHARED for card in cards)
    general = sum(card.get("category") == GENERAL for card in cards)
    curated = sum(card.get("category") == "Curated door comparison" for card in cards)
    prob, threshold = snapshot.get("probability"), snapshot.get("threshold")
    score = f"{prob:.3%}" if fraction(prob) else "unavailable"
    boundary = f"{threshold:.3%}" if fraction(threshold) else "unavailable"
    print(f"{label}: {snapshot.get('pathway')} | probability {score} | threshold {boundary} | "
          f"{shared} shared-feature lead(s), {general} general-context card(s), {curated} curated door example(s).", flush=True)


def grade(directory):
    passed = True
    for name in CASES:
        try:
            snap = read(directory / (name + ".json"))
            describe(name, snap)
            passed &= print_checks(name, snapshot_checks(name, snap))
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            print(f"[FAIL] {name}: {exc}", flush=True)
            passed = False
    try:
        passed &= print_checks("archive", walton_checks(read(directory / "walton.json")))
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        print(f"[FAIL] archive: {exc}", flush=True)
        passed = False
    return bool(passed)


def live(args):
    desk = Desk(args.base_url)
    if args.output_dir:
        directory = args.output_dir
        directory.mkdir(parents=True, exist_ok=True)
        if any(directory.iterdir()):
            raise ValueError("output directory must be new or empty; use --saved-dir to recheck an existing pair")
    else:
        parent = Path("var/milestone4")
        parent.mkdir(parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix="420-pair-", dir=parent))
    print(f"Evidence: {directory.resolve()}", flush=True)
    config = desk.request("/api/config")
    if config.get("mode") != "live":
        raise ValueError("Research Desk must say Live. No proposal was submitted.")
    homepage = desk.request("/", json_reply=False)
    archivepage = desk.request("/precedent-example", json_reply=False)
    archive = desk.request("/api/examples/walton")
    for rel in ("/assets/precedents.js", "/assets/precedent-example.js"):
        if not desk.request(rel, json_reply=False).strip():
            raise ValueError(f"empty asset {rel}")
    preflight = {"comparison and service-status sections exist in served HTML":
                 all(marker in homepage for marker in ('id="precedents"', 'id="report"', 'id="component-status"', 'href="/precedent-example"')),
                 "historical page served": 'id="archive-content"' in archivepage,
                 **walton_checks(archive)}
    if not print_checks("free preflight", preflight):
        raise ValueError("missing historical page, data or UI assets. No proposal was submitted.")
    write(directory / "walton.json", scrub(archive))
    timing = {"utc_start": datetime.now(timezone.utc).isoformat(), "base_url": desk.base, "cases": {}}
    readbacks_ok = True
    for name, work in CASES.items():
        print(f"Submitting {name} once: {work}", flush=True)
        start = time.monotonic()
        try:
            result = desk.request("/api/analyze", {"address": ADDRESS, "proposed_work": work})
            write(directory / (name + ".json"), scrub(result))
            analysis_id = result.get("analysis_id")
            if not nonblank(analysis_id):
                raise ValueError("no analysis ID for session readback")
            saved = desk.request("/api/results/" + quote(analysis_id, safe=""))
            matched = saved == result
            readbacks_ok &= print_checks(name, {"same-session readback matches submitted result": matched})
            timing["cases"][name] = {"readback_ok": matched, "seconds": round(time.monotonic() - start, 2)}
        except (OSError, ValueError) as exc:
            print(f"[FAIL] {name}: {exc}", flush=True)
            timing["cases"][name] = {"error": str(exc), "seconds": round(time.monotonic() - start, 2)}
            readbacks_ok = False
    write(directory / "run.json", timing)
    return grade(directory) and readbacks_ok


def self_test():
    src = [{"id": "R1", "kind": "rule", "text": "Illustrative excerpt"},
           {"id": "P1", "kind": "permit", "text": "Different work"}]
    card = dict.fromkeys(("title", "proposed", "outcome", "overlap", "difference", "unknown"), "Fixture")
    card.update(id="P1", category=GENERAL)
    door_card = {**card, "id": "ARCHIVE-DOOR", "title": "249 Church Street · 08-3436",
                 "category": "Curated door comparison", "links": [{"url": "https://www.nyc.gov/fixture"}]}
    full = {"address": ADDRESS, "proposed_work": CASES["full"], "pathway": "STAFF", "probability": 0.,
            "threshold": 0.03, "mode_label": "BALANCED", "warnings": [WARNING], "sources": src,
            "report": "Fixture report", "comparison": {"summary": "General context only.", "cards": [card, door_card]},
            "component_status": {"prediction": "available", "retrieval": "available", "report": "generated"}}
    assert all(snapshot_checks("full", full).values())
    assert all(snapshot_checks("short", {**full, "warnings": [], "proposed_work": CASES["short"]}).values())
    assert all(snapshot_checks("full", {**full, "probability": full["threshold"], "pathway": "COMMISSION_RISK"}).values())
    for unsuitable in ({"warnings": []}, {"probability": None}, {"probability": True}, {"report": None},
                       {"sources": []}, {"comparison": {"summary": "Ok", "cards": [{**card, "id": "LPC-19-26494"}]}}):
        assert not all(snapshot_checks("full", {**full, **unsuitable}).values())
    rows = [{"label": label, "pass": True} for label in sorted(DOM_LABELS)]
    assert browser_checks(rows)
    assert not browser_checks([{"label": "Loaded", "pass": True}])
    assert not browser_checks(rows[:-1])
    assert not browser_checks(rows[:-1] + [rows[0]])
    assert not browser_checks(rows[:-1] + [{**rows[-1], "pass": False}])
    assert not all(walton_checks({}).values())
    assert scrub({"analysis_id": "x", "inner": {"turn_id": "y", "keep": 0}}) == {"inner": {"keep": 0}}
    print("PASS offline checker self-test; no project services or cloud accounts contacted.")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:18100")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--browser-json", type=Path, help="offline review of a paired live browser export")
    mode.add_argument("--saved-dir", type=Path, help="grade full.json, short.json and walton.json offline")
    mode.add_argument("--output-dir", type=Path, help="new/empty destination for live checks")
    mode.add_argument("--self-test", action="store_true", help="exercise checker using offline fixtures")
    args = parser.parse_args()
    try:
        if args.self_test:
            ok = self_test()
        elif args.browser_json:
            export = read(args.browser_json)
            if export.get("mode") != "live":
                raise ValueError("export must come from the live browser pair")
            ok = True
            for name in CASES:
                snapshot = export.get(name) or {}
                describe(name, snapshot)
                ok &= print_checks(name, snapshot_checks(name, snapshot))
            ok &= print_checks("archive", walton_checks(export.get("walton") or {}))
            ui = export.get("ui") or {}
            for name in CASES:
                checks = records(ui.get(name))
                ui_ok = browser_checks(ui.get(name))
                missing = DOM_LABELS - {c["label"] for c in checks if isinstance(c.get("label"), str)}
                if missing:
                    print("  Missing browser checks: " + ", ".join(sorted(missing)))
                ok &= print_checks(name, {"all recorded browser display checks passed": ui_ok})
                for check in checks:
                    if check.get("pass") is not True:
                        print("  " + str(check.get("label", "")) + ": " + str(check.get("detail", "")))
            ok &= print_checks("browser historic view", {"historical case displayed in browser": ui.get("historical_page") is True and not ui.get("error")})
        elif args.saved_dir:
            ok = grade(args.saved_dir)
        else:
            ok = live(args)
    except (OSError, ValueError, TypeError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        return 2
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
