"""Capture one compact, immutable view of the existing /analyze contract."""
from collections import OrderedDict
from dataclasses import dataclass, field
import json
import math
import re
import secrets
from threading import Lock
from time import monotonic


def as_dict(value):
    return value if isinstance(value, dict) else {}


def text(value, limit):
    return value.strip()[:limit] if isinstance(value, str) else ""


def fraction(value):
    if type(value) in (float, int) and 0 <= value <= 1 and math.isfinite(value):
        return value
    return None


def usable_excerpt(value):
    excerpt = text(value, 6000)
    if excerpt.casefold() in {"n/a", "no rules found.", "no permits found.", "service unreachable over network."}:
        return ""
    if excerpt.startswith(("RAG error:", "RAG service offline.")):
        return ""
    return excerpt


def evidence_sources(evidence):
    """Cite local aliases while preserving the original Chroma identifier when available."""
    sources = []
    for kind, field, prefix in (("rule", "rules", "R"), ("permit", "permits", "P")):
        matches = as_dict(evidence.get("matches")).get(kind)
        records = []
        if isinstance(matches, list):
            for item in matches[:6]:
                match = as_dict(item)
                excerpt = usable_excerpt(match.get("document"))
                if excerpt:
                    records.append((excerpt, text(match.get("id"), 256), as_dict(match.get("metadata"))))
        if not records:
            original = evidence.get(field)
            if isinstance(original, str):
                # A legacy rule can span a "---" break. Only split at an actual new permit record.
                parts = re.split(r"\n\s*---\s*\n(?=LPC PERMIT PRECEDENT RECORD:)", original, maxsplit=5) if kind == "permit" else [original]
                records = [(v, "", {}) for part in parts if (v := usable_excerpt(part))]
        for number, (excerpt, source_id, metadata) in enumerate(records, 1):
            docket = re.search(r"(?m)^Docket Number:\s*([^\r\n]+)", excerpt)
            title = text(metadata.get("section") or metadata.get("source"), 180) or f"Retrieved {kind} excerpt"
            if kind == "permit" and docket:
                title = "Permit " + docket.group(1).strip()[:60]
            sources.append({"id": f"{prefix}{number}", "kind": kind, "title": title,
                            "upstream_id": source_id or None, "text": excerpt})
    return sources


def make_snapshot(address, proposed_work, body):
    prediction = as_dict(body.get("prediction"))
    supplied = as_dict(body.get("component_status"))
    probability = fraction(prediction.get("commission_probability"))
    pathway = text(prediction.get("predicted_pathway"), 80)
    usable = (probability is not None and pathway and pathway.upper() != "UNKNOWN"
              and supplied.get("prediction") != "unavailable" and not prediction.get("error")
              and str(prediction.get("model_status", "")).upper() != "FAILED")
    raw_warnings = body.get("warnings")
    warnings = ([text(v, 180) for v in raw_warnings[:20] if isinstance(v, str)]
                if isinstance(raw_warnings, list) else [])
    threshold = fraction(prediction.get("threshold")) if usable else None
    if usable and threshold == 0:
        # The M4 gateway substitutes 0.0 when Vertex omits threshold.
        threshold = None
        warnings.append("A zero threshold from this gateway cannot be verified against the model response.")
    if supplied.get("retrieval") == "unavailable":
        sources = []
    else:
        sources = evidence_sources(as_dict(body.get("retrieved_evidence")))
    evidence_types = len({source["kind"] for source in sources})
    retrieval = ("unavailable", "partial", "available")[evidence_types]
    if supplied.get("retrieval") == "partial" and sources:
        retrieval = "partial"
    report = text(body.get("report"), 12000)
    report_status = supplied.get("report")
    if report_status not in ("generated", "skipped", "failed"):
        report_status = "generated" if report and sources else "failed"
    if not report and report_status == "generated":
        report_status = "failed"
    prop = as_dict(body.get("property"))
    lookup = as_dict(body.get("lookup"))
    designations = lookup.get("designation_names")
    return {
        "address": address, "proposed_work": proposed_work,
        "pathway": pathway if usable else None,
        "probability": probability if usable else None,
        "threshold": threshold, "mode_label": text(prediction.get("operating_mode"), 64) or None,
        "resolved_address": text(prop.get("resolved_address"), 320) or None,
        "borough": text(prop.get("borough"), 100) or None,
        "designations": [text(v, 180) for v in designations[:8] if isinstance(v, str)] if isinstance(designations, list) else [],
        "sources": sources, "warnings": warnings, "report": report if report_status == "generated" else None,
        "component_status": {"prediction": "available" if usable else "unavailable",
                             "retrieval": retrieval, "report": report_status},
    }


@dataclass(frozen=True)
class Entry:
    owner: str
    expiry: float
    payload: str
    turns: OrderedDict = field(default_factory=OrderedDict)


class ResultStore:
    """Single-process, FIFO eviction, fixed TTL. Readers always receive a new JSON object."""

    def __init__(self, capacity=128, ttl=1800, clock=monotonic, turn_capacity=32):
        self.capacity, self.ttl, self.clock = capacity, ttl, clock
        self.turn_capacity = turn_capacity
        self.records = OrderedDict()
        self.lock = Lock()

    def save(self, owner, snapshot):
        analysis_id = secrets.token_urlsafe(24)
        payload = json.dumps({**snapshot, "analysis_id": analysis_id}, allow_nan=False)
        with self.lock:
            now = self.clock()
            while self.records:
                oldest = next(iter(self.records.values()))
                if oldest.expiry > now and len(self.records) < self.capacity:
                    break
                self.records.popitem(last=False)
            self.records[analysis_id] = Entry(owner, now + self.ttl, payload)
        return json.loads(payload)

    def _owned_entry(self, owner, analysis_id):
        # Call only while holding the store lock. Eviction drops the payload and all its turns.
        entry = self.records.get(analysis_id)
        if entry is None or not secrets.compare_digest(entry.owner, owner):
            return None
        if entry.expiry <= self.clock():
            del self.records[analysis_id]
            return None
        return entry

    def load(self, owner, analysis_id):
        with self.lock:
            entry = self._owned_entry(owner, analysis_id)
            return json.loads(entry.payload) if entry is not None else None

    def turn_history(self, owner, analysis_id, turn_id):
        with self.lock:
            entry = self._owned_entry(owner, analysis_id)
            return entry.turns.get(turn_id) if entry is not None else None

    def record_turn(self, owner, analysis_id, history, question, answer):
        # Each leaf has its own short immutable chain, so simultaneous questions can branch.
        history = (*history[-2:], (question[:1500], answer[:2000]))
        with self.lock:
            entry = self._owned_entry(owner, analysis_id)
            if entry is None:
                return None
            if len(entry.turns) >= self.turn_capacity:
                entry.turns.popitem(last=False)
            turn_id = secrets.token_urlsafe(24)
            entry.turns[turn_id] = history
            return turn_id
