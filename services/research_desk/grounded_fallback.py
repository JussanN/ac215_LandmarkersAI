# Describe the use of saved evidence to answer after an incomplete model review.
"""Answer from the linked result when a live review could not finish."""

# Recognize question intents and find exact citations in the saved passages.
import re

# Reuse server-generated wording for the prediction and classifier mode.
from .council import _mode, _prediction

# These are questions to investigate only when both the proposal and saved passage concern windows.
# Tie each window-specific suggestion to a phrase that must occur in a saved rule.
# Pair recognizable rule conditions with specific questions about a window proposal.
WINDOW_CHECKS = (
    # Look for the condition concerning historic windows without divided lights.
    (
        r"historic\s+condition\s+had\s+no\s+divided\s+lights(?:\s*\(without\s+muntins\))?",
        # Ask for photographs or drawings that establish that historic configuration.
        "Use historic photos or drawings to check whether the original windows had divided lights (muntins).",
    ),
    # Look for a condition requiring retention or replication of historic brickmolds.
    (
        r"historic\s+wood\s+brickmolds\s+are\s+retained\s+or\s+replicated",
        # Direct the reader to mark the corresponding trim detail on the drawings.
        "Mark on the proposed detail which historic brickmolds you will retain or replicate.",
    ),
    # Look for the rule condition about the installation plane.
    (
        r"same\s+plane\s+as\s+the\s+historic\s+window",
        # Ask the reader to compare proposed and historic window position.
        "Compare the proposed installation plane with the position of the historic window.",
    ),
    # Look for the reference to reproducing the historic finish.
    (
        r"finish\s+that\s+replicates\s+the\s+historic\s+finish",
        # Direct the user to compare the specified finish with historic evidence.
        "Compare the proposed finish with evidence of the historic finish.",
    ),
    # Finish the list of applicable condition-to-check pairs.
)


# Route an incomplete review to the kind of local answer the question permits.
def _intent(question):
    # Normalize capitalization before matching question phrases.
    words = question.casefold()
    # Recognize hypothetical changes, approval guarantees and feature-attribution requests.
    if re.search(
        r"\b(what[- ]if|if (?:i|we) (?:change|switch|replace|use)|guarantee\w*|approval guaranteed|will .*approv\w*|shap|feature attribution\w*)\b",  # noqa: E501
        words,
    ):
        # Abstain from constructing those answers from the saved result.
        return "unknown"
    # Detect next-step and verification questions before looking for generic score words.
    if re.search(
        r"\b(next steps?|what(?:'s| is) next|what to do|should (?:i|we) do|verify|check|missing|documentation|how (?:do|should) (?:i|we) proceed)\b",  # noqa: E501
        words,
    ):
        # Choose the source-backed checklist path.
        return "verify"
    # Detect requests for evidence generally or for a specific saved R or P identifier.
    if re.search(
        r"\b(sources?|citations?|evidence|precedents?|references?|which (rules?|permits?)|cite|[rp]\d+)\b", words
    ):
        # Choose the saved source explanation.
        return "sources"
    # Recognize direct references to the classifier's operating mode.
    if "operating mode" in words or "balanced mode" in words:
        # Return the mode-label intent.
        return "mode"
    # Recognize a question about the classifier's returned score, threshold or pathway.
    if re.search(r"\b(prediction|pathway|threshold|probability|score)\b", words):
        # Choose the server-rendered prediction.
        return "prediction"
    # Leave questions outside these patterns unclassified.
    return "unknown"


