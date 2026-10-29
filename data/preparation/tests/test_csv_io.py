"""Tests for the CSV writer's existing atomic replacement behavior."""

from pathlib import Path

import pandas as pd
import pytest

from data.csv_io import write_csv


def test_failed_csv_generation_keeps_existing_file(tmp_path: Path) -> None:
    output = tmp_path / "prepared.csv"
    original = "old,data\n1,2\n"
    output.write_text(original)

    def broken_chunks():
        yield pd.DataFrame({"data": ["new"]})
        raise RuntimeError("simulated transform failure")

    with pytest.raises(RuntimeError, match="transform failure"):
        write_csv(broken_chunks(), output)

    assert output.read_text() == original
