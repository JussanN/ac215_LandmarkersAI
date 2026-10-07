"""Run from the repository root: python -m data.query.demo_queries."""

from .buildings import get_buildings_by_bbl, get_buildings_by_property
from .connection import get_connection
from .permits import get_permits_by_borough_and_block


def main() -> None:
    connection = get_connection()
    try:
        for view in ("lpc_permit_applications", "lpc_buildings"):
            count = connection.table(view).count("*").fetchone()[0]
            print(f"{view}: {count:,} rows")

        permits = connection.execute(
            "SELECT docket, address, received_date, borough, block, lot "
            "FROM lpc_permit_applications LIMIT 3"
        ).fetchdf()
        buildings = connection.execute(
            "SELECT bbl, borough, block, lot, des_addres, lm_orig, lm_new, hist_dist "
            "FROM lpc_buildings LIMIT 3"
        ).fetchdf()
        print("\nSample permits:\n" + permits.to_string(index=False))
        print("\nSample buildings:\n" + buildings.to_string(index=False))

        permit = permits.iloc[0]
        result = get_permits_by_borough_and_block(
            permit["borough"], permit["block"], connection=connection,
        )
        print(f"\nPermits ({permit['borough']}, block {permit['block']}): {len(result)} rows")

        building = buildings.iloc[0]
        result = get_buildings_by_bbl(building["bbl"], connection=connection)
        print(f"Buildings (BBL {building['bbl']}): {len(result)} rows")
        result = get_buildings_by_property(
            building["borough"], building["block"], building["lot"], connection=connection,
        )
        print(f"Buildings ({building['borough']}, block {building['block']}, "
              f"lot {building['lot']}): {len(result)} rows")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
