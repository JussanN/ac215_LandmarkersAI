"""Test host-side evidence boundaries without starting Docker or contacting Google Cloud."""

from copy import deepcopy  # Keep each malformed response independent of the valid fixture.
import importlib.util  # Load the standalone host helpers from this checkout.
from pathlib import Path  # Resolve source files without depending on the current shell directory.
import tempfile  # Keep all source/configuration fixtures isolated from the real project.
import unittest  # Run the host tests with Python's standard library.


def load_helper(name):
    path = Path(__file__).resolve().parents[1] / "scripts" / f"{name}.py"  # Find the installed helper by its actual repository path.
    spec = importlib.util.spec_from_file_location(name + "_test", path)  # Give this import a private test identity.
    module = importlib.util.module_from_spec(spec)  # Allocate the module without running its terminal entry point.
    spec.loader.exec_module(module)  # Import functions without performing runtime operations.
    return module  # Return the actual helper under test.


stack = load_helper("chroma_http_stack")  # Exercise the installed local-stack implementation.
cloud = load_helper("chroma_http_cloud")  # Check the image-source contract shared with optional cloud publication.


def valid_response():
    return {
        "index": {"connection_mode": "http", "collection": "nyc_landmarks", "count": 21127,
                  "data_version": "data-2026-10-26_v3", "index_build_id": "rag-20261101-174719-62c46847"},
        "retrieved_rules": "Rule context", "retrieved_permits": "Permit context",
        "matches": {
            "rule": [{"id": "rule_368", "document": "Rule context", "metadata": {"type": "rule"}}],
            "permit": [{"id": "permit_3735", "document": "Permit context", "metadata": {"type": "permit"}}],
        },
    }  # Represent a small valid response without pretending this fixture is real retrieval evidence.


class StackBoundaryTests(unittest.TestCase):
    def test_embedded_or_different_build_is_not_an_http_handoff(self):
        response = valid_response()
        self.assertIs(stack.validate_retrieval(response), response)
        for key, value in (("connection_mode", "embedded"), ("index_build_id", "some-other-build"), ("count", 0)):
            invalid = deepcopy(response)
            invalid["index"][key] = value
            with self.subTest(field=key), self.assertRaises(stack.StackError):
                stack.validate_retrieval(invalid)

    def test_empty_or_wrong_type_context_cannot_pass(self):
        for kind, field in (("rule", "retrieved_rules"), ("permit", "retrieved_permits")):
            missing = valid_response()
            missing["matches"][kind] = []
            with self.subTest(kind=kind, failure="missing"), self.assertRaises(stack.StackError):
                stack.validate_retrieval(missing)
            wrong = valid_response()
            wrong["matches"][kind][0]["metadata"]["type"] = "unrelated"
            with self.subTest(kind=kind, failure="type"), self.assertRaises(stack.StackError):
                stack.validate_retrieval(wrong)
            blank = valid_response()
            blank[field] = " "
            with self.subTest(kind=kind, failure="blank"), self.assertRaises(stack.StackError):
                stack.validate_retrieval(blank)

    def test_generation_or_compose_change_invalidates_selection(self):
        with tempfile.TemporaryDirectory() as temporary:
            workflow = object.__new__(stack.Stack)
            workflow.repo = Path(temporary)
            compose = workflow.repo / stack.COMPOSE_RELATIVE
            compose.write_text("services: {}\n")
            workflow.state = {"image_id": "sha256:" + "1" * 64, "code_sha256": "2" * 64,
                              "manifest": {"uri": stack.MANIFEST_URI, "generation": stack.MANIFEST_GENERATION},
                              "chroma_host_port": 18000, "rag_host_port": 18003, "project": stack.PROJECT,
                              "generation_model": "model-one", "generation_location": "global"}
            original = workflow.selection()
            for key, value in (("project", "another-project"), ("generation_model", "model-two"), ("generation_location", "us-central1")):
                before = workflow.state[key]
                workflow.state[key] = value
                with self.subTest(setting=key):
                    self.assertNotEqual(original, workflow.selection())
                workflow.state[key] = before
            compose.write_text("services: {chroma: {image: changed}}\n")
            self.assertNotEqual(original, workflow.selection())

    def test_local_and_cloud_source_identity_agree_and_detect_changed_input(self):
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary)
            names = ("services/rag_service/src/app.py", "services/rag_service/Dockerfile",
                     "services/rag_service/pyproject.toml", "services/rag_service/uv.lock", "data/example.py")
            for name in names:
                path = repo / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name + "\n")
            hashes = stack.source_hashes(repo)
            state = {"code_hashes": hashes, "code_sha256": stack.object_hash(hashes)}
            self.assertEqual(cloud.source_selection(repo, state), hashes)
            (repo / "data/example.py").write_text("changed input copied into the image\n")
            self.assertNotEqual(stack.object_hash(hashes), stack.object_hash(stack.source_hashes(repo)))
            with self.assertRaisesRegex(cloud.CloudError, "Source changed"):
                cloud.source_selection(repo, state)

    def test_privileged_or_invalid_host_ports_are_rejected(self):
        self.assertEqual(stack.validate_port(18000), 18000)
        for value in (0, 80, 65536, True, "18000"):
            with self.subTest(port=value), self.assertRaises(stack.StackError):
                stack.validate_port(value)


if __name__ == "__main__":
    unittest.main()  # Run the isolated host suite without Docker or cloud credentials.
