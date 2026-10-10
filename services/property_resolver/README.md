# Property Resolver

This FastAPI service resolves a full NYC street address with the public
[NYC GeoSearch API](https://geosearch.planninglabs.nyc/docs/). It needs no API key
or `.env` file.

From the repository root:

```bash
uv run --project services/property_resolver uvicorn services.property_resolver.app:app --app-dir .
```

`GET /health` returns `{"status":"ok"}`. `POST /resolve` accepts an address:

```bash
curl -X POST http://localhost:8000/resolve \
  -H 'Content-Type: application/json' \
  -d '{"address":"420 West 45th St, New York, NY"}'
```

The response includes the matched address, borough, block, lot, BBL, and
coordinates when GeoSearch provides them. `source` is `NYC GeoSearch`. A street
location may resolve without a BBL; those property fields remain `null`.
Ambiguous property matches return HTTP 400, no match returns 404, provider errors
return 502, and timeouts return 504. The response fields are the same in each
case. Open `/docs` for the request and response schema.

The resolver uses the public `/v2/search` endpoint with a 20-second timeout.
Its [response notes](https://github.com/NYCPlanning/labs-geosearch-docker/blob/master/MIGRATING.md)
locate BBL at `properties.addendum.pad.bbl`.
