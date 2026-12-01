# Describe the conversion from the orchestrator contract to an immutable chat snapshot.
"""Capture one compact, immutable view of the existing /analyze contract."""

# Load helpers for evidence normalization and synchronized, bounded storage.
# Preserve insertion order for oldest-first eviction of analyses and turns.
from collections import OrderedDict

# Declare a compact record with a separate turn mapping for every instance.
from dataclasses import dataclass, field

# Encode snapshots into independent immutable strings.
import json

# Reject nonfinite scores before serializing a result.
import math

# Extract permit records and docket numbers from evidence text.
import re

# Create opaque handles and compare session owner IDs.
import secrets

# Serialize concurrent access to the in-memory store.
from threading import Lock

# Measure lifetimes with a clock that does not follow wall-clock adjustments.
from time import monotonic


# Normalize objects from optional upstream fields before reading keys.
def as_dict(value):
    # Substitute an empty mapping when a field arrives in another shape.
    return value if isinstance(value, dict) else {}


# Normalize a text field while bounding its retained size.
def text(value, limit):
    # Trim a real string to the supplied limit and discard other value types.
    return value.strip()[:limit] if isinstance(value, str) else ""


# Decide whether a value can represent a prediction fraction.
def fraction(value):
    # Require a finite number from zero to one and exclude booleans.
    if type(value) in (float, int) and 0 <= value <= 1 and math.isfinite(value):
        # Preserve the supplied score, including an actual zero.
        return value
    # Represent an absent or invalid score as missing.
    return None


# Filter upstream placeholders before exposing a passage as evidence.
def usable_excerpt(value):
    # Cap retained passage text at 6,000 characters.
    excerpt = text(value, 6000)
    # Identify missing-result messages regardless of capitalization.
    if excerpt.casefold() in {"n/a", "no rules found.", "no permits found.", "service unreachable over network."}:
        # Omit those placeholders from the evidence list.
        return ""
    # Recognize diagnostic text returned when RAG failed.
    if excerpt.startswith(("RAG error:", "RAG service offline.")):
        # Exclude service errors from material that the chat can cite.
        return ""
    # Keep an actual retrieved excerpt.
    return excerpt


# Allocate short display IDs and retain provenance across both supported RAG response formats.
def evidence_sources(evidence):
    # Document how the Desk aliases a source without losing its upstream identifier.
    """Cite local aliases while preserving the original Chroma identifier when available."""
    # Collect the normalized sources returned for the proposal.
    sources = []
    # Prefer structured result records and fall back to older response formats per category.
    # Process rule and permit matches separately using their respective R and P prefixes.
    for kind, field, prefix in (("rule", "rules", "R"), ("permit", "permits", "P")):  # noqa: F402
        # Read structured matches for the current source kind.
        matches = as_dict(evidence.get("matches")).get(kind)
        # Start a separate collection of valid records for this kind.
        records = []
        # Prefer the structured Chroma results when present.
        if isinstance(matches, list):
            # Examine at most six matches from this category.
            for item in matches[:6]:
                # Normalize an individual match before reading its metadata.
                match = as_dict(item)
                # Filter its document text using the same evidence-quality checks as legacy records.
                excerpt = usable_excerpt(match.get("document"))
                # Retain a match only if it includes a usable passage.
                if excerpt:
                    # Store the excerpt beside its bounded Chroma ID and optional metadata.
                    records.append((excerpt, text(match.get("id"), 256), as_dict(match.get("metadata"))))
        # Try the legacy response field if structured matches yielded nothing.
        if not records:
            # Read the retained aggregate rule or permit text.
            original = evidence.get(field)
            # Accept the legacy format only when it actually contains text.
            if isinstance(original, str):
                # A legacy rule can span a "---" break. Only split at an actual new permit record.
                # Split permit records only at a labeled record boundary and keep legacy rules intact.
                parts = (
                    re.split(r"\n\s*---\s*\n(?=LPC PERMIT PRECEDENT RECORD:)", original, maxsplit=5)
                    if kind == "permit"
                    else [original]
                )
                # Filter individual fragments and mark their missing upstream IDs and metadata.
                records = [(v, "", {}) for part in parts if (v := usable_excerpt(part))]
        # Create stable local source labels alongside the upstream record identifiers.
        # Number each retained record starting at one within its source type.
        for number, (excerpt, source_id, metadata) in enumerate(records, 1):
            # Locate the docket number on a labeled line of a permit excerpt.
            docket = re.search(r"(?m)^Docket Number:\s*([^\r\n]+)", excerpt)
            # Prefer a recorded section or source name, with a descriptive fallback.
            title = text(metadata.get("section") or metadata.get("source"), 180) or f"Retrieved {kind} excerpt"
            # Choose a more specific title for a permit with a docket number.
            if kind == "permit" and docket:
                # Build that display title from up to 60 characters of the docket identifier.
                title = "Permit " + docket.group(1).strip()[:60]
            # Assign the R or P alias and retain the source kind and display title.
            sources.append(
                {
                    "id": f"{prefix}{number}",
                    "kind": kind,
                    "title": title,
                    # Store the upstream identifier when known and preserve the supporting excerpt.
                    "upstream_id": source_id or None,
                    "text": excerpt,
                }
            )
    # Return the combined rule and permit list for this snapshot.
    return sources


