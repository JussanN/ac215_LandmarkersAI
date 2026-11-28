# Document the loopback HTTP integration and identify the synthetic dependencies in this module.
# Explain which downstream services are simulated for repeatable offline testing.
# Keep FastAPI input validation and gateway behavior within the real test boundary.
# Include RAG HTTP handling and response serialization in the integration check.
# End the module's contract description before importing its test harness.
"""Exercise the real gateway route and RAG HTTP handler with provider doubles.

The resolver reply, prepared data, Chroma collection, Vertex result, and Gemini
answer are synthetic test fixtures. FastAPI validation, gateway logic, HTTP
requests, RAG request handling, and JSON serialization use production code.
"""

# Duplicate the nested saved response so changes remain local to one test.
from copy import deepcopy

# Serve real HTTP requests on a temporary loopback port.
from http.server import HTTPServer

# Run the local fixture HTTP server beside the synchronous gateway client.
from threading import Thread

# Represent SDK objects using lightweight attributes without contacting a provider.
from types import SimpleNamespace

# Provide test discovery, lifecycle hooks and assertions.
import unittest

# Replace provider calls or configuration temporarily and record how the service uses them.
from unittest.mock import Mock, patch

# Exercise the FastAPI routes with their real input validation.
from fastapi.testclient import TestClient

# Use the gateway HTTP client types to emulate responses and connection failures.
import requests

# Test orchestration through the actual service module.
from services.orchestrator import app as gateway

# Reuse the production RAG request handler at the local HTTP boundary.
from src import app as rag


# Build the prepared proposal that the synthetic resolver and feature pipeline agree on.
PROPOSAL = {
    # Group the normalized property identifiers used across downstream requests.
    "property": {
        # Retain the user's spelling to test input versus resolved-address handling.
        "input_address": "17 King Street, New York, NY",
        # Supply the canonical address used downstream in the report prompt.
        "resolved_address": "17 KING STREET",
        # Identify the borough for this synthetic King Street property.
        "borough": "MANHATTAN",
        # Supply the fixture tax block as text as the pipeline expects.
        "block": "520",
        # Pair that block with the fixture tax lot.
        "lot": "40",
        # Use the combined borough-block-lot identifier for the lookup.
        "bbl": "1005200040",
        # Finish the resolved property's address and tax identifiers.
    },
    # Describe how the synthetic property matched an LPC record.
    "lookup": {
        # Mark BBL as the match method used by this fixture.
        "method": "BBL",
        # Represent a positive landmarks-dataset match.
        "lpc_match_found": True,
        # Link exactly one record to this synthetic lookup.
        "matching_record_count": 1,
        # Give the matched property an example district designation.
        "designation_types": ["HISTORIC_DISTRICT"],
        # Supply a fictional district name to keep the test self-contained.
        "designation_names": ["Fixture historic district"],
        # Finish the synthetic lookup metadata accompanying the property.
    },
    # Put a recognizable window-replacement token in the prepared model instance.
    "model_inputs": {"feature_work_tokens": "WINDOW_REPLACEMENT"},
    # Complete the independent preparation fixture returned by the gateway double.
}
# Define a browser-facing request using the same King Street address.
REQUEST = {
    # Carry the user-entered address into the public analyze route.
    "address": "17 King Street, New York, NY",
    # Describe the change from existing wooden windows to aluminum replacements.
    "proposed_work": "Replace existing wood windows with aluminum windows",
    # Request the standard operating policy for the fixture.
    "operating_mode": "standard",
    # Finish the minimal analysis request accepted by FastAPI.
}
# Give the model stub a complete decision with a probability and threshold.
PREDICTION = {
    # Provide the raw fractional score whose rounded percentage appears in the RAG prompt.
    "commission_probability": 0.006671603612091908,
    # Use the expected staff pathway because the score falls below the threshold.
    "predicted_pathway": "STAFF",
    # Preserve the model's threshold with enough precision to catch accidental rewriting.
    "threshold": 0.03102590674256369,
    # Complete the returned prediction instance.
}


