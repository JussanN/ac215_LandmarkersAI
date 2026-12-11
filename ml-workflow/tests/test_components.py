"""Exercise Vertex component handoffs and local failures without cloud calls."""

import importlib.util
import json
from pathlib import Path

import pytest


@pytest.fixture
def runner():
    source = Path(__file__).resolve().parents[1] / "component_runner.py"
    spec = importlib.util.spec_from_file_location("ml_component_runner", source)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_preparation_and_processing_publish_expected_artifacts(runner, monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "get_repository_root", lambda: tmp_path)
    uploaded = []
    monkeypatch.setattr(runner, "upload_file", lambda uri, source: uploaded.append((uri, source)))
    monkeypatch.setattr(runner, "upload_directory", lambda directory, uri: uploaded.append((uri, directory)))
    monkeypatch.setattr(runner, "download_gcs_file", lambda uri, path: path.write_text(uri))

    def fake_command(command, working_directory):
        if "data.ingestion.run_ingestion" in command:
            for name in ("lpc_permits.csv", "lpc_buildings.csv"):
                (tmp_path / "data/datasets/raw" / name).write_text("source")
        if "data.preparation.prepare_permits" in command or "data.preparation.prepare_buildings" in command:
            prepared = tmp_path / "data/datasets/prepared"
            prepared.mkdir(parents=True, exist_ok=True)
            for name in ("lpc_permits.csv", "lpc_buildings.csv"):
                (prepared / name).write_text("prepared")
        if "modeling.prepare_datasets" in command:
            out = Path(command[command.index("--output-dir") + 1])
            for name in ("train.csv", "validation.csv", "test.csv", "dataset_manifest.json"):
                (out / name).write_text("data")
        if "modeling.feature_selection" in command:
            path = tmp_path / "artifacts/feature_selection/final_feature_recommendations.csv"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("feature,recommendation\nwork_interior,KEEP\n")

    monkeypatch.setattr(runner, "run_command", fake_command)
    from modeling import dataset_manifest

    monkeypatch.setattr(dataset_manifest, "load_dataset_manifest", lambda path: None)

    permits_uri = tmp_path / "handoff/permits"
    buildings_uri = tmp_path / "handoff/buildings"
    runner.prepare_data("gs://bucket/raw/run/", "gs://bucket/prepared/run/", permits_uri, buildings_uri)
    assert permits_uri.read_text().strip() == "gs://bucket/prepared/run/lpc_permits.csv"
    assert buildings_uri.read_text().strip() == "gs://bucket/prepared/run/lpc_buildings.csv"
    assert any(uri.endswith("/lpc_permits.csv") for uri, _ in uploaded)

    dataset_uri = tmp_path / "handoff/dataset"
    runner.process_data(
        permits_uri.read_text().strip(),
        buildings_uri.read_text().strip(),
        "gs://bucket/model-training/run/",
        tmp_path / "split-output",
        dataset_uri,
    )
    assert dataset_uri.read_text().strip() == "gs://bucket/model-training/run/"
    assert (tmp_path / "split-output/final_feature_recommendations.csv").is_file()
    assert any(uri == "gs://bucket/model-training/run/" for uri, _ in uploaded)


def test_training_and_evaluation_require_manifest_and_expose_report(runner, monkeypatch, tmp_path):
    data = tmp_path / "dataset"
    data.mkdir()
    with pytest.raises(FileNotFoundError, match="manifest"):
        runner.train(data, tmp_path / "model", tmp_path / "evaluation")
    (data / "dataset_manifest.json").write_text("{}")
    with pytest.raises(FileNotFoundError, match="recommendations"):
        runner.train(data, tmp_path / "model", tmp_path / "evaluation")
    (data / "final_feature_recommendations.csv").write_text("feature\n")
    monkeypatch.setattr(runner, "get_repository_root", lambda: tmp_path)
    from modeling import train_pathway_model

    calls = []
    monkeypatch.setattr(train_pathway_model, "run_all", lambda *a, **kw: calls.append(kw))
    runner.train(data, tmp_path / "model", tmp_path / "evaluation", "gs://bucket/dataset/")
    assert calls[0]["model_directory"] == tmp_path / "model"
    summary = tmp_path / "evaluation/evaluation_summary.json"
    summary.write_text('{"pr_auc": 0.7}')
    report = tmp_path / "report.json"
    runner.evaluate(tmp_path / "model", tmp_path / "evaluation", report)
    assert json.loads(report.read_text())["pr_auc"] == 0.7
    summary.unlink()
    (tmp_path / "model/model.cbm").write_text("model")
    runner.evaluate(tmp_path / "model", tmp_path / "evaluation", report)
    assert "model.cbm" in json.loads(report.read_text())["model_files"]


def test_bad_gcs_uri_and_failed_subprocess_stop_component(runner, monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="gs://"):
        runner.parse_gcs_uri("https://example.org/not-gcs")
    with pytest.raises(ValueError, match="object name"):
        runner.upload_file("gs://bucket/", tmp_path / "unused")
    import subprocess

    monkeypatch.setattr(
        runner.subprocess,
        "run",
        lambda *a, **kw: (_ for _ in ()).throw(subprocess.CalledProcessError(2, "failed-stage")),
    )
    with pytest.raises(subprocess.CalledProcessError):
        runner.run_command(["failed-stage"], tmp_path)


def test_preprocess_stages_splits_and_recommendations(runner, monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "get_repository_root", lambda: tmp_path)
    monkeypatch.setattr(runner, "download_gcs_file", lambda uri, path: path.write_text(uri))

    def fake_command(command, working_directory):
        if "modeling.prepare_datasets" in command:
            output = Path(command[command.index("--output-dir") + 1])
            for filename in ("train.csv", "validation.csv", "test.csv", "dataset_manifest.json"):
                (output / filename).write_text(filename)
        if "modeling.feature_selection" in command:
            recommendation = tmp_path / "artifacts/feature_selection/final_feature_recommendations.csv"
            recommendation.parent.mkdir(parents=True, exist_ok=True)
            recommendation.write_text("feature,recommendation\nwork_interior,KEEP\n")

    monkeypatch.setattr(runner, "run_command", fake_command)
    output = tmp_path / "dataset"
    runner.preprocess("gs://bucket/prepared/permits.csv", "gs://bucket/prepared/buildings.csv", output)
    assert (output / "train.csv").read_text() == "train.csv"
    assert (output / "final_feature_recommendations.csv").is_file()
    assert (tmp_path / "data/datasets/modeling/validation.csv").is_file()


def test_component_cli_evaluates_and_rejects_missing_arguments(runner, monkeypatch, tmp_path):
    import sys

    model = tmp_path / "model"
    evaluation = tmp_path / "evaluation"
    model.mkdir()
    evaluation.mkdir()
    (evaluation / "evaluation_summary.json").write_text('{"pr_auc": 0.75}')
    output = tmp_path / "report.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "component_runner.py",
            "evaluate",
            "--model-dir",
            str(model),
            "--evaluation-dir",
            str(evaluation),
            "--output",
            str(output),
        ],
    )
    runner.main()
    assert json.loads(output.read_text())["pr_auc"] == 0.75
    monkeypatch.setattr(sys, "argv", ["component_runner.py", "evaluate"])
    with pytest.raises(SystemExit) as error:
        runner.main()
    assert error.value.code == 2