# Convert prediction, evidence and component status into the Desk's saved response.
def make_snapshot(address, proposed_work, body):
    # Validate the predictor output independently of evidence and report generation.
    # Read the upstream predictor response defensively.
    prediction = as_dict(body.get("prediction"))
    # Read any component health information supplied by the orchestrator.
    supplied = as_dict(body.get("component_status"))
    # Check the commission-hearing probability before displaying it.
    probability = fraction(prediction.get("commission_probability"))
    # Normalize and bound the predicted review-pathway label.
    pathway = text(prediction.get("predicted_pathway"), 80)
    # Require both a valid score and a meaningful pathway for a usable prediction.
    usable = (
        probability is not None
        and pathway
        and pathway.upper() != "UNKNOWN"
        # Also require the orchestrator and predictor to report no failure.
        and supplied.get("prediction") != "unavailable"
        and not prediction.get("error")
        # Exclude a response whose model status explicitly declares failure.
        and str(prediction.get("model_status", "")).upper() != "FAILED"
    )
    # Retrieve the warning list accompanying this proposal.
    raw_warnings = body.get("warnings")
    # Bound the number and length of warning strings kept for chat.
    warnings = (
        [text(v, 180) for v in raw_warnings[:20] if isinstance(v, str)]
        # Use an empty list when the upstream warning field has another shape.
        if isinstance(raw_warnings, list)
        else []
    )
    # Retain a validated decision threshold only for a usable prediction.
    threshold = fraction(prediction.get("threshold")) if usable else None
    # Check a zero threshold because this gateway may substitute zero for missing data.
    if usable and threshold == 0:
        # The M4 gateway substitutes 0.0 when Vertex omits threshold.
        # Expose the uncertain threshold as missing.
        threshold = None
        # Record why the snapshot cannot establish the returned threshold.
        warnings.append("A zero threshold from this gateway cannot be verified against the model response.")
    # Reconcile component health with the supporting material actually present.
    # Honor an explicit upstream retrieval failure.
    if supplied.get("retrieval") == "unavailable":
        # Leave citations empty when the upstream system declares evidence unavailable.
        sources = []
    # Otherwise normalize the retrieved material that actually arrived.
    else:
        # Convert evidence from this response into the Desk's source records.
        sources = evidence_sources(as_dict(body.get("retrieved_evidence")))
    # Count how many evidence types supplied a usable passage.
    evidence_types = len({source["kind"] for source in sources})
    # Distinguish no evidence, one category, and both rule and permit evidence.
    retrieval = ("unavailable", "partial", "available")[evidence_types]
    # Preserve an upstream partial result even when it contains usable passages.
    if supplied.get("retrieval") == "partial" and sources:
        # Mark the retained sources as a partial retrieval.
        retrieval = "partial"
    # Limit generated report text to 12,000 characters.
    report = text(body.get("report"), 12000)
    # Read the explicit report generation outcome.
    report_status = supplied.get("report")
    # Infer report status only when the upstream value is unrecognized.
    if report_status not in ("generated", "skipped", "failed"):
        # Require report text and supporting sources to infer successful generation.
        report_status = "generated" if report and sources else "failed"
    # Reconcile an empty report with a claimed successful generation.
    if not report and report_status == "generated":
        # Mark the absent report as failed in that inconsistent response.
        report_status = "failed"
    # Assemble the original proposal, property metadata and independently assessed component statuses.
    # Retrieve resolved property fields.
    prop = as_dict(body.get("property"))
    # Retrieve the lookup information associated with that property.
    lookup = as_dict(body.get("lookup"))
    # Read the designation list used to contextualize comparisons.
    designations = lookup.get("designation_names")
    # Assemble an independent display contract for the browser and reviewers.
    return {
        # Preserve the actual address and work description submitted by the user.
        "address": address,
        "proposed_work": proposed_work,
        # Show the pathway only when the prediction passed the usability checks.
        "pathway": pathway if usable else None,
        # Expose the original validated probability or a missing value.
        "probability": probability if usable else None,
        # Retain the immutable classifier release ID for live deployment checks.
        **(
            {"model_version": text(prediction["model_version"], 256)}
            if usable and prediction.get("model_version")
            else {}
        ),
        # Pair the threshold with a bounded, optional operating-mode label.
        "threshold": threshold,
        "mode_label": text(prediction.get("operating_mode"), 64) or None,
        # Retain a separate resolved address when the property service supplied one.
        "resolved_address": text(prop.get("resolved_address"), 320) or None,
        # Keep the borough for location comparisons.
        "borough": text(prop.get("borough"), 100) or None,
        # Keep up to eight bounded designation names when the upstream field is a list.
        "designations": (
            [text(v, 180) for v in designations[:8] if isinstance(v, str)] if isinstance(designations, list) else []
        ),
        # Include evidence and warnings, and expose report text only on successful generation.
        "sources": sources,
        "warnings": warnings,
        "report": report if report_status == "generated" else None,
        # Record the verified prediction status for the Service Status display.
        "component_status": {
            "prediction": "available" if usable else "unavailable",
            # Keep the separately assessed retrieval and report outcomes.
            "retrieval": retrieval,
            "report": report_status,
        },
        # Complete the snapshot consumed by the UI, comparison builder and chat.
    }


