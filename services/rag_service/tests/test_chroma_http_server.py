"""Exercise artifact-selection failures and the actual HTTP verification contract."""

import json  # Encode and decode the small manifest and receipt fixtures.
import sys  # Replace the lazily imported restore module inside isolated tests.
from types import SimpleNamespace  # Supply lightweight stand-ins for a module or collection boundary.

import pytest  # Use temporary fixtures, parameterized cases, and expected-exception assertions.

from src import (
    chroma_http_check as check,
)  # Exercise the production HTTP checker while substituting only its dependencies.
from src import chroma_server as server  # Exercise the production preparation and server-command safeguards.


def prepared_tree(tmp_path):  # Create a synthetic prepared layout without opening a database or contacting GCS.
    root = tmp_path / "server"  # Give this fixture its own server directory under the test temporary folder.
    database = (
        root / "index" / "chroma" / "chroma.sqlite3"
    )  # Match the database location required by the preparation validator.
    database.parent.mkdir(parents=True)  # Create the complete expected directory hierarchy.
    database.write_bytes(
        b"synthetic sqlite placeholder for metadata-only unit test"
    )  # Supply nonempty placeholder bytes; this is deliberately not a usable Chroma database.
    index = {
        "format_version": 1,
        "status": "complete",
        "data_version": server.DATA_VERSION,
        "index_build_id": server.BUILD_ID,
        "collection": server.COLLECTION,
        "chroma_version": server.CHROMA_VERSION,
        "counts": server.EXPECTED_COUNTS,
        "embedding": {"model": server.EMBEDDING_MODEL, "dimension": server.EMBEDDING_DIMENSION},
    }  # Describe the intended producer identity using the same pinned contract as production.
    receipt = {
        "status": "RESTORED",
        "data_version": server.DATA_VERSION,
        "index_build_id": server.BUILD_ID,
        "manifest": {"uri": server.MANIFEST_URI, "generation": server.MANIFEST_GENERATION},
        "expected_counts": server.EXPECTED_COUNTS,
        "snapshot": {
            "sha256": server.SNAPSHOT_SHA256,
            "generation": server.SNAPSHOT_GENERATION,
            "bytes": server.SNAPSHOT_BYTES,
            "uri": server.MANIFEST_URI.rsplit("/", 1)[0] + "/chroma.tar.gz",
        },
    }  # Describe a completed consumer restore with the exact selected object generations and checksum.
    (root / "index" / "manifest.json").write_text(
        json.dumps(index)
    )  # Write the synthetic producer manifest beside the placeholder database.
    (root / "restore-receipt.json").write_text(
        json.dumps(receipt)
    )  # Write the synthetic restore receipt at the consumer root.
    return root  # Return the fixture location for subsequent validation and mutation tests.


def test_reuses_matching_preparation_without_any_database_or_cloud_client(
    tmp_path, monkeypatch
):  # Prove that matching prepared state can be reused without downloading it again.
    root = prepared_tree(tmp_path)  # Start with a complete matching metadata fixture.

    def unexpected_restore(
        *args, **kwargs
    ):  # Replace the restore operation with a function that fails if unexpectedly called.
        pytest.fail(
            "Existing matching preparation must not download again"
        )  # Make an unnecessary download an immediate test failure.

    monkeypatch.setitem(
        sys.modules, "src.rag_restore", SimpleNamespace(restore_snapshot=unexpected_restore)
    )  # Intercept the lazy restore import without touching any real cloud client.
    result = server.prepare(
        root, require_prepared=True
    )  # Exercise the local prepared-only path through the real wrapper.
    assert (
        result["status"] == "CHROMA_INPUT_PREPARED"
    )  # Expect preparation success rather than a claim of a live HTTP server.
    assert result["chroma_dir"] == str(
        root / "index" / "chroma"
    )  # Ensure the returned database directory belongs to this selected fixture.


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "partial"),
        ("data_version", "another-release"),
        ("manifest", {"uri": server.MANIFEST_URI, "generation": 1}),
        ("snapshot", {"sha256": "0" * 64}),
    ],
)  # Test incomplete status and mismatched release, manifest generation, and snapshot identity.
def test_rejects_wrong_or_partial_existing_receipt_without_overwrite(
    tmp_path, field, value
):  # Require rejection of inconsistent receipts while preserving them for inspection.
    root = prepared_tree(tmp_path)  # Create an independent valid fixture for each parameterized failure.
    path = root / "restore-receipt.json"  # Select the consumer record that this case will deliberately corrupt.
    receipt = json.loads(path.read_text())  # Read the original matching receipt as a JSON object.
    receipt[field] = value  # Change only the field selected by the current failure case.
    path.write_text(json.dumps(receipt))  # Persist that mismatch as the state seen by production validation.
    original = path.read_bytes()  # Retain the exact mismatched bytes so preservation can be checked afterward.
    with pytest.raises(ValueError):  # Require a visible metadata-validation error.
        server.prepare(root)  # Exercise normal preparation against the existing inconsistent state.
    assert path.read_bytes() == original  # Ensure rejection did not overwrite or silently repair the retained receipt.


