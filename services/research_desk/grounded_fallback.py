"""Answer from the linked result when a live review could not finish."""
import re

from .council import _mode, _prediction


# These are questions to investigate only when both the proposal and saved passage concern windows.
WINDOW_CHECKS = (
    (r"historic\s+condition\s+had\s+no\s+divided\s+lights(?:\s*\(without\s+muntins\))?",
     "Use historic photos or drawings to check whether the original windows had divided lights (muntins)."),
    (r"historic\s+wood\s+brickmolds\s+are\s+retained\s+or\s+replicated",
     "Mark on the proposed detail which historic brickmolds you will retain or replicate."),
    (r"same\s+plane\s+as\s+the\s+historic\s+window",
     "Compare the proposed installation plane with the position of the historic window."),
    (r"finish\s+that\s+replicates\s+the\s+historic\s+finish",
     "Compare the proposed finish with evidence of the historic finish."),
)


def _intent(question):
    words = question.casefold()
    if re.search(r"\b(what[- ]if|if (?:i|we) (?:change|switch|replace|use)|guarantee\w*|approval guaranteed|will .*approv\w*|shap|feature attribution\w*)\b", words):
        return "unknown"
    if re.search(r"\b(next steps?|what(?:'s| is) next|what to do|should (?:i|we) do|verify|check|missing|documentation|how (?:do|should) (?:i|we) proceed)\b", words):
        return "verify"
    if re.search(r"\b(sources?|citations?|evidence|precedents?|references?|which (rules?|permits?)|cite|[rp]\d+)\b", words):
        return "sources"
    if "operating mode" in words or "balanced mode" in words:
        return "mode"
    if re.search(r"\b(prediction|pathway|threshold|probability|score)\b", words):
        return "prediction"
    return "unknown"


def _snippet(source, question, work):
    text = source["text"]
    if source["kind"] == "permit":
        address = re.search(r"(?im)^Address:[^\r\n]+(?:\r?\nWork Type:[^\r\n]+)?", text)
        if address:
            return address[0].strip()[:360]
    if source["kind"] == "rule" and re.search(r"\bwindows?\b", work, re.I):
        for pattern, _ in WINDOW_CHECKS:
            if match := re.search(pattern, text, re.I):
                return match[0]
    terms = set(re.findall(r"[a-z]{4,}", (question + " " + work).lower())) - {
        "which", "what", "analysis", "sources", "existing", "with", "does", "this", "support", "should"
    }
    # Keep each candidate contiguous so the displayed quotation can be checked verbatim.
    passages = re.split(r"\n\s*\n|\r?\n---\r?\n|(?<=[.;])\s+", text)
    candidates = [part.strip() for part in passages if len(part.strip()) >= 8]
    if not candidates:
        return ""
    def relevance(passage):
        return len(terms.intersection(re.findall(r"[a-z]{4,}", passage.lower())))
    best = max(candidates, key=relevance)
    if len(best) <= 360:
        return best
    return best[:360].rsplit(" ", 1)[0] or best[:360]


def _cited_peer(reply, wanted_kind):
    if not wanted_kind:
        return None
    for row in reply.get("rounds", []):
        if (row.get("role") in {"Quick review", "Evidence analyst", "Prediction reviewer"}
                and row.get("kind") == wanted_kind and row.get("citations") and row.get("summary")):
            # These are validated reviews of this very question, never an uncited history turn.
            return row
    return None


