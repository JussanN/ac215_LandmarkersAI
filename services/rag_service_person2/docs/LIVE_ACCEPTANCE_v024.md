# Version 0.2.4 — live execution record and reviewer limitations

**Execution passed; semantic quality is not accepted.** The user's local run
completed the new review stage, preserved its inputs and saved the draft/reviewer/
final-answer trail. The automated reviewer nevertheless accepted items with
scope or qualification problems. The observations below are an **assistant
source-text audit of the supplied excerpts and trace**, not a completed human
review, legal determination or independently labeled benchmark.

This is a documentation-only acceptance record. Freeze the current runtime as an
auditable Milestone 2 prototype for service-branch review. Do not rebuild, rerun
the paid query or overwrite the original response/trace to apply this record.

## Observed execution

| Item | Recorded result |
| --- | --- |
| Service | 0.2.4; user verified Docker readiness for this version. |
| Local checks | Ruff passed; 153 tests passed in 13.93 seconds. Fake-reviewer regression tests are implementation checks, not live semantic accuracy measurements. |
| Trace ID | `68312b4105844326b0440c5c6be87694` |
| Timestamp | `2026-10-12T10:19:19.963255Z` |
| Inputs/index | Same nonfixture index; 349 rule chunks and zero permit chunks. |
| Model/property handoff | Supplied prediction, all 34 SHAP factors and the prepared property payload were preserved exactly. Uploaded response equals the trace's final response. |
| Review result | `passed`; 6 candidate items, 6 published, 0 withheld: 4 claims and 2 recommendations. No reason codes were returned. |
| Review limits in response | `manual_review_required=true`; `semantic_verification=false`. |
| Source review | Still unreviewed; retrieval does not certify source completeness, currency or project applicability. |

| Timing | Milliseconds |
| --- | ---: |
| Total request | 10,453.773 |
| Retrieval | 3,532.972 |
| Draft generation | 3,504.253 |
| Grounding review | 3,355.094 |

| Reported model usage | Input tokens | Output tokens | Total tokens |
| --- | ---: | ---: | ---: |
| Generation | 9,066 | 823 | 9,889 |
| Grounding review | 6,700 | 1,082 | 7,782 |
| Aggregate | 15,766 | 1,905 | 17,671 |

These are this run's timings and reported tokens, not a latency or quality
benchmark. They do not establish dollar cost, general performance or an accuracy
rate. The successful call does not show that the reviewer filtered an error:
it published every candidate.

## Assistant source-text findings

Item numbers below are 1-based positions in the final response. The review trace
uses zero-based indexes. The two principal cited chunks are
`rule_f98ec5a5afc9eb42ab441ad25635dd70` and
`rule_976b560aa2897c68159cfd458e1896bc`, both from section 2-14.

| Item | Finding against the supplied excerpt | Qualification needed |
| --- | --- | --- |
| Claim 1 | The final sentence describes individual-landmark window replacement without preserving the primary-facade scope visible in the cited passage. The reviewer used a matching sentence without that governing heading. | Keep the applicable facade scope explicit; do not generalize the passage to every facade. |
| Claim 3 | The 10% metal and 6% wood figures are accurate. The excerpt includes governing scope and specified exceptions for limited exceedance that the summary does not preserve. | Qualify the scope and exceptions. This is not a finding that the numeric values are false or that every shortened summary asserts an absolute prohibition. |
| Claim 4 | The SDL summary omits same-material and interior-muntin conditions even though the reviewer's supporting quote includes them. The excerpt also describes a particular exception. | Preserve the relevant conditions and exception before presenting the sentence as an actionable rule summary. An exact quote alone did not protect the generated claim's meaning. |
| Recommendation 1 | It directs the applicant to submit an assessment although special-window status remains unknown in the same answer. | Make applicability conditional. An architect/engineer is a supported usual option; that choice is not itself false. Preserve the limited-scope alternative when describing the requirement. |
| Ancillary limitation | The statement that special/historic classification requires professional assessment and LPC review is not established by the cited excerpts. The reviewer still returned `ancillary_supported=true`. | Withhold or separately support this assertion. This finding concerns cited support, not what current law may require. |

These observations identify reviewer false positives and incomplete summaries.
They do not label all six published items wrong or establish that every other
sentence is correct. The supplied texts do not settle all project facts. A
qualified human must review the original provisions and property/work details
before the output is used as actionable advice.

## Preserve the evidence

Retain the original files under the ignored local evidence folder, normally
`var/person1-integration-v024/`. Keep older v0.2.3 records unchanged. Do not edit a
generated answer or reviewer verdict to make the historical run appear cleaner.

| Evidence identity | Value |
| --- | --- |
| Uploaded `response.json` SHA-256 | `4514203be2ab668bf538b94f27c682ebf3d0495d90bab14ddfad5fa7a2350e5d` |
| Uploaded `trace.json` SHA-256 | `0f4bbe5115e8bd47c5cbba1003f7fca5db054e0f7bd5ad820bacbfc2aa5d1dee` |
| Chroma collection | `lpc-p2-6d162b464dbb-1c02e8db` |
| Index fingerprint | `6d162b464dbb1eabe261a9e6eedf1d2b730c9c1401d95a67827147bf84a0abf6` |
| Corpus SHA-256 | `c6f2359c9177475b972f90d4ade296017fcf12c2e1d65cc90cb020625c43d368` |

The file hashes identify the supplied bytes; reformatting JSON changes a hash
even if its parsed data is equivalent. Share only intentionally reviewed,
redacted evidence, while retaining the originals privately for reproducibility.

## Milestone scope and next priorities

The [official Milestone 2 page](https://harvard-iacs.github.io/2026-AC215/milestone2/)
asks LLM teams for an initial containerized RAG workflow and a documented query-to-
context example. It does not state a perfect-generation requirement. That limited
criterion does not establish answer reliability or waive the separate team
pipeline and UI/backend deliverables.

This record supports the Person 2 execution demonstration and a candid discussion
of its limits. It is not a claim that the whole milestone is complete. Nick's
orchestration work and the team's UI integration need separate verification; the current
service's `/query` contract still needs the agreed application mapping.

1. Have a qualified human review the source excerpts and project assumptions;
   create independent expected answers and labels for scope/exception failures.
2. Evaluate grounding changes against those cases before claiming improvement.
   Preserve governing clauses and exceptions, and test reviewer false positives
   rather than treating matching quotes or an automated `passed` as proof.
3. Complete the team orchestrator/UI contract and show the shared startup and
   actual UI interaction, displaying limitations and requiring human review
   before actionable advice.