@pytest.mark.parametrize(
    "field,value",
    [
        ("chroma_version", "0.6.0"),
        ("collection", "empty"),
        ("counts", {"rule": 0, "permit": 0, "total": 0}),
        ("embedding", {"model": "gemini-embedding-001", "dimension": 768}),
    ],
)  # Exercise database release, collection, record counts, and embedding-space incompatibilities.
def test_rejects_incompatible_producer_metadata(
    tmp_path, field, value
):  # Reject producer metadata that cannot describe the selected artifact.
    root = prepared_tree(tmp_path)  # Create a clean matching producer record for this case.
    path = root / "index" / "manifest.json"  # Locate the producer manifest used by the preparation validator.
    manifest = json.loads(path.read_text())  # Load its ordinary JSON fields for one controlled mutation.
    manifest[field] = value  # Replace the selected compatibility field with the incompatible test value.
    path.write_text(
        json.dumps(manifest)
    )  # Save the invalid producer metadata without changing the other fixture fields.
    with pytest.raises(ValueError):  # Require the mismatch to be reported rather than accepted as prepared.
        server.validate_prepared(root)  # Exercise the real metadata and directory checks.


def test_require_prepared_does_not_create_missing_directory(
    tmp_path,
):  # Ensure prepared-only serving does not initialize missing state.
    target = tmp_path / "missing"  # Select a path that the fixture has not created.
    with pytest.raises(ValueError, match="Prepare"):  # Expect an actionable instruction to prepare the snapshot first.
        server.prepare(target, require_prepared=True)  # Exercise the no-implicit-download serving mode.
    assert not target.exists()  # Confirm that rejection leaves the absent target untouched.


def test_restore_new_directory_once_with_exact_pins(
    tmp_path, monkeypatch
):  # Check both exact restore arguments and reuse of the resulting preparation.
    root = tmp_path / "server"  # Choose a new consumer directory that initially does not exist.
    calls = []  # Record restore calls without downloading any actual source object.

    def fake_restore(
        uri, output, generation, project
    ):  # Simulate the existing restore API and its completed directory layout.
        calls.append(
            (uri, output, generation, project)
        )  # Capture the URI, destination, generation, and project passed by production code.
        prepared_tree(tmp_path)  # Create the successful restore fixture expected by validation.

    monkeypatch.setitem(
        sys.modules, "src.rag_restore", SimpleNamespace(restore_snapshot=fake_restore)
    )  # Replace only the external restore boundary for this unit test.
    assert (
        server.prepare(root)["status"] == "CHROMA_INPUT_PREPARED"
    )  # Require the first preparation to validate the simulated restored files.
    assert calls == [
        (server.MANIFEST_URI, root, server.MANIFEST_GENERATION, "apcomp-215-508000")
    ]  # Ensure restoration uses the exact selected manifest generation and shared project.
    server.prepare(root)  # Prepare the same now-complete directory a second time.
    assert len(calls) == 1  # Require the second call to reuse its matching files instead of downloading again.


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Symbolic link creation requires additional Windows privileges",
)
def test_rejects_linked_database_and_linked_restore_root(
    tmp_path,
):  # Prevent linked roots or linked database files from passing prepared-state validation.
    root = prepared_tree(tmp_path)  # Create ordinary matching files before introducing each link.
    link = tmp_path / "linked"  # Choose a separate path for a symlink to the whole consumer directory.
    link.symlink_to(
        root, target_is_directory=True
    )  # Make the target resolve to the valid fixture through a symbolic link.
    with pytest.raises(ValueError, match="symlink"):  # Require explicit rejection of the linked restore root.
        server.prepare(link)  # Exercise the outer preparation path check.
    database = (
        root / "index" / "chroma" / "chroma.sqlite3"
    )  # Select the ordinary database placeholder for the second link case.
    database.unlink()  # Remove only the synthetic test database so it can be replaced by a link.
    database.symlink_to(
        root / "index" / "manifest.json"
    )  # Point the database path at a different fixture file to simulate an invalid layout.
    with pytest.raises(
        ValueError, match="database"
    ):  # Require a database-layout error even though the linked target contains bytes.
        server.validate_prepared(root)  # Exercise the inner restored-tree validation.