def apply_fallback(snapshot, question, reply):
    """Retain model status and diagnostics. Never present a fallback as a council conclusion."""
    intent = _intent(question)
    rounds = reply.get("rounds", [])
    off_topic_final = (intent in {"sources", "verify"} and rounds and
                       rounds[-1].get("role") in {"Quick review", "Chair"} and
                       rounds[-1].get("kind") in {"prediction", "mode"} and not reply.get("citations"))
    if off_topic_final:
        reply = {**reply, "status": "insufficient_context",
                 "limitations": [*reply.get("limitations", []),
                                 "The final review did not address the requested evidence or verification steps."]}
    elif reply.get("status") not in {"partial", "unavailable"} or any(
        r.get("role") == "Chair" for r in reply.get("rounds", [])
    ):
        return reply

    general_sources = re.search(r"\b(sources?|citations?|evidence|references?)\b", question, re.I)
    permit_question = re.search(r"\b(permits?|precedents?)\b", question, re.I)
    answer_origin = "saved_analysis"
    citations = []
    sources = [s for s in snapshot.get("sources", []) if s.get("id") and s.get("text") and s.get("kind") in {"rule", "permit"}]
    work = snapshot.get("proposed_work") or ""
    requested = set(re.findall(r"\b[RP]\d+\b", question.upper()))
    if requested:
        sources = [s for s in sources if s["id"] in requested]

    peer = _cited_peer(reply, {"verify": "verification", "sources": "evidence"}.get(intent))
    # A review limited to one source type cannot answer a mixed source-and-precedent comparison.
    peer_ids = {citation["id"] for citation in peer["citations"]} if peer else set()
    mixed = intent == "sources" and general_sources and permit_question
    complete_scope = not mixed or {s["kind"] for s in sources if s["id"] in peer_ids} == {s["kind"] for s in sources}
    if peer and complete_scope and all(any(c["id"] == s["id"] and c["quote"] in s["text"] for s in sources) for c in peer["citations"]):
        answer, citations = peer["summary"], peer["citations"]
        answer_origin = "partial_review"
    elif requested and not sources:
        answer = "No passage with the requested source ID is attached to this analysis."
    elif intent == "verify":
        checks = []
        if re.search(r"\bwindows?\b", work, re.I):
            for pattern, check in WINDOW_CHECKS:
                for source in sources:
                    if source["kind"] == "rule" and (match := re.search(pattern, source["text"], re.I)):
                        checks.append(check + " [" + source["id"] + "]")
                        citations.append({"id": source["id"], "quote": match[0]})
                        break
                if len(checks) == 2:
                    break
        if not checks:
            checks.append("Gather photos or drawings of the existing condition and a description of the proposed changes.")
            for source in sources:
                if source["kind"] == "rule" and (quote := _snippet(source, question, work)):
                    checks.append(f'Compare those details with the full rule referenced by [{source["id"]}] and confirm it applies to this property.')
                    citations.append({"id": source["id"], "quote": quote})
                    break
            if not citations:
                checks.append("This analysis has no usable saved rule passage to verify applicability.")
        checks.append("Ask LPC staff to confirm the review pathway for the documented work.")
        answer = "\n".join(f"{i}. {item}" for i, item in enumerate(checks, 1))
    elif intent == "sources":
        lines = []
        kinds = {"rule", "permit"}
        if permit_question and not general_sources and "rule" not in question.lower():
            kinds = {"permit"}
        elif "rule" in question.lower() and not permit_question:
            kinds = {"rule"}
        for kind in ("rule", "permit"):
            if kind not in kinds:
                continue
            for source in (s for s in sources if s["kind"] == kind):
                quote = _snippet(source, question, work)
                if quote:
                    title = source.get("title") or ("Rule excerpt" if kind == "rule" else "Permit record")
                    if kind == "rule":
                        description = "Compare its conditions with the proposed work."
                        if re.search(r"divided\s+lights", quote, re.I):
                            description = "The passage describes a condition involving the historic window configuration."
                    else:
                        description = "This is a retrieved comparison record."
                        address = re.search(r"(?im)^Address:[ \t]*([^\r\n]+)", quote)
                        if address:
                            description = "The recorded address is " + address[1].strip() + "."
                        # Only describe complete activities actually visible in our exact quote.
                        work_field = re.search(r"(?im)^Work Type:[ \t]*([^\r\n]+)", quote)
                        if work_field:
                            activities = [v.strip() for v in work_field[1].split(",")]
                            if not source["text"].rstrip().endswith(quote.rstrip()) and len(quote) == 360:
                                activities = activities[:-1]
                            specific = next((v for v in activities if 2 < len(v) < 140 and v.casefold() not in {"n/a", "filing any work"}), "")
                            if specific:
                                description += f" Listed work includes “{specific}”."
                    lines.append(f'[{source["id"]}] {title}. {description}')
                    citations.append({"id": source["id"], "quote": quote})
                    if (kind == "rule" and not requested) or len(citations) >= 3:
                        break
            if len(citations) >= 3:
                break
        if any(s["kind"] == "permit" and any(c["id"] == s["id"] for c in citations) for s in sources):
            lines.append("Compare each permit’s location and scope with this proposal before relying on it as precedent.")
        if lines and snapshot.get("component_status", {}).get("prediction") == "available":
            lines.append("These passages are evidence for the report. The hearing probability comes from the classifier.")
        answer = "\n".join(lines) if lines else "This analysis has no matching saved source passage to cite."
    elif intent == "mode":
        answer = _mode(snapshot)
    elif intent == "prediction":
        answer = _prediction(snapshot)
    else:
        answer = "I could not verify an answer to that question from the saved analysis. Ask about its cited sources, recorded prediction, or details to check for the proposed work."
    return {**reply, "answer_origin": answer_origin, "citations": citations, "answer": answer}
