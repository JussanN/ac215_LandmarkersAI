# Describe the local comparison of retrieved permit records and curated historical examples.
"""Render verifiable case evidence alongside a saved analysis. No model calls."""
# Use packaged case fixtures and conservative text matching for provider-free comparisons.
# Cache the packaged historical example between requests.
from functools import lru_cache
# Decode the curated case records kept alongside the service.
import json
# Locate case files relative to this module.
from pathlib import Path
# Recognize project features and read labeled fields in retrieved permit text.
import re


# Keep the suggested comparison question consistent with its deterministic reply.
QUESTION = "Which precedents support this proposal?"
# Only literal component mentions are compared. Generic "openings" and "wood
# features" are deliberately absent: neither identifies a door or a window.
# Define which architectural components the comparison can identify by name.
# Map the supported architectural feature names to affirmative mentions in a proposal.
FEATURES = {
    # Match window work while screening out incidental references such as window wells.
    "windows": r"\bwindows?\b(?![- ](?:mounted|air|guards?|wells?))",
    # Recognize singular and plural door mentions.
    "doors": r"\bdoors?\b",
    # Treat roofing and roof descriptions as the same feature.
    "roofs": r"\b(?:roofs?|roofing)\b",
    # Recognize storefront references.
    "storefronts": r"\bstorefronts?\b",
    # Recognize a sign or signage description.
    "signs": r"\b(?:signs?|signage)\b",
    # Identify work explicitly mentioning a cornice.
    "cornices": r"\bcornices?\b",
    # Group stairs, staircases and stoops together for comparison.
    "stairs": r"\b(?:stairs?|staircases?|stoops?)\b",
    # Include repointing under mortar work.
    "mortar": r"\b(?:mortar|repointing)\b",
    # Recognize a railing mentioned by name.
    "railings": r"\brailings?\b",
# Complete the limited vocabulary used to compare work scopes.
}
# Define cues that exclude a clause from affirmative feature matching.
EXCLUDED = re.compile(
    # Recognize negation, retention and wording that explicitly omits work.
    r"\b(?:no|not|never|retain(?:ed|ing)?|retain in place|keep|without|"
    # Recognize additional unchanged or excluded conditions after normalizing apostrophes.
    r"remain(?:s|ing)?|exclud(?:e|ed|ing)|unchanged|except|don't|won't|avoid)\b"
# Compile the exclusion pattern once for use across clauses.
)
# Treat common missing-data strings as empty permit fields.
EMPTY = {"", "null", "none", "unknown", "n/a", "na", "nan", "not available"}
# Provide the public search entry point used for docket lookups.
PERMIT_FINDER = "https://www.nyc.gov/site/lpc/applications/permit-application-finder-map.page"


# Keep the single Walton archive record in the process cache.
@lru_cache(maxsize=1)
# Read the curated Walton record shared by live comparisons and the historical page.
def _walton():
    # Open the checked-in UTF-8 record adjacent to the Python package.
    with Path(__file__).with_name("data").joinpath("walton-avenue.json").open(encoding="utf-8") as source:
        # Decode its official action, secondary account and source links.
        return json.load(source)


# Isolate affirmative clauses before extracting a feature from work descriptions.
def _work_clauses(text):
    # Split normalized proposal text at punctuation or a change signaled by “but”.
    for clause in re.split(r"[;,.\n]|\bbut\b", text.casefold().replace("’", "'")):
        # Discard the part describing an alternative or exclusion after the first matching phrase.
        clause = re.split(r"\b(?:instead of|rather than|except for|without)\b", clause, maxsplit=1)[0]
        # Keep only clauses that pass the negation and retention test.
        if not EXCLUDED.search(clause):
            # Yield one eligible work clause at a time.
            yield clause


