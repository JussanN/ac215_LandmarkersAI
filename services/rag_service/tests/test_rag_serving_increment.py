"""Exercise serving failures and real local HTTP responses without cloud or Chroma calls."""  # Use lightweight doubles only at external dependencies.  # noqa: E501

from http.client import HTTPConnection  # Send actual HTTP requests to an ephemeral loopback server.
from http.server import HTTPServer  # Run the production request handler inside the test process.
import json  # Prepare requests, responses, and small index manifests.
import os  # Control the serving-mode environment for each isolated test.
from pathlib import Path  # Create temporary index paths without changing real artifacts.
import sys  # Substitute dependency modules before their lazy imports run.
from tempfile import TemporaryDirectory  # Remove every test-owned index directory afterward.
from threading import Thread  # Let the local server handle a request while the test waits for its response.
from types import ModuleType, SimpleNamespace  # Represent the small external-module interfaces used by the code.
import unittest  # Keep the test runner in the Python standard library.
from unittest.mock import Mock, patch  # Replace only database/provider boundaries, preserving application behavior.

from src import app, vector_db  # Importing the application must not start a server or contact a provider.


# Check that serving cannot silently create or rebuild data.
class CollectionLoadingTests(unittest.TestCase):  # Check that serving cannot silently create or rebuild data.
    # Give every test a new directory and independent database doubles.
    def setUp(self):  # Give every test a new directory and independent database doubles.
        self.temporary = TemporaryDirectory()  # Reserve a disposable filesystem location.
        self.addCleanup(self.temporary.cleanup)  # Remove the fixture after mock patches have been restored.
        self.database = Path(self.temporary.name) / "chroma"  # Leave the database directory absent initially.
        self.collection = Mock(name="existing_collection")  # Represent an already-built collection.
        self.collection.count.return_value = 3  # Keep the fixture small while requiring a nonempty collection.
        self.client = Mock(name="chroma_client")  # Represent the client's existing/create collection operations.
        self.client.get_collection.return_value = self.collection  # Return this fixture for an existing collection.
        self.client.get_or_create_collection.return_value = (
            self.collection
        )  # Retain the explicit builder's creation boundary.
        self.chroma = ModuleType("chromadb")  # Avoid importing or installing the real database library.
        self.chroma.PersistentClient = Mock(
            return_value=self.client
        )  # Track whether local client construction was attempted.
        self.chroma.HttpClient = Mock(
            return_value=self.client
        )  # Prevent an accidental connection to a remote Chroma server.
        self.enterContext(
            patch.dict(sys.modules, {"chromadb": self.chroma})
        )  # Replace the lazy database import for this test only.
        self.enterContext(
            patch.dict(os.environ, {"CHROMA_SERVER_HOST": "", "RAG_REQUIRE_INDEX": "0"})
        )  # Use the embedded fixture with explicit builder-compatible defaults.
        self.enterContext(
            patch.object(vector_db, "CHROMA_DB_DIR", self.database)
        )  # Point the production loader at the disposable path.

    # Model the loader's file-presence prerequisite without creating a real database.
    def mark_database_present(self):  # Model the loader's file-presence prerequisite without creating a real database.
        self.database.mkdir()  # Create only a test-owned directory.
        (self.database / "chroma.sqlite3").touch()  # The mocked Chroma client never interprets this presence marker.

    # Serving must not create an empty database during startup.
    def test_missing_database_fails_before_client_creation(
        self,
    ):  # Serving must not create an empty database during startup.
        # Scope resource cleanup to self.assertRaisesRegex(RuntimeError, 'completed RAG index').
        with self.assertRaisesRegex(
            RuntimeError, "completed RAG index"
        ):  # Require an actionable missing-index failure.
            vector_db.get_chroma_collection(require_existing=True)  # Exercise the actual strict loader.
        self.chroma.PersistentClient.assert_not_called()  # Opening Chroma must not create the missing directory.
        self.chroma.HttpClient.assert_not_called()  # The missing local database must not trigger a remote fallback.
        self.client.get_or_create_collection.assert_not_called()  # An empty collection is not an acceptable substitute.
        self.assertFalse(self.database.exists())  # Confirm that the loader left the absent index absent.

    # A database file alone does not establish a usable collection.
    def test_missing_collection_does_not_create_replacement(
        self,
    ):  # A database file alone does not establish a usable collection.
        self.mark_database_present()  # Pass the initial file-presence check.
        self.client.get_collection.side_effect = RuntimeError(
            "collection is missing"
        )  # Simulate a missing named collection.
        # Scope resource cleanup to self.assertRaisesRegex(RuntimeError, 'collection is missing').
        with self.assertRaisesRegex(
            RuntimeError, "collection is missing"
        ):  # Keep the meaningful database failure visible.
            vector_db.get_chroma_collection(require_existing=True)  # Open the index using serving semantics.
        self.client.get_or_create_collection.assert_not_called()  # Never repair this situation by creating empty data.

    # Existing but empty data must also fail readiness.
    def test_empty_collection_is_rejected(self):  # Existing but empty data must also fail readiness.
        self.mark_database_present()  # Make the local persistence path available.
        self.collection.count.return_value = 0  # Represent an empty named collection.
        # Scope resource cleanup to self.assertRaisesRegex(RuntimeError, 'collection is empty').
        with self.assertRaisesRegex(
            RuntimeError, "collection is empty"
        ):  # Require an explicit explanation of the unusable collection.
            vector_db.get_chroma_collection(require_existing=True)  # Run the strict loader against that collection.
        self.client.get_or_create_collection.assert_not_called()  # Do not replace or repopulate it implicitly.

    # Preserve the existing chunker's default helper call.
    def test_explicit_indexing_workflow_can_still_create_collection(
        self,
    ):  # Preserve the existing chunker's default helper call.
        actual = vector_db.get_chroma_collection()  # With serving mode disabled, the builder retains creation behavior.
        self.assertIs(actual, self.collection)  # Return the collection supplied by the database client.
        self.client.get_or_create_collection.assert_called_once_with(
            name=vector_db.COLLECTION_NAME
        )  # Create/open the configured collection for indexing.
        self.client.get_collection.assert_not_called()  # Do not require a pre-existing collection for a fresh build.

    # Preserve the Compose flag for other callers of the helper.
    def test_environment_can_require_existing_index(self):  # Preserve the Compose flag for other callers of the helper.
        os.environ["RAG_REQUIRE_INDEX"] = "1"  # Enable the already-documented strict mode.
        # Scope resource cleanup to self.assertRaisesRegex(RuntimeError, 'completed RAG index').
        with self.assertRaisesRegex(RuntimeError, "completed RAG index"):  # The default call must honor that setting.
            vector_db.get_chroma_collection()  # Exercise the environment-selected serving path.
        # A strict default must still avoid implicit database creation.
        self.chroma.PersistentClient.assert_not_called()


