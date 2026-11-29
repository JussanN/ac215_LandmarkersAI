"""Test host-side evidence boundaries without starting Docker or contacting Google Cloud."""

from copy import deepcopy  # Keep each malformed response independent of the valid fixture.
import importlib.util  # Load the standalone host helpers from this checkout.
from pathlib import Path  # Resolve source files without depending on the current shell directory.
import tempfile  # Keep all source/configuration fixtures isolated from the real project.
import unittest  # Run the host tests with Python's standard library.


def load_helper(name):  # Import the actual host helper from this checkout without invoking its CLI.
    path = (
        Path(__file__).resolve().parents[1] / "scripts" / f"{name}.py"
    )  # Find the installed helper by its actual repository path.
    spec = importlib.util.spec_from_file_location(name + "_test", path)  # Give this import a private test identity.
    module = importlib.util.module_from_spec(spec)  # Allocate the module without running its terminal entry point.
    spec.loader.exec_module(module)  # Import functions without performing runtime operations.
    return module  # Return the actual helper under test.


stack = load_helper("chroma_http_stack")  # Exercise the installed local-stack implementation.
cloud = load_helper("chroma_http_cloud")  # Check the image-source contract shared with optional cloud publication.


def valid_response():  # Return synthetic retrieval content that meets the handoff validator's shape.
    return {  # Provide a fresh dictionary so each rejection test can alter only its own fixture.
        "index": {
            "connection_mode": "http",
            "collection": "nyc_landmarks",
            "count": 21127,  # Model the expected HTTP connection, collection name, and total record count.
            "data_version": "data-2026-10-26_v3",
            "index_build_id": "rag-20261101-174719-62c46847",
        },  # Tie the fixture to the selected dataset release and index build identity.
        "retrieved_rules": "Rule context",
        # Supply nonblank context from both source categories required by the application.
        "retrieved_permits": "Permit context",
        "matches": {  # Include structured match records so type and identifier validation can be exercised.
            "rule": [
                {"id": "rule_368", "document": "Rule context", "metadata": {"type": "rule"}}
            ],  # Represent a rule match with source-type metadata and context.
            "permit": [
                {"id": "permit_3735", "document": "Permit context", "metadata": {"type": "permit"}}
            ],  # Represent a permit match independently of the rule result.
        },
    }  # Represent a small valid response without pretending this fixture is real retrieval evidence.