# Find supported features explicitly mentioned in proposed work.
def _features(text):
    # Document the conservative handling of negation and retention.
    """Conservative keyword filter, dropping clauses with negatives or retention."""
    # Collect unique feature labels for this text.
    found = set()
    # Inspect only the clauses retained by the scope filter.
    for clause in _work_clauses(text):
        # Test each label's pattern against the current clause.
        for label, pattern in FEATURES.items():
            # Check for an explicit mention of that feature.
            if re.search(pattern, clause):
                # Record the matching feature once even if it appears several times.
                found.add(label)
    # Supply the caller with the set of named work features.
    return found


# Extract one labeled field from a retrieved permit record.
def _field(record, name):
    # Find an entire field line by its literal label without consuming the next line.
    match = re.search(r"^" + re.escape(name) + r":[ \t]*([^\r\n]*)", record, flags=re.I | re.M)
    # Trim the captured field or give missing labels an empty value.
    value = match.group(1).strip() if match else ""
    # Normalize common missing-data placeholders to an empty field.
    return "" if value.casefold() in EMPTY else value


# Explain the recorded case location alongside the proposal's designation.
def _location_note(borough, district, snapshot):
    # Assemble a location string from whichever historical location fields are present.
    recorded = ", ".join(value for value in (borough, district) if value)
    # Join the designations returned for the submitted property.
    live = ", ".join(snapshot.get("designations") or [])
    # Collect the comparison's independently supported location statements.
    parts = []
    # Add the case location only when the record contains one.
    if recorded:
        # Label the borough and district as information about the recorded case.
        parts.append("Recorded location: " + recorded + ".")
    # Include the live proposal's designation when one is available.
    if live:
        # Label the linked designation so readers can distinguish the two properties.
        parts.append("Linked proposal designation: " + live + ".")
    # Join the available statements into a single case-card note.
    return " ".join(parts)


# Build one comparison card directly from a retrieved permit excerpt.
def _record_card(source, requested, snapshot):
    # Read this permit's original text, defaulting missing text to empty.
    record = source.get("text") or ""
    # Extract the permit's recorded street address.
    address = _field(record, "Address")
    # Extract the work scope used for feature matching.
    work = _field(record, "Work Type")
    # Read the historical regulation result for display.
    result = _field(record, "Regulation Result")
    # Retrieve the docket identifier used for independent verification.
    docket = _field(record, "Docket Number")
    # Compare features in the submitted work only with those in the historical work-type field.
    # Intersect the proposal's features with those explicitly named in the recorded work.
    overlap = sorted(requested & _features(work))
    # Identify requested features absent from this permit's work description.
    missing = sorted(requested - set(overlap))
    # Assemble the public fields for a single retrieved comparison.
    card = {
        # Retain its local source alias so chat can quote the same record.
        "id": source["id"],
        # Use docket and address as the title when present.
        "title": " · ".join(value for value in (docket, address) if value) or "Retrieved permit excerpt",
        # Distinguish shared work features from general contextual records.
        "category": "Shared feature · verify scope" if overlap else "General context",
        # Show the recorded work or explicitly identify the missing field.
        "proposed": work or "Work type is missing from this excerpt.",
        # Identify the recorded decision only when it appears in this excerpt.
        "outcome": f"Recorded regulation result: {result}." if result else "Outcome missing from this excerpt.",
        # Name architectural features that occur in both descriptions.
        "overlap": "Feature named in both texts: " + ", ".join(overlap) + "." if overlap else
                   # Explain when the excerpt offers no explicit feature match.
                   "No shared feature could be confirmed from the work-type field.",
        # Name requested features lacking a confirmed counterpart.
        "difference": "Requested features without an explicit match: " + ", ".join(missing) + "." if missing else
                      # Prompt a closer scope check when every requested feature has a keyword match.
                      "Compare the materials, location on the building, and treatment in the full docket.",
        # State the limit on drawing conclusions about a new proposal from one excerpt.
        "unknown": "The excerpt alone does not establish approval of the specific design in the current proposal.",
        # Offer the permit finder when the reader has a docket to look up.
        "links": [{"label": "Look up the docket in NYC LPC's permit finder", "url": PERMIT_FINDER}] if docket else [],
    # Finish the card before adding property-location context.
    }
    # Derive the location note from the permit and the linked property's designation.
    location = _location_note(_field(record, "Borough"), _field(record, "Historic District / Landmark"), snapshot)
    # Add location context only when one of the two records supplies it.
    if location:
        # Include those location details alongside the stated differences.
        card["difference"] += " " + location
    # Return the card for both on-screen display and comparison chat replies.
    return card