# Run the production RAG handler while supplying a deterministic resolver and optional RAG failure.
class QuietHandler(rag.RagHandler):
    # Document which parts of this HTTP handler are real and which are replaced by fixture data.
    """Keep RAG handling real and supply only a synthetic resolver boundary."""

    # Override the HTTP handler's default per-request diagnostic output.
    def log_message(self, format, *args):
        # Keep passing loopback test runs quiet.
        pass

    # Dispatch resolver requests, injected retrieval responses and the real RAG request handler.
    def do_POST(self):
        # Handle property resolution locally so the contract test needs no production data.
        if self.path == "/resolve":
            # Consume the resolver request body before returning its deterministic reply.
            self.rfile.read(int(self.headers["Content-Length"]))
            # Return HTTP success with the shape expected from the resolver.
            self.send_json(
                200,
                {
                    # Reuse the canonical property metadata in the prepared fixture.
                    **PROPOSAL["property"],
                    # Include the resolver-specific normalized address field.
                    "normalized_address": "17 KING STREET",
                    "status": "resolved",
                    # Complete serialization of the deterministic resolver response.
                },
            )
            # Stop dispatch after serving the synthetic property route.
            return
        # Honor explicit RAG overrides used to exercise older and broken response shapes.
        if self.server.rag_override is not None:
            # Drain the incoming retrieval body before writing the injected response.
            self.rfile.read(int(self.headers["Content-Length"]))
            # Extract the controlled HTTP status and body installed for this case.
            status, body = self.server.rag_override
            # Send the override through the same JSON response helper as the real handler.
            self.send_json(status, body)
            # Finish the override without executing production retrieval.
            return
        # For ordinary retrieval calls, delegate to the actual application's POST handler.
        super().do_POST()


