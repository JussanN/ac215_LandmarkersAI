"""Candidate lock generation never changes the checked-in production selection."""

import json

import pytest

from deployment.scripts.release_inputs import LOCK_PATH, load_reviewed
from scripts.propose_model_pin import propose


def test_proposes_valid_reviewable_pin(tmp_path):
    lock, original, schema = load_reviewed()
    gate_path = tmp_path / "gate.json"
    check_path = tmp_path / "endpoint.json"
    gate_path.write_text(json.dumps({"status": "passed", "model_output_uri": "gs://bucket/models/run-1/"}))
    check = {
        "status": "passed",
        "endpoint": lock["vertex"]["endpoint"],
        "traffic_percent": 100,
        "model_artifact_uri": "gs://bucket/models/run-1/model/",
        "image_uri": "us-central1-docker.pkg.dev/project/repo/image:" + "a" * 40,
        "deployed_model_id": "123",
        "model": "projects/project/locations/us-central1/models/456",
        "model_version_id": "7",
    }
    check_path.write_text(json.dumps(check))
    candidate = propose(gate_path, check_path, schema, tmp_path / "candidate")
    proposed, _, _ = load_reviewed(candidate)
    assert proposed["vertex"]["deployed_model_id"] == "123"
    assert proposed["vertex"]["registered_model_id"] == "456"
    assert proposed["vertex"]["model_version"] == "7"
    assert LOCK_PATH.read_bytes() == original

    check["model_artifact_uri"] = "gs://bucket/models/older/model/"
    check_path.write_text(json.dumps(check))
    with pytest.raises(ValueError, match="differs from the gated run"):
        propose(gate_path, check_path, schema, tmp_path / "rejected")
