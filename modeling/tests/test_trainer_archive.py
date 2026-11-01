"""Tests for the reference-shaped trainer archive build script."""

from pathlib import Path
import subprocess
import tarfile


MODELING_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = MODELING_ROOT / "package-trainer.sh"
ARCHIVE = MODELING_ROOT / "trainer.tar.gz"


def test_package_script_creates_trainer_archive_with_task_and_setup():
    try:
        result = subprocess.run(
            ["sh", str(SCRIPT)],
            cwd=MODELING_ROOT,
            text=True,
            capture_output=True,
            check=True,
        )
        assert result.stdout.strip().endswith(str(ARCHIVE))
        with tarfile.open(ARCHIVE, "r:gz") as archive:
            assert set(archive.getnames()) >= {
                "package/setup.py",
                "package/trainer/__init__.py",
                "package/trainer/task.py",
            }
    finally:
        ARCHIVE.unlink(missing_ok=True)
        (MODELING_ROOT / "trainer.tar").unlink(missing_ok=True)
