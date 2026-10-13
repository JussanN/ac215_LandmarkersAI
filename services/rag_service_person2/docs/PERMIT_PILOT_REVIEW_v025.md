# Permit pilot review failure and v0.2.5 diagnostics

This records a supplied v0.2.4 execution failure and an offline diagnostic update.
It is not an answer-quality pass or a complete Milestone II acceptance record.
The source snapshot and generated draft have not passed human semantic review.

## Observed pilot

The user downloaded and prepared 352,259 permit rows. The fresh CSV does not
match the team's original DVC snapshot; the original pointers were not changed.
The pilot selected 100 records (50 windows/doors and 50 other labeled records)
and combined them with the existing 349 Title 63 rule chunks in a separate
Chroma collection. Only those 100 permits were embedded for this pilot.

| Record | Observed value |
| --- | --- |
| Service used for live execution | 0.2.4 |
| Pilot collection | `lpc-p2-ff4ed4b564df-906d7e94` |
| Live rules-only collection, unchanged | `lpc-p2-6d162b464dbb-1c02e8db` |
| Retrieval-only trace | `49472972ff3c42e699ab714cc74aefe5` |
| Synthesis/review trace | `9bc0aafd8f83411e9fecba936c937b35` |
| Indexed documents | 349 rules; 100 permits |
| Retrieved evidence | 5 rule chunks; 3 permits |
| Generated draft | 5 claims; 1 recommendation |
| Published items after checks | 0 |
| Final answer status | `insufficient_context` |
| Generation tokens | 8,265 |
| Review tokens | 10,000 |
| Total recorded tokens | 18,265 |
| Total query latency | 13,719.902 ms |

The pilot request had no Person 1 prediction or property context. Earlier Person 1
integration results are separate evidence; this run does not demonstrate a
combined permits-plus-prediction workflow. Similarity scores are not probabilities
or proof that historical applications are materially comparable.

## Why the answer was withheld

Both Gemini calls returned. The saved review parsed and labeled all six items
supported, but failed deterministic validation. The v0.2.4 label
`automated_grounding_review_unavailable_claims_withheld` did not distinguish an
invalid returned review from a provider failure.

The saved response contains two independent protocol defects. Item indexes below
are zero-based:

| Item | Code | Finding |
| --- | --- | --- |
| `claims[1]` | `citation_quote_missing` | The claim cites two chunks, but the reviewer supplied no quote for `rule_6e667170f6088bf3d4d518c2f32f6fbd`. |
| `recommendations[0]` | `quote_not_in_cited_text` | A quote attributed to `rule_4184d413ca219bb5fd1a2022792559f5` joins noncontiguous source passages and changes punctuation, so it is not a verbatim substring after whitespace normalization. |

The first defect caused the original early failure. The second would also fail
the original quote check. Review coverage, all cited chunks and exact quotations
remain mandatory. The diagnostic update neither repairs model output nor relaxes
these checks. Any invalid review protocol still withholds the entire draft.

## Changes in v0.2.5

- Collect protocol defects before publication, preserving the existing decisions.
- Add a structured `grounding_review.failure` object, also recorded in the audit.
- Distinguish invalid draft, provider failure, invalid review JSON/schema, invalid
  review protocol, and finalization failure with fixed codes and stage names.
- Use `automated_grounding_review_invalid_claims_withheld` for invalid returned
  reviews; provider failures keep the original unavailable validation label.
- Keep the existing `status: unavailable` and `reasons: [review_unavailable]`
  fields for existing consumers. Consumers should inspect the new failure object
  for the cause and tolerate additive fields/new validation values.
- Add a saved regression fixture and six offline test cases. The fixture contains
  the generic query, draft, evidence, returned review and usage, not credentials.

For this saved review, the failure category is `protocol_invalid`, the stage is
`review_protocol`, and codes include `citation_quote_missing` and
`quote_not_in_cited_text`. Diagnostic items give the array, index and known chunk
ID, without copying quote text or raw provider exception messages.

Prompts, retrieval, parsing of source documents, embeddings, dependencies, Docker
configuration and indexes are unchanged. There are no automatic retries or extra
provider calls. The lockfile changes only the local package version to 0.2.5.

## Offline verification and installation

Assistant-side verification used the saved provider response with the provider
boundary mocked. The final answer exactly matches the v0.2.4 withheld answer;
both protocol defects are reported. Provider errors and malformed review JSON
are tested separately, as are the service labels, trace, usage and unchanged
inputs. The project Ruff check and all **159 tests** passed in the assistant's
validation environment. These are not yet user-side v0.2.5 execution results.

The guarded updater validates the known v0.2.4 files, supports `--check`, and
backs up originals under ignored `var/person2-diagnostics-backups/`. It refuses
unexpected local edits. It neither stages nor commits nor pushes Git changes.

After applying it, run from `services/rag_service_person2`:

```bash
uv sync --locked --group dev --python 3.12 &&
uv run --no-sync ruff check src tests &&
uv run --no-sync pytest -q
```

No live query, reindex or Docker rebuild is required for this offline regression
check. Existing containers remain v0.2.4 until explicitly rebuilt/recreated.
Do not relabel the original live trace as a v0.2.5 live result. When ready to use
the new diagnostics through the API, rebuild/recreate RAG only, preserve the
Chroma volume and index, and verify its package version separately.

## Remaining quality work

Protocol validity establishes quote provenance, not semantic support. An
assistant inspection of the supplied excerpts also found draft scope and
qualification problems despite the reviewer's supported verdicts:

- Generalizing scoped permissive window rules into universal requirements.
- Omitting an exception to the glazing percentages and relying on a fragment
  without its governing facade scope.
- Omitting conditions in the finish/brickmold wording.
- Extending a condition-assessment statement beyond the special-window/door
  categories supported by the cited text and dropping a professional qualifier.

These are observations about the saved text, not verification of current law.
The draft permit claim lists historical records as nonbinding context; those
records do not establish matching window specifications or approval eligibility.

Next, have a reviewer label the saved draft against the full relevant source
sections, including exceptions and cross-references. Use those labels to evaluate
scope-preserving retrieval/generation and reviewer false positives offline before
another controlled live check. Do not repeatedly call Gemini until it passes,
remove citations to pass, release the withheld draft, or treat this diagnostic
patch as a quality fix. Broader permit coverage and full team orchestration remain
separate work; embedding all 352,259 records is not justified by this pilot alone.