# Exercise the gateway and RAG together over loopback HTTP with model and data dependencies replaced.
class ApiContractTests(unittest.TestCase):
    # Set up isolated model, search and text-generation dependencies and an actual loopback HTTP boundary.
    def setUp(self):
        # Seed the minimal corpus with one excerpt for each expected retrieval type.
        self.documents = {
            # Model a rule excerpt without quoting actual regulations.
            "rule": ["Synthetic rule excerpt used only by automated tests."],
            # Provide an independent historical permit for joint-retrieval coverage.
            "permit": ["Synthetic permit excerpt used only by automated tests."],
            # Finish the two-document test corpus.
        }
        # Create a stand-in for the active Chroma collection.
        self.collection = Mock()
        # Route every collection search through the test's filtered document callback.
        self.collection.query.side_effect = self.query
        # Supply index metadata that can be compared end to end in API responses.
        self.index = {
            # Report that the fixture collection is ready.
            "status": "ok",
            # Use the configured collection name seen by real callers.
            "collection": "nyc_landmarks",
            # Match the total number of synthetic permits and rules supplied above.
            "count": 2,
            # Tag the data fixture separately from the current production release.
            "data_version": "fixture-m4",
            # Give the index build its own observable provenance identifier.
            "index_build_id": "fixture-build",
            # Finish the index-readiness and provenance record.
        }
        # Use in-process provider doubles behind the real gateway and RAG HTTP boundary.
        # Override just the retrieval dependency responsible for loading the local index.
        self.ready = self.enterContext(
            patch.object(
                # Return the synthetic collection and its metadata as a matched pair.
                rag,
                "ready_collection",
                return_value=(self.collection, self.index),
                # Keep the collection hook installed through this test's cleanup.
            )
        )
        # Intercept report generation while observing the actual prompt passed by RAG.
        self.generate = self.enterContext(
            patch.object(
                # Return known report text so successful synthesis can be checked over HTTP.
                rag,
                "generate_report",
                return_value="Synthetic generated report.",
                # Retain the tracked generator for prompt and call-count assertions.
            )
        )
        # Replace preparation upstream of inference with deterministic model inputs.
        self.prepare = self.enterContext(
            patch.object(
                # Return a private copy to keep this test's fixture independent.
                gateway,
                "prepare_proposal",
                return_value=deepcopy(PROPOSAL),
                # Track preparation calls so input-validation cases can assert they were skipped.
            )
        )
        # Create a Vertex endpoint stand-in for successful and failing score scenarios.
        self.endpoint = Mock()
        # Use the prediction attribute expected by the production SDK adapter.
        self.endpoint.predict.return_value = SimpleNamespace(
            # Return one independent copy of the fixture decision for one input instance.
            predictions=[deepcopy(PREDICTION)],
            # Complete the default Vertex response used by success cases.
        )
        # Intercept endpoint lookup while preserving the production scoring logic.
        self.vertex = self.enterContext(
            patch.object(
                # Return the controllable endpoint double to the actual gateway pipeline.
                gateway,
                "get_vertex_endpoint",
                return_value=self.endpoint,
                # Keep lookup observable in tests for errors before model inference.
            )
        )
        # Make unexpected token acquisition on local HTTP immediately visible.
        self.token = self.enterContext(
            patch.object(
                # Fail if any loopback service request asks Google for an identity token.
                gateway,
                "get_id_token",
                side_effect=AssertionError("Local HTTP needs no token"),
                # Retain the tracked token function to verify the local authentication contract.
            )
        )
        # Connect both service URLs to a single temporary server before constructing the FastAPI client.
        # Start an HTTP server on an OS-assigned loopback port using the real RAG route wrapper.
        self.server = HTTPServer(("127.0.0.1", 0), QuietHandler)
        # Default to production RAG request handling until a test injects a reply.
        self.server.rag_override = None
        # Keep the fixture server responsive while FastAPI runs in the test thread.
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        # Begin accepting resolver and retrieval requests on the temporary port.
        self.thread.start()
        # Guarantee socket and thread cleanup even if an assertion fails.
        self.addCleanup(self.stop_server)
        # Construct the service origin from the port actually assigned by the OS.
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"
        # Send gateway address resolution through the temporary HTTP server.
        self.enterContext(patch.object(gateway, "PROPERTY_RESOLVER_URL", self.base_url + "/resolve"))
        # Route gateway retrieval requests through the same loopback server.
        self.enterContext(patch.object(gateway, "RAG_SERVICE_URL", self.base_url + "/query"))
        # Exercise the real FastAPI request validation and analyze handler.
        self.client = self.enterContext(TestClient(gateway.app))

    # Shut down the temporary server and join its worker before the next test.
    def stop_server(self):
        # Stop HTTP request processing cleanly.
        self.server.shutdown()
        # Release the bound socket after the server loop stops.
        self.server.server_close()
        # Bound the time spent waiting for the serving thread to finish.
        self.thread.join(timeout=5)

    # Emulate Chroma's response nesting for a single filtered query.
    def query(self, **kwargs):
        # Honor the real handler's filter separating rules and permits.
        kind = kwargs["where"]["type"]
        # Choose the fixture documents matching the requested source type.
        documents = self.documents[kind]
        # Build the aligned document, ID, metadata and distance lists expected by RAG.
        return {
            # Preserve Chroma's one-query outer list around document text.
            "documents": [documents],
            # Generate stable IDs containing the source type and ordinal.
            "ids": [[f"fixture-{kind}-{i}" for i in range(len(documents))]],
            # Pair each match with its kind and synthetic provenance.
            "metadatas": [[{"type": kind, "source": "synthetic-test"} for _ in documents]],
            # Supply one deterministic embedding distance per returned document.
            "distances": [[0.25 for _ in documents]],
            # Finish the single-query response consumed by the production handler.
        }

    # Send one valid proposal through the public route and parse its complete result.
    def analyze(self):
        # Submit the same case across tests to isolate the effect of each injected failure.
        response = self.client.post("/analyze", json=REQUEST)
        # Expect HTTP 200 (successful handling) for response.
        self.assertEqual(response.status_code, 200, response.text)
        # Return the parsed body so callers can inspect component-level status.
        return response.json()

    # Success runs gateway to rag over http and preserves citations.
    def test_success_runs_gateway_to_rag_over_http_and_preserves_citations(self):
        # Run the healthy path end to end across the loopback service boundary.
        body = self.analyze()
        # Verify each component independently of the envelope's HTTP success.
        self.assertEqual(
            body["component_status"],
            {
                # Expect a usable prediction, returned evidence and a generated report.
                "prediction": "available",
                "retrieval": "available",
                "report": "generated",
                # Finish the normal-response status contract.
            },
        )
        # Check that orchestrator response.warnings is empty for this case.
        self.assertEqual(body["warnings"], [])
        # Compare orchestrator response.report with the expected value "Synthetic generated report.".
        self.assertEqual(body["report"], "Synthetic generated report.")
        # Follow source content and identifiers through retrieval, then inspect the downstream synthesis prompt.
        # Extract the actual retrieved evidence for quote, ID and provenance checks.
        evidence = body["retrieved_evidence"]
        # Compare evidence.rules with the expected value fixture passages.rule[0].
        self.assertEqual(evidence["rules"], self.documents["rule"][0])
        # Compare evidence.matches.permit[0].id with the expected value "fixture-permit-0".
        self.assertEqual(evidence["matches"]["permit"][0]["id"], "fixture-permit-0")
        # Compare evidence.index with the expected value loaded index metadata.
        self.assertEqual(evidence["index"], self.index)
        # Require exactly one invocation of model endpoint.predict with instances=[PROPOSAL["model_inputs"]].
        self.endpoint.predict.assert_called_once_with(instances=[PROPOSAL["model_inputs"]])
        # Verify the identity token lookup was never invoked in this path.
        self.token.assert_not_called()
        # Check that the report generator ran exactly once.
        self.generate.assert_called_once()
        # Read the prompt passed by the actual RAG handler to report generation.
        prompt = self.generate.call_args.args[0]
        # Look for "17 KING STREET" in prompt.
        self.assertIn("17 KING STREET", prompt)
        # Look for "0.7%" in prompt.
        self.assertIn("0.7%", prompt)
        # Look for fixture passages.rule[0] in prompt.
        self.assertIn(self.documents["rule"][0], prompt)

    # Vertex failure keeps evidence and skips generation.
    def test_vertex_failure_keeps_evidence_and_skips_generation(self):
        # Make model inference fail while leaving retrieval responsive.
        self.endpoint.predict.side_effect = RuntimeError("Synthetic endpoint outage")
        # Analyze the request to observe how the model failure reaches the public response.
        body = self.analyze()
        # Check each component in the degraded analysis.
        self.assertEqual(
            body["component_status"],
            {
                # Preserve retrieved evidence and skip the report that requires a prediction.
                "prediction": "unavailable",
                "retrieval": "available",
                "report": "skipped",
                # Complete the checks on the model-outage status mapping.
            },
        )
        # Verify that source evidence remains usable and that the unavailable score never reaches synthesis.
        # Both prediction and report warnings should identify their unavailable states.
        self.assertEqual(set(body["warnings"]), {"PREDICTION_UNAVAILABLE", "REPORT_SKIPPED"})
        # Require a truthy value for orchestrator response.retrieved_evidence.matches.rule.
        self.assertTrue(body["retrieved_evidence"]["matches"]["rule"])
        # Ensure orchestrator response.prediction omits "commission_probability".
        self.assertNotIn("commission_probability", body["prediction"])
        # Require a truthy value for body["report"].startswith("Prediction unavailable.").
        self.assertTrue(body["report"].startswith("Prediction unavailable."))
        # Verify the report generator was never invoked in this path.
        self.generate.assert_not_called()

    # Retrieval failure does not generate a report.
    def test_retrieval_failure_does_not_generate_a_report(self):
        # Make opening the retrieval index fail while the model still returns its score.
        self.ready.side_effect = RuntimeError("Synthetic index outage")
        # Run the whole request to test how the index outage propagates through HTTP.
        body = self.analyze()
        # Inspect independent retrieval, prediction and generation outcomes.
        self.assertEqual(
            body["component_status"],
            {
                # Preserve the available score while declaring evidence unavailable and the report failed.
                "prediction": "available",
                "retrieval": "unavailable",
                "report": "failed",
                # Complete the expected index-outage status contract.
            },
        )
        # Both evidence and report warnings should identify their unavailable states.
        self.assertEqual(set(body["warnings"]), {"RAG_EVIDENCE_UNAVAILABLE", "REPORT_UNAVAILABLE"})
        # Expect orchestrator response.report to be absent (None).
        self.assertIsNone(body["report"])
        # Verify the report generator was never invoked in this path.
        self.generate.assert_not_called()

    # Generation failure retains rules permits and source metadata.
    def test_generation_failure_retains_rules_permits_and_source_metadata(self):
        # Fail synthesis after successful inference and retrieval.
        self.generate.side_effect = RuntimeError("Synthetic Gemini outage")
        # Analyze the same proposal and observe which earlier outputs survive.
        body = self.analyze()
        # Inspect all component states for a generation-only failure.
        self.assertEqual(
            body["component_status"],
            {
                # Keep the score and retrieved sources while surfacing the missing report.
                "prediction": "available",
                "retrieval": "available",
                "report": "failed",
                # Complete the expected generation-outage mapping.
            },
        )
        # Compare orchestrator response.warnings with the expected value ["REPORT_UNAVAILABLE"].
        self.assertEqual(body["warnings"], ["REPORT_UNAVAILABLE"])
        # Expect orchestrator response.report to be absent (None).
        self.assertIsNone(body["report"])
        # Compare orchestrator response.retrieved_evidence.rules with the expected value fixture passages.rule[0].
        self.assertEqual(body["retrieved_evidence"]["rules"], self.documents["rule"][0])
        # Compare orchestrator response.retrieved_evidence.index with the expected value loaded index metadata.
        self.assertEqual(body["retrieved_evidence"]["index"], self.index)

    # One missing source type is explicitly partial.
    def test_one_missing_source_type_is_explicitly_partial(self):
        # Remove rules and permits in independent iterations.
        for kind in ("rule", "permit"):
            # Identify which missing source category causes any assertion failure.
            with self.subTest(missing=kind):
                # Retain the complete category so the next iteration starts from the same corpus.
                previous = self.documents[kind]
                # Remove one evidence category and verify how partial coverage reaches the caller.
                # Simulate an empty search for exactly this type.
                self.documents[kind] = []
                # Re-run the gateway and RAG request with one source type missing.
                body = self.analyze()
                # Compare orchestrator response.component_status.retrieval with the expected value "partial".
                self.assertEqual(body["component_status"]["retrieval"], "partial")
                # Compare orchestrator response.warnings with the expected value ["RAG_EVIDENCE_PARTIAL"].
                self.assertEqual(body["warnings"], ["RAG_EVIDENCE_PARTIAL"])
                # Check that body["retrieved_evidence"]["matches"][kind] is empty for this case.
                self.assertEqual(body["retrieved_evidence"]["matches"][kind], [])
                # Restore the category before removing the other one.
                self.documents[kind] = previous

    # No evidence is unavailable.
    def test_no_evidence_is_unavailable(self):
        # Empty both retrieval categories to distinguish unavailable evidence from partial coverage.
        self.documents = {"rule": [], "permit": []}
        # Analyze against a ready collection that returns zero matches.
        body = self.analyze()
        # Compare orchestrator response.component_status.retrieval with the expected value "unavailable".
        self.assertEqual(body["component_status"]["retrieval"], "unavailable")
        # Expect orchestrator response.report to be absent (None).
        self.assertIsNone(body["report"])
        # Verify the report generator was never invoked in this path.
        self.generate.assert_not_called()

    # Zero probability is a usable prediction.
    def test_zero_probability_is_a_usable_prediction(self):
        # Use a valid zero score to catch accidental truthiness checks on probabilities.
        self.endpoint.predict.return_value.predictions[0]["commission_probability"] = 0.0
        # Analyze with that exact boundary value.
        body = self.analyze()
        # Confirm that a genuine zero reaches both the API and the synthesis prompt.
        # Compare orchestrator response.prediction.commission_probability with the expected value 0.0.
        self.assertEqual(body["prediction"]["commission_probability"], 0.0)
        # Compare orchestrator response.component_status.prediction with the expected value "available".
        self.assertEqual(body["component_status"]["prediction"], "available")
        # Look for "0.0%" in report generator.call_args.args[0].
        self.assertIn("0.0%", self.generate.call_args.args[0])

    # Missing or invalid probability never becomes zero.
    def test_missing_or_invalid_probability_never_becomes_zero(self):
        # Probe missing, boolean, string, out-of-range and non-finite scores.
        for score in (None, True, "0.2", -0.1, 1.1, float("nan"), float("inf")):
            # Label failures with the malformed score that escaped validation.
            with self.subTest(score=score):
                # Corrupt just the probability field while keeping the rest of the model reply intact.
                self.endpoint.predict.return_value.predictions[0]["commission_probability"] = score
                # Re-run the public request and inspect its failure behavior.
                body = self.analyze()
                # Compare orchestrator response.component_status.prediction with the expected value "unavailable".
                self.assertEqual(body["component_status"]["prediction"], "unavailable")
                # Ensure orchestrator response.prediction omits "commission_probability".
                self.assertNotIn("commission_probability", body["prediction"])
        # Verify the report generator was never invoked in this path.
        self.generate.assert_not_called()

    # Unknown or missing pathway skips generation.
    def test_unknown_or_missing_pathway_skips_generation(self):
        # Try absent, empty, whitespace-only and unsupported pathway labels.
        for pathway in (None, "", " ", "UNKNOWN"):
            # Identify each representation of an unusable pathway in the test report.
            with self.subTest(pathway=pathway):
                # Substitute just the label while preserving the fixture's numeric score.
                self.endpoint.predict.return_value.predictions[0]["predicted_pathway"] = pathway
                # Analyze to test whether a numeric score alone wrongly triggers generation.
                body = self.analyze()
                # Compare orchestrator response.component_status.prediction with the expected value "unavailable".
                self.assertEqual(body["component_status"]["prediction"], "unavailable")
        # Verify the report generator was never invoked in this path.
        self.generate.assert_not_called()

    # Empty inputs use fastapi validation before dependencies.
    def test_empty_inputs_use_fastapi_validation_before_dependencies(self):
        # Send incomplete user input through the HTTP entry point; neither preparation nor inference should run.
        # Exercise a completely missing request and each missing required text field.
        for payload in ({}, {**REQUEST, "address": ""}, {**REQUEST, "proposed_work": ""}):
            # Report which malformed body reached the service.
            with self.subTest(payload=payload):
                # Submit invalid input through FastAPI's public request-validation path.
                response = self.client.post("/analyze", json=payload)
                # Expect HTTP 422 (validation failure) for response.
                self.assertEqual(response.status_code, 422)
        # Verify the feature preparation was never invoked in this path.
        self.prepare.assert_not_called()
        # Verify the endpoint lookup was never invoked in this path.
        self.vertex.assert_not_called()

    # Preparation failure is an http error.
    def test_preparation_failure_is_an_http_error(self):
        # Simulate failure before any prepared features exist.
        self.prepare.side_effect = RuntimeError("Synthetic prepared data missing")
        # Exercise the public HTTP response to a preparation error.
        response = self.client.post("/analyze", json=REQUEST)
        # Expect HTTP 500 (an internal preparation error) for response.
        self.assertEqual(response.status_code, 500)
        # Verify the endpoint lookup was never invoked in this path.
        self.vertex.assert_not_called()
        # Verify the report generator was never invoked in this path.
        self.generate.assert_not_called()

    # Both dependency outages do not claim model success.
    def test_both_dependency_outages_do_not_claim_model_success(self):
        # Fail inference while also arranging a separate service-connection failure.
        self.endpoint.predict.side_effect = RuntimeError("Synthetic endpoint outage")
        # Keep address lookup healthy so the test reaches the two failing stages.
        self.server.rag_override = (503, {"error": "Synthetic retrieval outage"})
        body = self.analyze()
        # Inspect statuses to catch a false claim of model or report success.
        self.assertEqual(
            body["component_status"],
            {
                # Mark inference and retrieval unavailable and dependent generation failed.
                "prediction": "unavailable",
                "retrieval": "unavailable",
                "report": "failed",
                # Finish the combined-outage component expectations.
            },
        )
        # Expect orchestrator response.report to be absent (None).
        self.assertIsNone(body["report"])
        # Look for "PREDICTION_UNAVAILABLE" in orchestrator response.warnings.
        self.assertIn("PREDICTION_UNAVAILABLE", body["warnings"])

    # Legacy m3 response keeps its text fields.
    def test_legacy_m3_response_keeps_its_text_fields(self):
        # Serve an older successful RAG shape lacking structured citations and index metadata.
        self.server.rag_override = (
            200,
            {
                # Make the legacy rules text distinguishable in the gateway response.
                "retrieved_rules": "Legacy rule excerpt",
                # Preserve the independent legacy permit-text field.
                "retrieved_permits": "Legacy permit excerpt",
                # Include the generated text used by older clients.
                "report": "Legacy generated report",
                # Complete the deliberately unstructured successful response.
            },
        )
        # Exercise gateway compatibility across the real HTTP boundary.
        body = self.analyze()
        # Compare orchestrator response.component_status.report with the expected value "generated".
        self.assertEqual(body["component_status"]["report"], "generated")
        # Compare orchestrator response.report with the expected value "Legacy generated report".
        self.assertEqual(body["report"], "Legacy generated report")
        # Compare orchestrator response.retrieved_evidence.matches with the expected value {"rule": [], "permit": []}.
        self.assertEqual(body["retrieved_evidence"]["matches"], {"rule": [], "permit": []})
        # Expect orchestrator response.retrieved_evidence.index to be absent (None).
        self.assertIsNone(body["retrieved_evidence"]["index"])

    # Legacy error text never counts as retrieved evidence.
    def test_legacy_error_text_never_counts_as_retrieved_evidence(self):
        # Serve a legacy HTTP success envelope containing textual failure placeholders.
        self.server.rag_override = (
            200,
            {
                # Replace any actual rule passage with the old unreachable-service marker.
                "retrieved_rules": "Service unreachable over network.",
                # Do the same for the permit field to prevent fabricated evidentiary support.
                "retrieved_permits": "Service unreachable over network.",
                # Return the historical offline message in the report slot.
                "report": "RAG service offline. Review pathway model completed successfully.",
                # Complete the legacy failure fixture.
            },
        )
        # Verify how the gateway interprets textual placeholders despite HTTP success.
        body = self.analyze()
        # Compare orchestrator response.component_status.retrieval with the expected value "unavailable".
        self.assertEqual(body["component_status"]["retrieval"], "unavailable")
        # Compare orchestrator response.component_status.report with the expected value "failed".
        self.assertEqual(body["component_status"]["report"], "failed")
        # Expect orchestrator response.report to be absent (None).
        self.assertIsNone(body["report"])

    # Non json rag failure is an explicit partial result.
    def test_non_json_rag_failure_is_an_explicit_partial_result(self):
        # Model a proxy error between the gateway and RAG while leaving address lookup intact.
        # Save the original POST function so successful resolver traffic can still use the real socket.
        actual_post = requests.post

        # Interpose only on the RAG path to emulate a non-JSON proxy error.
        def post(url, **kwargs):
            # Identify retrieval calls by the query route suffix.
            if url.endswith("/query"):
                # Construct a real requests response object for downstream error handling.
                response = requests.Response()
                # Use the HTTP status a failing reverse proxy might return.
                response.status_code = 502
                # Use an HTML error page to exercise response parsing failure.
                response._content = b"<html>Synthetic proxy error</html>"
                # Return the fake proxy response only for RAG.
                return response
            # Forward resolver and other requests unchanged to the local fixture server.
            return actual_post(url, **kwargs)

        # Install the selective POST wrapper around this one analysis.
        with patch.object(gateway.requests, "post", side_effect=post):
            # Run the complete public pipeline against the simulated proxy failure.
            body = self.analyze()
        # Compare orchestrator response.component_status.report with the expected value "failed".
        self.assertEqual(body["component_status"]["report"], "failed")
        # Expect orchestrator response.report to be absent (None).
        self.assertIsNone(body["report"])


