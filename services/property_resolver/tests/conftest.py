"""Keep the standard suite independent of local secrets and the network."""

import pytest
import requests

from .. import config


@pytest.fixture(autouse=True)
def offline_environment(monkeypatch):
    monkeypatch.delenv("GEOCLIENT_API_KEY", raising=False)
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: None)

    def reject_network(*args, **kwargs):
        raise AssertionError("Tests must mock Geoclient; external requests are disabled.")

    monkeypatch.setattr(requests.sessions.Session, "request", reject_network)
