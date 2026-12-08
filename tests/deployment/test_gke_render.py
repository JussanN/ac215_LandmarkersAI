"""The final GKE manifest must match the reviewed target and release."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "deployment/scripts"


class RenderGuardTests(unittest.TestCase):
    def test_target_and_serving_mismatches_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            # Canonicalize macOS /var -> /private/var before Kustomize resolves paths.
            temporary = Path(directory).resolve()
            lock = yaml.safe_load((ROOT / "deployment/releases/production/release-lock.yaml").read_text())
            registry = f"{lock['region']}-docker.pkg.dev/{lock['project']}/{lock['target']['registry']}"
            bundle = temporary / "release-bundle.json"
            overlay = temporary / "gke-generated/kustomization.yaml"
            create = [sys.executable, str(SCRIPTS / "release-bundle.py"), "create", "--output", str(bundle)]
            for number, service in enumerate(("research-desk", "orchestrator", "property-resolver", "rag-service"), 1):
                create.extend(["--image", f"{service}={registry}/{service}@sha256:{number:064x}"])
            subprocess.run(create, cwd=ROOT, check=True, capture_output=True, text=True)
            subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "release-bundle.py"),
                    "render",
                    "--bundle",
                    str(bundle),
                    "--overlay",
                    str(overlay),
                    "--digest-list",
                    str(temporary / "digests.txt"),
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )
            raw = Path(directory) / "raw.yaml"
            rendered = Path(directory) / "rendered.yaml"
            with raw.open("w") as handle:
                subprocess.run(["kubectl", "kustomize", str(overlay.parent)], cwd=ROOT, stdout=handle, check=True)
            subprocess.run([sys.executable, str(SCRIPTS / "render-locked.py"), str(raw), str(rendered)], check=True)
            docs = list(yaml.safe_load_all(rendered.read_text()))

            def rejected(kind, mutate):
                changed = [yaml.safe_load(yaml.safe_dump(doc)) for doc in docs]
                doc = next(
                    item
                    for item in changed
                    if item
                    and item["kind"] == kind
                    and (kind != "Deployment" or item["metadata"]["name"] == "research-desk")
                )
                mutate(doc)
                rendered.write_text(yaml.safe_dump_all(changed))
                result = subprocess.run(
                    [sys.executable, str(SCRIPTS / "check-gke-render.py"), str(rendered)],
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(result.returncode, 0)

            rejected("Gateway", lambda d: d["spec"]["addresses"][0].update(value="wrong-address"))
            rejected("HTTPRoute", lambda d: d["spec"].update(hostnames=["wrong.example"]))
            rejected("ConfigMap", lambda d: d["data"].update(GOOGLE_CLOUD_PROJECT="wrong-project"))
            rejected("ConfigMap", lambda d: d["data"].update(RAG_EXPECTED_INDEX_BUILD_ID="wrong-index"))
            rejected(
                "Deployment",
                lambda d: d["spec"]["template"]["spec"]["containers"][0]["env"].append(
                    {"name": "DESK_ANALYST_MODEL", "value": "wrong-model"}
                ),
            )
