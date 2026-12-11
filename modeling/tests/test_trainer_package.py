"""Tests for the reference-shaped packaged trainer entry point."""

import importlib
from pathlib import Path
import subprocess
import sys


PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "package"


def task_module(monkeypatch):
    monkeypatch.syspath_prepend(str(PACKAGE_ROOT))
    sys.modules.pop("trainer.task", None)
    sys.modules.pop("trainer", None)
    return importlib.import_module("trainer.task")


def test_packaged_task_exposes_help():
    result = subprocess.run(
        [sys.executable, "-m", "trainer.task", "--help"],
        cwd=PACKAGE_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0
    assert "--dataset-manifest" in result.stdout
    assert "--model-dir" in result.stdout


def test_dataset_object_uri_normalizes_slashes(monkeypatch):
    task = task_module(monkeypatch)

    assert (
        task.dataset_object_uri("gs://bucket/datasets/model-training///", "/dataset_manifest.json")
        == "gs://bucket/datasets/model-training/dataset_manifest.json"
    )
    assert (
        task.dataset_object_uri("gs://bucket/datasets/model-training/\n", "dataset_manifest.json")
        == "gs://bucket/datasets/model-training/dataset_manifest.json"
    )


def test_packaged_task_delegates_manifest_and_model_directory(monkeypatch, tmp_path: Path):
    task = task_module(monkeypatch)
    manifest = tmp_path / "dataset_manifest.json"
    model_directory = tmp_path / "model"
    received = {}

    def fake_run(dataset_manifest, output_directory, config_path):
        received.update(
            {
                "dataset_manifest": dataset_manifest,
                "model_directory": output_directory,
                "config_path": config_path,
            }
        )
        return output_directory

    monkeypatch.setattr(task, "run_existing_training", fake_run)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "task.py",
            "--dataset-manifest",
            str(manifest),
            "--model-dir",
            str(model_directory),
        ],
    )

    task.main()

    assert received == {
        "dataset_manifest": manifest,
        "model_directory": model_directory,
        "config_path": None,
    }
