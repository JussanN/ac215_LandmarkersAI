"""Ensure a failed validation stops snapshot before DVC is invoked."""

import os
import subprocess
from pathlib import Path


def test_snapshot_does_not_call_dvc_after_validation_failure(tmp_path: Path) -> None:
    commands = tmp_path / "commands.log"
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "python").write_text(
        "#!/bin/sh\necho python \"$@\" >> \"$CALL_LOG\"\nexit 1\n"
    )
    (bin_dir / "dvc").write_text(
        "#!/bin/sh\necho dvc \"$@\" >> \"$CALL_LOG\"\nexit 0\n"
    )
    for command in bin_dir.iterdir():
        command.chmod(0o755)

    script = Path(__file__).resolve().parents[3] / "data/docker/data-command.sh"
    environment = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "CALL_LOG": str(commands),
    }
    result = subprocess.run(
        ["sh", str(script), "snapshot"],
        cwd=tmp_path,
        env=environment,
        text=True,
        capture_output=True,
    )

    assert result.returncode != 0
    assert commands.read_text().splitlines() == ["python -m data.preparation.validation"]


def test_snapshot_adds_only_shared_datasets(tmp_path: Path) -> None:
    commands = tmp_path / "commands.log"
    bin_dir = tmp_path / "bin"
    repository = tmp_path / "repository"
    bin_dir.mkdir()
    (bin_dir / "python").write_text("#!/bin/sh\necho python \"$@\" >> \"$CALL_LOG\"\n")
    (bin_dir / "dvc").write_text("#!/bin/sh\necho dvc \"$@\" >> \"$CALL_LOG\"\n")
    for command in bin_dir.iterdir():
        command.chmod(0o755)

    shared_datasets = [
        "data/datasets/raw/lpc_permits.csv",
        "data/datasets/raw/lpc_buildings.csv",
        "data/datasets/prepared/lpc_permits.csv",
        "data/datasets/prepared/lpc_buildings.csv",
        "data/datasets/rag/lpc_rules/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf",
    ]
    for dataset in shared_datasets:
        pointer = repository / f"{dataset}.dvc"
        pointer.parent.mkdir(parents=True, exist_ok=True)
        pointer.write_text("outs: []\n")
        (tmp_path / dataset).parent.mkdir(parents=True, exist_ok=True)

    script = Path(__file__).resolve().parents[3] / "data/docker/data-command.sh"
    environment = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "CALL_LOG": str(commands),
        "HOST_REPOSITORY_ROOT": str(repository),
    }
    result = subprocess.run(
        ["sh", str(script), "snapshot"],
        cwd=tmp_path,
        env=environment,
        text=True,
        capture_output=True,
    )

    assert result.returncode == 0, result.stderr
    assert commands.read_text().splitlines() == [
        "python -m data.preparation.validation",
        *(f"dvc add {dataset}" for dataset in shared_datasets),
        "dvc push",
        "dvc status",
    ]


def test_prepare_runs_only_shared_preparation_modules(tmp_path: Path) -> None:
    commands = tmp_path / "commands.log"
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    python = bin_dir / "python"
    python.write_text("#!/bin/sh\necho python \"$@\" >> \"$CALL_LOG\"\n")
    python.chmod(0o755)

    script = Path(__file__).resolve().parents[3] / "data/docker/data-command.sh"
    environment = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "CALL_LOG": str(commands),
    }
    result = subprocess.run(
        ["sh", str(script), "prepare"],
        cwd=tmp_path,
        env=environment,
        text=True,
        capture_output=True,
    )

    assert result.returncode == 0, result.stderr
    assert commands.read_text().splitlines() == [
        "python -m data.preparation.prepare_permits",
        "python -m data.preparation.prepare_buildings",
    ]
