# Property context

This local Python application layer connects a user address to NYC property
identity and then to LPC building/designation records. It returns borough,
block, lot, BBL, coordinates, landmark and historic district flags/names, and
every matching source record. Later code can use this context for model features,
rule selection, review pathways, and agent reasoning.

The layer directly reuses `services.property_resolver.geoclient.resolve_address`
and `data.query.buildings` helpers. It has no HTTP server and does not require the
Property Resolver API to be running. Its small `uv` project supplies the combined
dependencies needed by this library, its demo, and its tests; the ingestion and
resolver environments stay independent.

## Setup and offline tests

Run from the repository root:

```bash
uv sync --project services/property_context --locked
uv run --project services/property_context --locked pytest services/property_context/tests
```

Or run `uv sync` and `uv run pytest` inside `services/property_context`.
Tests mock the existing resolver, disable external `requests` calls, ignore
local secrets, and use small temporary Parquet fixtures through the real query
layer. They need no Geoclient key, local production data, or GCP credentials.

Runtime dependencies are DuckDB, pandas, Pydantic, requests, and python-dotenv.
Development dependencies are pytest and PyArrow (for fixture generation).

## Manual demo and live local testing

From the repository root:

```bash
uv run --project services/property_context --locked python -m services.property_context.demo \
  "420 West 45th St, New York, NY"
```

With the context environment activated, the equivalent command is
`python -m services.property_context.demo "420 West 45th St, New York, NY"`.
The demo prints a JSON summary without the potentially large `matching_records`.

The live local demo on 2026-10-05 resolved `420 West 45th St, New York, NY` to
Manhattan, block `1054`, lot `41`, BBL `1010540041`. Both local LPC lookups missed,
so the result was `status="OK"`, `lookup_method="NO_MATCH"`, and zero matching
records. This is a dataset lookup outcome, not a determination beyond the dataset.

Live use requires `GEOCLIENT_API_KEY` in the environment or the existing ignored
`services/property_resolver/.env`. It uses the same key loader as Phase 1D;
do not create another secret file. Live requests are never part of pytest.
The existing query connection requires both files below to be present and nonempty:

- `data/datasets/raw/lpc_buildings.parquet`
- `data/datasets/raw/lpc_permits.parquet`

Restore existing locally cached versions with `dvc checkout` as documented in
[the data README](../../data/README.md). This layer reads existing Parquet views;
it creates no persistent database and does not change ingestion or DVC.

## Python interface

```python
from services.property_context import get_property_context

context = get_property_context("420 West 45th St, New York, NY")
print(context.bbl, context.is_individual_landmark, context.historic_district_names)
```

An optional `connection=` argument accepts an existing Phase 1C DuckDB connection.
Caller connections remain open; connections created by this layer are closed.

## Lookup and response contract

1. `get_buildings_by_bbl`: exact BBL, reported as `BBL`.
2. If BBL is absent or misses, `get_buildings_by_property`: exact borough/block/lot,
   reported as `BOROUGH_BLOCK_LOT`. Canonical borough names/codes map to LPC's
   `MN`, `BX`, `BK`, `QN`, `SI`; both uppercase and lowercase source codes are checked.
3. Otherwise return `NO_MATCH`. Block-only matching is omitted to avoid assigning
   a neighboring property's designations to the requested lot.

Successful resolution has `status="OK"`, including a valid no-LPC-match result.
No match produces false designation flags, empty name/record lists, and count zero;
it means no record was found in this local dataset. Incomplete property identifiers
also return a clear message. Resolution failures return `ADDRESS_NOT_RESOLVED` and
the resolver's safe message, without opening or querying DuckDB. Missing/unreadable
Parquet errors propagate instead of masquerading as no match.

The identity fields retain Geoclient's values; `matching_records` retain LPC's
values, including differing source BBLs on a successful fallback. All matching
rows, source columns, and duplicate records are preserved. Summary names are
trimmed, unique, and sorted; source records are unchanged. Nested geometries and
nulls are converted to JSON-compatible values.

## Actual LPC fields and designation rules

Source: [Individual Landmark and Historic District Building Database](https://data.cityofnewyork.us/d/gpmc-yuvp)
and its [official field metadata](https://data.cityofnewyork.us/api/views/gpmc-yuvp.json).
Rules below follow the metadata and the inspected local Parquet values.

| Meaning | Source fields / rule |
| --- | --- |
| Property identity | `bbl`, `borough`, `block`, `lot` |
| Landmark names | `lm_orig` (designation-report name), `lm_new` (AKA name) |
| Individual landmark | A meaningful landmark name unless the row is explicitly scenic, or `hist_dist="Individual Landmark"` |
| Historic district | Meaningful `hist_dist` excluding `Individual Landmark` and `Scenic Landmark` |
| LPC designation | Individual landmark, historic district, or explicit scenic-landmark label |
| Designation address | `des_addres`, retained in each source record |
| Building name/type | `build_nme`, `build_type`, retained as context rather than designation classifiers |

The local data uses `"0"` for absent landmark names. Blank and null values are
also ignored in summaries. `hist_dist` has two non-district labels:
`Individual Landmark` and `Scenic Landmark`. They are never returned as district
names. A scenic landmark is designated but does not alone set the individual
landmark flag. An individual-landmark label can establish status even when names
are absent. Separate rows can establish both individual and district status.

Source ambiguities include outdated/dummy BBLs (documented by LPC), lowercase
`bk`, multiple buildings/designations on one lot, and different original/AKA names.
The local data includes two individual-landmark-labeled rows with both name fields
equal to `"0"`; their status comes from the explicit label. These values are
preserved rather than repaired or deduplicated. No address/coordinate fuzzy
matching, rule lookup, modeling, or downstream decisions are performed.
