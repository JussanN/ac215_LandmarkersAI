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
    original_archive = ARCHIVE.read_bytes() if ARCHIVE.exists() else None
    fake_gsutil.write_text(
        "#!/bin/sh\n"
        "if [ \"$1\" = \"-q\" ] && [ \"$2\" = \"stat\" ]; then exit 1; fi\n"
        "printf '%s\\n' \"$@\" > \"$GSUTIL_LOG\"\n"
    )
    fake_gsutil.chmod(0o755)
    monkeypatch.setenv(
        "TRAINER_PACKAGE_URI",
        "gs://training-bucket/trainer/git-test/trainer.tar.gz",
    )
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
                "package/modeling/train_pathway_model.py",
                "package/modeling/pathway_model_config.json",
                "package/data/normalization/worktypes/taxonomy.json",
                "package/artifacts/feature_selection/final_feature_recommendations.csv",
            }
        assert upload_log.read_text().splitlines() == [
            "cp",
            "trainer.tar.gz",
            "gs://training-bucket/trainer/git-test/trainer.tar.gz",
        ]
    finally:
        if original_archive is None:
            ARCHIVE.unlink(missing_ok=True)
        else:
            ARCHIVE.write_bytes(original_archive)
        (MODELING_ROOT / "trainer.tar").unlink(missing_ok=True)


def test_extracted_archive_runs_help_without_repository_checkout(monkeypatch, tmp_path: Path):
    fake_gsutil = tmp_path / "gsutil"
    original_archive = ARCHIVE.read_bytes() if ARCHIVE.exists() else None
    fake_gsutil.write_text(
        "#!/bin/sh\n"
        "if [ \"$1\" = \"-q\" ] && [ \"$2\" = \"stat\" ]; then exit 1; fi\n"
        "exit 0\n"
    )
    fake_gsutil.chmod(0o755)
    monkeypatch.setenv(
        "TRAINER_PACKAGE_URI",
        "gs://training-bucket/trainer/git-test/trainer.tar.gz",
    )
    monkeypatch.setenv("PATH", f"{tmp_path}:{__import__('os').environ['PATH']}")
    try:
        subprocess.run(
            ["sh", str(SCRIPT)],
            cwd=MODELING_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        extraction = tmp_path / "extracted"
        extraction.mkdir()
        subprocess.run(
            ["tar", "-xzf", str(ARCHIVE), "-C", str(extraction)],
            check=True,
        )
        result = subprocess.run(
            [__import__('sys').executable, "-m", "trainer.task", "--help"],
            cwd=extraction / "package",
            check=False,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "--dataset-manifest" in result.stdout
    finally:
        if original_archive is None:
            ARCHIVE.unlink(missing_ok=True)
        else:
            ARCHIVE.write_bytes(original_archive)
        (MODELING_ROOT / "trainer.tar").unlink(missing_ok=True)
