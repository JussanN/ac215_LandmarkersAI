"""Keep resolver checks independent of the public API."""

import pytest
import requests


@pytest.fixture(autouse=True)
def offline_environment(monkeypatch):
    """Block real HTTP calls during resolver tests."""

    def reject_network(*args, **kwargs):
        """Fail a test if it tries to make a real HTTP request."""
        raise AssertionError("Tests must mock GeoSearch; external requests are disabled.")

    monkeypatch.setattr(requests.sessions.Session, "request", reject_network)
