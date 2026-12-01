"""Offline checks for MS5 routes, backend isolation, and the training/serving contract."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from render import render


class DeploymentContract(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.source = Path(self.folder.name, "model-source.json")
        self.source.write_text(json.dumps({
            "lpc_buildings.csv": {"uri": "gs://team-data/releases/nov/lpc_buildings.csv", "generation": "341"},
            "lpc_permits.csv": {"uri": "gs://team-data/releases/nov/lpc_permits.csv", "generation": "387"},
        }))
        self.settings = {
            "GCP_PROJECT": "test-project",
            "IMAGE_PREFIX": "us-central1-docker.pkg.dev/test-project/ms5",
            "IMAGE_TAG": "run-51",
            "MODEL_URI": "gs://team-model/ms5/releases/run-51/model",
            "MODEL_SOURCE_FILE": str(self.source),
        }

    def test_live_service_routing_and_model_gate(self):
        items = render(self.settings)["items"]
        self.assertEqual(len(items), 10)
        services = {i["metadata"]["name"]: i["spec"] for i in items if i["kind"] == "Service"}
        deployments = {i["metadata"]["name"]: i["spec"] for i in items if i["kind"] == "Deployment"}
        self.assertEqual(set(services), set(deployments))
        self.assertEqual([n for n, s in services.items() if s["type"] == "LoadBalancer"], ["research-desk"])
        env = {}
        for name, deployment in deployments.items():
            container = deployment["template"]["spec"]["containers"][0]
            env[name] = {v["name"]: v["value"] for v in container["env"]}
            self.assertEqual(services[name]["selector"], deployment["selector"]["matchLabels"])
            self.assertEqual(services[name]["ports"][0]["targetPort"], container["ports"][0]["name"])
            self.assertEqual(container["image"], f"{self.settings['IMAGE_PREFIX']}/{name}:run-51")
        self.assertEqual(env["classifier"]["MODEL_GATE_REQUIRED"], "1")
        self.assertEqual(env["classifier"]["AIP_STORAGE_URI"], self.settings["MODEL_URI"])
        self.assertEqual(env["orchestrator"]["CLASSIFIER_URL"], "http://classifier:8080/predict")
        self.assertEqual(env["orchestrator"]["PREPARED_BUILDINGS_GENERATION"], "341")
        self.assertEqual(env["orchestrator"]["GCS_MODEL_BUCKET"], "team-data")
        self.assertEqual(env["orchestrator"]["GCS_DATASET_PREFIX"], "releases/nov/")
        self.assertEqual(env["research-desk"]["DESK_ANALYZE_URL"], "http://orchestrator:8080/analyze")
        self.assertEqual(deployments["research-desk"]["strategy"], {"type": "Recreate"})
        self.assertEqual(env["research-desk"]["DESK_MODE"], "live")
        self.assertGreater(int(env["rag-service"]["RAG_MANIFEST_GENERATION"]), 0)

    def test_missing_required_source_is_rejected(self):
        self.source.unlink()
        with self.assertRaises(FileNotFoundError):
            render(self.settings)

    def test_invalid_manifest_override_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "together"):
            render({**self.settings, "LIVE_CONFIG_JSON": '{"RAG_MANIFEST_GENERATION":"12"}'})

    def test_unpinned_or_misnamed_building_object_is_rejected(self):
        inputs = json.loads(self.source.read_text())
        for field, value in (("generation", "latest"), ("uri", "gs://bucket/other.csv")):
            with self.subTest(field=field):
                with patch.dict(inputs["lpc_buildings.csv"], {field: value}):
                    self.source.write_text(json.dumps(inputs))
                    with self.assertRaises(ValueError):
                        render(self.settings)


if __name__ == "__main__":
    unittest.main()
