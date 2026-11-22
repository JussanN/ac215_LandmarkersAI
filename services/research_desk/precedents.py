"""Render verifiable case evidence alongside a saved analysis. No model calls."""
from functools import lru_cache
import json
from pathlib import Path
import re


QUESTION = "Which precedents support this proposal?"
# Only literal component mentions are compared. Generic "openings" and "wood
# features" are deliberately absent: neither identifies a door or a window.
FEATURES = {
    "windows": r"\bwindows?\b(?![- ](?:mounted|air|guards?|wells?))",
    "doors": r"\bdoors?\b",
    "roofs": r"\b(?:roofs?|roofing)\b",
    "storefronts": r"\bstorefronts?\b",
    "signs": r"\b(?:signs?|signage)\b",
    "cornices": r"\bcornices?\b",
    "stairs": r"\b(?:stairs?|staircases?|stoops?)\b",
    "mortar": r"\b(?:mortar|repointing)\b",
    "railings": r"\brailings?\b",
}
EXCLUDED = re.compile(
    r"\b(?:no|not|never|retain(?:ed|ing)?|retain in place|keep|without|"
    r"remain(?:s|ing)?|exclud(?:e|ed|ing)|unchanged|except|don't|won't|avoid)\b"
)
EMPTY = {"", "null", "none", "unknown", "n/a", "na", "nan", "not available"}
PERMIT_FINDER = "https://www.nyc.gov/site/lpc/applications/permit-application-finder-map.page"


@lru_cache(maxsize=1)
def _walton():
    with Path(__file__).with_name("data").joinpath("walton-avenue.json").open(encoding="utf-8") as source:
        return json.load(source)


def _work_clauses(text):
    for clause in re.split(r"[;,.\n]|\bbut\b", text.casefold().replace("’", "'")):
        clause = re.split(r"\b(?:instead of|rather than|except for|without)\b", clause, maxsplit=1)[0]
        if not EXCLUDED.search(clause):
            yield clause


def _features(text):
    """Conservative keyword filter, dropping clauses with negatives or retention."""
    found = set()
    for clause in _work_clauses(text):
        for label, pattern in FEATURES.items():
            if re.search(pattern, clause):
                found.add(label)
    return found


def _field(record, name):
    match = re.search(r"^" + re.escape(name) + r":[ \t]*([^\r\n]*)", record, flags=re.I | re.M)
    value = match.group(1).strip() if match else ""
    return "" if value.casefold() in EMPTY else value


def _location_note(borough, district, snapshot):
    recorded = ", ".join(value for value in (borough, district) if value)
    live = ", ".join(snapshot.get("designations") or [])
    parts = []
    if recorded:
        parts.append("Recorded location: " + recorded + ".")
    if live:
        parts.append("Linked proposal designation: " + live + ".")
    return " ".join(parts)


def _record_card(source, requested, snapshot):
    record = source.get("text") or ""
    address = _field(record, "Address")
    work = _field(record, "Work Type")
    result = _field(record, "Regulation Result")
    docket = _field(record, "Docket Number")
    overlap = sorted(requested & _features(work))
    missing = sorted(requested - set(overlap))
    card = {
        "id": source["id"],
        "title": " · ".join(value for value in (docket, address) if value) or "Retrieved permit excerpt",
        "category": "Shared feature · verify scope" if overlap else "General context",
        "proposed": work or "Work type is missing from this excerpt.",
        "outcome": f"Recorded regulation result: {result}." if result else "Outcome missing from this excerpt.",
        "overlap": "Feature named in both texts: " + ", ".join(overlap) + "." if overlap else
                   "No shared feature could be confirmed from the work-type field.",
        "difference": "Requested features without an explicit match: " + ", ".join(missing) + "." if missing else
                      "Compare the materials, location on the building, and treatment in the full docket.",
        "unknown": "The excerpt alone does not establish approval of the specific design in the current proposal.",
        "links": [{"label": "Look up the docket in NYC LPC's permit finder", "url": PERMIT_FINDER}] if docket else [],
    }
    location = _location_note(_field(record, "Borough"), _field(record, "Historic District / Landmark"), snapshot)
    if location:
        card["difference"] += " " + location
    return card


def _walton_card(historical=False):
    case = _walton()
    return {
        "id": case["docket"],
        "title": f'{case["address"]}, {case["borough"]} · {case["docket"]}',
        "category": "Archived hearing" if historical else "Curated window comparison",
        "proposed": case["proposed"],
        "outcome": f'Official LPC action, {case["hearing_date"]}: “{case["official_action"]}”.',
        "overlap": ("Historic front windows and windows on the secondary and rear façades were at issue."
                    if historical else "Both scopes mention windows. Check the façade, material and treatment separately."),
        "difference": case["secondary_account"],
        "unknown": "The official action line gives no item-by-item rationale. The secondary account supplies those details.",
        "links": case["links"],
    }


