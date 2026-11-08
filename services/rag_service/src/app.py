"""Serve the selected Chroma index and return explicit retrieval/generation failures."""  # Index construction remains an explicit preparation step.

from http.server import BaseHTTPRequestHandler, HTTPServer  # Keep the existing small HTTP service.
import json  # Decode requests and encode responses and manifests.
import os  # Read the configured port and optional Chroma server mode.
from src.config import CHROMA_DB_DIR, COLLECTION_NAME, GCP_LOCATION, GCP_PROJECT, GENERATIVE_MODEL, SYSTEM_INSTRUCTION  # Reuse the team's configuration and prompt.
from src.vector_db import get_chroma_collection  # Use one shared connection helper for serving.


def ready_collection():  # Open only an existing, nonempty collection and describe the selected artifact.
    collection = get_chroma_collection(require_existing=True)  # Never build an index or create a collection during serving.
    state = {"status": "ok", "service": "rag_service", "collection": COLLECTION_NAME, "count": collection.count()}  # Measure the live collection count.
    if not os.getenv("CHROMA_SERVER_HOST"):  # An embedded index carries its producer manifest beside the database directory.
        manifest = json.loads((CHROMA_DB_DIR.parent / "manifest.json").read_text(encoding="utf-8"))  # Read the manifest belonging to the selected index.
        if manifest.get("status") != "complete" or manifest.get("collection") != COLLECTION_NAME or manifest.get("counts", {}).get("total") != state["count"]:  # Check that database and manifest describe the same completed index.
            raise RuntimeError("Selected database count or collection does not match its completed index manifest")  # Fail clearly before generating any report.
        state.update(data_version=manifest["data_version"], index_build_id=manifest["index_build_id"])  # Expose the selected artifact identity for the integration check.
    return collection, state  # Return the measured readiness information and open collection.


def generate_report(prompt):  # Keep the existing Gemini call in one replaceable boundary for local unit tests.
    from google import genai  # Load the client only when a request actually needs generation.
    client = genai.Client(vertexai=True, project=GCP_PROJECT, location=GCP_LOCATION)  # Resolve runtime ADC using the configured project.
    response = client.models.generate_content(model=GENERATIVE_MODEL, contents=prompt, config=genai.types.GenerateContentConfig(system_instruction=SYSTEM_INSTRUCTION, temperature=0.0))  # Preserve the existing model and generation settings.
    if not isinstance(response.text, str) or not response.text.strip():  # Treat a missing model answer as an unsuccessful request.
        raise RuntimeError("Gemini returned no report text")  # Prevent a blank report from being presented as a successful result.
    return response.text  # Return the actual generated report.


