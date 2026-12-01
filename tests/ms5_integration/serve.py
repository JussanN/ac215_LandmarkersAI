"""Launch one production HTTP handler with deterministic external dependencies for PRs."""

import argparse
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


def run_asgi(app, port):
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=port, access_log=False)


def resolver(port):
    from services.property_resolver import app, geosearch

    features = [
        {
            "properties": {
                "housenumber": "17",
                "street": "KING STREET",
                "borough": "MANHATTAN",
                "addendum": {"pad": {"bbl": "1005200040"}},
            }
        }
    ]
    response = Mock()
    response.json.return_value = {"type": "FeatureCollection", "features": features}
    geosearch.requests.get = Mock(return_value=response)
    run_asgi(app.app, port)


def orchestrator(port):
    from data.query import csv_store
    from services.orchestrator import app

    # Use the ordinary local CSV reader with one fixture row.
    os.environ.pop("GCS_MODEL_BUCKET", None)
    csv_store.PREPARED_BUILDINGS_CSV_PATH = Path(__file__).with_name("buildings.csv")

    run_asgi(app.app, port)


def rag(port):
    from http.server import HTTPServer
    from src import app

    docs = {
        "rule": "Synthetic window rule used by the automated integration test.",
        "permit": "Permit Record\nDocket Number: TEST-17\nWork Type: Windows",
    }

    def query(*, query_texts, where, **kwargs):
        assert len(query_texts) == 1 and "window" in query_texts[0].casefold()
        kind = where["type"]
        return {
            "documents": [[docs[kind]]],
            "ids": [["pr-" + kind]],
            "metadatas": [[{"type": kind}]],
            "distances": [[0.25]],
        }

    def generate(prompt):
        assert all(passage in prompt for passage in docs.values()) and "Commission Hearing Probability:" in prompt
        return "Integration fixture report grounded in the test rule and permit."

    app.ready_collection = lambda: (SimpleNamespace(query=query), {"status": "ok", "count": 2})
    app.generate_report = generate
    with HTTPServer(("0.0.0.0", port), app.RagHandler) as server:
        server.serve_forever()


if __name__ == "__main__":
    runners = {"resolver": resolver, "orchestrator": orchestrator, "rag": rag}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("service", choices=runners)
    parser.add_argument("port", type=int)
    args = parser.parse_args()
    runners[args.service](args.port)
