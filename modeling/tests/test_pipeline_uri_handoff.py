"""Guard the literal URI values handed between Vertex pipeline components."""

import importlib.util
from pathlib import Path

from modeling import dataset_manifest


def test_processing_hands_training_an_exact_dataset_prefix(monkeypatch, tmp_path: Path):
    module_path = Path(__file__).resolve().parents[2] / "ml-workflow" / "component_runner.py"
    spec = importlib.util.spec_from_file_location("component_runner_under_test", module_path)
    assert spec and spec.loader
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)

    monkeypatch.setattr(runner, "get_repository_root", lambda: tmp_path)
    monkeypatch.setattr(
        runner,
        "download_gcs_file",
        lambda uri, destination: destination.write_text(uri),
    )
    monkeypatch.setattr(runner, "upload_directory", lambda directory, uri: None)
    monkeypatch.setattr(dataset_manifest, "load_dataset_manifest", lambda path: None)

    def fake_run(command, working_directory):
        if "modeling.prepare_datasets" in command:
            output = Path(command[command.index("--output-dir") + 1])
            for name in ("train.csv", "validation.csv", "test.csv", "dataset_manifest.json"):
                (output / name).write_text("fixture")
        elif "modeling.feature_selection" in command:
            recommendations = tmp_path / "artifacts/feature_selection/final_feature_recommendations.csv"
            recommendations.parent.mkdir(parents=True, exist_ok=True)
            recommendations.write_text("fixture")

    monkeypatch.setattr(runner, "run_command", fake_run)
    output_path = tmp_path / "handoff/dataset_uri"
    runner.process_data(
        "gs://bucket/prepared/permits.csv",
        "gs://bucket/prepared/buildings.csv",
        "gs://bucket/datasets/run-1/",
        tmp_path / "output",
        output_path,
    )

    assert output_path.read_text() == "gs://bucket/datasets/run-1/"
