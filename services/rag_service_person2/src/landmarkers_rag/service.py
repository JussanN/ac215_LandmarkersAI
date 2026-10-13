"""Query -> retrieval -> Gemini prompt -> validated response -> saved trace."""
from __future__ import annotations
from copy import deepcopy
import hashlib
import time
from datetime import datetime, timezone
from uuid import uuid4

from . import __version__
from .config import Settings
from .embeddings import google_client
from .grounding import review_answer
from .schemas import Answer, Claim, QueryRequest
from .synthesis import SYSTEM_INSTRUCTION, GroundingError, build_prompt, generate_answer, validate_answer
from .tracing import write_trace
from .vector_store import Retriever


class RequestFailed(RuntimeError):
    def __init__(self, trace_id: str, code: str):
        self.trace_id, self.code = trace_id, code
        super().__init__(f"{code}; trace_id={trace_id}")


def property_screening(request: QueryRequest):
    """Attribute supplied lookup data without converting it into rule evidence."""
    prepared = request.property_context.get("prepared_proposal")
    if not isinstance(prepared, dict) or not prepared:
        return {"status": "unavailable", "source": None, "prepared_proposal": None}
    source = request.property_context.get("source", "user_supplied")
    return {
        "status": "supplied_unverified",
        "source": source if isinstance(source, str) else "user_supplied",
        "prepared_proposal": deepcopy(prepared),
    }


def model_screening(request: QueryRequest):
    if request.prediction is None:
        return {"status": "unavailable", "prediction": None,
                "explanation": "No Person 1 prediction was supplied. No probability or SHAP values were inferred."}
    p = request.prediction
    return {"status": "supplied_unverified", "prediction": p.model_dump(mode="json"),
            "explanation": (
                f"The supplied {p.model_version} model estimates Commission review at "
                f"{p.commission_probability:.2%}. Under {p.operating_mode}, its threshold is "
                f"{p.threshold:.6%} and its screening label is {p.predicted_pathway}. "
                "This estimates a review pathway, not approval, rejection, legal compliance or timing."
            ),
            "shap_status": "supplied_local_associations" if p.shap_factors else "unavailable",
            "shap_interpretation": "Signed raw-margin contributions; not calibrated probability changes or causes."}


