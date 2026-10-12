# Version 0.2.4 — review generated claims before returning them

This update adds an automated grounding review after Gemini drafts an answer.
It responds to observed citation-scope errors; it does not certify legal accuracy
or turn model review into human source review. The user's live v0.2.4 replay has
completed. Execution passed, but an assistant source-text audit found reviewer
false positives. See [LIVE_ACCEPTANCE_v024.md](LIVE_ACCEPTANCE_v024.md). This
documentation update needs no rebuild or new paid query; preserve the original
response and trace as the frozen prototype's evidence.

## Evidence that motivated the change

The v0.2.3 audit trace `c62d737d868543c28a4bc7696252d0d9`, timestamp
`2026-10-12T05:14:14.734277Z`, preserved all 34 supplied SHAP factors across the
request, prompt and response. Its Commission probability was **1.0329866%**,
below the **3.1401349%** operating threshold, with the supplied label **STAFF**.
These are model screening outputs, not approval likelihood or legal findings.

The run used 349 rule chunks and zero permits. Total latency was 5,156.031 ms,
including 1,960.733 ms for retrieval. Reported generation usage was 8,816 input
tokens plus 633 output tokens, totaling 9,449. Source review remained unreviewed.
Claim 1 cited rule text for a property-specific fact; claim 2 and recommendations
also had scope problems. No human legal review was established by that run.
Keep [the earlier acceptance record](LIVE_ACCEPTANCE_v023.md) as historical
evidence; do not relabel its answers as v0.2.4 output.

## What changes

For a Gemini draft containing claims or recommendations, `grounding.py` makes
one additional structured Gemini call using the configured generation model.
The reviewer assesses each item against its cited passages. Local checks require
complete item coverage and supporting quotes that occur in the cited evidence
after whitespace normalization.
A bounded property-identity guard also catches some attempts to cite general
rules as proof of supplied property lookup facts. It can also withhold a
legitimate contextual name mention and does not resolve all aliases or pronouns.

Retained claims are kept unchanged. Rejected items are withheld rather than
rewritten into an unverified replacement. If items are filtered, the final answer
uses `needs_information`. A technical review failure returns no generated claims
and `insufficient_context`. A draft with no claims or recommendations needs no
extra review call and returns no generated items with `insufficient_context`.
Retrieval-only and extractive/offline paths do not call the
reviewer.

The extra model call adds latency and token usage. No source, chunk, embedding,
index, Chroma or dependency versions change in this release. The service version
becomes 0.2.4. Existing indexed data and embedding caches remain usable.

## API and trace changes

| Field | Meaning |
| --- | --- |
| `grounding_review` | Review status, item counts and reason codes. Gemini review statuses include `passed`, `filtered`, `unavailable` and `not_run_empty`; non-generation paths can report `not_run`. |
| `manual_review_required` | Remains `true`; a reviewer model can miss errors. |
| `semantic_verification` | Remains `false`; an automated pass is not proof of semantic correctness. |
| `property_screening` | Separately attributed `supplied_unverified` prepared lookup payload, or `unavailable` if no prepared lookup was supplied. It is not rule evidence. |
| `usage_by_stage` | Separates `generation` and `grounding_review`; top-level `usage` aggregates reported stage usage. |

The two review flags are inside `grounding_review`. `model_screening` continues
to preserve the supplied probability, threshold, policy and SHAP factors.
Consumers should display `answer` from the final response, never the unreviewed
draft as a fallback when review fails. Show review limitations and withheld-item
counts alongside the final answer.

Protocol failures such as missing/duplicate item coverage or quotes absent from
the cited text make the review `unavailable` and withhold the complete generated
answer. Per-item negative verdicts or property-identity flags produce `filtered`
and withhold those items. The exact quote check establishes text provenance, not
whether that quotation entails the claim.

With `TRACE_MODE=full`, traces retain the original generation `raw_response`,
`draft_answer`, `grounding_audit` containing reviewer prompt/raw response/checks,
and the final `response`. This permits comparison without overwriting the draft.
Metadata traces omit user text, evidence bodies, prompts and raw answers; they
retain status/count/timing/usage information. Review logs before sharing them.

## Reproduction only — the user's upgrade and replay are complete

The following commands document the completed procedure. Do not rerun them to
apply this acceptance note. For a future reproduction, after installing the
update, sync the host environment while retaining its model
dependencies, then run the offline checks from this service directory:

