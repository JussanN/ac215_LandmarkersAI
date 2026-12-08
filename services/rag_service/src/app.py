"""Serve the selected Chroma index and return explicit retrieval/generation failures."""  # Index construction remains an explicit preparation step.  # noqa: E501

# The service accepts JSON over HTTP and uses the configured collection for lookup.
from http.server import BaseHTTPRequestHandler, HTTPServer  # Keep the existing small HTTP service.
import json  # Decode requests and encode responses and manifests.
import os  # Read the configured port and optional Chroma server mode.
from pathlib import Path  # Read the selected producer manifest for HTTP serving.
from src.config import (
    CHROMA_DB_DIR,
    COLLECTION_NAME,
    GCP_LOCATION,
    GCP_PROJECT,
    GENERATIVE_MODEL,
    SYSTEM_INSTRUCTION,
)  # Reuse the team's configuration and prompt.
from src.vector_db import get_chroma_collection  # Use one shared connection helper for serving.


# Readiness identifies the selected index and cross-checks its metadata before serving evidence.
def ready_collection():  # Check the live collection against the selected producer manifest.
    collection = get_chroma_collection(require_existing=True)  # Never create or rebuild data while serving a request.
    http_mode = bool(
        os.getenv("CHROMA_SERVER_HOST", "").strip()
    )  # Distinguish the database protocol from the application's own HTTP port.
    state = {
        "status": "ok",
        "service": "rag_service",
        "collection": COLLECTION_NAME,
        "count": collection.count(),
        "connection_mode": "http" if http_mode else "embedded",
    }  # Report an observed record count and the actual selected client mode.
    # Decide which producer manifest describes the collection the client has opened.
    manifest_setting = os.getenv(
        "CHROMA_INDEX_MANIFEST", ""
    ).strip()  # An HTTP caller receives its selected producer manifest as a small read-only file.
    if (
        http_mode and os.getenv("CHROMA_REQUIRE_HTTP") == "1" and not manifest_setting
    ):  # Require an explicit artifact selection in the new server workflow.
        raise RuntimeError(
            "Strict HTTP serving requires CHROMA_INDEX_MANIFEST"
        )  # Avoid presenting an unidentified remote collection as the verified snapshot.
    manifest_path = (
        Path(manifest_setting) if manifest_setting else (None if http_mode else CHROMA_DB_DIR.parent / "manifest.json")
    )  # Preserve the previous adjacent manifest for embedded mode.
    if manifest_path is not None:  # Validate producer metadata whenever this serving configuration selects it.
        manifest = json.loads(
            manifest_path.read_text(encoding="utf-8")
        )  # Read only the small producer manifest, not the database files.
        if (
            manifest.get("status") != "complete"
            or manifest.get("collection") != COLLECTION_NAME
            or manifest.get("counts", {}).get("total") != state["count"]
        ):  # Compare the claimed artifact with the observed collection and count.
            raise RuntimeError(
                "Selected database count or collection does not match its completed index manifest"
            )  # Preserve the established readiness failure contract.
        # An external Chroma server also needs the embedding model and vector width expected by the query client.
        if http_mode:  # Apply the new HTTP handoff's exact embedding and format expectations.
            embedding = manifest.get("embedding", {})  # Read how the stored document vectors were created.
            if (
                manifest.get("chroma_version") != "1.5.9"
                or embedding.get("model") != "all-MiniLM-L6-v2"
                or embedding.get("dimension") != 384
            ):  # The HTTP query client must match the snapshot's vector space.
                raise RuntimeError(
                    "HTTP manifest must describe Chroma 1.5.9 and all-MiniLM-L6-v2 with 384 dimensions"
                )  # Reject an incompatible snapshot selection before querying.
        state.update(
            data_version=manifest["data_version"], index_build_id=manifest["index_build_id"]
        )  # Identify the configured source and build for integration evidence.
        state["manifest_check"] = (
            "configured_manifest_and_live_count"  # This check alone does not attest every remote database byte.
        )
    if os.getenv("LANDMARKERS_DEPLOYMENT") == "kubernetes":
        receipt_path = CHROMA_DB_DIR.parent.parent / "restore-receipt.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if (
            not manifest_setting
            or state.get("index_build_id") != os.environ["RAG_EXPECTED_INDEX_BUILD_ID"]
            or receipt.get("index_build_id") != state["index_build_id"]
            or receipt.get("manifest")
            != {
                "uri": os.environ["RAG_MANIFEST_URI"],
                "generation": int(os.environ["RAG_MANIFEST_GENERATION"]),
            }
            or receipt.get("snapshot", {}).get("sha256") != os.environ["RAG_EXPECTED_SNAPSHOT_SHA256"]
        ):
            raise RuntimeError("Restored RAG index does not match the pinned release")
    return collection, state  # Return the collection for the request's retrieval step.


