# Request and response examples

| File | Origin and intended use |
|---|---|
| `analyze-request.json` | The original 17 King Street request, copied byte for byte for the capture command. |
| `m3-historical-request.json` | Exact copy of `docs/evidence/milestone3/orchestrator-17-king/request.json`. |
| `m3-historical-response.json` | Exact copy of the saved Milestone 3 response at the same evidence path. It records the historical model result, retrieved text, and generated report. |
| `m4-success-legacy.example.json` | Illustrative projection of the historical success into the M4 response shape. The report and evidence text come from the historical response. New status fields are supplied for the example. |
| `m4-prediction-unavailable.example.json` | Illustrative prediction failure. Historical evidence text is retained to demonstrate evidence-only UI behavior. The failure is constructed for this example. |
| `m4-evidence-unavailable.example.json` | Illustrative retrieval failure while the historical prediction remains available. The failure is constructed for this example. |
| `m4-generation-failed.example.json` | Illustrative Gemini failure that preserves historical evidence text. The failure is constructed for this example. |

The M4 examples carry `matches` as empty arrays and `index` as `null` because those fields were absent from the saved M3 gateway response. Their contents cannot recover the original Chroma match IDs, distances, or artifact identity. A current RAG response supplies those fields when available.

The historical response predicts `STAFF` with Commission probability `0.006671603612091908`. The generated report displays this as `0.7%`. The stored report also explains that the retrieved permit dockets concern other work and provide limited precedent for the requested window replacement. Preserve that qualification when presenting the example.

The constructed examples support UI integration and discussion of failure states. Record new live outputs using `scripts/m4-capture-liam.py` before presenting a Milestone 4 runtime result.