# Prepare the curated Walton window case for either historical or proposal display.
def _walton_card(historical=False):
    # Load the same cached record for both views.
    case = _walton()
    # Build the historical card using its stored provenance.
    return {
        # Use the actual case docket as the archive card's identifier.
        "id": case["docket"],
        # Pair the street and borough with its docket in the card title.
        "title": f'{case["address"]}, {case["borough"]} · {case["docket"]}',
        # Label the case according to how the user reached it.
        "category": "Archived hearing" if historical else "Curated window comparison",
        # Present the proposed work from the archived record.
        "proposed": case["proposed"],
        # Attribute the action and date explicitly to the official LPC record.
        "outcome": f'Official LPC action, {case["hearing_date"]}: “{case["official_action"]}”.',
        # Summarize the façades involved when illustrating the original hearing.
        "overlap": ("Historic front windows and windows on the secondary and rear façades were at issue."
                    # For live comparisons, limit the overlap to windows and ask the reader to check detail.
                    if historical else "Both scopes mention windows. Check the façade, material and treatment separately."),
        # Include the secondary account as a separate source of additional detail.
        "difference": case["secondary_account"],
        # Identify the evidence limits of the official action line.
        "unknown": "The official action line gives no item-by-item rationale. The secondary account supplies those details.",
        # Pass through the original links so the reader can verify each source.
        "links": case["links"],
    # Complete the Walton case-card contract.
    }


# Serve the historical page with its source-backed case and no model inference.
def historical_example():
    # Build the archive page's summary and cards together.
    return {
        # Introduce the February 2020 historical hearing as a past event.
        "summary": "Archived example from the February 11, 2020 hearing. Read what happened to this application. "
                   # Explain why this archive response does not carry a new probability.
                   "There is no new prediction or probability for this example.",
        # Supply Walton in its archived-hearing display mode.
        "cards": [_walton_card(historical=True)],
    # Complete the historical-only response.
    }