def test_real_server_command_uses_selected_directory_and_port(
    monkeypatch,
):  # Check the actual CLI arguments without starting a Chroma process.
    monkeypatch.setattr(
        server, "version", lambda _: server.CHROMA_VERSION
    )  # Represent an installed package matching the selected database release.
    command = server.server_command(
        "/work/server/index/chroma", 8000
    )  # Build the launch command for an explicit consumer directory and listening port.
    assert command[1:] == [
        "run",
        "--path",
        "/work/server/index/chroma",
        "--host",
        "0.0.0.0",
        "--port",
        "8000",
    ]  # Verify the server receives the intended path, interface, and port.
    monkeypatch.setattr(server, "version", lambda _: "0.6.0")  # Simulate an incompatible installed Chroma package.
    with pytest.raises(RuntimeError, match="locked"):  # Require a locked-version compatibility error before launch.
        server.server_command(
            "/work/server/index/chroma", 8000
        )  # Repeat command construction under the incompatible version.


@pytest.mark.parametrize(
    "port", [0, 65536, True, "8000"]
)  # Cover out-of-range values and types that must not be accepted as integer ports.
def test_invalid_port_never_launches_server(
    port,
):  # Reject an invalid listener configuration before resolving the runtime executable.
    with pytest.raises(ValueError):  # Require the port validator to fail visibly.
        server.server_command("/unused", port)  # Call command construction with the parameterized invalid port.


class CollectionDouble:  # Model the collection API for deterministic checker unit tests without a live database.
    def __init__(self):  # Give each test its own independent collection state.
        self.counts = dict(
            server.EXPECTED_COUNTS
        )  # Start with a copy of the selected real-data counts so test mutations remain isolated.
        self.dimension = 384  # Represent the expected stored-vector dimension.
        self.wrong_id = False  # Allow a failure case to substitute an unexpected retrieval identifier.
        self.missing_text = False  # Allow a failure case to remove otherwise usable context text.
        self.query_calls = []  # Record how many source-specific queries the checker actually performs.

    def get(
        self, where=None, limit=1, offset=0, include=None
    ):  # Model the vector sample and paginated identifier reads used by the checker.
        if include == ["embeddings"]:  # Distinguish the stored-vector dimension check from filtered identifier listing.
            return {
                "embeddings": [[0.0] * self.dimension]
            }  # Return a synthetic vector of the selected dimension without performing embedding.
        label = where["type"]  # Use the requested source type to select its configured fixture count.
        return {
            "ids": [f"{label}_{i}" for i in range(offset, min(offset + limit, self.counts[label]))]
        }  # Return only the requested page of unique synthetic identifiers.

    def count(self):  # Expose the collection-wide total independently of each type-specific count.
        return self.counts["total"]  # Return the configured total so count inconsistencies can be detected.

    def query(
        self, query_embeddings, n_results, where, include
    ):  # Model the result structure of a source-filtered Chroma similarity query.
        self.query_calls.append(
            (query_embeddings, n_results, where)
        )  # Retain the supplied vectors, result limit, and type filter for later assertions.
        label = where["type"]  # Select the rule or permit result requested by this query.
        identifier = (
            "wrong" if self.wrong_id else check.EXPECTED_QUERY_IDS[label]
        )  # Return the expected probe ID unless this case deliberately simulates a mismatch.
        return {
            "ids": [[identifier]],
            "documents": [["" if self.missing_text else "usable context"]],
            "metadatas": [[{"type": label}]],
            "distances": [[0.25]],
        }  # Supply nested Chroma-shaped IDs, context, metadata, and distance with controllable failures.


class ClientDouble:  # Model the SDK client boundary used by the live HTTP checker.
    def __init__(self):  # Start each client double with matching collection and version settings.
        self.collection = CollectionDouble()  # Use an independent collection double for this client.
        self.server_version = (
            server.CHROMA_VERSION
        )  # Initially report the accepted package-version form of the server version.

    def heartbeat(self):  # Model a successful heartbeat without making an HTTP request.
        return 123456789  # Return a positive integer in the shape required by the checker.

    def get_version(self):  # Expose the configured server-version response for compatibility cases.
        return self.server_version  # Return the fixture version, including any deliberate test mutation.

    def get_collection(
        self, name, embedding_function
    ):  # Check how the production checker opens its existing collection.
        assert name == server.COLLECTION  # Require the exact selected collection name.
        assert (
            embedding_function is None
        )  # Require explicit query vectors rather than attaching another embedding function here.
        return self.collection  # Return the controlled collection for subsequent integrity and retrieval checks.