class StackBoundaryTests(
    unittest.TestCase
):  # Test local evidence and source-selection boundaries without launching containers.
    def test_embedded_or_different_build_is_not_an_http_handoff(
        self,
    ):  # Require a handoff to identify HTTP mode and the correct populated index build.
        response = valid_response()  # Start from a complete valid response fixture.
        self.assertIs(
            stack.validate_retrieval(response), response
        )  # Confirm validation accepts and returns the original response object.
        for key, value in (
            ("connection_mode", "embedded"),
            ("index_build_id", "some-other-build"),
            ("count", 0),
        ):  # Exercise embedded mode, a different build, and an empty collection independently.
            invalid = deepcopy(response)  # Copy the valid response so a failing case cannot contaminate the next one.
            invalid["index"][key] = value  # Change only the selected index field for this rejection case.
            with (
                self.subTest(field=key),
                self.assertRaises(stack.StackError),
            ):  # Label the failing field and require a stack-validation error.
                stack.validate_retrieval(
                    invalid
                )  # Validate the deliberately mismatched response through the real helper.

    def test_empty_or_wrong_type_context_cannot_pass(
        self,
    ):  # Require both source categories to contain usable, correctly labeled context.
        for kind, field in (
            ("rule", "retrieved_rules"),
            ("permit", "retrieved_permits"),
        ):  # Exercise rule and permit response fields with the same rejection cases.
            missing = valid_response()  # Create a fresh response for the missing-match case.
            missing["matches"][kind] = []  # Remove every match from the selected source category.
            with (
                self.subTest(kind=kind, failure="missing"),
                self.assertRaises(stack.StackError),
            ):  # Require a missing category to fail despite otherwise valid index metadata.
                stack.validate_retrieval(missing)  # Run the retrieval validator on the incomplete match set.
            wrong = valid_response()  # Create an independent response for the metadata-type mismatch.
            wrong["matches"][kind][0]["metadata"][
                "type"
            ] = "unrelated"  # Mislabel the returned match so it no longer belongs to the requested source type.
            with (
                self.subTest(kind=kind, failure="type"),
                self.assertRaises(stack.StackError),
            ):  # Require incorrectly typed context to fail separately from missing context.
                stack.validate_retrieval(wrong)  # Validate the response carrying the wrong source-type metadata.
            blank = valid_response()  # Create an independent response for the blank-context case.
            blank[field] = " "  # Replace the selected context field with whitespace only.
            with (
                self.subTest(kind=kind, failure="blank"),
                self.assertRaises(stack.StackError),
            ):  # Require blank context to fail even when structured matches are present.
                stack.validate_retrieval(blank)  # Run the validator against the empty human-readable context.

    def test_generation_or_compose_change_invalidates_selection(
        self,
    ):  # Ensure changes to generation settings or Compose invalidate the recorded configuration identity.
        # Use a temporary checkout so selection tests cannot overwrite real project configuration.
        with tempfile.TemporaryDirectory() as temporary:
            workflow = object.__new__(
                stack.Stack
            )  # Allocate the workflow object without triggering its Docker/state initialization.
            workflow.repo = Path(temporary)  # Give the isolated workflow its fixture repository path.
            compose = (
                workflow.repo / stack.COMPOSE_RELATIVE
            )  # Locate the Compose file included in the selection fingerprint.
            compose.write_text(
                "services: {}\n"
            )  # Create the minimal initial Compose content to establish a baseline hash.
            workflow.state = {
                "image_id": "sha256:" + "1" * 64,
                "code_sha256": "2" * 64,  # Model a selected immutable image and its source fingerprint.
                "manifest": {
                    "uri": stack.MANIFEST_URI,
                    "generation": stack.MANIFEST_GENERATION,
                },  # Include the pinned restore artifact in the synthetic configuration.
                "chroma_host_port": 18000,
                "rag_host_port": 18003,
                "project": stack.PROJECT,  # Include published host ports and the selected Google Cloud project.
                "generation_model": "model-one",
                "generation_location": "global",
            }  # Include generation model and location because those affect the runtime selection.
            original = workflow.selection()  # Capture the baseline configuration fingerprint before any changes.
            for key, value in (
                ("project", "another-project"),
                ("generation_model", "model-two"),
                ("generation_location", "us-central1"),
            ):  # Exercise project, model, and generation-location drift separately.
                before = workflow.state[
                    key
                ]  # Retain the original setting so each subtest starts from the same baseline.
                workflow.state[key] = value  # Substitute one changed runtime setting.
                with self.subTest(setting=key):  # Identify the setting whose effect on the fingerprint is being tested.
                    self.assertNotEqual(
                        original, workflow.selection()
                    )  # Require the material setting change to produce a different configuration identity.
                workflow.state[key] = before  # Restore the original value before testing the next setting.
            compose.write_text(
                "services: {chroma: {image: changed}}\n"
            )  # Change the Compose contents after restoring all runtime values.
            self.assertNotEqual(
                original, workflow.selection()
            )  # Require the Compose-file edit alone to invalidate the old selection.

    def test_local_and_cloud_source_identity_agree_and_detect_changed_input(
        self,
    ):  # Keep local and cloud image-source fingerprints consistent and sensitive to data-source edits.
        with (
            tempfile.TemporaryDirectory() as temporary
        ):  # Construct all image inputs in an isolated temporary directory.
            repo = Path(temporary)  # Use the temporary directory as the fixture repository root.
            names = (
                "services/rag_service/src/app.py",
                "services/rag_service/Dockerfile",  # Select a minimal application module and its container recipe.
                "services/rag_service/pyproject.toml",
                "services/rag_service/uv.lock",
                "data/example.py",
            )  # Include dependency manifests and a data module copied into the image.
            for name in names:  # Populate each required image input before recording its identity.
                path = repo / name  # Resolve the fixture file beneath the temporary repository root.
                path.parent.mkdir(
                    parents=True, exist_ok=True
                )  # Create the nested directories needed by this source or packaging input.
                path.write_text(
                    name + "\n"
                )  # Write deterministic per-file bytes so different inputs have explicit identities.
            hashes = stack.source_hashes(repo)  # Compute the same input map the local build records.
            state = {
                "code_hashes": hashes,
                "code_sha256": stack.object_hash(hashes),
            }  # Construct cloud-check state using the local helper's aggregate fingerprint.
            self.assertEqual(
                cloud.source_selection(repo, state), hashes
            )  # Confirm the cloud helper accepts the untouched local source selection.
            (repo / "data/example.py").write_text(
                "changed input copied into the image\n"
            )  # Edit a data module after its original hash was recorded.
            self.assertNotEqual(
                stack.object_hash(hashes), stack.object_hash(stack.source_hashes(repo))
            )  # Require the local fingerprint to notice the changed data source.
            with self.assertRaisesRegex(
                cloud.CloudError, "Source changed"
            ):  # Require the cloud helper to reject that same source drift.
                cloud.source_selection(
                    repo, state
                )  # Check the edited tree against its original recorded image-input map.

    def test_privileged_or_invalid_host_ports_are_rejected(
        self,
    ):  # Constrain host-port selection to actual nonprivileged integer TCP ports.
        self.assertEqual(stack.validate_port(18000), 18000)  # Accept the prepared Chroma host port.
        for value in (
            0,
            80,
            65536,
            True,
            "18000",
        ):  # Exercise out-of-range values, a privileged port, and incorrect input types.
            with (
                self.subTest(port=value),
                self.assertRaises(stack.StackError),
            ):  # Label each invalid input and require a validation failure.
                stack.validate_port(value)  # Run the real port validator on the malformed value.


if __name__ == "__main__":  # Run the standard-library suite only when this file is executed directly.
    unittest.main()  # Run the isolated host suite without Docker or cloud credentials.
