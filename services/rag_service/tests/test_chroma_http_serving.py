# Describe the scope of this component: Check HTTP-mode selection,
# credential refresh, and the retrieval-only application contract.
"""Check HTTP-mode selection, credential refresh, and the retrieval-only application contract."""

from http.client import HTTPConnection  # Exercise actual application HTTP responses locally.
from http.server import HTTPServer  # Run the production handler on an ephemeral test port.
import json  # Prepare manifest fixtures and HTTP payloads.
import os  # Select one isolated Chroma configuration per test.
from pathlib import Path  # Keep fixture files in a temporary directory.
import sys  # Substitute only SDK boundaries in tests that do not need a real server.
from tempfile import TemporaryDirectory  # Remove test credentials and manifests afterward.
from threading import Thread  # Serve HTTP while the test client waits for a response.
from types import ModuleType  # Provide lightweight stand-ins for lazily imported SDK modules.
import unittest  # Keep these focused tests runnable in the service's standard Python environment.
from unittest.mock import Mock, patch  # Observe dependency calls without contacting GCS, Chroma, or Gemini.

from src import app, vector_db  # Exercise the production modules without starting their entry points.


# Protect against accidental embedded fallback and credential misuse.
class HttpClientSelectionTests(
    unittest.TestCase
):  # Protect against accidental embedded fallback and credential misuse.
    # Give each test independent clients and environment variables.
    def setUp(self):  # Give each test independent clients and environment variables.
        vector_db.close_chroma_http_client()  # Clear an earlier test's cached client before installing mocks.
        self.addCleanup(vector_db.close_chroma_http_client)  # Close this test's cached SDK connection afterward.
        self.temporary = TemporaryDirectory()  # Store only synthetic credentials under a disposable directory.
        self.addCleanup(self.temporary.cleanup)  # Delete the synthetic token file after use.
        self.collection = Mock()  # Replace the database boundary while preserving loader behavior.
        self.collection.count.return_value = 21127  # Represent the intended nonempty collection.
        self.collection.configuration_json = {
            "embedding_function": {"name": "default"}
        }  # Match the snapshot's Chroma default embedding name.
        self.client = Mock()  # Represent a Chroma 1.5.9 SDK client.
        self.client.get_collection.return_value = (
            self.collection
        )  # Return the collection when the existing index is requested.
        self.chroma = ModuleType("chromadb")  # Keep SDK import behavior inside this test.
        self.chroma.__version__ = "1.5.9"  # Match the deliberately pinned client release.
        self.chroma.HttpClient = Mock(return_value=self.client)  # Observe HTTP connection construction.
        self.chroma.PersistentClient = Mock()  # Detect an unwanted fallback to local files.
        self.types = ModuleType("chromadb.api.types")  # Provide the single embedding class imported by the loader.
        self.types.DefaultEmbeddingFunction = Mock(
            return_value=object()
        )  # Avoid downloading the MiniLM model in unit tests.
        self.enterContext(
            patch.dict(sys.modules, {"chromadb": self.chroma, "chromadb.api.types": self.types})
        )  # Replace only lazy SDK modules.
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "CHROMA_SERVER_HOST": "chroma",
                    "CHROMA_SERVER_PORT": "8000",
                    "CHROMA_SERVER_SSL": "0",
                    "CHROMA_REQUIRE_HTTP": "1",
                    "CHROMA_ID_TOKEN_FILE": "",
                    "CHROMA_ID_TOKEN_AUDIENCE": "",
                },
            )
        )  # Select a token-free local Docker server.

    # A missing host must fail even if a previous local database exists.
    def test_strict_http_never_falls_back_to_embedded(
        self,
    ):  # A missing host must fail even if a previous local database exists.
        os.environ["CHROMA_SERVER_HOST"] = ""  # Simulate the older Compose override clearing the new server hostname.
        # Scope resource cleanup to self.assertRaisesRegex(RuntimeError, 'CHROMA_REQUIRE_HTTP').
        with self.assertRaisesRegex(RuntimeError, "CHROMA_REQUIRE_HTTP"):  # Require an actionable mode-selection error.
            vector_db.get_chroma_collection(require_existing=True)  # Exercise the real strict loader.
        self.chroma.PersistentClient.assert_not_called()  # Never silently open an embedded database.
        self.chroma.HttpClient.assert_not_called()  # Do not construct an unusable remote client either.

    # Preserve the producer's stored embedding-function name.
    def test_http_opens_existing_collection_with_compatible_default(
        self,
    ):  # Preserve the producer's stored embedding-function name.
        result = vector_db.get_chroma_collection(
            require_existing=True
        )  # Open the selected server collection through production code.
        self.assertIs(result, self.collection)  # Return the live collection supplied by the HTTP client.
        self.chroma.HttpClient.assert_called_once_with(
            host="chroma", port=8000, ssl=False, headers=None
        )  # Use the actual Docker service endpoint.
        self.client.get_or_create_collection.assert_not_called()  # Serving must never create missing remote data.
        self.chroma.PersistentClient.assert_not_called()  # The index's local files are owned by the separate server.
        self.assertIs(
            self.client.get_collection.call_args.kwargs["embedding_function"],
            self.types.DefaultEmbeddingFunction.return_value,
        )  # Preserve the compatible MiniLM wrapper.

    # A reachable collection with another model is not a valid handoff.
    def test_existing_other_embedding_space_is_rejected(
        self,
    ):  # A reachable collection with another model is not a valid handoff.
        self.collection.configuration_json = {
            "embedding_function": {"name": "google_generative_ai"}
        }  # Simulate a collection from an unrelated tutorial configuration.
        # Scope resource cleanup to self.assertRaisesRegex(RuntimeError, 'incompatible embedding').
        with self.assertRaisesRegex(
            RuntimeError, "incompatible embedding"
        ):  # Fail before an incompatible query vector is sent.
            vector_db.get_chroma_collection(
                require_existing=True
            )  # Inspect the selected server's public configuration.

    # A long-running application must not retain expired bearer credentials forever.
    def test_token_refresh_replaces_and_closes_previous_client(
        self,
    ):  # A long-running application must not retain expired bearer credentials forever.
        token_file = (
            Path(self.temporary.name) / "id-token.txt"
        )  # Use a synthetic token file with no real account credentials.
        token_file.write_text("fixture-token-one\n")  # Supply the first short-lived credential.
        os.environ.update(
            CHROMA_SERVER_HOST="fixture.run.app",
            CHROMA_SERVER_PORT="443",
            CHROMA_SERVER_SSL="1",
            CHROMA_ID_TOKEN_FILE=str(token_file),
        )  # Select a private HTTPS service.
        second = Mock()  # Represent the replacement client after token rotation.
        self.chroma.HttpClient.side_effect = [self.client, second]  # Distinguish the two SDK systems.
        self.assertIs(vector_db.get_chroma_client(), self.client)  # Open the initial authenticated connection.
        self.assertIs(
            vector_db.get_chroma_client(), self.client
        )  # Reuse it while the file's credential remains unchanged.
        token_file.write_text("fixture-token-two\n")  # Model a developer refreshing the mounted ID token.
        self.assertIs(vector_db.get_chroma_client(), second)  # Reconnect with the refreshed header.
        self.client.close.assert_called_once()  # Release the old SDK cache entry and connection pool.
        self.assertEqual(
            self.chroma.HttpClient.call_count, 2
        )  # Keep repeated requests from creating unbounded clients.
        self.assertEqual(
            self.chroma.HttpClient.call_args.kwargs["headers"], {"Authorization": "Bearer fixture-token-two"}
        )  # Send the new credential to the selected HTTPS service.

    # Validate identity settings before token minting or an HTTP request.
    def test_plaintext_token_and_wrong_audience_are_rejected(
        self,
    ):  # Validate identity settings before token minting or an HTTP request.
        os.environ["CHROMA_ID_TOKEN_FILE"] = (
            "/does/not/need/to/exist"  # TLS must be checked before any credential file is read.
        )
        # Scope resource cleanup to self.assertRaisesRegex(ValueError, 'require CHROMA_SERVER_SSL').
        with self.assertRaisesRegex(
            ValueError, "require CHROMA_SERVER_SSL"
        ):  # Do not send bearer credentials over plaintext.
            vector_db.get_chroma_client()  # Exercise the actual configuration check.
        os.environ.update(
            CHROMA_ID_TOKEN_FILE="", CHROMA_SERVER_SSL="1", CHROMA_ID_TOKEN_AUDIENCE="https://different.run.app"
        )  # Select an audience unrelated to the configured host.
        # Scope resource cleanup to self.assertRaisesRegex(ValueError, 'matching CHROMA_SERVER_HOST').
        with self.assertRaisesRegex(
            ValueError, "matching CHROMA_SERVER_HOST"
        ):  # Reject mismatched token recipients locally.
            vector_db.get_chroma_client()  # No metadata-server or Google authentication call should be necessary.
        self.chroma.HttpClient.assert_not_called()  # Both configuration errors precede networking.

    # Keep callers on the tested database format/API release.
    def test_wrong_client_version_is_rejected(self):  # Keep callers on the tested database format/API release.
        self.chroma.__version__ = "0.5.0"  # Simulate an older environment on a teammate's machine.
        # Scope resource cleanup to self.assertRaisesRegex(RuntimeError, 'chromadb==1.5.9').
        with self.assertRaisesRegex(
            RuntimeError, "chromadb==1.5.9"
        ):  # Give the caller the required dependency version.
            vector_db.get_chroma_client()  # Check compatibility before connecting.
        self.chroma.HttpClient.assert_not_called()  # Avoid a potentially misleading partial connection.


