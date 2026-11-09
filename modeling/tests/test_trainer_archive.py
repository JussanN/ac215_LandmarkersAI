"""Tests for the reference-shaped trainer archive build script."""

from pathlib import Path
import subprocess
import tarfile


MODELING_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = MODELING_ROOT / "package-trainer.sh"
ARCHIVE = MODELING_ROOT / "trainer.tar.gz"


def test_package_script_creates_and_uploads_trainer_archive(monkeypatch, tmp_path: Path):
    fake_gsutil = tmp_path / "gsutil"
    upload_log = tmp_path / "upload.log"
    fake_gsutil.write_text(
        "#!/bin/sh\nprintf '%s\\n' \"$@\" > \"$GSUTIL_LOG\"\n"
    )
    fake_gsutil.chmod(0o755)
    monkeypatch.setenv("GCS_BUCKET_URI", "gs://training-bucket")
    monkeypatch.setenv("GSUTIL_LOG", str(upload_log))
    monkeypatch.setenv("PATH", f"{tmp_path}:{__import__('os').environ['PATH']}")
    try:
        result = subprocess.run(
            ["sh", str(SCRIPT)],
            cwd=MODELING_ROOT,
            text=True,
            capture_output=True,
            check=True,
        )
        assert result.returncode == 0
        with tarfile.open(ARCHIVE, "r:gz") as archive:
            assert set(archive.getnames()) >= {
                "package/setup.py",
                "package/trainer/__init__.py",
                "package/trainer/task.py",
            }
        assert upload_log.read_text().splitlines() == [
            "cp",
            "trainer.tar.gz",
            "gs://training-bucket/trainer.tar.gz",
        ]
    finally:
        ARCHIVE.unlink(missing_ok=True)
        (MODELING_ROOT / "trainer.tar").unlink(missing_ok=True)
