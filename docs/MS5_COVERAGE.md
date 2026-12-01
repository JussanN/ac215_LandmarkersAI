# Backend coverage

The bundle's clean Python 3.12 run passed **257 tests** with zero skips. Coverage.py measured **2,338 of 2,801 executable lines (83.47%)**. The tests used real local HTTP sockets, an in-process FastAPI client, fake cloud responses, and a small locally trained CatBoost model. These results describe local code execution. The GitHub Actions run for the submitted commit and a live GKE check provide deployment evidence.

[Local line report](evidence/ms5/backend-lines.txt) · [Functions and exact missed lines](evidence/ms5/backend-functions.md)

## Reproduce from the repository root

Use Python 3.12 in WSL or Linux. Install Docker CLI and Compose v2 to include the MS4 Compose rendering test. Installing the packages requires internet access. The suite runs with local fixtures and requires no Google credentials.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r scripts/ms5_coverage/requirements.txt
bash scripts/ms5_coverage/run.sh
```

The script creates `var/ms5/coverage/coverage.txt`, `coverage.json`, `coverage.xml`, `gaps.md` and the JUnit results in `tests.xml`. It checks the combined executed-line fraction against 70%. Each statement has equal weight. A single service with low coverage is visible in the line report. A test failure or a total below 70% exits with an error.

## What the denominator covers

| Backend scope | Examples exercised |
| --- | --- |
| Research Desk Python | Proposal and chat routes, session ownership, citations, missing evidence, council fallbacks |
| Orchestrator and resolver | Address validation, GeoSearch ambiguity, downstream failures, private classifier input, retry and partial-result handling |
| RAG Python under `src/` | Request validation, retrieval, generation failures, manifests, snapshot restore, Chroma clients and offline indexing helpers |
| Classifier serving and inference | Model server routes, actual local predictions, calibration, threshold modes, feature schema errors |
| Shared online preparation | Normalized work types, building lookup, exact BBL and block/lot matching from CSV bytes, blank flags, failed storage reads |

The denominator is configured in `.coveragerc.ms5`. It includes unexecuted production modules within those paths. Static browser files, notebooks, tests, archived service prototypes, bulk data preparation, model-training jobs and release tooling are outside the online backend threshold. CI also runs container-specific tests for training and data preparation.

## Remaining gaps

The standalone RAG example in `src/agent.py` had zero executed lines. The suite does not run its top-level Google and Chroma calls. The actual `src/app.py` service reached 90.62%. Other gaps include RAG index creation and publication against a real bucket, the full GeoSearch response space, alternate calibration paths, and some council error handling. The linked function report lists every missed function or module-level region. Capture the Actions coverage artifact again after changes to code, fixtures or dependencies.