class RAGService:
    def __init__(self, settings: Settings, retriever=None, client=None):
        self.settings, self._retriever, self.client = settings, retriever, client

    @property
    def retriever(self):
        if self._retriever is None:
            self._retriever = Retriever(self.settings)
        return self._retriever

    def close(self):
        if self.client is not None:
            self.client.close()
        if self._retriever is not None and hasattr(self._retriever, "embedder"):
            self._retriever.embedder.close()

    def run(self, request: QueryRequest, *, retrieve_only=False):
        start = time.perf_counter()
        trace_id = uuid4().hex
        trace = {"trace_id": trace_id, "timestamp": datetime.now(timezone.utc).isoformat(),
                 "schema_version": "1.0", "service_version": __version__,
                 "operation": "retrieve" if retrieve_only else "query",
                 "trace_mode": self.settings.trace_mode,
                 "query_sha256": hashlib.sha256(request.query.encode()).hexdigest(),
                 "synthesis_backend": self.settings.synthesis_backend,
                 "generation_model": self.settings.generative_model,
                 "llm_called": False}
        if self.settings.trace_mode == "full":
            trace["request"] = request.model_dump(mode="json")
        try:
            retrieval_started = time.perf_counter()
            hits = self.retriever.search(request.query, request.top_k_rules, request.top_k_permits)
            trace["retrieval_ms"] = round((time.perf_counter()-retrieval_started)*1000, 3)
            trace["index"] = self.retriever.manifest
            trace["retrieved_chunk_ids"] = [h.chunk_id for h in hits]
            if self.settings.trace_mode == "full":
                trace["retrieved_evidence"] = [h.model_dump(mode="json") for h in hits]
            usage, usage_by_stage, answer = {}, {}, None
            grounding_report = {"status": "not_run", "manual_review_required": True,
                                "semantic_verification": False, "scope": "automated_grounding_checks"}
            warnings = [
                "Nearest-neighbor similarity is not legal relevance or calibrated confidence.",
                "This source snapshot does not establish current or historical rule applicability.",
                "Citation checks do not establish that a passage supports a generated claim.",
            ]
            if any(h.is_fixture for h in hits):
                warnings.insert(0, "SYNTHETIC FIXTURE: fictional demonstration text, not NYC regulations.")
            if self.settings.embedding_backend == "hash":
                warnings.append("Hash embeddings are an offline wiring test, not Gemini or a semantic quality benchmark.")
            validation = "not_run_retrieval_only"
            if not retrieve_only:
                if not any(h.kind == "rule" for h in hits):
                    answer = Answer(status="insufficient_context", limitations=["No rule evidence was retrieved."])
                    validation = "abstained_no_rules"
                elif self.settings.synthesis_backend == "extractive":
                    answer = Answer(status="needs_information", claims=[
                        Claim(text=h.text, citations=[h.chunk_id], kind=h.kind if h.kind == "rule" else "precedent")
                        for h in hits], limitations=["Extractive mode only displays source text; Gemini was not called."])
                    # Full quotes may reference provisions absent from this retrieval. They
                    # are copied evidence, not generated claims subject to citation regex.
                    validation = "exact_quotes_only_no_generated_answer"
                else:
                    if any(h.is_fixture for h in hits):
                        raise ValueError("Gemini synthesis is disabled for synthetic fixture indexes")
                    prompt = build_prompt(request, hits)
                    trace["prompt_sha256"] = hashlib.sha256(prompt.encode()).hexdigest()
                    if self.settings.trace_mode == "full":
                        trace["system_instruction"] = SYSTEM_INSTRUCTION
                        trace["prompt"] = prompt
                    if self.client is None:
                        self.client = google_client(self.settings)
                    trace["llm_called"] = True
                    generation_started = time.perf_counter()
                    draft, generation_usage, raw = generate_answer(self.client, self.settings.generative_model, prompt)
                    trace["generation_ms"] = round((time.perf_counter()-generation_started)*1000, 3)
                    usage_by_stage["generation"] = generation_usage
                    usage = dict(generation_usage)
                    trace["usage"] = usage
                    trace["usage_by_stage"] = dict(usage_by_stage)
                    if self.settings.trace_mode == "full":
                        trace["raw_response"] = raw
                        trace["draft_answer"] = draft.model_dump(mode="json")
                    validate_answer(draft, hits)
                    review_started = time.perf_counter()
                    answer, grounding_report, grounding_audit, review_usage = review_answer(
                        self.client, self.settings.generative_model, request, draft, hits,
                    )
                    trace["grounding_review_ms"] = round((time.perf_counter()-review_started)*1000, 3)
                    usage_by_stage["grounding_review"] = review_usage
                    usage = {
                        key: sum(stage.get(key, 0) for stage in usage_by_stage.values())
                        for key in set().union(*(stage.keys() for stage in usage_by_stage.values()))
                    }
                    trace["usage"] = usage
                    trace["usage_by_stage"] = dict(usage_by_stage)
                    trace["grounding_review"] = grounding_report
                    if self.settings.trace_mode == "full":
                        trace["grounding_audit"] = grounding_audit
                    validate_answer(answer, hits)
                    review_status = grounding_report["status"]
                    validation = {
                        "passed": "automated_grounding_review_passed_human_review_required",
                        "filtered": "automated_grounding_review_filtered_human_review_required",
                        "not_run_empty": "grounding_review_skipped_no_generated_claims",
                    }.get(review_status, "automated_grounding_review_unavailable_claims_withheld")
                    if grounding_report.get("failure", {}).get("category") in {"protocol_invalid", "response_invalid"}:
                        validation = "automated_grounding_review_invalid_claims_withheld"
                    warnings.append("Automated grounding review can miss errors; retained claims still need human review.")
            trace["grounding_review"] = grounding_report
            trace["usage_by_stage"] = usage_by_stage
            response = {"trace_id": trace_id,
                        "status": "retrieved" if retrieve_only else answer.status,
                        "answer": answer.model_dump(mode="json") if answer else None,
                        "model_screening": model_screening(request),
                        "property_screening": property_screening(request),
                        "grounding_review": grounding_report,
                        "evidence": [h.model_dump(mode="json") for h in hits],
                        "validation": validation, "warnings": warnings, "usage": usage,
                        "usage_by_stage": usage_by_stage,
                        "llm_called": trace["llm_called"],
                        "latency_ms": round((time.perf_counter()-start)*1000, 3),
                        "versions": {"service": __version__, "index": self.retriever.manifest,
                                     "generation_model": self.settings.generative_model if trace["llm_called"] else None}}
            trace.update({"status": "success", "validation": validation, "usage": usage,
                          "latency_ms": response["latency_ms"]})
            if self.settings.trace_mode == "full":
                trace["response"] = response
        except Exception as exc:
            code = "grounding_validation_failed" if isinstance(exc, GroundingError) else "dependency_or_configuration_failed"
            trace.update({"status": "failed", "error_code": code, "error_type": type(exc).__name__,
                          "latency_ms": round((time.perf_counter()-start)*1000, 3)})
            write_trace(self.settings.data_dir / "traces", trace)
            # Provider exception strings can contain URLs/headers; keep them out of API/logs.
            raise RequestFailed(trace_id, code) from None
        write_trace(self.settings.data_dir / "traces", trace)
        return response