# Prevent reassignment of an entry's owner, expiry, serialized payload or turn mapping.
@dataclass(frozen=True)
# Define the fields carried by one retained proposal.
class Entry:
    # Tie the result to its originating browser session.
    owner: str
    # Store the deadline measured on the store's monotonic clock.
    expiry: float
    # Hold the serialized snapshot independently of callers' mutable dictionaries.
    payload: str
    # Give this result its own ordered mapping of chat branches.
    turns: OrderedDict = field(default_factory=OrderedDict)


# Manage short-lived, owner-scoped proposal snapshots in a single server process.
class ResultStore:
    # Document the expiry policy and the copy-on-read guarantee.
    """Single-process, FIFO eviction, fixed TTL. Readers always receive a new JSON object."""

    # Set the capacity, lifetime, clock and turn limit when the store is created.
    def __init__(self, capacity=128, ttl=1800, clock=monotonic, turn_capacity=32):
        # Save the result capacity, lifetime in seconds and clock implementation.
        self.capacity, self.ttl, self.clock = capacity, ttl, clock
        # Limit the number of conversation branches retained per result.
        self.turn_capacity = turn_capacity
        # Keep analysis IDs in the order their entries were saved.
        self.records = OrderedDict()
        # Give reads and evictions a shared lock.
        self.lock = Lock()

    # Freeze a newly produced snapshot and return its caller-visible copy.
    def save(self, owner, snapshot):
        # Allocate an opaque analysis handle using 24 random bytes.
        analysis_id = secrets.token_urlsafe(24)
        # Encode the snapshot and its new handle while refusing nonfinite JSON numbers.
        payload = json.dumps({**snapshot, "analysis_id": analysis_id}, allow_nan=False)
        # Discard old entries before inserting the new session-owned record.
        # Evict and insert under a single critical section.
        with self.lock:
            # Sample the clock once for expiry calculations in this insertion.
            now = self.clock()
            # Inspect existing entries starting with the oldest.
            while self.records:
                # Look up the oldest saved analysis without removing it yet.
                oldest = next(iter(self.records.values()))
                # Stop evicting once the oldest is fresh and there is room.
                if oldest.expiry > now and len(self.records) < self.capacity:
                    # Leave the remaining entries in place.
                    break
                # Remove the oldest expired entry or clear a slot at capacity.
                self.records.popitem(last=False)
            # Register the serialized result and its absolute expiry for this owner.
            self.records[analysis_id] = Entry(owner, now + self.ttl, payload)
        # Give the caller a fresh decoded copy that cannot mutate the stored payload.
        return json.loads(payload)

    # Find a live result belonging to the supplied owner under the caller's lock.
    def _owned_entry(self, owner, analysis_id):
        # Call only while holding the store lock. Eviction drops the payload and all its turns.
        # Retrieve the entry by its opaque analysis ID.
        entry = self.records.get(analysis_id)
        # Treat a missing lookup and an incorrect owner as unavailable.
        if entry is None or not secrets.compare_digest(entry.owner, owner):
            # Withhold the entry in either case.
            return None
        # Check the deadline even if no newer result has triggered eviction.
        if entry.expiry <= self.clock():
            # Remove the expired analysis and its turn mapping together.
            del self.records[analysis_id]
            # Signal that the expired result is unavailable.
            return None
        # Return a live entry whose owner was verified.
        return entry

    # Retrieve a saved result without sharing its mutable data with the reader.
    def load(self, owner, analysis_id):
        # Hold the lock because an expiry check can remove the entry.
        with self.lock:
            # Apply the shared ownership and lifetime checks.
            entry = self._owned_entry(owner, analysis_id)
            # Decode a fresh copy or report that the result is unavailable.
            return json.loads(entry.payload) if entry is not None else None

    # Retrieve the prior exchanges for a specific follow-up branch.
    def turn_history(self, owner, analysis_id, turn_id):
        # Protect lookups from concurrent turn insertion or eviction.
        with self.lock:
            # Verify that this owner can still access the parent proposal.
            entry = self._owned_entry(owner, analysis_id)
            # Resolve the branch ID only within the authorized entry.
            return entry.turns.get(turn_id) if entry is not None else None

    # Append one bounded question-and-answer pair to an independent conversation branch.
    def record_turn(self, owner, analysis_id, history, question, answer):
        # Each leaf has its own short immutable chain, so simultaneous questions can branch.
        # Keep up to two prior pairs plus the new pair and bound its text lengths.
        history = (*history[-2:], (question[:1500], answer[:2000]))
        # Record this branch under the same lock that controls eviction.
        with self.lock:
            # Recheck ownership and expiry after any time spent producing the answer.
            entry = self._owned_entry(owner, analysis_id)
            # Detect a result evicted or expired during review.
            if entry is None:
                # Decline to issue a turn ID for an unavailable analysis.
                return None
            # Check the per-proposal turn limit before adding a new branch.
            if len(entry.turns) >= self.turn_capacity:
                # Evict the oldest conversation handle when the limit is reached.
                entry.turns.popitem(last=False)
            # Generate an opaque handle for this new branch tip.
            turn_id = secrets.token_urlsafe(24)
            # Store the bounded history under its own turn ID.
            entry.turns[turn_id] = history
            # Return the handle the browser can send with its next question.
            return turn_id
