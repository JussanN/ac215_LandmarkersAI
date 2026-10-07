"""Configuration is loaded only when a live resolution is requested."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

GEOCLIENT_BASE_URL = "https://api.nyc.gov/geoclient/v2"
GEOCLIENT_SEARCH_URL = f"{GEOCLIENT_BASE_URL}/search"
REQUEST_TIMEOUT_SECONDS = 20
ENV_FILE = Path(__file__).with_name(".env")


class ConfigurationError(RuntimeError):
    """A live call cannot proceed with the local configuration."""


@dataclass(frozen=True)
class Settings:
    api_key: str = field(repr=False)
    search_url: str = GEOCLIENT_SEARCH_URL
    timeout: float = REQUEST_TIMEOUT_SECONDS


def get_settings() -> Settings:
    load_dotenv(ENV_FILE, override=False)
    key = os.getenv("GEOCLIENT_API_KEY", "").strip()
    if not key or key == "replace-with-your-key":
        raise ConfigurationError(
            "GEOCLIENT_API_KEY is not configured. Set it in the environment "
            "or services/property_resolver/.env for live requests."
        )
    return Settings(api_key=key)
