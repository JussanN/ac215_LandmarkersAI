"""Exercise cloud destination, privacy, source, and revision boundaries without cloud calls."""

import argparse  # Construct an isolated workflow without parsing terminal arguments.
import hashlib  # Build a real source-selection hash for the drift test.
import importlib.util  # Load the standalone host helper without installing the application.
import json  # Encode the same deterministic source map used by the real workflow.
from pathlib import Path  # Find the helper beside this repository's tests.
import tempfile  # Keep source fixtures outside the user's checkout.
import unittest  # Run these host-only checks with Python's standard library.
from unittest.mock import patch  # Replace only actual provider/network boundaries.
from urllib.error import HTTPError  # Simulate authentication failures without making requests.

SCRIPT = (
    Path(__file__).resolve().parents[1] / "scripts/chroma_http_cloud.py"
)  # Locate the installed optional cloud helper.
SPEC = importlib.util.spec_from_file_location(
    "chroma_cloud_under_test", SCRIPT
)  # Load the module with a unique test-only identity.
cloud = importlib.util.module_from_spec(SPEC)  # Allocate the module without invoking its CLI.
SPEC.loader.exec_module(cloud)  # Import functions without cloud mutations.


def plan():  # Build a reusable synthetic deployment plan with no credentials or live cloud requests.
    return {
        "owner": "liam-chroma-http-abc123",
        "service_name": "landmarkers-chroma-m3",
        "region": "us-central1",
        "service_account": "model-trainer@apcomp-215-508000.iam.gserviceaccount.com",
        "image_uri": "us-central1-docker.pkg.dev/apcomp-215-508000/team-images/chroma:m3",
        "published_image": "us-central1-docker.pkg.dev/apcomp-215-508000/team-images/chroma@sha256:" + "1" * 64,
    }  # Use complete synthetic identities without contacting these resources.


