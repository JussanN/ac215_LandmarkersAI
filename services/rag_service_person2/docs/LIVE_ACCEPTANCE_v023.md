# Live acceptance record — Person 2 service 0.2.3

Observed on October 11, 2026 in America/Toronto (October 12 UTC for the Docker
run below). These results apply to the local `service/person2-rag-m2` worktree.
The added service files were still untracked; no Git commit identifies the
tested service yet. Record the eventual commit separately after review.

**Execution passed for the observed service runs. Answer faithfulness needs
revision. Full Person 2 acceptance and whole-team milestone completion are not
established by this record.**

## Evidence and scope

The user supplied the terminal results and the API response JSON. The response
was compared with its embedded cited passages by the assistant. Docker and
Google calls ran on the user's machine. This review is not a human-approved
legal interpretation, a representative benchmark, or an independent rerun.

| Check | Observed result |
| --- | --- |
| Locked environment, Ruff and tests | User reported successful sync, Ruff pass, and 115 tests passed in 9.90 seconds. |
| Container service version | `0.2.3` verified inside the RAG image. |
| Chroma build/startup | Source-built Chroma image; container healthy with the base Compose and local Vertex override. |
| Docker pipeline | All five stages succeeded: wait, prepare, index, query, and write response. Total 64.721 seconds. |
| API | Container healthy; health, readiness, query, service version, active-index identities, and saved-trace checks passed. |
| API response | Real Gemini generation; `evidence_summary`; 7.611 seconds. |
| Corpus | 349 real rule chunks, zero permits; source review remains `unreviewed`. |
| Git file/ignore check | Exactly 38 intended untracked workflow/service files before this documentation update. Local `.env`, `sources.json`, Vertex override, `var/`, and `.venv/` were ignored and absent from the tracked-file query. This checks paths, not every file's contents. |

The user recovered from a full Windows C: drive and Docker input/output errors,
then successfully built the two services separately. No global Docker reset or
volume deletion was needed. Do not repeat a successful build for this
documentation-only update.

## Run identities

| Item | Value |
| --- | --- |
| Docker pipeline run | `0900161f847f486883163d5914de54fa` |
| Docker pipeline trace | `7231578445d0484f88a33cd45e0e476c` |
| API trace | `2af5180a61544075ab596a7b3cad8f71` |
| Embedding model | `gemini-embedding-001`, 768 dimensions, L2 normalization |
| Generation model | `gemini-3.1-flash-lite` |
| Active collection | `lpc-p2-6d162b464dbb-1c02e8db` |
| Corpus SHA-256 | `c6f2359c9177475b972f90d4ade296017fcf12c2e1d65cc90cb020625c43d368` |
| Index fingerprint | `6d162b464dbb1eabe261a9e6eedf1d2b730c9c1401d95a67827147bf84a0abf6` |
| PDF SHA-256 | `3a406c66f831823d56e08dc4b1e0e37b56934ae44575e37a102cff64b55ebd03` |
| Uploaded API JSON SHA-256 | `8acb313b9a02d19fd9df60e405d02b6faf0c37b10c316af674ec760155bb0a29` |

The last digest identifies the uploaded `api-response(1).json` bytes. Formatting
changes produce a different file digest; the trace and index identities remain
the link to the recorded run.

Local evidence remains under ignored `var/docker-acceptance-v023/`:

- `title63-response-docker-v023.json`
- `title63-response-docker-v023.pipeline.json`
- `api-health.json`, `api-ready.json`, and `api-response.json`
- The matching trace in `traces/`

The raw files and credentials are not included in this source documentation.
Retain original responses/traces unchanged and review any evidence before sharing.

## Answer review: unresolved citation-faithfulness finding

The question asked how section 2-14 organizes its windows and doors rules by
facade and building type. All four generated claims cited
`rule_fcda299444e5204736a488c8e61a4c89`, the introduction on physical PDF page 65.

| Claim | Review result |
| --- | --- |
| 1: Organization by facade and building type | Broadly supported as an organizational summary. More precise location wording is buildings designated Individual Landmarks or located within historic districts or scenic landmarks. |
| 2: Facade categories | Listed examples are supported. Preserve the source's examples qualifier instead of implying an exhaustive classification. |
| 3: Building categories | Needs qualification: the introduction gives examples, not a claim that the two listed groups exhaust all building types. |
| 4: Modified or new window and door openings | Not fully supported by its cited passage. See the scope distinction below. |

The cited introduction distinguishes **modified window openings** from **new
window and door openings**. The generated wording, “modified or new window and
door openings,” also applies “modified” to door openings. Other retrieved
passages discuss modified doors under visible-secondary-facade conditions, but
claim 4 did not cite them or preserve those conditions. This finding does not
mean modified doors are prohibited. The additional covered-work claim was also
unnecessary for the organization question.

Version 0.2.3's stronger prompt did not eliminate this previously observed error.
The reported `citation_structure_passed_semantic_review_required` validation is
accurate: the citation ID exists, but that does not prove support for the claim.
The 115 automated tests did not establish live answer faithfulness.

### Separate reference wording prepared during review

The following is assistant-authored review wording, not Gemini output, a rerun,
or a human-approved legal answer. It must not replace the raw response:

> The introduction to section 2-14 organizes its rules by facade type and
> building type. Its examples include primary facades, visible secondary
> facades, and minimally visible and non-visible facades; building examples
> include small residential and commercial buildings and large residential
> and commercial buildings.

This wording cites the same introduction. Applicability and current requirements
still need human verification.

## Remaining acceptance work

| Item | Status and next evidence |
| --- | --- |
| Generated-answer faithfulness | This sample needs revision. Preserve it as a known failure; evaluate representative questions, qualifier preservation, unsupported claims, and appropriate abstention. A prompt edit or one successful retry is not sufficient evidence of a general fix. |
| Source review | Still unreviewed. Inspect extraction and cited passages against the actual selected PDF; record reviewed scope without implying full legal coverage. |
| Retrieval evaluation | No independently reviewed benchmark results. `evaluation.py` measures retrieval only; a valid template or this answer review is not a completed quality benchmark. |
| Real Person 1 prediction/SHAP | Not demonstrated. The response explicitly reports the model unavailable. Requires the producer's actual model bundle, preparation code/data, and proposal. Fake-producer tests do not complete this check. |
| Historical permits | Zero indexed. Permit retrieval is untested and should be demonstrated separately if included in the team's scope. |
| Shared orchestration and UI | This record proves the Person 2 service slice. The team's shared runner/Compose and actual UI/backend interaction require separate integration evidence. |
| Branch publication | File paths and ignore rules checked. Review the staged source and documentation, then record the eventual commit and remaining limitations before any agreed push. |

The local pass/fail record is evidence for an academic prototype with known
limitations; it is not a declaration that all Milestone 2 requirements are met.
