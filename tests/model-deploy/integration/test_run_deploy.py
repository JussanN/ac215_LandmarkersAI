"""Check the deployment launcher's command handoff without cloud access."""

import json
import os
from pathlib import Path
import shlex
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[3]
LAUNCHER = ROOT / "model-deploy/run_deploy.sh"
REQUIRED_CONFIG = {
    "GCP_PROJECT": "demo-project",
    "GCP_REGION": "us-central1",
    "MODEL_ARTIFACT_URI": "gs://demo-bucket/models/run-42/",
}
CONFIG_KEYS = (
    *REQUIRED_CONFIG,
    "ENDPOINT_DISPLAY_NAME",
    "MODEL_DISPLAY_NAME",
    "MACHINE_TYPE",
    "SERVING_IMAGE_URI",
    "VERTEX_PREDICTION_SERVICE_ACCOUNT",
)
STUB = """#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys

with Path(os.environ["RUN_DEPLOY_CALL_LOG"]).open("a", encoding="utf-8") as output:
    output.write(json.dumps([Path(sys.argv[0]).name, *sys.argv[1:]]) + "\\n")
"""


def run_launcher(tmp_path, config_values):
    """Source a temporary config and record every stubbed external command."""
    stub_dir = tmp_path / "bin"
    stub_dir.mkdir()
    for name in ("gcloud", "docker", "uv"):
        stub = stub_dir / name
        stub.write_text(STUB, encoding="utf-8")
        stub.chmod(0o755)
    config = tmp_path / "config.env"
    config.write_text(
        "".join(f"{name}={shlex.quote(value)}\n" for name, value in config_values.items()), encoding="utf-8"
    )
    call_log = tmp_path / "calls.jsonl"
    env = os.environ.copy()
    for name in CONFIG_KEYS:
        env.pop(name, None)
    env.update(
        CONFIG_FILE=str(config),
        RUN_DEPLOY_CALL_LOG=str(call_log),
        PATH=f"{stub_dir}{os.pathsep}{os.environ.get('PATH', os.defpath)}",
    )
    result = subprocess.run(["bash", str(LAUNCHER)], cwd=ROOT, env=env, capture_output=True, text=True, timeout=20)
    calls = (
        [json.loads(line) for line in call_log.read_text(encoding="utf-8").splitlines()] if call_log.exists() else []
    )
    return result, calls


@pytest.mark.parametrize("missing", tuple(REQUIRED_CONFIG))
def test_missing_required_config_stops_before_external_commands(tmp_path, missing):
    config = {name: value for name, value in REQUIRED_CONFIG.items() if name != missing}

    result, calls = run_launcher(tmp_path, config)

    assert result.returncode != 0
    assert f"Set {missing}" in result.stderr
    assert calls == []


def test_default_image_and_deployment_arguments_reach_the_cli(tmp_path):
    result, calls = run_launcher(tmp_path, REQUIRED_CONFIG)

    assert result.returncode == 0, result.stderr
    image = "us-central1-docker.pkg.dev/demo-project/landmarkersai/pathway-serving:latest"
    assert calls == [
        ["gcloud", "storage", "ls", REQUIRED_CONFIG["MODEL_ARTIFACT_URI"]],
        ["gcloud", "auth", "configure-docker", "us-central1-docker.pkg.dev"],
        ["docker", "build", "-f", "model-deploy/Dockerfile", "-t", image, "."],
        ["docker", "push", image],
        [
            "uv",
            "run",
            "--project",
            "modeling",
            "--locked",
            "python",
            "model-deploy/deploy_model.py",
            "--project",
            "demo-project",
            "--region",
            "us-central1",
            "--model-artifact-uri",
            REQUIRED_CONFIG["MODEL_ARTIFACT_URI"],
            "--serving-image-uri",
            image,
            "--endpoint-display-name",
            "landmarkers-ai-pathway-endpoint",
            "--model-display-name",
            "landmarkers-ai-pathway",
            "--machine-type",
            "n1-standard-2",
        ],
    ]


def test_custom_image_region_and_service_account_reach_the_cli(tmp_path):
    image = "europe-west1-docker.pkg.dev/demo-project/custom/pathway:v4"
    service_account = "predictor@demo-project.iam.gserviceaccount.com"
    config = {
        **REQUIRED_CONFIG,
        "GCP_REGION": "europe-west1",
        "SERVING_IMAGE_URI": image,
        "VERTEX_PREDICTION_SERVICE_ACCOUNT": service_account,
        "ENDPOINT_DISPLAY_NAME": "custom endpoint",
        "MODEL_DISPLAY_NAME": "custom model",
        "MACHINE_TYPE": "n1-standard-4",
    }

    result, calls = run_launcher(tmp_path, config)

    assert result.returncode == 0, result.stderr
    assert calls[0] == ["gcloud", "storage", "ls", REQUIRED_CONFIG["MODEL_ARTIFACT_URI"]]
    assert calls[1] == ["gcloud", "auth", "configure-docker", "europe-west1-docker.pkg.dev"]
    assert calls[2] == ["docker", "build", "-f", "model-deploy/Dockerfile", "-t", image, "."]
    assert calls[3] == ["docker", "push", image]
    assert len(calls) == 5
    deploy = calls[4]
    assert deploy[:7] == ["uv", "run", "--project", "modeling", "--locked", "python", "model-deploy/deploy_model.py"]
    assert deploy[deploy.index("--region") + 1] == "europe-west1"
    assert deploy[deploy.index("--model-artifact-uri") + 1] == REQUIRED_CONFIG["MODEL_ARTIFACT_URI"]
    assert deploy[deploy.index("--serving-image-uri") + 1] == image
    assert deploy[deploy.index("--endpoint-display-name") + 1] == "custom endpoint"
    assert deploy[deploy.index("--model-display-name") + 1] == "custom model"
    assert deploy[deploy.index("--machine-type") + 1] == "n1-standard-4"
    assert deploy[deploy.index("--service-account") + 1] == service_account