# Check the boundary between selected artifact metadata and observed server contents.
class HttpManifestTests(
    unittest.TestCase
):  # Check the boundary between selected artifact metadata and observed server contents.
    # Create a small producer-manifest fixture and an independent live-count double.
    def setUp(self):  # Create a small producer-manifest fixture and an independent live-count double.
        self.temporary = TemporaryDirectory()  # Keep metadata fixtures outside actual snapshot directories.
        self.addCleanup(self.temporary.cleanup)  # Remove this test's manifest afterward.
        self.manifest_path = Path(self.temporary.name) / "manifest.json"  # Select the small file the RAG caller mounts.
        self.manifest = {
            "status": "complete",
            "collection": "nyc_landmarks",
            "counts": {"total": 21127},
            "data_version": "data-2026-10-26_v3",
            "index_build_id": "fixture-build",
            "chroma_version": "1.5.9",
            "embedding": {"model": "all-MiniLM-L6-v2", "dimension": 384},
        }  # Use the intended serving configuration with a clearly synthetic build label.
        self.collection = Mock()  # Replace only the network/database operation.
        self.collection.count.return_value = 21127  # Supply the live collection count separately from the manifest.
        self.enterContext(
            patch.object(app, "get_chroma_collection", return_value=self.collection)
        )  # Keep manifest validation real.
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "CHROMA_SERVER_HOST": "chroma",
                    "CHROMA_REQUIRE_HTTP": "1",
                    "CHROMA_INDEX_MANIFEST": str(self.manifest_path),
                },
            )
        )  # Select strict HTTP serving.

    # Store the current fixture as the production code expects it.
    def write_manifest(self):  # Store the current fixture as the production code expects it.
        self.manifest_path.write_text(json.dumps(self.manifest))  # Write only this test's small manifest.

    # A matching count supports readiness without claiming full remote-byte attestation.
    def test_http_readiness_reports_mode_and_limited_verification_scope(
        self,
    ):  # A matching count supports readiness without claiming full remote-byte attestation.
        self.write_manifest()  # Provide compatible producer metadata.
        _, state = app.ready_collection()  # Compare the live count against the chosen manifest.
        self.assertEqual(
            state["connection_mode"], "http"
        )  # Distinguish database HTTP mode from the application's own listener.
        self.assertEqual(state["count"], 21127)  # Report the measured server count.
        self.assertEqual(
            state["manifest_check"], "configured_manifest_and_live_count"
        )  # Describe exactly what readiness checked.
        self.assertEqual(state["index_build_id"], "fixture-build")  # Surface the selected build identity.

    # Prevent readiness against an unidentified or incompatible index.
    def test_strict_http_requires_manifest_and_matching_embedding(
        self,
    ):  # Prevent readiness against an unidentified or incompatible index.
        os.environ["CHROMA_INDEX_MANIFEST"] = ""  # Simulate a missing caller-side artifact selection.
        # Scope resource cleanup to self.assertRaisesRegex(RuntimeError, 'CHROMA_INDEX_MANIFEST').
        with self.assertRaisesRegex(RuntimeError, "CHROMA_INDEX_MANIFEST"):  # Require an explicit selected manifest.
            app.ready_collection()  # Fail before a request can claim verified artifact provenance.
        os.environ["CHROMA_INDEX_MANIFEST"] = str(
            self.manifest_path
        )  # Restore the fixture path for the embedding mismatch check.
        self.manifest["embedding"]["dimension"] = 768  # Model an incompatible vector space.
        self.write_manifest()  # Present the mismatched producer metadata.
        # Scope resource cleanup to self.assertRaisesRegex(RuntimeError, '384 dimensions').
        with self.assertRaisesRegex(RuntimeError, "384 dimensions"):  # Reject the incompatible snapshot selection.
            app.ready_collection()  # Keep retrieval from using incorrectly configured embeddings.


