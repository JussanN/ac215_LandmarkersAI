"""Production traffic changes only for a gated, staged and verified model."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import switch_model_traffic as traffic


ENDPOINT = "projects/demo/locations/us-central1/endpoints/123"
IMAGE = "us-central1-docker.pkg.dev/demo/repo/serving:" + "a" * 40


def inputs(tmp_path, monkeypatch, check_result=None):
    gate = tmp_path / "gate.json"
    deployment = tmp_path / "staged.json"
    gate.write_text(json.dumps({"status": "passed", "model_output_uri": "gs://bucket/models/run-1/"}))
    deployment.write_text(
        json.dumps({"endpoint": ENDPOINT, "deployed_model_id": "222", "traffic_percentage": 0})
    )
    lock = {"project": "demo", "region": "us-central1", "vertex": {"endpoint": ENDPOINT, "deployed_model_id": "111"}}
    monkeypatch.setattr(traffic, "load_reviewed", lambda *_: (lock, b"", Path("schema.json")))
    endpoint = Mock()
    endpoint.traffic_split = {"111": 100}
    endpoint.list_models.return_value = [SimpleNamespace(id="111"), SimpleNamespace(id="222")]
    endpoint.update.side_effect = lambda traffic_split: setattr(endpoint, "traffic_split", traffic_split)
    client = Mock()
    client.Endpoint.return_value = endpoint
    monkeypatch.setattr(traffic, "aiplatform", client)
    check = check_result or {
        "deployed_model_id": "222",
        "model_artifact_uri": "gs://bucket/models/run-1/model/",
        "image_uri": IMAGE,
        "traffic_percent": 100,
    }
    monkeypatch.setattr(traffic, "check_endpoint", lambda *_: check)
    args = SimpleNamespace(
        gate_result=gate,
        deployment_record=deployment,
        rollback_record=tmp_path / "rollback.json",
        endpoint_check=tmp_path / "endpoint_check.json",
        image_uri=IMAGE,
        request=Path("request.json"),
        lock=Path("lock.yaml"),
    )
    return args, endpoint


def test_switches_only_after_gate_and_writes_verified_evidence(tmp_path, monkeypatch):
    args, endpoint = inputs(tmp_path, monkeypatch)
    traffic.promote(args)
    assert endpoint.traffic_split == {"222": 100}
    assert json.loads(args.endpoint_check.read_text())["deployed_model_id"] == "222"
    assert json.loads(args.rollback_record.read_text())["prior_split"] == {"111": 100}


def test_failed_prediction_restores_prior_traffic(tmp_path, monkeypatch):
    bad = {"deployed_model_id": "111", "model_artifact_uri": "gs://bucket/models/run-1/model/", "image_uri": IMAGE}
    args, endpoint = inputs(tmp_path, monkeypatch, bad)
    with pytest.raises(ValueError, match="did not use"):
        traffic.promote(args)
    assert endpoint.traffic_split == {"111": 100}
    assert not args.endpoint_check.exists()


def test_rejects_stale_production_selection_before_switch(tmp_path, monkeypatch):
    args, endpoint = inputs(tmp_path, monkeypatch)
    endpoint.traffic_split = {"other": 100}
    with pytest.raises(ValueError, match="differs from the reviewed"):
        traffic.promote(args)
    endpoint.update.assert_not_called()


def test_rollback_restores_prior_traffic_only_from_promoted_model(tmp_path, monkeypatch):
    args, endpoint = inputs(tmp_path, monkeypatch)
    traffic.promote(args)
    traffic.rollback(args.rollback_record, args.lock)
    assert endpoint.traffic_split == {"111": 100}
    endpoint.undeploy.assert_called_with("222", traffic_split={"111": 100})
    traffic.rollback(args.rollback_record, args.lock)  # already restored
    endpoint.traffic_split = {"333": 100}
    with pytest.raises(ValueError, match="Live traffic changed"):
        traffic.rollback(args.rollback_record, args.lock)


def test_cleanup_removes_unrouted_staged_model(tmp_path, monkeypatch):
    args, endpoint = inputs(tmp_path, monkeypatch)
    traffic.cleanup_staged(args.deployment_record, args.lock)
    endpoint.undeploy.assert_called_once_with("222", traffic_split={"111": 100})
    endpoint.update.assert_not_called()