def historical_example():
    return {
        "summary": "Archived example from the February 11, 2020 hearing. Read what happened to this application. "
                   "There is no new prediction or probability for this example.",
        "cards": [_walton_card(historical=True)],
    }


def build_comparison(snapshot):
    work = snapshot.get("proposed_work") or ""
    requested = _features(work)
    cards = [_record_card(source, requested, snapshot) for source in snapshot.get("sources", [])
             if source.get("kind") == "permit" and source.get("id") and source.get("text")]
    similar = sum(card["category"] == "Shared feature · verify scope" for card in cards)
    summary = (
        f"{len(cards)} retrieved permit excerpt(s). {similar} with an explicit feature in common. "
        "A shared feature is a lead for checking the docket. It does not confirm the same "
        "design, material, façade or approval."
        if cards else "No permit excerpts came back for this proposal."
    )
    # Keep a hand-selected historical case separate from the count of live permits.
    # Only surface it for an affirmative request to replace an entrance door.
    entry_replacement = (
        r"\b(?:replace|replacing|replacement of)\s+(?:(?:the|an?|existing|historic|original|"
        r"main|wood|wooden|metal|exterior|front)\s+)*(?:entrance|entry|front)\s+doors?\b"
        r"(?![ -](?:hardware|knobs?|hinges?|locks?|frames?|surrounds?|handles?|closers?)\b)"
    )
    if cards and "doors" in requested and any(
        re.search(entry_replacement, clause) for clause in _work_clauses(work)
    ):
        path = Path(__file__).with_name("data") / "door-case.json"
        cards.append(json.loads(path.read_text(encoding="utf-8")))
        summary += " The separate 249 Church Street example comes from two archived NYC LPC meeting records."
    if "windows" in requested:
        card = _walton_card()
        case = _walton()
        card["difference"] += " " + _location_note(case["borough"], case["district"], snapshot)
        cards.append(card)
        summary += " The separate Walton Avenue illustration comes from a curated historical hearing."
    if not requested:
        summary += " The comparison could not isolate a supported building feature in the proposed work."
    return {"summary": summary, "cards": cards}


def comparison_reply(snapshot, question):
    """Answer narrowly scoped intents from the same comparison displayed in the UI."""
    normalized = " ".join(question.casefold().strip().rstrip("?.!").split())
    # Match the complete question so a different material, façade or property
    # in a follow-up cannot accidentally inherit the historical answer.
    walton = r"711 walton(?: avenue| ave)?"
    front = r"(?:the )?(?:original |historic )?front windows"
    vinyl_questions = (
        rf"does {walton} support replacing {front} with vinyl",
        rf"did (?:the )?(?:lpc|commission) (?:allow|approve) vinyl for {front} at {walton}",
    )
    if any(re.fullmatch(pattern, normalized) for pattern in vinyl_questions):
        if "windows" not in _features(snapshot.get("proposed_work") or ""):
            return None
        case = _walton_card()
        return {
            "answer": "No. " + case["outcome"] + " " + case["difference"] +
                      " That record supplies no support for replacing the historic front windows with vinyl.",
            "status": "answered", "answer_origin": "precedent_comparison", "citations": [],
            "source_links": case["links"], "rounds": [],
            "limitations": [case["unknown"]],
        }
    comparison_question = re.fullmatch(
        r"(?:which|what) (?:past |historical |retrieved )?(?:precedents|permits|records|cases) "
        r"are (?:similar|comparable)(?: to (?:this|my) proposal)?", normalized
    )
    if normalized != QUESTION.casefold().rstrip("?") and not comparison_question:
        return None
    comparison = snapshot.get("comparison") or build_comparison(snapshot)
    answer = [comparison["summary"]]
    sources = {source["id"]: source for source in snapshot.get("sources", []) if source.get("id")}
    citations = []
    links = []
    for card in comparison["cards"]:
        if card["category"] in {"Curated window comparison", "Curated door comparison"}:
            answer.append(f'{card["title"]}: {card["outcome"]} {card["difference"]} '
                          'This is a historical comparison and cannot confirm the current design.')
            links.extend(card["links"])
        elif card["id"] in sources:
            answer.append(f'[{card["id"]}] {card["title"]} — {card["category"]}. {card["overlap"]}')
            record = sources[card["id"]]["text"]
            quote = _field(record, "Work Type") or _field(record, "Docket Number") or record.strip()
            if quote:
                citations.append({"id": card["id"], "quote": quote[:240]})
    return {"answer": "\n\n".join(answer), "status": "answered" if comparison["cards"] else "insufficient_context",
            "answer_origin": "precedent_comparison", "citations": citations, "source_links": links,
            "rounds": [], "limitations": ["Work-type matches use a limited vocabulary. Check the underlying case before relying on it."]}
