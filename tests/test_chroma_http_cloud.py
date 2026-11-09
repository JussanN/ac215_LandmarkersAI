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

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/chroma_http_cloud.py"  # Locate the installed optional cloud helper.
SPEC = importlib.util.spec_from_file_location("chroma_cloud_under_test", SCRIPT)  # Load the module with a unique test-only identity.
cloud = importlib.util.module_from_spec(SPEC)  # Allocate the module without invoking its CLI.
SPEC.loader.exec_module(cloud)  # Import functions without cloud mutations.


def plan():
    return {"owner": "liam-chroma-http-abc123", "service_name": "landmarkers-chroma-m3", "region": "us-central1", "service_account": "model-trainer@apcomp-215-508000.iam.gserviceaccount.com", "image_uri": "us-central1-docker.pkg.dev/apcomp-215-508000/team-images/chroma:m3", "published_image": "us-central1-docker.pkg.dev/apcomp-215-508000/team-images/chroma@sha256:" + "1" * 64}  # Use complete synthetic identities without contacting these resources.


class CloudBoundaryTests(unittest.TestCase):
    def test_image_destination_rejects_other_project_and_traversal(self):
        for uri in ("us-central1-docker.pkg.dev/another-project/repo/chroma:m3", "us-central1-docker.pkg.dev/apcomp-215-508000/repo/../chroma:m3", "us-central1-docker.pkg.dev/apcomp-215-508000/REPOSITORY/chroma:TAG"):
            with self.subTest(uri=uri), self.assertRaises(cloud.CloudError):
                cloud.validate_image_uri(uri)
        self.assertEqual(cloud.validate_image_uri(plan()["image_uri"]), "team-images")

    def test_runtime_identity_requires_team_account(self):
        cloud.validate_service_account(plan()["service_account"])
        cloud.validate_service_account("507335899324-compute@developer.gserviceaccount.com")
        for email in ("dan299@g.harvard.edu", "model-trainer@another-project.iam.gserviceaccount.com", "REPLACE_ME"):
            with self.subTest(email=email), self.assertRaises(cloud.CloudError):
                cloud.validate_service_account(email)

    def test_source_change_invalidates_selected_image(self):
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary)
            names = ("services/rag_service/src/app.py", "services/rag_service/Dockerfile", "services/rag_service/pyproject.toml", "services/rag_service/uv.lock")
            for name in names:
                path = repo / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fixture source\n")
            file = repo / names[0]
            hashes = {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}
            state = {"code_hashes": hashes, "code_sha256": hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}
            self.assertEqual(cloud.source_selection(repo, state), hashes)
            file.write_text("print('changed after test')\n")
            with self.assertRaisesRegex(cloud.CloudError, "Source changed"):
                cloud.source_selection(repo, state)

    def test_new_or_removed_image_input_invalidates_selected_image(self):
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary)
            names = ("services/rag_service/src/app.py", "services/rag_service/Dockerfile", "services/rag_service/pyproject.toml", "services/rag_service/uv.lock")
            for name in names:
                path = repo / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("fixture source\n")
            hashes = {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}
            state = {"code_hashes": hashes, "code_sha256": hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()}
            for folder in ("services/rag_service/src", "services/rag_service/tests", "data"):
                added = repo / folder / "nested/new_input.py"
                added.parent.mkdir(parents=True, exist_ok=True)
                added.write_text("new source after image build\n")
                with self.subTest(added=folder), self.assertRaisesRegex(cloud.CloudError, "Source input set changed"):
                    cloud.source_selection(repo, state)
                added.unlink()
            (repo / names[0]).unlink()
            with self.assertRaisesRegex(cloud.CloudError, "Source input set changed"):
                cloud.source_selection(repo, state)

    def test_old_local_evidence_does_not_authorize_new_image(self):
        state = {"image_id": "sha256:" + "1" * 64, "code_sha256": "2" * 64}
        check = {"status": "CHROMA_HTTP_AND_RETRIEVAL_PASSED", **state, "selection": "3" * 64}
        restart = {"status": "CHROMA_HTTP_RESTART_PASSED", "selection": check["selection"]}
        cloud.validate_local_evidence(state, check, restart)
        check["image_id"] = "sha256:" + "4" * 64
        with self.assertRaisesRegex(cloud.CloudError, "HTTP/retrieval"):
            cloud.validate_local_evidence(state, check, restart)

    def test_unrelated_service_and_public_binding_are_rejected(self):
        with self.assertRaisesRegex(cloud.CloudError, "ownership"):
            cloud.validate_service({"metadata": {"labels": {}}}, plan())
        for principal in ("allUsers", "allAuthenticatedUsers"):
            with self.subTest(principal=principal), self.assertRaisesRegex(cloud.CloudError, "public"):
                cloud.validate_private_policy({"bindings": [{"role": "roles/run.invoker", "members": [principal]}]})
        cloud.validate_private_policy({"bindings": [{"role": "roles/run.invoker", "members": ["serviceAccount:orchestrator-sa@apcomp-215-508000.iam.gserviceaccount.com"]}]})

    def test_deployment_requires_immutable_image_and_authentication(self):
        mutable = plan()
        mutable["published_image"] = mutable["image_uri"]
        with self.assertRaisesRegex(cloud.CloudError, "Publish"):
            cloud.deploy_arguments(mutable)
        args = cloud.deploy_arguments(plan())
        self.assertIn("--invoker-iam-check", args)
        self.assertIn("--no-allow-unauthenticated", args)
        self.assertIn(plan()["published_image"], args)
        self.assertNotIn("--allow-unauthenticated", args)

    def test_anonymous_success_is_not_private(self):
        class Response:
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *_):
                return False
        with patch.object(cloud, "urlopen", return_value=Response()):
            with self.assertRaisesRegex(cloud.CloudError, "without authentication"):
                cloud.check_anonymous_rejection("https://example.run.app")
        error = HTTPError("https://example.run.app", 403, "Forbidden", None, None)
        with patch.object(cloud, "urlopen", side_effect=error):
            self.assertEqual(cloud.check_anonymous_rejection("https://example.run.app"), 403)

    def test_permission_denied_cannot_be_treated_as_absent_service(self):
        workflow = cloud.CloudWorkflow(argparse.Namespace(repo=".", state="var/chroma-http/state.json", configuration="landmarkers-team"))
        result = argparse.Namespace(returncode=1, stdout="", stderr="PERMISSION_DENIED: Cannot find service or no access")
        with patch.object(cloud.subprocess, "run", return_value=result):
            with self.assertRaisesRegex(cloud.CloudError, "Could not inspect"):
                workflow.service(plan(), allow_missing=True)

    def test_ready_revision_must_match_selected_image_and_traffic(self):
        selection = plan()
        workflow = cloud.CloudWorkflow(argparse.Namespace(repo=".", state="var/chroma-http/state.json", configuration="landmarkers-team"))
        service = {"status": {"conditions": [{"type": "Ready", "status": "True"}], "latestReadyRevisionName": "chroma-00001", "latestCreatedRevisionName": "chroma-00001", "url": "https://example.run.app", "traffic": [{"revisionName": "chroma-00001", "percent": 100}]}}
        revision = {"spec": {"serviceAccountName": selection["service_account"], "containers": [{"image": selection["published_image"], "env": [{"name": "CHROMA_MANIFEST_URI", "value": cloud.MANIFEST_URI}, {"name": "CHROMA_MANIFEST_GENERATION", "value": str(cloud.MANIFEST_GENERATION)}]}]}}
        with patch.object(workflow, "gcloud", return_value=json.dumps(revision)):
            self.assertEqual(workflow.deployed_identity(selection, service), ("https://example.run.app", "chroma-00001"))
            service["status"]["traffic"][0]["percent"] = 50
            with self.assertRaisesRegex(cloud.CloudError, "100%"):
                workflow.deployed_identity(selection, service)
        service["status"]["traffic"][0]["percent"] = 100
        revision["spec"]["containers"][0]["image"] = selection["image_uri"]
        with patch.object(workflow, "gcloud", return_value=json.dumps(revision)):
            with self.assertRaisesRegex(cloud.CloudError, "image or runtime"):
                workflow.deployed_identity(selection, service)


if __name__ == "__main__":
    unittest.main()  # Run the isolated boundary suite without cloud credentials.