# Build the comparison displayed to the user and reused by the chat.
# Compare the current proposal with available permit records and relevant curated cases.
def build_comparison(snapshot):
    # Read the original submitted work for feature extraction.
    work = snapshot.get("proposed_work") or ""
    # Find the explicitly proposed architectural features once.
    requested = _features(work)
    # Create a comparison card per qualifying source from this saved analysis.
    cards = [_record_card(source, requested, snapshot) for source in snapshot.get("sources", [])
             # Include only permit records with an identifier and supporting text.
             if source.get("kind") == "permit" and source.get("id") and source.get("text")]
    # Count the retrieved cards that share an explicit work feature.
    similar = sum(card["category"] == "Shared feature · verify scope" for card in cards)
    # Build a summary from the retrieved permit cards before adding illustrations.
    summary = (
        # Report both the number retrieved and the number with overlap.
        f"{len(cards)} retrieved permit excerpt(s). {similar} with an explicit feature in common. "
        # Explain why sharing a word or work feature calls for checking the docket.
        "A shared feature is a lead for checking the docket. It does not confirm the same "
        # Identify details that the overlap alone cannot establish.
        "design, material, façade or approval."
        # Give an explicit empty-result message when there are no permit excerpts.
        if cards else "No permit excerpts came back for this proposal."
    # Finish the evidence summary for the current proposal.
    )
    # Select curated examples separately so they do not inflate the live retrieval count.
    # Keep a hand-selected historical case separate from the count of live permits.
    # Only surface it for an affirmative request to replace an entrance door.
    # Define the affirmative entrance-door replacement scope used to select the curated door case.
    entry_replacement = (
        # Match replacement wording and optional descriptors preceding the door.
        r"\b(?:replace|replacing|replacement of)\s+(?:(?:the|an?|existing|historic|original|"
        # Recognize entrance, entry and front doors with common location or material modifiers.
        r"main|wood|wooden|metal|exterior|front)\s+)*(?:entrance|entry|front)\s+doors?\b"
        # Exclude replacement of hardware and other adjacent components from the door-case trigger.
        r"(?![ -](?:hardware|knobs?|hinges?|locks?|frames?|surrounds?|handles?|closers?)\b)"
    # Finish the whole-door replacement expression.
    )
    # Require a retrieved permit and a positively identified door component.
    if cards and "doors" in requested and any(
        # Look for a full entry-door replacement in an eligible clause.
        re.search(entry_replacement, clause) for clause in _work_clauses(work)
    # Enter the curated-door branch only after all three scope checks succeed.
    ):
        # Locate the separate 249 Church Street case fixture.
        path = Path(__file__).with_name("data") / "door-case.json"
        # Include that source-backed illustration alongside retrieved cards.
        cards.append(json.loads(path.read_text(encoding="utf-8")))
        # Explain the curated case's archival provenance in the summary.
        summary += " The separate 249 Church Street example comes from two archived NYC LPC meeting records."
    # Check whether the proposal actually includes work on windows.
    if "windows" in requested:
        # Prepare Walton as a window comparison for this proposal.
        card = _walton_card()
        # Retrieve the record's location fields for the comparison note.
        case = _walton()
        # Pair the case's location with the current designation when available.
        card["difference"] += " " + _location_note(case["borough"], case["district"], snapshot)
        # Append Walton after the live retrieved records.
        cards.append(card)
        # Label Walton as a separate archived hearing.
        # summary += " The separate Walton Avenue illustration comes from a curated historical hearing."
    # Detect when the vocabulary cannot identify any proposed architectural feature.
    if not requested:
        # Explain the resulting limitation to the comparison user.
        summary += " The comparison could not isolate a supported building feature in the proposed work."
    # Return the case cards and their shared summary to the Desk.
    return {"summary": summary, "cards": cards}