class RagHandler(BaseHTTPRequestHandler):  # Preserve the HTTP interface expected by the orchestrator.
    def send_json(self, status, body):  # Send one complete JSON response with the intended HTTP status.
        encoded = json.dumps(body).encode("utf-8")  # Serialize the response before writing HTTP headers.
        self.send_response(status)  # Set success or failure explicitly.
        self.send_header("Content-Type", "application/json")  # Tell clients how to parse the body.
        self.send_header("Content-Length", str(len(encoded)))  # Describe the exact response size.
        self.end_headers()  # Finish the HTTP headers.
        self.wfile.write(encoded)  # Return the JSON body.

    def do_GET(self):  # Check index readiness without calling Gemini.
        if self.path not in ("/", "/health"):  # Keep the two existing readiness routes.
            self.send_json(404, {"error": "NOT_FOUND"})  # Report an unknown route.
            return  # Finish this request.
        try:  # Convert an unusable index into an explicit unavailable response.
            _, state = ready_collection()  # Verify the collection and its local manifest.
        except Exception as exc:  # Keep the underlying diagnosis in the service logs.
            print(f"[rag_service] Index readiness failed: {exc}", flush=True)  # Make the failure visible to the operator.
            self.send_json(503, {"error": "RAG_INDEX_UNAVAILABLE"})  # Do not report a healthy index after a failure.
            return  # Finish before sending a success response.
        self.send_json(200, state)  # Return the observed count and artifact identity.

    def do_POST(self):  # Retrieve context and generate a report for the orchestrator's request.
        if self.path not in ("/query", "/"):  # Support the orchestrator route and the earlier root-route client.
            self.send_json(404, {"error": "NOT_FOUND"})  # Reject an unsupported route.
            return  # Finish this request.
        try:  # Validate the request before opening the database or calling Gemini.
            length = int(self.headers.get("Content-Length", "0"))  # Read the declared body size.
            if not 0 < length <= 1024 * 1024:  # Require a nonempty body within the service's one-MiB request limit.
                raise ValueError("Expected a nonempty JSON request smaller than one MiB")  # Report an invalid request size.
            payload = json.loads(self.rfile.read(length))  # Decode the request JSON.
            if not isinstance(payload, dict):  # Require the documented JSON object shape.
                raise ValueError("Expected a JSON object")  # Reject lists and scalar values.
            query = payload.get("query", "")  # Read the user's proposed work or question.
            property_context = payload.get("property_context", {})  # Keep property context optional.
            prediction = payload.get("prediction", {})  # Keep the model prediction optional for a RAG-only smoke test.
            if not isinstance(query, str) or not query.strip() or not isinstance(property_context, dict) or not isinstance(prediction, dict):  # Validate the fields used below.
                raise ValueError("Expected a nonempty query and object-valued context and prediction")  # Avoid treating invalid input as a downstream service failure.
            probability = prediction.get("commission_probability")  # Distinguish an absent prediction from a measured zero probability.
            if probability is not None and (type(probability) not in (int, float) or not 0 <= probability <= 1):  # Require a valid numeric probability when supplied.
                raise ValueError("commission_probability must be a number from zero to one")  # Keep the prompt's probability representation meaningful.
        except (ValueError, UnicodeError) as exc:  # Handle malformed JSON, invalid fields, and invalid body sizes.
            self.send_json(400, {"error": "INVALID_REQUEST", "message": str(exc)})  # Give clients an actionable input error.
            return  # Finish before any retrieval or generation call.

        try:  # Retrieval must succeed before the model receives a prompt.
            collection, index_state = ready_collection()  # Open the completed selected index.
            rule_res = collection.query(query_texts=[query], n_results=2, where={"type": "rule"})  # Preserve the existing two-rule retrieval setting.
            permit_res = collection.query(query_texts=[query], n_results=2, where={"type": "permit"})  # Preserve the existing two-permit retrieval setting.
            rules = (rule_res.get("documents") or [[]])[0]  # Read the rule documents returned for this query.
            permits = (permit_res.get("documents") or [[]])[0]  # Read the permit documents returned for this query.
            if not rules and not permits:  # Avoid generating a report without any retrieved context.
                raise RuntimeError("The selected index returned no rule or permit context")  # Surface the missing context as a retrieval failure.
            retrieved_rules = "\n---\n".join(rules) if rules else "No rules found."  # Preserve the successful response's rule field.
            retrieved_permits = "\n---\n".join(permits) if permits else "No permits found."  # Preserve the successful response's permit field.
        except Exception as exc:  # Catch database, embedding, and readiness failures at the retrieval boundary.
            print(f"[rag_service] Retrieval failed: {exc}", flush=True)  # Keep the operator's diagnosis in logs.
            self.send_json(503, {"error": "RAG_RETRIEVAL_FAILED"})  # Tell the caller the report could not be produced.
            return  # Ensure Gemini is not called after failed retrieval.

        probability_text = "not supplied" if probability is None else f"{probability:.1%}"  # Avoid inventing a prediction for a RAG-only request.
        prompt_full = f"""
        You are an expert NYC Landmarks Preservation Commission (LPC) consultant.

        PROPERTY CONTEXT:
        {property_context}

        REVIEW PATHWAY PREDICTION:
        - Predicted Review Pathway: {prediction.get('predicted_pathway')}
        - Commission Hearing Probability: {probability_text}
        - Operating Mode: {prediction.get('operating_mode')}

        PROPOSED WORK:
        {query}

        RETRIEVED LPC RULES:
        {retrieved_rules}

        HISTORICAL PERMIT PRECEDENTS:
        {retrieved_permits}

        TASK: Provide a structured compliance report explaining the pathway decision and rule citations.
        """  # Preserve the existing prompt structure and retrieved-context content.
        try:  # Keep generation failure distinct from retrieval failure.
            report_text = generate_report(prompt_full)  # Make one Gemini request with the retrieved context.
        except Exception as exc:  # Handle provider errors and empty model answers.
            print(f"[rag_service] Generation failed: {exc}", flush=True)  # Retain the diagnostic in logs.
            self.send_json(502, {"error": "RAG_GENERATION_FAILED"})  # Do not encode a failed generation as a successful report.
            return  # Finish before sending a success response.
        reply = {"retrieved_rules": retrieved_rules, "retrieved_permits": retrieved_permits, "report": report_text, "index": index_state, "listen_port": self.server.server_address[1], "sender_port": self.client_address[1]}  # Preserve existing success fields and add the selected index identity.
        self.send_json(200, reply)  # Report success only after retrieval and generation both finish.


def main():  # Start the server only when the module is executed directly.
    _, state = ready_collection()  # Fail at startup if the selected index cannot be used.
    port = int(os.environ.get("PORT", "8001"))  # Preserve the existing internal port setting.
    print(f"[rag_service] Ready: {json.dumps(state, sort_keys=True)}", flush=True)  # Record the loaded artifact identity for review.
    with HTTPServer(("", port), RagHandler) as server:  # Release the listening socket when the process exits.
        server.serve_forever()  # Process requests using the existing small HTTP server.


if __name__ == "__main__":  # Keep imports safe for the focused behavior tests.
    main()  # Run the actual service entry point.
