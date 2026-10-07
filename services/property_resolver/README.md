# Property Resolver

The Property Resolver converts a user-entered NYC address into deterministic NYC
property identifiers for LandmarkersAI. 

Input (from UI): full address
Output: normalized address, borough, borough code, block, lot, BBL, latitude, and longitude.

These identifiers will let later components connect addresses to LPC designations,
permit history, geographic model features, and historic district/property context.

This is an independent local FastAPI service with its own `pyproject.toml`,
`uv.lock`, and `.venv`. It does not query LPC datasets or DuckDB.

## Local setup and tests

From the repository root:

```bash
cd services/property_resolver
uv sync
uv run pytest
```

Automated tests mock Geoclient and do not require a real API key, GCP credentials,
or external API access. Tests ignore your local `.env`, unset the key, and block
unmocked `requests` calls. `pytest` also works with this project's environment
activated. `httpx` and `pytest` are development dependencies.

## Run locally

From `services/property_resolver`:

```bash
uv run uvicorn services.property_resolver.app:app --app-dir ../.. --reload
```

The module path and `--app-dir` support package imports from the repository root.
Open [Swagger UI](http://localhost:8000/docs) to try the API.

```bash
curl http://localhost:8000/health
```

Expected health response: `{"status":"ok"}`. Health, startup, and the docs work
without a key and never call Geoclient.

## Optional live testing

An authorized developer can copy `.env.example` to `.env` in this directory and
replace its placeholder privately:

```text
GEOCLIENT_API_KEY=<your-project-subscription-key>
```

An existing environment variable takes precedence over `.env`. The key is loaded
only when `/resolve` makes a live request. Without it, resolution returns HTTP 500
with a configuration message. Live requests are manual and separate from pytest.

With the service running:

```bash
curl -X POST http://localhost:8000/resolve \
  -H "Content-Type: application/json" \
  -d '{"address":"420 West 45th St, New York, NY"}'
```

The response always has `input_address`, `normalized_address`, `borough`,
`borough_code`, `block`, `lot`, `bbl`, `latitude`, `longitude`, `source`, `status`,
and `message`. Successful results use `status="resolved"` and
`source="NYC Geoclient V2"`. Missing optional address/coordinate fields are `null`.
No BBL or coordinates for the example address are assumed here.

| HTTP status | Meaning |
| --- | --- |
| 200 | One exact property match |
| 400 | Ambiguous or unusable input; refine borough/ZIP |
| 404 | No property match |
| 422 | Request schema validation, including blank addresses |
| 500 | Missing key or unexpected internal error |
| 502 | Upstream HTTP/network failure, malformed JSON, or incomplete/conflicting property data |
| 504 | Upstream timeout |

Resolver errors use the same response schema with a safe message and empty
property fields; FastAPI validation errors use its standard 422 body.

## Geoclient V2 contract and assumptions

References: the maintainer's [current V2 user guide](https://mlipper.github.io/geoclient/)
and [gateway examples](https://github.com/mlipper/geoclient-examples).
The [DCP BBL layout](https://nycplanning.github.io/Geosupport-UPG/appendices/appendix13/)
defines its identifier components.

The client sends `GET https://api.nyc.gov/geoclient/v2/search` with query
`input=<full address>`, header `Ocp-Apim-Subscription-Key`, and a 20-second timeout.
JSON is the default. `/search` performs address parsing, including borough/ZIP;
no frontend-specific Geoclient parameters are needed.

| Application field | Geoclient result field |
| --- | --- |
| `normalized_address` | Returned `houseNumber` + `firstStreetNameNormalized`, with repeated whitespace collapsed |
| `borough` | `firstBoroughName`, standardized by the authoritative BBL borough code |
| `borough_code` | `bblBoroughCode` |
| `block` | `bblTaxBlock`, string without leading zeroes |
| `lot` | `bblTaxLot`, string without leading zeroes |
| `bbl` | `bbl`, preserved as a ten-digit string |
| `latitude`, `longitude` | `latitude`, `longitude` |

Search wraps candidates in `results[].response`. The resolver requires one
`EXACT_MATCH`; possible-only or multiple exact matches are rejected as ambiguous.
`REJECTED` or empty results are no match. For address function 1B, property-side
`geosupportReturnCode2` (alias `returnCode1a`) must be `00` or `01` when present.
A successful street match alone is insufficient.

A valid returned BBL is required for success. Omitted borough/block/lot components
are parsed from that BBL: one borough digit, five block digits, four lot digits.
Returned components must agree with the BBL. Borough names use the five canonical
NYC names. No BBL is constructed and no missing coordinates are inferred.

The live local smoke test on 2026-10-05 resolved `420 West 45th St, New York, NY`
to Manhattan, block `1054`, lot `41`, BBL `1010540041`, latitude `40.760743`, and
longitude `-73.992174`. Geoclient's returned street contained repeated spaces;
the resolver collapses those spaces in `normalized_address`. These are verified
results from that test, not fixed expectations for future API responses.

## Security

The key is server-side only; application users never provide or receive it.
`.env` is local only and ignored by the repository's existing Git rules;
`.env.example` contains a placeholder and is safe to track. Raw upstream JSON,
authentication errors, and exception text are excluded from responses and logs.
Share project credentials with authorized teammates through a private secret
channel outside the repository. Future cloud deployment will store the key in
Google Secret Manager; no cloud integration is implemented here.

## Future integration

Later code can consume `property_info.bbl` or its borough/block/lot to query
the separate Phase 1C layer. This service does not know how LPC data is stored.