```bash
uv sync --locked --extra modeling --group dev --python 3.12
uv run --no-sync ruff check src tests
uv run --no-sync pytest -q
```

The model extra is for the separate host-side Person 1 adapter. The RAG container
continues to accept supplied prediction payloads without installing that extra.
Offline release checks passed locked dependency sync, Ruff and **153 tests**.
The user's local run also passed Ruff and 153 tests, in 13.93 seconds.
The new review regressions use fake provider responses to test control flow,
coverage/quote checks, filtering and failure handling. They are not a measured
semantic benchmark or a live Gemini result.

Check that the existing Chroma service is healthy, then rebuild and recreate
**RAG only**. Do not rebuild/restart Chroma, rerun preparation/indexing, or delete
volumes for this update:

```bash
docker compose -f compose.yaml -f compose.vertex.local.yaml ps chroma
docker compose -f compose.yaml -f compose.vertex.local.yaml build rag
docker compose -f compose.yaml -f compose.vertex.local.yaml up -d --no-deps --force-recreate rag
mkdir -p var/person1-integration-v024
curl --fail --silent --show-error --retry 15 --retry-all-errors --retry-delay 2 --retry-max-time 45 --connect-timeout 2 --max-time 5 http://127.0.0.1:8002/health -o var/person1-integration-v024/health.json
curl --fail --silent --show-error --retry 15 --retry-all-errors --retry-delay 2 --retry-max-time 45 --connect-timeout 2 --max-time 5 http://127.0.0.1:8002/ready -o var/person1-integration-v024/ready.json
```

Inspect `health.json` for version 0.2.4 and `ready.json` for the existing intended
index. If either is wrong, resolve it before making the paid query. Keep the
already audited host request `var/person1-request-v023.json` unchanged:

```bash
test -f var/person1-request-v023.json
curl --fail-with-body --silent --show-error http://127.0.0.1:8002/query \
  -H 'Content-Type: application/json' \
  --data-binary @var/person1-request-v023.json \
  -o var/person1-integration-v024/response.json
```

Run this POST once; it is not automatically retried. For a nonempty draft it
makes the generation call plus the new review call. After inspecting the response,
save only its matching trace; this read makes no additional Gemini call:

```bash
RAG_V024_TRACE_ID=$(uv run --no-sync python -c 'import json; print(json.load(open("var/person1-integration-v024/response.json"))["trace_id"])')
docker compose -f compose.yaml -f compose.vertex.local.yaml exec -T rag python -c 'import pathlib,re,sys; assert re.fullmatch(r"[0-9a-f]{32}",sys.argv[1]); matches=list(pathlib.Path("/app/var/traces").glob(sys.argv[1]+"_*.json")); assert len(matches)==1, "Expected exactly one matching trace"; sys.stdout.write(matches[0].read_text())' "$RAG_V024_TRACE_ID" > var/person1-integration-v024/trace.json
```

The container filename includes an independent suffix. The command finds that
actual filename and saves the contents as `trace.json` in this run's host folder.

## What the completed replay established and did not establish

- The supplied prediction, all 34 SHAP factors and prepared property payload were
  preserved exactly; the existing 349-rule, zero-permit index was retained.
- The trace contains the draft and review/final-answer record with stage usage.
  Generation used 9,889 tokens and review 7,782, totaling 17,671; total request
  time was 10,453.773 ms for this run.
- The reviewer returned `passed` and published all six candidates, withholding
  none. An assistant comparison with the cited excerpts found missing scope or
  qualifications, including claims 1 and 4 and recommendation 1. Claim 3's 10%/6%
  figures are accurate; its scope/exceptions need qualification. These findings
  do not mean every published item is wrong, and they are not human legal review.
- The review-unavailable path is covered by offline fake-provider regressions;
  this successful live replay did not exercise that failure path.

The user supplied the live response and trace; no new credentials, paid calls or
runtime changes were used to write this acceptance note. Source review and an
independently reviewed benchmark remain outstanding. The runtime can be reviewed
as an auditable M2 prototype with these disclosed limits, not a reliable source
of actionable advice without qualified human review. Nick's orchestration work
and the team's UI integration require separate verification; this record does not prove the whole
team's one-command application pipeline or completion of the milestone.