# Prove that Nick's endpoint returns context without invoking Gemini.
class RetrievalOnlyTests(unittest.TestCase):  # Prove that Nick's endpoint returns context without invoking Gemini.
    # Start a real local HTTP handler with controlled dependency responses.
    def setUp(self):  # Start a real local HTTP handler with controlled dependency responses.
        self.collection = Mock()  # Replace only Chroma retrieval.
        self.collection.query.side_effect = lambda **kwargs: {
            "ids": [[kwargs["where"]["type"] + "_fixture"]],
            "documents": [[kwargs["where"]["type"] + " text"]],
            "metadatas": [[{"type": kwargs["where"]["type"], "source": "fixture"}]],
            "distances": [[0.125]],
        }  # Supply traceable, Chroma-shaped results.
        self.state = {
            "connection_mode": "http",
            "count": 21127,
            "data_version": "fixture-v1",
        }  # Make the tested protocol visible in the response.
        self.enterContext(
            patch.object(app, "ready_collection", return_value=(self.collection, self.state))
        )  # Keep database readiness independent of HTTP behavior.
        self.generate = self.enterContext(
            patch.object(app, "generate_report", return_value="Generated fixture report")
        )  # Detect any unwanted generation call.
        self.server = HTTPServer(("127.0.0.1", 0), app.RagHandler)  # Bind a test-owned ephemeral port.
        self.thread = Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
        )  # Handle the test client's requests concurrently.
        self.thread.start()  # Start only the local fixture application.
        self.addCleanup(self.stop)  # Shut it down before restoring dependency patches.

    # Release the listener and worker thread after each test.
    def stop(self):  # Release the listener and worker thread after each test.
        self.server.shutdown()  # Request a clean serving-loop exit.
        self.thread.join(timeout=2)  # Bound the cleanup wait.
        self.server.server_close()  # Release the ephemeral listening socket.

    # Use the production handler through an actual TCP connection.
    def request(self, path, body):  # Use the production handler through an actual TCP connection.
        connection = HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=3
        )  # Connect only to the local fixture.
        # Keep the operation inside this boundary so its failure takes the handler below.
        try:  # Close the client even if response parsing fails.
            connection.request(
                "POST", path, body=json.dumps(body), headers={"Content-Type": "application/json"}
            )  # Send the documented JSON request shape.
            response = connection.getresponse()  # Observe the HTTP status returned by production code.
            return response.status, json.loads(response.read())  # Decode the actual response for assertions.
        finally:  # Run cleanup for both success and failure.
            connection.close()  # Avoid leaving client sockets open.

    # Make the separate Gemini flow possible without duplicate generation.
    def test_retrieve_returns_citations_without_generation(
        self,
    ):  # Make the separate Gemini flow possible without duplicate generation.
        status, body = self.request(
            "/retrieve", {"query": "window repairs"}
        )  # Request only retrieval using the new endpoint.
        self.assertEqual(status, 200)  # Successful retrieval is a successful application response.
        self.assertEqual(body["retrieved_rules"], "rule text")  # Preserve the existing rule-context field.
        self.assertEqual(
            body["matches"]["permit"][0]["id"], "permit_fixture"
        )  # Return the actual document identifier for source traceability.
        self.assertEqual(
            body["matches"]["rule"][0]["metadata"]["source"], "fixture"
        )  # Retain source metadata instead of inventing citations.
        self.assertFalse(body["generation_performed"])  # Make the response's scope explicit.
        self.assertNotIn("report", body)  # Do not fabricate a generated report for a retrieval-only request.
        self.generate.assert_not_called()  # Prove no paid Gemini request occurs through this endpoint.

    # Preserve the existing orchestrator contract during the transition.
    def test_query_retains_one_generation_call(
        self,
    ):  # Preserve the existing orchestrator contract during the transition.
        # For (status, body), call self.request with '/query'.
        status, body = self.request(
            "/query",
            {
                # Supply query in the structured record that encloses this entry.
                "query": "window repairs",
                # Supply prediction in the structured record that encloses this entry.
                "prediction": {
                    # Supply model status in the structured record that encloses this entry.
                    "model_status": "LOCAL",
                    # Supply predicted pathway in the structured record that encloses this entry.
                    "predicted_pathway": "STAFF",
                    # Supply commission probability in the structured record that encloses this entry.
                    "commission_probability": 0.0,
                    # Finish constructing (status, body).
                },
                # Finish constructing (status, body).
            },
        )
        self.assertEqual(status, 200)  # Keep the documented successful response.
        self.assertEqual(body["report"], "Generated fixture report")  # Return actual generation output.
        self.generate.assert_called_once()  # Generate once after successful retrieval.

    # A retrieval outage must remain visible to the orchestrator.
    def test_retrieve_failure_does_not_call_gemini(self):  # A retrieval outage must remain visible to the orchestrator.
        self.collection.query.side_effect = RuntimeError(
            "fixture server unavailable"
        )  # Simulate an HTTP database failure.
        status, body = self.request(
            "/retrieve", {"query": "window repairs"}
        )  # Send an otherwise valid retrieval request.
        self.assertEqual(status, 503)  # Report an unavailable retrieval service.
        self.assertEqual(body["error"], "RAG_RETRIEVAL_FAILED")  # Preserve the stable error contract.
        self.generate.assert_not_called()  # Never hide missing context with a generated answer.


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":  # Support direct execution and unittest discovery.
    unittest.main()  # Run the focused HTTP-serving regression checks.