# Check the connection between the selected database and its manifest.
class ReadinessTests(unittest.TestCase):  # Check the connection between the selected database and its manifest.
    # Prepare a small manifest beside a mocked collection.
    def setUp(self):  # Prepare a small manifest beside a mocked collection.
        self.temporary = TemporaryDirectory()  # Keep fixture files outside the project artifacts.
        self.addCleanup(self.temporary.cleanup)  # Clean up the temporary manifest afterward.
        self.index = Path(self.temporary.name) / "index"  # Mirror the published archive's index/ layout.
        self.index.mkdir()  # Create the manifest's parent directory.
        self.collection = Mock(name="ready_collection")  # Avoid loading Chroma for manifest-contract checks.
        self.collection.count.return_value = 3  # Describe the count actually observed from this fixture.
        self.loader = self.enterContext(
            patch.object(app, "get_chroma_collection", return_value=self.collection)
        )  # Mock only database opening.
        self.enterContext(
            patch.object(app, "CHROMA_DB_DIR", self.index / "chroma")
        )  # Let the real readiness function find its neighboring manifest.
        self.enterContext(
            patch.dict(os.environ, {"CHROMA_SERVER_HOST": ""})
        )  # Require the embedded-index manifest contract.
        self.manifest = {
            "status": "complete",
            "collection": app.COLLECTION_NAME,
            "counts": {"total": 3},
            "data_version": "fixture-v1",
            "index_build_id": "fixture-build",
        }  # Represent a completed, clearly synthetic index.

    # Write each test's intended manifest without touching production evidence.
    def write_manifest(self, changes=None):  # Write each test's intended manifest without touching production evidence.
        record = {**self.manifest, **(changes or {})}  # Override only the field relevant to this case.
        (self.index / "manifest.json").write_text(
            json.dumps(record), encoding="utf-8"
        )  # Produce the file consumed by the real readiness function.

    # Successful readiness should identify the loaded artifact.
    def test_ready_index_exposes_observed_artifact_identity(
        self,
    ):  # Successful readiness should identify the loaded artifact.
        self.write_manifest()  # Supply matching producer metadata.
        collection, state = app.ready_collection()  # Execute the actual manifest/count checks.
        self.assertIs(collection, self.collection)  # Keep the opened database available to retrieval.
        self.assertEqual(state["count"], 3)  # Report the count measured from the database.
        self.assertEqual(state["data_version"], "fixture-v1")  # Expose the selected source version.
        self.assertEqual(state["index_build_id"], "fixture-build")  # Expose the selected index build.
        self.loader.assert_called_once_with(require_existing=True)  # Serving must request strict collection loading.

    # Reject manifests that cannot describe the selected database.
    def test_incomplete_wrong_collection_or_wrong_count_is_rejected(
        self,
    ):  # Reject manifests that cannot describe the selected database.
        cases = (
            {"status": "building"},
            {"collection": "different_collection"},
            {"counts": {"total": 4}},
        )  # Cover completion, collection identity, and count mismatch separately.
        # Process each changes from cases.
        for changes in cases:  # Exercise each independently meaningful mismatch.
            # Scope resource cleanup to self.subTest(changes=changes).
            with self.subTest(changes=changes):  # Identify the failing condition if the contract regresses.
                self.write_manifest(changes)  # Present this incompatible producer record.
                # Scope resource cleanup to self.assertRaisesRegex(RuntimeError, 'does not match').
                with self.assertRaisesRegex(
                    RuntimeError, "does not match"
                ):  # Require rejection before generation can begin.
                    app.ready_collection()  # Use the production readiness checks.


