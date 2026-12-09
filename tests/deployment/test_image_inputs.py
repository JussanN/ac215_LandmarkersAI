"""Check that image tags change only with their actual build inputs."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deployment/scripts"))

from image_inputs import content_tag, tracked_inputs  # noqa: E402


class ImageInputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=self.root, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=self.root, check=True)
        self.write(".dockerignore", "var/\n")
        self.write("services/__init__.py", "")
        self.write("tests/__init__.py", "")
        for service in ("research_desk", "orchestrator", "property_resolver", "rag_service"):
            self.write(f"services/{service}/Dockerfile", "FROM scratch\n")
            self.write(f"services/{service}/app.py", "print('v1')\n")
        self.write("data/normalization/identifiers.py", "VALUE = 1\n")
        self.write("modeling/predictor.py", "VALUE = 1\n")
        self.write("artifacts/models/model.txt", "model\n")
        self.write("tests/orchestrator/test_app.py", "pass\n")
        self.write("tests/property_resolver/test_app.py", "pass\n")
        self.write("tests/rag_service/test_app.py", "pass\n")
        self.write("pytest.ini", "[pytest]\n")
        self.commit()

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)

    def commit(self):
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "test inputs"], cwd=self.root, check=True)

    def tag(self, service):
        return content_tag(self.root, service, tracked_inputs(self.root, service))

    def test_desk_edit_does_not_rebuild_other_services(self):
        services = ("research-desk", "orchestrator", "property-resolver", "rag-service")
        before = {service: self.tag(service) for service in services}
        self.write("services/research_desk/app.py", "print('v2')\n")
        with self.assertRaisesRegex(ValueError, "Commit research-desk build inputs"):
            self.tag("research-desk")
        self.commit()
        after = {service: self.tag(service) for service in before}
        self.assertNotEqual(before["research-desk"], after["research-desk"])
        for service in ("orchestrator", "property-resolver", "rag-service"):
            self.assertEqual(before[service], after[service])

    def test_shared_resolver_edit_rebuilds_only_its_dependents(self):
        services = ("research-desk", "orchestrator", "property-resolver", "rag-service")
        before = {service: self.tag(service) for service in services}
        self.write("services/property_resolver/app.py", "print('v2')\n")
        self.commit()
        after = {service: self.tag(service) for service in before}
        self.assertEqual(before["research-desk"], after["research-desk"])
        self.assertNotEqual(before["orchestrator"], after["orchestrator"])
        self.assertNotEqual(before["property-resolver"], after["property-resolver"])
        self.assertEqual(before["rag-service"], after["rag-service"])


if __name__ == "__main__":
    unittest.main()
