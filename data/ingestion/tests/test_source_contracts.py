"""Exercise pagination and source validation without calling public services."""

from pathlib import Path

import pytest
import requests

from data.ingestion import ingest_buildings, ingest_permits, socrata_client


class Reply:
    def __init__(self, rows, status=200):
        self.rows = rows
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        return self.rows


def test_socrata_pages_and_retries_without_duplicate_rows(monkeypatch):
    calls = []
    replies = [requests.Timeout(), Reply([{"id": 1}, {"id": 2}]), Reply([{"id": 3}])]

    def fake_get(url, *, params, timeout):
        calls.append((params["$offset"], params.get("$where")))
        answer = replies.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(socrata_client.requests, "get", fake_get)
    monkeypatch.setattr(socrata_client.time, "sleep", lambda seconds: None)
    assert socrata_client.fetch_dataset("https://example.test", 2, where="year > 2020") == [
        {"id": 1},
        {"id": 2},
        {"id": 3},
    ]
    assert calls == [(0, "year > 2020"), (0, "year > 2020"), (2, "year > 2020")]


def test_socrata_rejects_bad_page_and_exhausted_retry(monkeypatch):
    with pytest.raises(ValueError, match="positive"):
        socrata_client.fetch_dataset("https://example.test", 0)
    monkeypatch.setattr(socrata_client.requests, "get", lambda *a, **kw: Reply({"wrong": "shape"}))
    with pytest.raises(ValueError, match="list"):
        socrata_client.fetch_dataset("https://example.test")
    monkeypatch.setattr(socrata_client.requests, "get", lambda *a, **kw: Reply([], 503))
    monkeypatch.setattr(socrata_client.time, "sleep", lambda seconds: None)
    with pytest.raises(requests.HTTPError):
        socrata_client.fetch_dataset("https://example.test")


@pytest.mark.parametrize(
    "module,required",
    [
        (ingest_permits, {"received_date", "address", "block", "lot", "borough"}),
        (ingest_buildings, {"block", "lot", "borough"}),
    ],
)
def test_ingestion_rejects_missing_columns_and_publishes_valid_rows(module, required, monkeypatch, tmp_path: Path):
    monkeypatch.setattr(module, "fetch_dataset", lambda *args, **kwargs: [])
    ingest = getattr(module, module.__name__.rsplit(".", 1)[-1])
    with pytest.raises(ValueError, match="empty"):
        ingest(tmp_path / "raw.csv")
    monkeypatch.setattr(module, "fetch_dataset", lambda *args, **kwargs: [{"block": "1"}])
    with pytest.raises(ValueError, match="missing required fields"):
        ingest(tmp_path / "raw.csv")
    row = {name: name for name in required}
    monkeypatch.setattr(module, "fetch_dataset", lambda *args, **kwargs: [row])
    result = ingest(tmp_path / "raw.csv")
    assert len(result) == 1
    assert (tmp_path / "raw.csv").is_file()
