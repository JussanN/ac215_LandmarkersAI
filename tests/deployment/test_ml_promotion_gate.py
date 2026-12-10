"""The promotion gate accepts only metrics from the submitted training run."""

import hashlib
import json

import pytest

from scripts.check_ml_promotion import GateError, check_run, main


def write_json(path, value):
    path.write_text(json.dumps(value) + "\n")
    return path


@pytest.fixture
def run_files(tmp_path):
    run_id = "github-123-1"
    manifest = write_json(tmp_path / "dataset_manifest.json", {"git_commit": "abc123", "outputs": {}})
    record = write_json(
        tmp_path / "pipeline_run.json",
        {
            "run_id": run_id,
            "pipeline_job": "projects/test/locations/us-central1/pipelineJobs/456",
            "dataset_uri": "gs://bucket/datasets/runs/github-123-1/",
            "model_output_uri": "gs://bucket/models/runs/github-123-1/",
            "trainer_version": "abc123",
        },
    )
    metadata = write_json(
        tmp_path / "run_metadata.json",
        {
            "run_id": run_id,
            "dataset_uri": "gs://bucket/datasets/runs/github-123-1/",
            "model_output_uri": "gs://bucket/models/runs/github-123-1/model/",
            "trainer_version": "abc123",
            "dataset_manifest_git_commit": "abc123",
            "dataset_manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        },
    )
    evaluation = write_json(
        tmp_path / "evaluation_summary.json",
        {
            "validation_pr_auc": 0.3665,
            "development_test_pr_auc": 0.3586,
            "development_test_commission_recall": 0.6197,
        },
    )
    return evaluation, metadata, manifest, record, run_id


def test_passing_run_records_metrics_and_lineage(run_files, tmp_path):
    evaluation, metadata, manifest, record, run_id = run_files
    output = tmp_path / "gate_result.json"
    assert (
        main(
            [
                "--evaluation",
                str(evaluation),
                "--metadata",
                str(metadata),
                "--dataset-manifest",
                str(manifest),
                "--run-record",
                str(record),
                "--run-id",
                run_id,
                "--output",
                str(output),
            ]
        )
        == 0
    )
    result = json.loads(output.read_text())
    assert result["status"] == "passed"
    assert result["metrics"]["development_test_commission_recall"] == 0.6197
    assert result["dataset_manifest_sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest()


@pytest.mark.parametrize("bad_value", [0.29, float("nan"), None])
def test_failing_metric_blocks_promotion(run_files, bad_value, tmp_path):
    evaluation, metadata, manifest, record, run_id = run_files
    metrics = json.loads(evaluation.read_text())
    metrics["validation_pr_auc"] = bad_value
    write_json(evaluation, metrics)
    output = tmp_path / "gate_result.json"
    assert (
        main(
            [
                "--evaluation",
                str(evaluation),
                "--metadata",
                str(metadata),
                "--dataset-manifest",
                str(manifest),
                "--run-record",
                str(record),
                "--run-id",
                run_id,
                "--output",
                str(output),
            ]
        )
        == 1
    )
    assert json.loads(output.read_text())["status"] == "failed"


def test_stale_run_metadata_blocks_promotion(run_files):
    evaluation, metadata, manifest, record, run_id = run_files
    details = json.loads(metadata.read_text())
    details["run_id"] = "old-run"
    write_json(metadata, details)
    with pytest.raises(GateError, match="Training run ID"):
        check_run(evaluation, metadata, manifest, record, run_id)