# Select one short verbatim excerpt that can be traced to its saved source.
def _snippet(source, question, work):
    # Work only with the source text retained for this proposal.
    text = source["text"]
    # Prefer a permit record identifier or a recognized window-rule condition before ranking arbitrary passages.
    # Give a permit's recorded identity and work special treatment.
    if source["kind"] == "permit":
        # Look for its address line and the adjacent work-type line, if present.
        address = re.search(r"(?im)^Address:[^\r\n]+(?:\r?\nWork Type:[^\r\n]+)?", text)
        # Prefer that record-identifying passage when it exists.
        if address:
            # Keep up to 360 characters of the actual permit excerpt.
            return address[0].strip()[:360]
    # Look for specific rule conditions only when the proposal concerns windows.
    if source["kind"] == "rule" and re.search(r"\bwindows?\b", work, re.I):
        # Examine the known window condition patterns in order.
        for pattern, _ in WINDOW_CHECKS:
            # Match against the saved passage while ignoring capitalization.
            if match := re.search(pattern, text, re.I):
                # Return the exact text that matched the rule condition.
                return match[0]
    # Rank contiguous original passages by overlap with the actual proposal and question.
    # Extract substantive candidate words from the proposal and question.
    terms = set(re.findall(r"[a-z]{4,}", (question + " " + work).lower())) - {
        # Exclude frequent question and proposal words from the relevance score.
        "which",
        "what",
        "analysis",
        "sources",
        "existing",
        "with",
        "does",
        "this",
        "support",
        "should",
        # Complete the list of excluded generic words.
    }
    # Keep each candidate contiguous so the displayed quotation can be checked verbatim.
    # Split the source into contiguous candidates at paragraph or sentence boundaries.
    passages = re.split(r"\n\s*\n|\r?\n---\r?\n|(?<=[.;])\s+", text)
    # Keep nonempty candidates long enough to serve as quotes.
    candidates = [part.strip() for part in passages if len(part.strip()) >= 8]
    # Stop when no candidate passage meets the minimum length.
    if not candidates:
        # Return an empty quote to signal that the source cannot support this response.
        return ""

    # Rank candidate passages by overlap with words used in the question or proposal.
    def relevance(passage):
        # Count distinct shared words so repetition does not improve a passage's rank.
        return len(terms.intersection(re.findall(r"[a-z]{4,}", passage.lower())))

    # Select the highest-overlap passage, retaining source order on ties.
    best = max(candidates, key=relevance)
    # Keep a complete passage when it fits within the quote budget.
    if len(best) <= 360:
        # Return the full selected passage verbatim.
        return best
    # For longer passages, prefer a word boundary inside the 360-character limit.
    return best[:360].rsplit(" ", 1)[0] or best[:360]


# Select a validated initial review that already addresses the requested answer type.
def _cited_peer(reply, wanted_kind):
    # Check that the question was routed to an intent with a matching review kind.
    if not wanted_kind:
        # Skip peer recovery when no such review kind was requested.
        return None
    # Inspect completed role findings from this particular question.
    for row in reply.get("rounds", []):
        # Limit recovery to an actual quick review or one of the two initial specialists.
        if (
            row.get("role") in {"Quick review", "Evidence analyst", "Prediction reviewer"}
            # Require the matching kind, cited evidence and a public summary.
            and row.get("kind") == wanted_kind
            and row.get("citations")
            and row.get("summary")
        ):
            # These are validated reviews of this very question, never an uncited history turn.
            # Hand the caller that grounded peer finding.
            return row
    # Signal that no suitable specialist reply was retained.
    return None