# Answer recognized precedent questions from the same cards already shown to the user.
def comparison_reply(snapshot, question):
    # Document the narrow question scope and shared source of truth for these replies.
    """Answer narrowly scoped intents from the same comparison displayed in the UI."""
    # Normalize spacing, capitalization and final punctuation for exact intent matching.
    normalized = " ".join(question.casefold().strip().rstrip("?.!").split())
    # Match the complete question so a different material, façade or property
    # in a follow-up cannot accidentally inherit the historical answer.
    # Handle narrowly phrased Walton questions using the archive’s explicit outcome and provenance.
    # Define the supported ways to refer to 711 Walton Avenue.
    walton = r"711 walton(?: avenue| ave)?"
    # Require a reference to front windows and allow their historic or original qualifier.
    front = r"(?:the )?(?:original |historic )?front windows"
    # Define the two supported phrasings for the archived vinyl question.
    vinyl_questions = (
        # Recognize questions asking whether Walton supports vinyl for those specific windows.
        rf"does {walton} support replacing {front} with vinyl",
        # Recognize questions asking whether the Commission approved that same change at Walton.
        rf"did (?:the )?(?:lpc|commission) (?:allow|approve) vinyl for {front} at {walton}",
    # Complete the set of exact historical-question patterns.
    )
    # Route a question here only if a complete supported phrasing matches.
    if any(re.fullmatch(pattern, normalized) for pattern in vinyl_questions):
        # Verify the user's linked proposal includes affirmative window work.
        if "windows" not in _features(snapshot.get("proposed_work") or ""):
            # Delegate unrelated proposal scopes to the regular answer path.
            return None
        # Load the curated Walton card and its sources.
        case = _walton_card()
        # Return a recorded, source-linked answer about this historical window question.
        return {
            # State the archived action and details from the secondary account.
            "answer": "No. " + case["outcome"] + " " + case["difference"] +
                      # Bound the conclusion to the historic front-window vinyl question.
                      " That record supplies no support for replacing the historic front windows with vinyl.",
            # Mark the reply as deterministic historical comparison rather than a quoted retrieved passage.
            "status": "answered", "answer_origin": "precedent_comparison", "citations": [],
            # Return the case links and an empty set of model rounds.
            "source_links": case["links"], "rounds": [],
            # Carry forward the limits of the official docket's level of detail.
            "limitations": [case["unknown"]],
        # Complete the historical reply.
        }
    # Recognize full-question paraphrases asking for similar past cases.
    comparison_question = re.fullmatch(
        # Accept common names for prior permits and historical records.
        r"(?:which|what) (?:past |historical |retrieved )?(?:precedents|permits|records|cases) "
        # Match the comparison intent and optional reference to the user's proposal.
        r"are (?:similar|comparable)(?: to (?:this|my) proposal)?", normalized
    # Complete the full-string check.
    )
    # Check the suggested question and its narrow paraphrases before using this shortcut.
    if normalized != QUESTION.casefold().rstrip("?") and not comparison_question:
        # Let other questions use the regular chat review path.
        return None
    # Build the chat reply from the same comparison, linking curated records and quoting retrieved permits separately.
    # Reuse the saved comparison, or build it for older snapshots.
    comparison = snapshot.get("comparison") or build_comparison(snapshot)
    # Begin the answer with the same comparison summary shown on the proposal page.
    answer = [comparison["summary"]]
    # Index available sources by their saved IDs for verifiable quotations.
    sources = {source["id"]: source for source in snapshot.get("sources", []) if source.get("id")}
    # Accumulate quotations tied to retrieved sources.
    citations = []
    # Accumulate external links supplied by curated historical cards.
    links = []
    # Add one explanation per displayed comparison card.
    for card in comparison["cards"]:
        # Handle the two curated examples through their documented source links.
        if card["category"] in {"Curated window comparison", "Curated door comparison"}:
            # Include the curated case title, outcome and difference from the proposal.
            answer.append(f'{card["title"]}: {card["outcome"]} {card["difference"]} '
                          # Keep the historical result separate from any conclusion about the new design.
                          'This is a historical comparison and cannot confirm the current design.')
            # Retain the archive citations provided with that case.
            links.extend(card["links"])
        # For an actual retrieved match, require a source with the corresponding identifier.
        elif card["id"] in sources:
            # Summarize the docket, category and feature overlap beside its local source alias.
            answer.append(f'[{card["id"]}] {card["title"]} — {card["category"]}. {card["overlap"]}')
            # Retrieve the original permit excerpt for verbatim support.
            record = sources[card["id"]]["text"]
            # Prefer its work-type text, then docket, then the original excerpt itself.
            quote = _field(record, "Work Type") or _field(record, "Docket Number") or record.strip()
            # Include a citation only when supporting text exists.
            if quote:
                # Keep the quote to 240 characters and identify its exact saved source.
                citations.append({"id": card["id"], "quote": quote[:240]})
    # Join the card summaries and report insufficient context for an empty comparison.
    return {"answer": "\n\n".join(answer), "status": "answered" if comparison["cards"] else "insufficient_context",
            # Identify the deterministic answer origin and send both forms of supporting evidence.
            "answer_origin": "precedent_comparison", "citations": citations, "source_links": links,
            # Return the vocabulary limitation alongside the empty model-review history.
            "rounds": [], "limitations": ["Work-type matches use a limited vocabulary. Check the underlying case before relying on it."]}