# Zip each document with its available provenance fields for downstream evidence cards.
def result_matches(result):  # Keep traceable Chroma IDs and source metadata alongside the existing text fields.
    documents = (result.get("documents") or [[]])[0]  # Read the first query's returned document text.
    identifiers = (result.get("ids") or [[]])[0]  # Read the server's identifiers when supplied.
    metadata = (result.get("metadatas") or [[]])[0]  # Read source metadata needed for citations and inspection.
    distances = (result.get("distances") or [[]])[0]  # Retain raw distances without inventing a confidence score.
    matches = []  # Build one explicit record per returned document.
    for position, document in enumerate(documents):  # Preserve the database's similarity ordering.
        matches.append(
            {
                "id": identifiers[position] if position < len(identifiers) else None,
                "document": document,
                "metadata": metadata[position] if position < len(metadata) else None,
                "distance": distances[position] if position < len(distances) else None,
            }
        )  # Use null for absent optional result fields.
    return matches  # Allow a downstream Gemini component to use the actual retrieved evidence.


# This boundary concentrates the cloud generation call after retrieval has supplied its sources.
def generate_report(prompt):  # Keep the existing Gemini call in one replaceable boundary for local unit tests.
    from google import genai  # Load the client only when a request actually needs generation.

    client = genai.Client(
        vertexai=True, project=GCP_PROJECT, location=GCP_LOCATION
    )  # Resolve runtime ADC using the configured project.
    response = client.models.generate_content(
        model=GENERATIVE_MODEL,
        contents=prompt,
        config=genai.types.GenerateContentConfig(system_instruction=SYSTEM_INSTRUCTION, temperature=0.0),
    )  # Preserve the existing model and generation settings.
    if (
        not isinstance(response.text, str) or not response.text.strip()
    ):  # Treat a missing model answer as an unsuccessful request.
        raise RuntimeError(
            "Gemini returned no report text"
        )  # Prevent a blank report from being presented as a successful result.
    return response.text  # Return the actual generated report.


