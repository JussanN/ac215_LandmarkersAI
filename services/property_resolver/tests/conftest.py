"""Keep resolver checks independent of the public API."""

import pytest
import requests

@pytest.fixture(autouse=True)
def offline_environment(monkeypatch):
    def reject_network(*args, **kwargs):
        raise AssertionError("Tests must mock GeoSearch; external requests are disabled.")

    monkeypatch.setattr(requests.sessions.Session, "request", reject_network)