def embedded_probe(texts):  # Replace MiniLM inference with a deterministic dimension-compatible unit-test vector.
    assert texts == [check.QUERY]  # Require the same probe text used by the real checker.
    return [[0.1] * 384]  # Return one finite 384-dimensional synthetic embedding without model downloads.


# Prove that success depends on both source types and produces a small evidence record.
def test_http_check_requires_counts_dimension_and_both_known_retrievals():
    client = ClientDouble()  # Start with a fully matching controlled SDK response.
    result = check.verify_http(
        client, embedding_function=embedded_probe
    )  # Run production verification with only embedding inference substituted.
    assert result["status"] == "CHROMA_HTTP_VERIFIED"  # Require the checker to report its full successful contract.
    assert (
        result["counts"] == server.EXPECTED_COUNTS
    )  # Ensure evidence contains the counts measured from the collection double.
    assert result["retrieved_ids"] == {
        "rule": ["rule_368"],
        "permit": ["permit_3735"],
    }  # Ensure both expected source-specific probe results appear in the evidence.
    assert len(client.collection.query_calls) == 2  # Confirm the checker queried rules and permits separately.
    assert "usable context" not in json.dumps(
        result
    )  # Keep document text out of the small shareable verification record.


# Keep the observed Rust API version distinct from the installed Python package version.
def test_accepts_native_rust_api_version_without_mislabeling_package_version():
    client = ClientDouble()  # Start with matching metadata and retrieval responses.
    client.server_version = "1.0.0"  # Simulate the API-version string observed from the tested Rust server.
    result = check.verify_http(
        client, embedding_function=embedded_probe
    )  # Exercise acceptance of that API version without changing the package requirement.
    assert result["server_version"] == "1.0.0"  # Report the server response exactly as observed.
    assert result["client_package_version"] == "1.5.9"  # Report the locked SDK package version separately.
    assert (
        "locked image" in result["version_identity_note"]
    )  # Retain the explanation of how the deployed package identity is established.


@pytest.mark.parametrize(
    "failure", ["version", "count", "dimension", "wrong_id", "missing_text"]
)  # Exercise incompatible version, missing records, wrong dimensions, changed IDs, and missing context.
def test_http_check_rejects_incomplete_or_incompatible_server(
    failure,
):  # Ensure each failed integrity or retrieval check prevents a success result.
    client = ClientDouble()  # Create an otherwise valid client for a single controlled failure.
    if failure == "version":  # Select the server-version incompatibility case.
        client.server_version = "0.6.0"  # Report an unsupported server release.
    elif failure == "count":  # Select the missing-permit-records case.
        client.collection.counts["permit"] = 0  # Make the filtered permit count disagree with the pinned artifact.
    elif failure == "dimension":  # Select the incompatible stored-vector-space case.
        client.collection.dimension = 768  # Return a stored-vector dimension different from the required 384.
    else:  # Handle the two retrieval-content failure flags.
        setattr(client.collection, failure, True)  # Activate either an unexpected record ID or missing context text.
    with pytest.raises(RuntimeError):  # Require every selected failure to prevent a verified result.
        check.verify_http(
            client, embedding_function=embedded_probe
        )  # Exercise the same production verifier used for a real server check.


# Detect duplicate identifiers that would make an observed count unreliable.
def test_count_detects_duplicate_paged_identifiers():
    collection = SimpleNamespace(
        get=lambda **kwargs: {"ids": ["same", "same"]}
    )  # Supply a deliberately duplicated identifier page from the collection boundary.
    with pytest.raises(RuntimeError, match="duplicate"):  # Require a specific duplicate-count diagnosis.
        check.type_count(collection, "rule")  # Exercise the type-specific pagination and uniqueness checks.


def test_output_is_a_small_complete_json_record(
    tmp_path,
):  # Check readable evidence output and cleanup of the temporary write file.
    target = (
        tmp_path / "evidence" / "check.json"
    )  # Choose a new evidence subdirectory under the disposable test folder.
    check.write_evidence(
        target, {"status": "CHROMA_HTTP_VERIFIED", "counts": server.EXPECTED_COUNTS}
    )  # Exercise the production atomic JSON writer with a small successful result.
    assert (
        json.loads(target.read_text())["counts"] == server.EXPECTED_COUNTS
    )  # Ensure the final file can be read and retains the expected counts.
    assert not target.with_name(
        target.name + ".tmp"
    ).exists()  # Ensure the temporary file was replaced by the completed evidence file.
