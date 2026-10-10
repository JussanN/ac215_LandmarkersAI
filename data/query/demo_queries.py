"""Run from the repository root: python -m data.query.demo_queries."""

from .buildings import get_buildings_by_bbl, get_buildings_by_property
from .csv_store import load_permits, load_prepared_buildings
from .permits import get_permits_by_borough_and_block


def main() -> None:
    """Print small examples of permit and building CSV lookups."""
    permits = load_permits()
    buildings = load_prepared_buildings()
    print(f"lpc_permit_applications: {len(permits):,} rows")
    print(f"lpc_buildings: {len(buildings):,} rows")
    print("\nSample permits:\n" + permits[
        ["docket", "address", "received_date", "borough", "block", "lot"]
    ].head(3).to_string(index=False))
    print("\nSample buildings:\n" + buildings[
        ["bbl", "borough", "block", "lot", "des_addres", "lm_orig", "lm_new", "hist_dist"]
    ].head(3).to_string(index=False))

    permit = permits.iloc[0]
    result = get_permits_by_borough_and_block(permit["borough"], permit["block"], data=permits)
    print(f"\nPermits ({permit['borough']}, block {permit['block']}): {len(result)} rows")
    building = buildings.iloc[0]
    result = get_buildings_by_bbl(building["bbl"], data=buildings)
    print(f"Buildings (BBL {building['bbl']}): {len(result)} rows")
    result = get_buildings_by_property(
        building["borough_normalized"], building["block_normalized"],
        building["lot_normalized"], data=buildings,
    )
    print(f"Buildings ({building['borough_normalized']}, "
          f"block {building['block_normalized']}, "
          f"lot {building['lot_normalized']}): {len(result)} rows")


if __name__ == "__main__":
    main()
