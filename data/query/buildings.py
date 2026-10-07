"""Exact-value property/designation lookups, preserving overlapping records."""

import pandas as pd

from .csv_store import load_buildings


def get_buildings_by_borough_and_block(
    borough: str, block: str, *, data: pd.DataFrame | None = None,
) -> pd.DataFrame:
    frame = load_buildings() if data is None else data
    return frame.loc[frame["borough"].eq(borough) & frame["block"].eq(block)].copy()


def get_buildings_by_bbl(bbl: str, *, data: pd.DataFrame | None = None) -> pd.DataFrame:
    frame = load_buildings() if data is None else data
    return frame.loc[frame["bbl"].eq(bbl)].copy()


def get_buildings_by_property(
    borough: str, block: str, lot: str | None = None,
    *, data: pd.DataFrame | None = None,
) -> pd.DataFrame:
    frame = load_buildings() if data is None else data
    mask = frame["borough"].eq(borough) & frame["block"].eq(block)
    if lot is not None:
        mask &= frame["lot"].eq(lot)
    return frame.loc[mask].copy()