# Verify how the gateway chooses credentials for local and Cloud Run service addresses.
class AuthenticationTests(unittest.TestCase):
    # Local http does not request a google token.
    def test_local_http_does_not_request_a_google_token(self):
        # Intercept identity-token acquisition so any accidental local request is observable.
        with patch.object(gateway, "get_id_token") as token:
            # Build JSON headers for the Compose service-name URL.
            headers = gateway.service_headers("http://rag_service:8001/query")
        # Compare headers with the expected value {"Content-Type": "application/json"}.
        self.assertEqual(headers, {"Content-Type": "application/json"})
        # Verify the token was never invoked in this path.
        token.assert_not_called()

    # Https call sends a bearer token.
    def test_https_call_sends_a_bearer_token(self):
        # Return a synthetic ID token without contacting Google.
        with patch.object(gateway, "get_id_token", return_value="synthetic-token"):
            # Build the headers the gateway would send to a private HTTPS backend.
            headers = gateway.service_headers("https://example.run.app/query")
        # Compare headers.Authorization with the expected value "Bearer synthetic-token".
        self.assertEqual(headers["Authorization"], "Bearer synthetic-token")

    # Cloud run token audience is the service origin.
    def test_cloud_run_token_audience_is_the_service_origin(self):
        # Intercept the underlying Google token fetcher and retain its requested audience.
        with patch.object(gateway.id_token, "fetch_id_token", return_value="synthetic-token") as fetch:
            # Generate a token for a service URL that includes both a path and query string.
            token = gateway.get_id_token("https://example.run.app/query?ignored=1")
        # Compare token with the expected value "synthetic-token".
        self.assertEqual(token, "synthetic-token")
        # Compare fetch.call_args.args[1] with the expected value "https://example.run.app".
        self.assertEqual(fetch.call_args.args[1], "https://example.run.app")


# Support running this module directly as well as through unittest discovery.
if __name__ == "__main__":
    # Discover the test methods in this module and report any contract failures.
    unittest.main()