# Recover a relevant answer from the same linked analysis while preserving the review's status.
def apply_fallback(snapshot, question, reply):
    # Document why fallback provenance remains visible to the user.
    """Retain model status and diagnostics. Never present a fallback as a council conclusion."""
    # Decide whether the partial or off-topic model review needs a grounded replacement.
    # Classify the request before deciding which local material can answer it.
    intent = _intent(question)
    # Read the public findings produced before the review completed or stopped.
    rounds = reply.get("rounds", [])
    # Check whether a request for sources or checks received an off-topic final finding.
    off_topic_final = (
        intent in {"sources", "verify"}
        and rounds
        and
        # Inspect only the final Quick or Chair finding for this specific mismatch.
        rounds[-1].get("role") in {"Quick review", "Chair"}
        and
        # Detect a score or mode summary that omitted the requested citations.
        rounds[-1].get("kind") in {"prediction", "mode"}
        and not reply.get("citations")
    )
    # Correct the answer status when the final review missed the user's evidence request.
    if off_topic_final:
        # Copy the original reply while marking its evidentiary context insufficient.
        reply = {
            **reply,
            "status": "insufficient_context",
            # Preserve other limitations already recorded by the review.
            "limitations": [
                *reply.get("limitations", []),
                # Add an explanation for replacing the off-topic response.
                "The final review did not address the requested evidence or verification steps.",
            ],
        }
    # Otherwise retain reviews that completed or have a Chair finding.
    elif reply.get("status") not in {"partial", "unavailable"} or any(
        # Look for a completed Chair role in the retained public rounds.
        r.get("role") == "Chair"
        for r in reply.get("rounds", [])
        # Finish the decision about retaining the model review.
    ):
        # Return the existing review intact when fallback is unnecessary.
        return reply

    # Restrict candidate evidence to the requested source types and aliases.
    # Distinguish general evidence questions from narrowly scoped permit requests.
    general_sources = re.search(r"\b(sources?|citations?|evidence|references?)\b", question, re.I)
    # Check whether the user explicitly asked about precedents or permits.
    permit_question = re.search(r"\b(permits?|precedents?)\b", question, re.I)
    # Initially attribute the fallback to data already saved by the application.
    answer_origin = "saved_analysis"
    # Start an empty list for the fallback's verifiable citations.
    citations = []
    # Retain only actual rule and permit passages with both IDs and text.
    sources = [
        s for s in snapshot.get("sources", []) if s.get("id") and s.get("text") and s.get("kind") in {"rule", "permit"}
    ]
    # Read the original work description so suggested checks match this proposal.
    work = snapshot.get("proposed_work") or ""
    # Collect any specific rule or permit aliases requested by the user.
    requested = set(re.findall(r"\b[RP]\d+\b", question.upper()))
    # Narrow the evidence pool for an explicit source-ID question.
    if requested:
        # Keep only the requested aliases from this snapshot.
        sources = [s for s in sources if s["id"] in requested]

    # Prefer an already validated peer review when its scope and citations answer the question.
    # Request a verification or evidence finding depending on the user's intent.
    peer = _cited_peer(reply, {"verify": "verification", "sources": "evidence"}.get(intent))
    # A review limited to one source type cannot answer a mixed source-and-precedent comparison.
    # Collect the source aliases in that peer review when one exists.
    peer_ids = {citation["id"] for citation in peer["citations"]} if peer else set()
    # Detect questions asking for both evidence and permit comparisons.
    mixed = intent == "sources" and general_sources and permit_question
    # Require a peer to cover all available source types for mixed-scope questions.
    complete_scope = not mixed or {s["kind"] for s in sources if s["id"] in peer_ids} == {s["kind"] for s in sources}
    # Confirm that every selected peer citation still occurs in the applicable saved source.
    if (
        peer
        and complete_scope
        and all(any(c["id"] == s["id"] and c["quote"] in s["text"] for s in sources) for c in peer["citations"])
    ):
        # Reuse the validated peer's summary and its original citations.
        answer, citations = peer["summary"], peer["citations"]
        # Tell the browser that a partial review produced this response.
        answer_origin = "partial_review"
    # Handle an explicit source alias that has no matching passage.
    elif requested and not sources:
        # Explain that the requested reference is absent from this proposal.
        answer = "No passage with the requested source ID is attached to this analysis."
    # Build an action checklist for a request about verification or next steps.
    elif intent == "verify":
        # Build a short verification checklist from matching rule conditions.
        # Accumulate checks relevant to this work and its available records.
        checks = []
        # Only apply the specialized window guidance to a window proposal.
        if re.search(r"\bwindows?\b", work, re.I):
            # Try the available condition-and-check pairs.
            for pattern, check in WINDOW_CHECKS:
                # Search this snapshot's passages for evidence supporting the current check.
                for source in sources:
                    # Require an actual match in a rule passage before suggesting the window detail.
                    if source["kind"] == "rule" and (match := re.search(pattern, source["text"], re.I)):
                        # Include the action and its source alias in the checklist.
                        checks.append(check + " [" + source["id"] + "]")
                        # Save a citation containing the matching original phrase.
                        citations.append({"id": source["id"], "quote": match[0]})
                        # Stop searching other sources once this condition is supported.
                        break
                # Limit the specialized guidance to two checks.
                if len(checks) == 2:
                    # Finish scanning condition patterns when the limit is reached.
                    break
        # Provide a general evidence-gathering step if no specialized rule check matched.
        if not checks:
            # Suggest documenting existing conditions and the proposed changes.
            checks.append(
                "Gather photos or drawings of the existing condition and a description of the proposed changes."
            )
            # Look for one saved rule that can inform a second, case-specific check.
            for source in sources:
                # Require both a rule entry and a usable verbatim excerpt.
                if source["kind"] == "rule" and (quote := _snippet(source, question, work)):
                    # Ask the user to verify the rule's applicability against the full referenced text.
                    checks.append(
                        f"Compare those details with the full rule referenced by [{source['id']}] "
                        "and confirm it applies to this property."
                    )
                    # Supply the saved quote so the user can inspect that rule.
                    citations.append({"id": source["id"], "quote": quote})
                    # Stop at the first suitable rule for this general checklist.
                    break
            # Determine whether any rule supports the guidance so far.
            if not citations:
                # Make the evidence gap explicit when no suitable rule exists.
                checks.append("This analysis has no usable saved rule passage to verify applicability.")
        # Include an LPC staff verification step for the documented work.
        checks.append("Ask LPC staff to confirm the review pathway for the documented work.")
        # Number the steps in the order they were assembled.
        answer = "\n".join(f"{i}. {item}" for i, item in enumerate(checks, 1))
    # Describe the saved sources using exact excerpts and documented permit fields.
    # Build a source-by-source explanation for an evidence question.
    elif intent == "sources":
        # Collect the individual source descriptions for this answer.
        lines = []
        # Start with both supported evidence categories.
        kinds = {"rule", "permit"}
        # Detect a permit-only question without a broader evidence or rule request.
        if permit_question and not general_sources and "rule" not in question.lower():
            # Restrict the citations to permits for that request.
            kinds = {"permit"}
        # Detect a rule-only question without an accompanying permit request.
        elif "rule" in question.lower() and not permit_question:
            # Restrict the citations to rules in that case.
            kinds = {"rule"}
        # Process rules first and then permits for a consistent display order.
        for kind in ("rule", "permit"):
            # Skip categories outside the user's requested scope.
            if kind not in kinds:
                # Move directly to the next source category.
                continue
            # Inspect each saved source within the current category.
            for source in (s for s in sources if s["kind"] == kind):
                # Choose an exact passage relevant to the work and question.
                quote = _snippet(source, question, work)
                # Include this source only when the chosen passage is usable.
                if quote:
                    # Use a recorded title or a readable category-specific default.
                    title = source.get("title") or ("Rule excerpt" if kind == "rule" else "Permit record")
                    # Describe rules in terms of conditions the user should check.
                    if kind == "rule":
                        # Suggest comparing the rule conditions with the specified work.
                        description = "Compare its conditions with the proposed work."
                        # Detect an excerpt specifically discussing divided window lights.
                        if re.search(r"divided\s+lights", quote, re.I):
                            # Explain why the historic window configuration matters to that passage.
                            description = (
                                "The passage describes a condition involving the historic window configuration."
                            )
                    # Describe retrieved permit examples through the facts recorded about their own project.
                    else:
                        # Identify the permit as a comparison when more specific fields are absent.
                        description = "This is a retrieved comparison record."
                        # Look for an address within the selected quotation itself.
                        address = re.search(r"(?im)^Address:[ \t]*([^\r\n]+)", quote)
                        # Use an address only when that quotation contains it.
                        if address:
                            # Identify the recorded property in the source description.
                            description = "The recorded address is " + address[1].strip() + "."
                        # Only describe complete activities actually visible in our exact quote.
                        # Find the work field within the retained quote.
                        work_field = re.search(r"(?im)^Work Type:[ \t]*([^\r\n]+)", quote)
                        # Describe individual activities only if that field is visible.
                        if work_field:
                            # Split the visible work list into candidate activities.
                            activities = [v.strip() for v in work_field[1].split(",")]
                            # Detect a truncated excerpt that may end midway through its last activity.
                            if not source["text"].rstrip().endswith(quote.rstrip()) and len(quote) == 360:
                                # Drop the incomplete trailing activity from consideration.
                                activities = activities[:-1]
                            # Pick an informative, reasonably short entry and skip placeholder activities.
                            specific = next(
                                (
                                    v
                                    for v in activities
                                    if 2 < len(v) < 140 and v.casefold() not in {"n/a", "filing any work"}
                                ),
                                "",
                            )
                            # Add a specific activity only when this selection succeeded.
                            if specific:
                                # Quote that activity in the description alongside the permit identity.
                                description += f" Listed work includes “{specific}”."
                    # Append the source alias, title and relevant description to the answer.
                    lines.append(f"[{source['id']}] {title}. {description}")
                    # Retain the underlying exact passage for independent inspection.
                    citations.append({"id": source["id"], "quote": quote})
                    # Limit unspecified rule listings to one and cap the total citations at three.
                    if (kind == "rule" and not requested) or len(citations) >= 3:
                        # Stop processing further entries in this category when a limit is reached.
                        break
            # Check the overall citation limit before inspecting another category.
            if len(citations) >= 3:
                # Stop assembling citations once the total reaches three.
                break
        # Check whether a retained quotation actually comes from a permit.
        if any(s["kind"] == "permit" and any(c["id"] == s["id"] for c in citations) for s in sources):
            # Explain the need to compare the recorded location and scope.
            lines.append(
                "Compare each permit’s location and scope with this proposal before relying on it as precedent."
            )
        # Add the score-provenance reminder only when sources and a usable prediction exist.
        if lines and snapshot.get("component_status", {}).get("prediction") == "available":
            # Attribute the evidence and hearing probability to their respective components.
            lines.append(
                "These passages are evidence for the report. The hearing probability comes from the classifier."
            )
        # Assemble the source lines or make the lack of supporting material explicit.
        answer = "\n".join(lines) if lines else "This analysis has no matching saved source passage to cite."
    # Handle a request about the selected operating policy.
    elif intent == "mode":
        # Reuse the recorded mode explanation from the server.
        answer = _mode(snapshot)
    # Handle a request about the estimated review pathway.
    elif intent == "prediction":
        # Render the recorded numbers with the shared prediction formatter.
        answer = _prediction(snapshot)
    # Handle any remaining question whose answer cannot be grounded.
    else:
        # Explain which supported questions the linked analysis can answer.
        answer = "I could not verify an answer to that question from the saved analysis. Ask about its cited sources, recorded prediction, or details to check for the proposed work."  # noqa: E501
    # Return the revised answer and citations while preserving the original review metadata.
    return {**reply, "answer_origin": answer_origin, "citations": citations, "answer": answer}
