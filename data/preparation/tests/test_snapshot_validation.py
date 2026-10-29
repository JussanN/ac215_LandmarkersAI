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
