"""Exact lookups over the prepared LPC building dataset."""

import pandas as pd
from .csv_store import load_prepared_buildings


def get_buildings_by_borough_and_block(
    borough: str, block: str, *, data: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Find prepared building rows for an exact borough and block."""
    frame = load_prepared_buildings() if data is None else data
    return frame.loc[
        frame["borough_normalized"].eq(borough)
        & frame["block_normalized"].eq(block)
    ].copy()


def get_buildings_by_bbl(bbl: str, *, data: pd.DataFrame | None = None) -> pd.DataFrame:
    """Find prepared building rows for an exact BBL - a special number used for identifying buildings."""
    frame = load_prepared_buildings() if data is None else data
    return frame.loc[frame["bbl_normalized"].eq(bbl)].copy()


def get_buildings_by_property(
    borough: str, block: str, lot: str,
    *, data: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Find prepared building rows for an exact borough, block, and lot."""
    frame = load_prepared_buildings() if data is None else data
    mask = (
        frame["borough_normalized"].eq(borough)
        & frame["block_normalized"].eq(block)
        & frame["lot_normalized"].eq(lot)
    )
    return frame.loc[mask].copy()
