"""Exact-value permit lookups returning all source columns."""

import pandas as pd

from .csv_store import load_permits


def get_permits_by_borough(borough: str, *, data: pd.DataFrame | None = None) -> pd.DataFrame:
    frame = load_permits() if data is None else data
    return frame.loc[frame["borough"].eq(borough)].copy()


def get_permits_by_block(block: str, *, data: pd.DataFrame | None = None) -> pd.DataFrame:
    frame = load_permits() if data is None else data
    return frame.loc[frame["block"].eq(block)].copy()


def get_permits_by_borough_and_block(
    borough: str, block: str, *, data: pd.DataFrame | None = None,
) -> pd.DataFrame:
    frame = load_permits() if data is None else data
    return frame.loc[frame["borough"].eq(borough) & frame["block"].eq(block)].copy()


def get_permits_by_address(address: str, *, data: pd.DataFrame | None = None) -> pd.DataFrame:
    frame = load_permits() if data is None else data
    return frame.loc[frame["address"].eq(address)].copy()
