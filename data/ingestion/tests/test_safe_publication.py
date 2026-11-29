"""Local tests for the existing no-replace-on-failure ingestion behavior."""

import subprocess
from pathlib import Path

import pytest

from data.ingestion import ingest_lpc_rules, run_ingestion


def test_failed_rules_download_keeps_existing_pdf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    output = tmp_path / "rules.pdf"
    original = b"%PDF-1.4\nexisting rules"
    output.write_bytes(original)

    def fail_download(*args, **kwargs) -> None:
        raise subprocess.CalledProcessError(22, "curl")

    monkeypatch.setattr(ingest_lpc_rules.subprocess, "run", fail_download)

    with pytest.raises(subprocess.CalledProcessError):
        ingest_lpc_rules.download_rules(output)

    assert output.read_bytes() == original


def test_failed_building_download_keeps_both_existing_raw_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    permits = tmp_path / "lpc_permits.csv"
    buildings = tmp_path / "lpc_buildings.csv"
    permits.write_text("old permits\n")
    buildings.write_text("old buildings\n")

    def write_new_permits(output: Path) -> None:
        output.write_text("new permits\n")

    def fail_buildings(output: Path) -> None:
        raise RuntimeError("simulated building download failure")

    monkeypatch.setattr(run_ingestion, "PERMIT_OUTPUT_PATH", permits)
    monkeypatch.setattr(run_ingestion, "BUILDING_OUTPUT_PATH", buildings)
    monkeypatch.setattr(run_ingestion, "ingest_permits", write_new_permits)
    monkeypatch.setattr(run_ingestion, "ingest_buildings", fail_buildings)

    with pytest.raises(RuntimeError, match="building download failure"):
        run_ingestion.main()

    assert permits.read_text() == "old permits\n"
    assert buildings.read_text() == "old buildings\n"
    assert not (tmp_path / ".lpc_permits.staging.csv").exists()
    assert not (tmp_path / ".lpc_buildings.staging.csv").exists()