# Dispatch readiness, retrieval-only and report requests through the standard-library HTTP server.
class RagHandler(BaseHTTPRequestHandler):  # Preserve the HTTP interface expected by the orchestrator.
    # Headers and body are written together so clients can decode both success and failure responses.
    def send_json(self, status, body):  # Send one complete JSON response with the intended HTTP status.
        encoded = json.dumps(body).encode("utf-8")  # Serialize the response before writing HTTP headers.
        self.send_response(status)  # Set success or failure explicitly.
        self.send_header("Content-Type", "application/json")  # Tell clients how to parse the body.
        self.send_header("Content-Length", str(len(encoded)))  # Describe the exact response size.
        self.end_headers()  # Finish the HTTP headers.
        self.wfile.write(encoded)  # Return the JSON body.

    # Readiness exercises the database connection and manifest checks independently of report generation.
    def do_GET(self):  # Check index readiness without calling Gemini.
        if self.path == "/livez":
            self.send_json(200, {"status": "ok", "service": "rag_service"})
            return
        if self.path not in ("/", "/health", "/readyz"):  # Keep the existing readiness routes.
            self.send_json(404, {"error": "NOT_FOUND"})  # Report an unknown route.
            return  # Finish this request.
        try:  # Convert an unusable index into an explicit unavailable response.
            _, state = ready_collection()  # Verify the collection and its local manifest.
        except Exception as exc:  # Keep the underlying diagnosis in the service logs.
            print(
                f"[rag_service] Index readiness failed: {exc}", flush=True
            )  # Make the failure visible to the operator.
            self.send_json(503, {"error": "RAG_INDEX_UNAVAILABLE"})  # Do not report a healthy index after a failure.
            return  # Finish before sending a success response.
        self.send_json(200, state)  # Return the observed count and artifact identity.

    # POST has three phases: validate input, retrieve sources, then optionally synthesize a report.
    def do_POST(self):  # Return retrieval-only context or preserve the existing retrieve-and-generate route.
        if self.path not in (
            "/query",
            "/",
            "/retrieve",
        ):  # Add retrieval-only integration while preserving both earlier generation routes.
            self.send_json(404, {"error": "NOT_FOUND"})  # Reject an unsupported route.
            return  # Finish this request.
        try:  # Validate the request before opening the database or calling Gemini.
            # Validate the expected request shape before spending database or provider resources.
            length = int(self.headers.get("Content-Length", "0"))  # Read the declared body size.
            if not 0 < length <= 1024 * 1024:  # Require a nonempty body within the service's one-MiB request limit.
                raise ValueError(
                    "Expected a nonempty JSON request smaller than one MiB"
                )  # Report an invalid request size.
            payload = json.loads(self.rfile.read(length))  # Decode the request JSON.
            if not isinstance(payload, dict):  # Require the documented JSON object shape.
                raise ValueError("Expected a JSON object")  # Reject lists and scalar values.
            query = payload.get("query", "")  # Read the user's proposed work or question.
            property_context = payload.get("property_context", {})  # Keep property context optional.
            prediction = payload.get("prediction", {})  # Keep the model prediction optional for a RAG-only smoke test.
            if (
                not isinstance(query, str)
                or not query.strip()
                or not isinstance(property_context, dict)
                or not isinstance(prediction, dict)
            ):  # Validate the fields used below.
                raise ValueError(
                    "Expected a nonempty query and object-valued context and prediction"
                )  # Avoid treating invalid input as a downstream service failure.
            probability = prediction.get(
                "commission_probability"
            )  # Distinguish an absent prediction from a measured zero probability.
            if probability is not None and (
                type(probability) not in (int, float) or not 0 <= probability <= 1
            ):  # Require a valid numeric probability when supplied.
                raise ValueError(
                    "commission_probability must be a number from zero to one"
                )  # Keep the prompt's probability representation meaningful.
        except (ValueError, UnicodeError) as exc:  # Handle malformed JSON, invalid fields, and invalid body sizes.
            self.send_json(
                400, {"error": "INVALID_REQUEST", "message": str(exc)}
            )  # Give clients an actionable input error.
            return  # Finish before any retrieval or generation call.

        # Retrieve rule and permit records independently, retaining the rankings for the same proposal.
        try:  # Retrieval must succeed before the model receives a prompt.
            collection, index_state = ready_collection()  # Open the completed selected index.
            rule_res = collection.query(
                query_texts=[query],
                n_results=2,
                where={"type": "rule"},
                include=["documents", "metadatas", "distances"],
            )  # Preserve the existing two-rule retrieval setting.
            permit_res = collection.query(
                query_texts=[query],
                n_results=2,
                where={"type": "permit"},
                include=["documents", "metadatas", "distances"],
            )  # Preserve the existing two-permit retrieval setting.
            rules = (rule_res.get("documents") or [[]])[0]  # Read the rule documents returned for this query.
            permits = (permit_res.get("documents") or [[]])[0]  # Read the permit documents returned for this query.
            if not rules and not permits:  # Avoid generating a report without any retrieved context.
                raise RuntimeError(
                    "The selected index returned no rule or permit context"
                )  # Surface the missing context as a retrieval failure.
            retrieved_rules = (
                "\n---\n".join(rules) if rules else "No rules found."
            )  # Preserve the successful response's rule field.
            retrieved_permits = (
                "\n---\n".join(permits) if permits else "No permits found."
            )  # Preserve the successful response's permit field.
        except Exception as exc:  # Catch database, embedding, and readiness failures at the retrieval boundary.
            print(f"[rag_service] Retrieval failed: {exc}", flush=True)  # Keep the operator's diagnosis in logs.
            self.send_json(
                503,
                {
                    "error": "RAG_RETRIEVAL_FAILED",
                    "retrieval_status": "unavailable",
                    "report_status": "failed",
                    "generation_performed": False,
                },
            )  # Tell the caller the report could not be produced.
            return  # Ensure Gemini is not called after failed retrieval.

        # Build the structured evidence response before deciding whether to request report generation.
        matches = {
            "rule": result_matches(rule_res),
            "permit": result_matches(permit_res),
        }  # Preserve IDs, documents, source metadata, and distances for both source types.
        # Mark retrieval partial when only one of the two evidence types was found.
        retrieval_status = "available" if rules and permits else "partial"
        if (
            self.path == "/retrieve"
        ):  # Nick's separate Gemini component can consume context without invoking generation here.
            self.send_json(
                200,
                {
                    "retrieved_rules": retrieved_rules,
                    "retrieved_permits": retrieved_permits,
                    "matches": matches,
                    "index": index_state,
                    "retrieval_status": retrieval_status,
                    "report_status": "skipped",
                    "generation_performed": False,
                },
            )  # Report retrieval success and explicitly identify its scope.
            return  # Guarantee that /retrieve never reaches generate_report below.

        # Start the query reply with evidence and a skipped-generation status until a report exists.
        reply = {
            # Keep the joined rule excerpts for clients that consume the text response.
            "retrieved_rules": retrieved_rules,
            # Keep the joined historical permit excerpts for the same text interface.
            "retrieved_permits": retrieved_permits,
            # Include individual rule and permit matches so the UI can show their citations.
            "matches": matches,
            # Identify the active Chroma collection and snapshot alongside the evidence.
            "index": index_state,
            # Carry the observed availability of rule and permit evidence into the response.
            "retrieval_status": retrieval_status,
            # Start with a skipped report so a later return can still deliver evidence without generated prose.
            "report_status": "skipped",
            # Start with generation incomplete. Success is recorded only after the model returns a usable report.
            "generation_performed": False,
            # Record the local service port observed by the request handler.
            "listen_port": self.server.server_address[1],
            # Record the network peer’s source port for request diagnostics.
            "sender_port": self.client_address[1],
            # Finish assembling the fields shared by skipped and generated reports.
        }
        # Read the pathway label supplied by the classifier for this proposal.
        pathway = prediction.get("predicted_pathway")
        # Normalize the model status string before checking its failure marker.
        failed = str(prediction.get("model_status", "")).strip().upper() == "FAILED"
        # Guard the prompt against missing or failed classifier output while preserving all retrieved records.
        if (
            # Skip generation if there is no hearing probability to report.
            probability is None
            # Require a text pathway label to describe the classification in the report.
            or not isinstance(pathway, str)
            # Treat an empty or whitespace-only label as missing.
            or not pathway.strip()
            # Treat the classifier’s UNKNOWN sentinel as an unavailable pathway.
            or pathway.strip().upper() == "UNKNOWN"
            # Skip generation when the classifier explicitly reported a failed status.
            or failed
            # Also skip generation when the predictor attached an error message.
            or prediction.get("error")
            # Enter the evidence-only response branch if any of the preceding conditions holds.
        ):
            # Keep retrieval evidence available without asking Gemini to infer a missing prediction.
            # Explain the unavailable prediction while directing the reader to the retrieved records.
            reply["report"] = "Prediction unavailable. See the retrieved LPC rules and permit precedents."
            # Deliver the evidence and skipped report as a completed HTTP response.
            self.send_json(200, reply)
            # End the request before calling the cloud model.
            return

        # Render the classifier probability as a percentage with one decimal place for the report prompt.
        probability_text = f"{probability:.1%}"
        # Build a single prompt using this request’s property, prediction, proposal and sources.
        # The lines below describe the content in order; the literal is kept intact because Gemini receives it verbatim.
        # Opening: Start the interpolated instruction string.
        # Role: Ask the model to write in the role of an NYC preservation consultant.
        # Property heading: Introduce the resolved property metadata.
        # Property value: Insert the property context from this request.
        # Prediction heading: Introduce the existing classifier result.
        # Pathway field: Insert the classifier’s predicted review route.
        # Probability field: Insert the formatted hearing probability.
        # Operating-mode field: Include the classifier policy that produced the result.
        # Proposed-work heading: Introduce the applicant’s scope of work.
        # Proposed-work value: Preserve the complete proposal text, including façade details.
        # Rules heading: Label the retrieved rule text as the regulatory evidence.
        # Rules value: Insert the passages the local index returned for this query.
        # Precedents heading: Label historical permits separately from rules.
        # Precedents value: Insert the permit passages retrieved for this proposal.
        # Task: Ask for a structured report tying the pathway explanation to rule citations.
        # Closing: End the string. The intervening blank lines visually separate prompt sections.
        prompt_full = f"""
        You are an expert NYC Landmarks Preservation Commission (LPC) consultant.

        PROPERTY CONTEXT:
        {property_context}

        REVIEW PATHWAY PREDICTION:
        - Predicted Review Pathway: {pathway}
        - Commission Hearing Probability: {probability_text}
        - Operating Mode: {prediction.get("operating_mode")}

        PROPOSED WORK:
        {query}

        RETRIEVED LPC RULES:
        {retrieved_rules}

        HISTORICAL PERMIT PRECEDENTS:
        {retrieved_permits}

        TASK: Provide a structured compliance report explaining the pathway decision and rule citations.
        """  # Preserve the existing prompt structure and retrieved-context content.
        # Generate the report after the prediction and retrieval checks, preserving evidence on failure.
        try:  # Keep generation failure distinct from retrieval failure.
            report_text = generate_report(prompt_full)  # Make one Gemini request with the retrieved context.
        except Exception as exc:  # Handle provider errors and empty model answers.
            print(f"[rag_service] Generation failed: {exc}", flush=True)  # Retain the diagnostic in logs.
            # Record the provider failure and failed report status alongside the retrieved records.
            reply.update(error="RAG_GENERATION_FAILED", report_status="failed")
            self.send_json(502, reply)  # Keep retrieved evidence available after a generation failure.
            return  # Finish before sending a success response.
        # Attach the usable report text returned by the generation step.
        reply["report"] = report_text
        # Record the completed generation so the client can distinguish a report from an evidence-only reply.
        reply.update(report_status="generated", generation_performed=True)
        self.send_json(200, reply)  # Report success only after retrieval and generation both finish.


# Validate the database at startup and keep accepting requests on the configured port.
def main():  # Start the server only when the module is executed directly.
    _, state = ready_collection()  # Fail at startup if the selected index cannot be used.
    port = int(os.environ.get("PORT", "8001"))  # Preserve the existing internal port setting.
    print(
        f"[rag_service] Ready: {json.dumps(state, sort_keys=True)}", flush=True
    )  # Record the loaded artifact identity for review.
    with HTTPServer(("", port), RagHandler) as server:  # Release the listening socket when the process exits.
        server.serve_forever()  # Process requests using the existing small HTTP server.


# Run the HTTP server when this module is invoked as the process entry point.
if __name__ == "__main__":  # Keep imports safe for the focused behavior tests.
    main()  # Run the actual service entry point.
