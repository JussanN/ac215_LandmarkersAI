"""Check Vertex pipeline compilation and submission boundaries without Vertex calls."""

import importlib.util
import json
from pathlib import Path

import pytest


@pytest.fixture
def pipeline(monkeypatch):
    monkeypatch.setenv("PIPELINE_IMAGE_URI", "us-central1-docker.pkg.dev/example/landmarkers/ml:sha")
    source = Path(__file__).resolve().parents[1] / "pipeline.py"
    spec = importlib.util.spec_from_file_location("ml_pipeline_under_test", source)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_compiled_templates_include_all_pipeline_stages(pipeline, tmp_path):
    combined = tmp_path / "pipeline.yaml"
    pipeline.compile_pipeline(str(combined), str(tmp_path))
    text = combined.read_text()
    assert "training-component" in text
    assert "data-processing-component" in text
    assert "data-preparation-component" in text
    assert all((tmp_path / name).is_file() for name in ("preparation.yaml", "processing.yaml", "training.yaml"))


def test_pipeline_records_the_exact_run_only_after_success(pipeline, monkeypatch, tmp_path):
    created = []

    class Job:
        resource_name = "projects/123/locations/us-central1/pipelineJobs/run-1"

        def __init__(self, **kwargs):
            created.append(kwargs)

        def run(self, **kwargs):
            assert kwargs["sync"] is True
            assert kwargs["service_account"].startswith("ml-workflow@")

    monkeypatch.setattr(pipeline.aiplatform, "init", lambda **kw: created.append(kw))
    monkeypatch.setattr(pipeline.aiplatform, "PipelineJob", Job)
    record = tmp_path / "evidence/run.json"
    pipeline.run_pipeline(
        "pipeline.yaml",
        "example",
        "us-central1",
        "gs://bucket/root/",
        "gs://bucket/raw/",
        "gs://bucket/prepared/",
        "gs://bucket/dataset/",
        "gs://bucket/trainer.tar.gz",
        "abc123",
        "gs://bucket/model/",
        "gs://bucket",
        "run-1",
        str(record),
    )
    saved = json.loads(record.read_text())
    assert saved["run_id"] == "run-1"
    assert saved["dataset_uri"] == "gs://bucket/dataset/"
    assert created[1]["enable_caching"] is False
    pipeline.run_stage(
        "training",
        "training.yaml",
        "example",
        "us-central1",
        "gs://bucket/root/",
        {"dataset_uri": "gs://bucket/dataset/"},
    )
    assert created[-1]["parameter_values"]["dataset_uri"] == "gs://bucket/dataset/"


def test_failed_pipeline_does_not_write_a_success_record(pipeline, monkeypatch, tmp_path):
    class BrokenJob:
        def __init__(self, **kwargs):
            pass

        def run(self, **kwargs):
            raise RuntimeError("Vertex training failed")

    monkeypatch.setattr(pipeline.aiplatform, "init", lambda **kw: None)
    monkeypatch.setattr(pipeline.aiplatform, "PipelineJob", BrokenJob)
    record = tmp_path / "run.json"
    with pytest.raises(RuntimeError, match="training failed"):
        pipeline.run_pipeline(
            "pipeline.yaml",
            "example",
            "us-central1",
            "gs://bucket/root/",
            "gs://bucket/raw/",
            "gs://bucket/prepared/",
            "gs://bucket/dataset/",
            "gs://bucket/trainer.tar.gz",
            "sha",
            "gs://bucket/model/",
            "gs://bucket",
            "run-1",
            str(record),
        )
    assert not record.exists()
