"""A submitted pipeline exposes its exact run and immutable output prefixes."""

import importlib.util
import json
from pathlib import Path
from unittest.mock import Mock


PIPELINE_PATH = Path(__file__).resolve().parents[2] / "ml-workflow/pipeline.py"


def test_pipeline_record_binds_run_id_and_outputs(monkeypatch, tmp_path):
    monkeypatch.setenv("PIPELINE_IMAGE_URI", "example.invalid/landmarkers/ml-workflow:test")
    spec = importlib.util.spec_from_file_location("landmarkers_ml_pipeline_test", PIPELINE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    job = Mock()
    job.resource_name = "projects/test/locations/us-central1/pipelineJobs/456"
    monkeypatch.setattr(module.aiplatform, "PipelineJob", Mock(return_value=job))
    monkeypatch.setattr(module.aiplatform, "init", Mock())
    record = tmp_path / "pipeline_run.json"

    module.run_pipeline(
        template_path="pipeline.yaml",
        project="test",
        region="us-central1",
        pipeline_root="gs://bucket/pipeline-root/",
        raw_output_uri="gs://bucket/raw/runs/run-1/",
        prepared_output_uri="gs://bucket/prepared/runs/run-1/",
        dataset_uri="gs://bucket/datasets/runs/run-1/",
        trainer_package_uri="gs://bucket/trainer/runs/run-1/trainer.tar.gz",
        trainer_version="abc123",
        model_output_uri="gs://bucket/models/runs/run-1/",
        staging_bucket="gs://bucket",
        run_id="run-1",
        run_record=str(record),
    )

    parameters = module.aiplatform.PipelineJob.call_args.kwargs["parameter_values"]
    assert parameters["run_id"] == "run-1"
    assert parameters["dataset_uri"] == "gs://bucket/datasets/runs/run-1/"
    assert parameters["model_output_uri"] == "gs://bucket/models/runs/run-1/"
    assert job.run.call_args.kwargs["sync"] is True
    saved = json.loads(record.read_text())
    assert saved["pipeline_job"] == job.resource_name
    assert saved["run_id"] == "run-1"
