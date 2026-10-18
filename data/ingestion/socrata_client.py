"""Fetch all source rows using Socrata limit/offset pagination."""

import time
import requests
from .config import PAGE_SIZE


def fetch_dataset(
    api_url: str, page_size: int = PAGE_SIZE, *, where: str | None = None,
) -> list[dict]:
    """Return source records in stable row-ID order without transforming them."""
    if page_size <= 0:
        raise ValueError("page_size must be positive")

    records = []
    offset = 0
    while True:
        for attempt in range(3):
            try:
                params = {"$limit": page_size, "$offset": offset, "$order": ":id"}
                if where:
                    params["$where"] = where
                response = requests.get(
                    api_url,
                    params=params,
                    timeout=120,
                )
            except (requests.ConnectionError, requests.Timeout):
                if attempt == 2:
                    raise
            else:
                if response.status_code not in (500, 502, 503, 504) or attempt == 2:
                    response.raise_for_status()
                    break
            delay = 2 ** (attempt + 1)
            print(f"Socrata: retrying offset={offset} in {delay}s "
                  f"(attempt {attempt + 2}/3)", flush=True)
            time.sleep(delay)
        page = response.json()
        if not isinstance(page, list):
            raise ValueError(f"Expected a list of source records from {api_url}")
        records.extend(page)
        print(f"Socrata: downloaded {len(records)} rows from {api_url}", flush=True)
        if len(page) < page_size:
            return records
        offset += page_size