class CloudBoundaryTests(
    unittest.TestCase
):  # Test the guards that protect publication, privacy, and deployment evidence.
    def test_image_destination_rejects_other_project_and_traversal(
        self,
    ):  # Verify that an image destination must belong to the chosen team project and be unambiguous.
        for uri in (
            "us-central1-docker.pkg.dev/another-project/repo/chroma:m3",
            "us-central1-docker.pkg.dev/apcomp-215-508000/repo/../chroma:m3",
            "us-central1-docker.pkg.dev/apcomp-215-508000/REPOSITORY/chroma:TAG",
        ):  # Exercise a foreign project, a traversal path, and an unsubstituted placeholder.
            with (
                self.subTest(uri=uri),
                self.assertRaises(cloud.CloudError),
            ):  # Report each malformed URI separately and require an explicit validation failure.
                cloud.validate_image_uri(uri)  # Run the real destination parser against the malformed fixture.
        self.assertEqual(
            cloud.validate_image_uri(plan()["image_uri"]), "team-images"
        )  # Accept the complete team image URI and extract its repository name.

    def test_runtime_identity_requires_team_account(
        self,
    ):  # Check the difference between a valid runtime service account and unrelated identities.
        cloud.validate_service_account(
            plan()["service_account"]
        )  # Accept the syntactically valid team account in the synthetic plan.
        cloud.validate_service_account(
            "507335899324-compute@developer.gserviceaccount.com"
        )  # Also accept the known team Compute Engine default service-account pattern.
        for email in (
            "dan299@g.harvard.edu",
            "model-trainer@another-project.iam.gserviceaccount.com",
            "REPLACE_ME",
        ):  # Exercise a human login, an account from another project, and a placeholder.
            with (
                self.subTest(email=email),
                self.assertRaises(cloud.CloudError),
            ):  # Require each unsuitable runtime identity to fail independently.
                cloud.validate_service_account(email)  # Use the real service-account validator without consulting IAM.

    def test_source_change_invalidates_selected_image(
        self,
    ):  # Ensure source-file edits invalidate an image that was built from earlier bytes.
        with (
            tempfile.TemporaryDirectory() as temporary
        ):  # Create an isolated fixture tree that is removed when this test finishes.
            repo = Path(temporary)  # Represent the temporary directory as the test repository root.
            names = (
                "services/rag_service/src/app.py",
                "services/rag_service/Dockerfile",
                "services/rag_service/pyproject.toml",
                "services/rag_service/uv.lock",
            )  # Select a minimal source file and the three required image-packaging inputs.
            for name in names:  # Create each expected image input inside the synthetic checkout.
                path = repo / name  # Resolve the current input beneath the temporary repository root.
                path.parent.mkdir(
                    parents=True, exist_ok=True
                )  # Create only the fixture directories needed for this file.
                path.write_text(
                    "fixture source\n"
                )  # Write stable initial bytes whose hashes can represent a tested build.
            file = repo / names[0]  # Select the application module for an edit after the initial source check.
            hashes = {
                name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names
            }  # Record the initial SHA-256 of every selected fixture file.
            state = {
                "code_hashes": hashes,
                "code_sha256": hashlib.sha256(
                    json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest(),
            }  # Construct the same canonical source-map fingerprint as the production helper.
            self.assertEqual(
                cloud.source_selection(repo, state), hashes
            )  # Prove the untouched fixture is accepted before introducing the mismatch.
            file.write_text(
                "print('changed after test')\n"
            )  # Change one input while retaining the old image-source record.
            with self.assertRaisesRegex(
                cloud.CloudError, "Source changed"
            ):  # Require the precise source-drift failure rather than accepting the stale build.
                cloud.source_selection(repo, state)  # Recheck the edited tree against its original file hashes.

    def test_new_or_removed_image_input_invalidates_selected_image(
        self,
    ):  # Ensure discovering a new or missing module invalidates an otherwise unchanged source map.
        with (
            tempfile.TemporaryDirectory() as temporary
        ):  # Keep file additions and deletions inside a temporary test repository.
            repo = Path(temporary)  # Resolve the isolated tree used to model a previously built image.
            names = (
                "services/rag_service/src/app.py",
                "services/rag_service/Dockerfile",
                "services/rag_service/pyproject.toml",
                "services/rag_service/uv.lock",
            )  # Use the mandatory packaging inputs plus one initially selected application module.
            for name in names:  # Populate the image inputs before recording their source identity.
                path = repo / name  # Locate the current fixture input under the temporary root.
                path.parent.mkdir(
                    parents=True, exist_ok=True
                )  # Create the nested source or packaging directory for this fixture.
                path.write_text("fixture source\n")  # Give every initial input deterministic content.
            hashes = {
                name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names
            }  # Capture the hashes of the file set that existed at build time.
            state = {
                "code_hashes": hashes,
                "code_sha256": hashlib.sha256(
                    json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest(),
            }  # Bind the recorded file set to its canonical aggregate fingerprint.
            for folder in (
                "services/rag_service/src",
                "services/rag_service/tests",
                "data",
            ):  # Exercise all three source areas copied or selected for the image.
                added = (
                    repo / folder / "nested/new_input.py"
                )  # Add a nested Python module that was absent from the earlier image identity.
                added.parent.mkdir(
                    parents=True, exist_ok=True
                )  # Create the new module's parent directories inside the fixture.
                added.write_text(
                    "new source after image build\n"
                )  # Simulate a source addition after image build without updating recorded evidence.
                with (
                    self.subTest(added=folder),
                    self.assertRaisesRegex(cloud.CloudError, "Source input set changed"),
                ):  # Require discovery of the changed file set in each selected source area.
                    cloud.source_selection(
                        repo, state
                    )  # Check the actual discovery-based selection logic rather than only known filenames.
                added.unlink()  # Remove this added fixture so the next source area is tested independently.
            (repo / names[0]).unlink()  # Remove the original application module to exercise source deletion too.
            with self.assertRaisesRegex(
                cloud.CloudError, "Source input set changed"
            ):  # Require a missing previously selected input to invalidate the evidence.
                cloud.source_selection(repo, state)  # Reconcile the reduced tree against the old complete source set.

    def test_old_local_evidence_does_not_authorize_new_image(
        self,
    ):  # Keep earlier local success records from authorizing a different image.
        state = {
            "image_id": "sha256:" + "1" * 64,
            "code_sha256": "2" * 64,
        }  # Define the image and source identity that the workflow currently selected.
        check = {
            "status": "CHROMA_HTTP_AND_RETRIEVAL_PASSED",
            **state,
            "selection": "3" * 64,
        }  # Model a successful HTTP/retrieval record tied to that image and configuration.
        restart = {
            "status": "CHROMA_HTTP_RESTART_PASSED",
            "selection": check["selection"],
        }  # Model the matching restart record for the same configuration.
        cloud.validate_local_evidence(
            state, check, restart
        )  # Confirm the internally consistent evidence is accepted before corruption.
        check["image_id"] = "sha256:" + "4" * 64  # Substitute a different image into the stored query-check evidence.
        with self.assertRaisesRegex(
            cloud.CloudError, "HTTP/retrieval"
        ):  # Require the image mismatch to fail the HTTP/retrieval evidence gate.
            cloud.validate_local_evidence(
                state, check, restart
            )  # Run the real evidence validator with the mismatched check record.

    def test_unrelated_service_and_public_binding_are_rejected(
        self,
    ):  # Test rejection of another service owner and publicly callable invocation policies.
        with self.assertRaisesRegex(
            cloud.CloudError, "ownership"
        ):  # Require absent ownership labels to prevent updates to an unrelated service.
            cloud.validate_service(
                {"metadata": {"labels": {}}}, plan()
            )  # Pass an unlabeled service fixture to the actual ownership validator.
        for principal in (
            "allUsers",
            "allAuthenticatedUsers",
        ):  # Exercise both anonymous and broadly authenticated invocation grants.
            with (
                self.subTest(principal=principal),
                self.assertRaisesRegex(cloud.CloudError, "public"),
            ):  # Report each broad principal separately and require the public-policy rejection.
                cloud.validate_private_policy(
                    {"bindings": [{"role": "roles/run.invoker", "members": [principal]}]}
                )  # Build the smallest IAM policy that would permit that broad invoker group.
        cloud.validate_private_policy(
            {
                "bindings": [
                    {
                        "role": "roles/run.invoker",
                        "members": ["serviceAccount:orchestrator-sa@apcomp-215-508000.iam.gserviceaccount.com"],
                    }
                ]
            }
        )  # Accept a narrowly named workload invoker in a synthetic policy without granting it.

    def test_deployment_requires_immutable_image_and_authentication(
        self,
    ):  # Ensure a deployment uses the published digest and retains the private-service flags.
        mutable = plan()  # Copy a complete valid plan so only its published-image identity will change.
        mutable["published_image"] = mutable[
            "image_uri"
        ]  # Replace the immutable digest with a mutable tag to model incomplete publication.
        with self.assertRaisesRegex(
            cloud.CloudError, "Publish"
        ):  # Require deployment argument construction to reject an unverified image tag.
            cloud.deploy_arguments(mutable)  # Exercise the real deployment boundary using the malformed plan.
        args = cloud.deploy_arguments(plan())  # Build CLI arguments for the valid synthetic immutable-image plan.
        self.assertIn("--invoker-iam-check", args)  # Require Cloud Run invoker IAM checking to remain enabled.
        self.assertIn(
            "--no-allow-unauthenticated", args
        )  # Require the deployment to avoid granting unauthenticated access.
        self.assertIn(
            plan()["published_image"], args
        )  # Ensure the exact immutable published image is used in the deployment request.
        self.assertNotIn(
            "--allow-unauthenticated", args
        )  # Confirm the public-invocation option is absent from those arguments.

    def test_anonymous_success_is_not_private(
        self,
    ):  # Distinguish an anonymously reachable service from one that actually rejects access.
        class Response:  # Provide a minimal successful HTTP context manager for the privacy-check fixture.
            status = 200  # Model a request that reached the service without an authentication denial.

            def __enter__(self):  # Implement the interface used by the real urlopen context manager.
                return self  # Return the synthetic response on entering the with block.

            def __exit__(self, *_):  # Model normal context-manager cleanup without suppressing raised exceptions.
                return False  # Let any assertion or workflow error propagate out of the fixture context.

        with patch.object(
            cloud, "urlopen", return_value=Response()
        ):  # Replace the network call with an anonymous HTTP 200 response.
            with self.assertRaisesRegex(
                cloud.CloudError, "without authentication"
            ):  # Require anonymous success to be reported as a privacy failure.
                cloud.check_anonymous_rejection(
                    "https://example.run.app"
                )  # Run the real check while ensuring no actual service is contacted.
        error = HTTPError(
            "https://example.run.app", 403, "Forbidden", None, None
        )  # Construct the authorization-denied response expected from a private service.
        with patch.object(cloud, "urlopen", side_effect=error):  # Make the mocked HTTP call raise the synthetic denial.
            self.assertEqual(
                cloud.check_anonymous_rejection("https://example.run.app"), 403
            )  # Accept and retain the observed forbidden status as the privacy-check outcome.

    def test_permission_denied_cannot_be_treated_as_absent_service(
        self,
    ):  # Ensure an inspection permission error cannot be mistaken for an absent service.
        workflow = cloud.CloudWorkflow(
            argparse.Namespace(repo=".", state="var/chroma-http/state.json", configuration="landmarkers-team")
        )  # Construct a workflow that only resolves local paths and its CLI configuration.
        result = argparse.Namespace(
            returncode=1, stdout="", stderr="PERMISSION_DENIED: Cannot find service or no access"
        )  # Model a provider error whose wording mentions both missing access and a missing service.
        with patch.object(
            cloud.subprocess, "run", return_value=result
        ):  # Substitute the failed provider command without invoking gcloud.
            with self.assertRaisesRegex(
                cloud.CloudError, "Could not inspect"
            ):  # Require an inspection failure even when the caller allows a genuinely absent service.
                workflow.service(
                    plan(), allow_missing=True
                )  # Verify the allow_missing option does not bypass a permission denial.

    def test_ready_revision_must_match_selected_image_and_traffic(
        self,
    ):  # Require the ready revision, image, and traffic destination to match the saved plan.
        selection = plan()  # Use a fresh plan so other test mutations cannot affect this revision check.
        workflow = cloud.CloudWorkflow(
            argparse.Namespace(repo=".", state="var/chroma-http/state.json", configuration="landmarkers-team")
        )  # Construct the local workflow object without making provider calls.
        service = {
            "status": {
                "conditions": [{"type": "Ready", "status": "True"}],
                "latestReadyRevisionName": "chroma-00001",
                "latestCreatedRevisionName": "chroma-00001",
                "url": "https://example.run.app",
                "traffic": [{"revisionName": "chroma-00001", "percent": 100}],
            }
        }  # Model one ready revision receiving all ordinary traffic at a managed HTTPS URL.
        revision = {
            "spec": {
                "serviceAccountName": selection["service_account"],
                "containers": [
                    {
                        "image": selection["published_image"],
                        "env": [
                            {"name": "CHROMA_MANIFEST_URI", "value": cloud.MANIFEST_URI},
                            {"name": "CHROMA_MANIFEST_GENERATION", "value": str(cloud.MANIFEST_GENERATION)},
                        ],
                    }
                ],
            }
        }  # Model the same revision's runtime account, immutable image, and pinned restore manifest.
        with patch.object(
            workflow, "gcloud", return_value=json.dumps(revision)
        ):  # Return the synthetic revision from the provider inspection boundary.
            self.assertEqual(
                workflow.deployed_identity(selection, service), ("https://example.run.app", "chroma-00001")
            )  # Accept the matching URL and revision identity before introducing any drift.
            service["status"]["traffic"][0][
                "percent"
            ] = 50  # Change traffic routing so the selected revision receives only half the requests.
            with self.assertRaisesRegex(
                cloud.CloudError, "100%"
            ):  # Require the check to reject a route that does not select this revision exclusively.
                workflow.deployed_identity(
                    selection, service
                )  # Validate the changed traffic state using the same otherwise valid revision.
        service["status"]["traffic"][0][
            "percent"
        ] = 100  # Restore full traffic so the next failure isolates the image mismatch.
        revision["spec"]["containers"][0]["image"] = selection[
            "image_uri"
        ]  # Replace the revision's digest with a mutable image tag.
        with patch.object(
            workflow, "gcloud", return_value=json.dumps(revision)
        ):  # Return the modified revision while keeping every cloud call mocked.
            with self.assertRaisesRegex(
                cloud.CloudError, "image or runtime"
            ):  # Require a revision image mismatch to fail independently of routing.
                workflow.deployed_identity(
                    selection, service
                )  # Exercise the actual revision-identity validator with the changed image.


if __name__ == "__main__":  # Support direct execution while keeping imports free of test-runner side effects.
    unittest.main()  # Run the isolated boundary suite without cloud credentials.