# Keep production request handling while suppressing access-log noise in tests.
class QuietRagHandler(app.RagHandler):  # Keep production request handling while suppressing access-log noise in tests.
    # Override only BaseHTTPRequestHandler's console access logging.
    def log_message(self, format, *args):  # Override only BaseHTTPRequestHandler's console access logging.
        pass  # Request validation, retrieval, generation, and response writing remain unchanged.


# Exercise complete request/response behavior over a real loopback socket.
class HttpServingTests(unittest.TestCase):  # Exercise complete request/response behavior over a real loopback socket.
    # Create independent model/database doubles and an ephemeral local server.
    def setUp(self):  # Create independent model/database doubles and an ephemeral local server.
        self.collection = Mock(name="query_collection")  # Replace the external database, not the HTTP application.
        self.documents = {
            "rule": ["Fixture rule about window repairs."],
            "permit": ["Fixture permit precedent 123."],
        }  # Provide distinguishable rule and permit context.
        self.collection.query.side_effect = lambda **kwargs: {
            "documents": [self.documents[kwargs["where"]["type"]]]
        }  # Return Chroma-shaped results for each requested source type.
        self.state = {
            "status": "ok",
            "service": "rag_service",
            "collection": app.COLLECTION_NAME,
            "count": 3,
            "data_version": "fixture-v1",
            "index_build_id": "fixture-build",
        }  # Supply an explicit synthetic artifact identity.
        self.ready = self.enterContext(
            patch.object(app, "ready_collection", return_value=(self.collection, self.state))
        )  # Keep filesystem/database preparation outside these HTTP-contract tests.
        # For self.prediction, assemble fields model_status, predicted_pathway, commission_probability.
        self.prediction = {
            # Supply model status in the structured record that encloses this entry.
            "model_status": "LOCAL",
            # Supply predicted pathway in the structured record that encloses this entry.
            "predicted_pathway": "STAFF",
            # Supply commission probability in the structured record that encloses this entry.
            "commission_probability": 0.125,
            # Finish constructing self.prediction.
        }
        self.real_generate_report = (
            app.generate_report
        )  # Retain the real lazy-provider boundary for the empty-answer test.
        self.generate = self.enterContext(
            patch.object(app, "generate_report", return_value="Fixture grounded report.")
        )  # Prevent paid provider calls during ordinary response tests.
        self.server = HTTPServer(
            ("127.0.0.1", 0), QuietRagHandler
        )  # Ask the operating system for an unused loopback port.
        self.thread = Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )  # Handle requests concurrently with the test client.
        self.thread.start()  # Start only this test-owned server.
        self.addCleanup(self.stop_server)  # Stop the listener before the dependency patches are removed.

    # Release the test server and socket reliably after every case.
    def stop_server(self):  # Release the test server and socket reliably after every case.
        self.server.shutdown()  # Ask the serving loop to exit.
        self.thread.join(timeout=2)  # Wait for request processing to finish within a short bound.
        self.server.server_close()  # Release the ephemeral port.

    # Send a request through the actual production handler.
    def request(self, body=None, method="POST", path="/query"):  # Send a request through the actual production handler.
        encoded = (
            json.dumps(body).encode("utf-8") if isinstance(body, (dict, list)) else body
        )  # Allow both normal JSON objects and deliberately malformed raw bytes.
        connection = HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=3
        )  # Connect only to the local test server.
        # Keep the operation inside this boundary so its failure takes the handler below.
        try:  # Always close the client socket, including on an assertion or response-parsing failure.
            connection.request(
                method, path, body=encoded, headers={"Content-Type": "application/json"}
            )  # Send the declared request body and route.
            response = connection.getresponse()  # Read the actual HTTP status and headers.
            result = json.loads(response.read().decode("utf-8"))  # Require the service to return valid JSON.
            self.assertEqual(
                response.getheader("Content-Type"), "application/json"
            )  # Preserve the documented response format for failures as well as successes.
            return response.status, result  # Let each test assess its own response semantics.
        finally:  # Run regardless of how the request completed.
            connection.close()  # Avoid leaking client sockets across tests.

    # A successful response must contain usable retrieval and generation output.
    def test_success_preserves_report_and_retrieval_fields(
        self,
    ):  # A successful response must contain usable retrieval and generation output.
        # For (status, body), call self.request with {'query': 'Repair historic
        # windows', 'property_context': {'address':….
        status, body = self.request(
            {
                # Supply query in the structured record that encloses this entry.
                "query": "Repair historic windows",
                # Supply property context in the structured record that encloses this entry.
                "property_context": {"address": "Fixture address"},
                # Supply prediction in the structured record that encloses this entry.
                "prediction": self.prediction,
                # Finish constructing (status, body).
            }
        )
        self.assertEqual(status, 200)  # Report success only for the completed request.
        self.assertEqual(body["retrieved_rules"], self.documents["rule"][0])  # Preserve retrieved rule content.
        self.assertEqual(body["retrieved_permits"], self.documents["permit"][0])  # Preserve retrieved permit content.
        self.assertEqual(body["report"], "Fixture grounded report.")  # Return actual generation output.
        self.assertEqual(body["index"], self.state)  # Include the artifact identity used by this request.
        self.assertEqual(body["listen_port"], self.server.server_port)  # Preserve the existing listening-port field.
        self.assertIsInstance(body["sender_port"], int)  # Preserve the existing client-port field.
        self.generate.assert_called_once()  # Make exactly one generation request after successful retrieval.
        prompt = self.generate.call_args.args[0]  # Inspect the prompt passed across the provider boundary.
        self.assertIn(self.documents["rule"][0], prompt)  # Supply retrieved rules to generation.
        self.assertIn(self.documents["permit"][0], prompt)  # Supply retrieved permits to generation.
        self.assertIn("12.5%", prompt)  # Retain the supplied model probability in its readable form.

    # A failed index check must not yield a healthy readiness response.
    def test_health_returns_unavailable_for_an_unusable_index(
        self,
    ):  # A failed index check must not yield a healthy readiness response.
        self.ready.side_effect = RuntimeError(
            "fixture manifest does not match"
        )  # Simulate a failed real readiness check.
        status, body = self.request(method="GET", path="/health")  # Exercise the readiness HTTP route.
        self.assertEqual(status, 503)  # Make the unavailable index visible to the caller.
        self.assertEqual(body["error"], "RAG_INDEX_UNAVAILABLE")  # Return a stable failure identifier.
        self.generate.assert_not_called()  # A health check must not invoke Gemini.

    # Do not generate a report after a database or embedding failure.
    def test_retrieval_error_prevents_generation(
        self,
    ):  # Do not generate a report after a database or embedding failure.
        self.collection.query.side_effect = RuntimeError("fixture retrieval failed")  # Fail the actual query boundary.
        status, body = self.request({"query": "Window repairs"})  # Send an otherwise valid request.
        self.assertEqual(status, 503)  # Surface the retrieval failure as an unavailable response.
        self.assertEqual(body["error"], "RAG_RETRIEVAL_FAILED")  # Identify the failed stage.
        self.generate.assert_not_called()  # Prove no provider call follows failed retrieval.

    # Empty retrieval must not be passed off as grounded generation.
    def test_no_retrieved_context_prevents_generation(
        self,
    ):  # Empty retrieval must not be passed off as grounded generation.
        self.collection.query.side_effect = None  # Replace the normal fixture query behavior.
        self.collection.query.return_value = {"documents": [[]]}  # Return no rule or permit documents.
        status, body = self.request({"query": "Window repairs"})  # Exercise the otherwise valid request path.
        self.assertEqual(status, 503)  # Report that no grounded report could be produced.
        self.assertEqual(body["error"], "RAG_RETRIEVAL_FAILED")  # Use the retrieval-stage failure contract.
        self.generate.assert_not_called()  # Avoid a generation call with empty evidence.

    # A provider exception must produce a non-success HTTP result.
    def test_generation_error_is_not_a_successful_report(
        self,
    ):  # A provider exception must produce a non-success HTTP result.
        self.generate.side_effect = RuntimeError(
            "fixture provider failure"
        )  # Simulate an unsuccessful generation request.
        # For (status, body), call self.request with {'query': 'Window repairs', 'prediction': self.prediction}.
        status, body = self.request({"query": "Window repairs", "prediction": self.prediction})
        self.assertEqual(status, 502)  # Distinguish the provider failure from success.
        self.assertEqual(body["error"], "RAG_GENERATION_FAILED")  # Identify the failed generation stage.
        self.assertNotIn("report", body)  # Do not disguise an error message as a completed report.

    # Exercise generate_report itself without importing the real SDK.
    def test_empty_gemini_text_is_rejected_through_real_provider_boundary(
        self,
    ):  # Exercise generate_report itself without importing the real SDK.
        client = Mock(name="genai_client")  # Replace the provider client and its model call.
        genai = SimpleNamespace(
            Client=Mock(return_value=client), types=SimpleNamespace(GenerateContentConfig=Mock())
        )  # Provide the two SDK interfaces used by generate_report.
        google = ModuleType("google")  # Supply an isolated module for the lazy import.
        google.genai = genai  # Make from google import genai resolve to the controlled fake.
        self.generate.side_effect = self.real_generate_report  # Run the production empty-response validation.
        # Scope resource cleanup to patch.dict(sys.modules, {'google': google}).
        with patch.dict(sys.modules, {"google": google}):  # Keep all provider behavior inside this test process.
            # Process each empty from (None, '', ' ').
            for empty in (None, "", "   "):  # Cover absent, empty, and whitespace-only model responses.
                # Scope resource cleanup to self.subTest(text=empty).
                with self.subTest(text=empty):  # Identify which empty-answer form regressed.
                    client.models.generate_content.return_value = SimpleNamespace(
                        text=empty
                    )  # Return a successful SDK call with no usable text.
                    # For (status, body), call self.request with {'query': 'Window repairs',
                    # 'prediction': self.prediction}.
                    status, body = self.request({"query": "Window repairs", "prediction": self.prediction})
                    self.assertEqual(status, 502)  # A blank model answer must not produce HTTP success.
                    self.assertEqual(
                        body["error"], "RAG_GENERATION_FAILED"
                    )  # Keep the documented generation failure identifier.
        self.assertEqual(
            client.models.generate_content.call_count, 3
        )  # Confirm all cases reached the mocked provider rather than failing earlier.

    # Validate input failures independently of cloud or database state.
    def test_malformed_requests_fail_before_retrieval_or_generation(
        self,
    ):  # Validate input failures independently of cloud or database state.
        cases = (
            b"{broken",
            [],
            {"query": " "},
            {"query": 12},
            {"query": "Windows", "property_context": []},
            {"query": "Windows", "prediction": {"commission_probability": True}},
            {"query": "Windows", "prediction": {"commission_probability": 1.5}},
        )  # Cover JSON syntax, object shape, text, context, and probability constraints.
        # Process each request from cases.
        for request in cases:  # Send each malformed request through the real socket.
            # Scope resource cleanup to self.subTest(body=request).
            with self.subTest(body=request):  # Identify the invalid input if a check regresses.
                status, body = self.request(request)  # Preserve ordinary HTTP parsing and response behavior.
                self.assertEqual(
                    status, 400
                )  # Return a client-input error instead of crashing or calling dependencies.
                self.assertEqual(body["error"], "INVALID_REQUEST")  # Expose a stable invalid-input identifier.
        self.ready.assert_not_called()  # Input validation must precede opening the index.
        self.generate.assert_not_called()  # Input validation must precede provider calls.


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":  # Support direct execution in addition to unittest discovery.
    unittest.main()  # Run the focused standard-library test suite.
