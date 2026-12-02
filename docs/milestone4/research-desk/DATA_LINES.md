# Reading the Research Desk data files

The numbers refer to the source files in this handoff. JSON fixtures use strict JSON. Their annotations live here so request examples remain ready to paste into the API and quoted source passages keep their original text. The final section explains the generated Research Desk lockfile.

## [sample.json](../../../services/research_desk/sample.json)

| Source line | Meaning |
|---:|---|
| 1 | Open the document object. |
| 2 | `request` — Inputs that reproduce the saved demo proposal. |
| 3 | `address` — Street address submitted for this example or shown on the historical card. |
| 4 | `proposed_work` — Full description of the proposed alteration supplied with the address. |
| 5 | `operating_mode` — Operating-mode label carried in this request or prediction. |
| 6 | Close the request object. |
| 7 | `response` — Gateway reply that the offline demo can display. |
| 8 | `property` — Property identifier and location returned by the address resolver. |
| 9 | `input_address` — Original user address retained alongside the normalized lookup. |
| 10 | `resolved_address` — Address returned by the resolver for the matched property. |
| 11 | `borough` — Borough attached to this property record. |
| 12 | `block` — Tax block used to identify the property. |
| 13 | `lot` — Tax lot within the block. |
| 14 | `bbl` — Borough, block and lot combined into the parcel lookup key. |
| 15 | `latitude` — North–south coordinate from the resolver. |
| 16 | `longitude` — East–west coordinate from the resolver. |
| 17 | Close the property object. |
| 18 | `lookup` — Details of the property-to-landmarks dataset match. |
| 19 | `method` — Method used to find the landmarks record. |
| 20 | `lpc_match_found` — Whether this example found matching LPC property data. |
| 21 | `matching_record_count` — Number of matching property records reported by the lookup. |
| 22 | `designation_types` — Designation categories returned for the matched property. |
| 23 | Include `HISTORIC_DISTRICT` in the designation_types list. |
| 24 | Close the designation_types list. |
| 25 | `designation_names` — Names of the matched designations or districts. |
| 26 | Include `Charlton-King-Vandam Historic District` in the designation_names list. |
| 27 | Close the designation_names list. |
| 28 | Close the lookup object. |
| 29 | `prediction` — Review-pathway classifier output, or its failure details. |
| 30 | `commission_probability` — Model score for a commission hearing on the zero-to-one scale. The UI renders a percentage. |
| 31 | `predicted_pathway` — Classification returned under the selected decision policy. |
| 32 | `threshold` — Cutoff against which the model’s commission score was compared. |
| 33 | `operating_mode` — Operating-mode label carried in this request or prediction. |
| 34 | `model_status` — Serving status or label from the model response. |
| 35 | Close the prediction object. |
| 36 | `retrieved_evidence` — Rule and permit material returned for the proposal. |
| 37 | `rules` — Rule passages in the string representation of the retrieval result. |
| 38 | `permits` — Historical permit excerpts in the string representation of the retrieval result. |
| 39 | Close the retrieved_evidence object. |
| 40 | `report` — Report text, or a user-facing explanation of why report generation could not complete. |
| 41 | Close the response object. |
| 42 | Close the document object. |

## [door-case.json](../../../services/research_desk/data/door-case.json)

| Source line | Meaning |
|---:|---|
| 1 | Open the document object. |
| 2 | `id` — Stable local identifier for the curated precedent card. |
| 3 | `title` — Property name and case identifier displayed on the comparison card. |
| 4 | `category` — Label identifying this as a curated comparison. |
| 5 | `proposed` — Scope of the archived work, as summarized for the case card. |
| 6 | `outcome` — Historical action taken for the archived application. |
| 7 | `overlap` — Feature shared by the submitted proposal and the archive case. |
| 8 | `difference` — Material differences in scope to consider before using this case as a comparison. |
| 9 | `unknown` — Questions the cited records do not resolve. |
| 10 | `links` — Source links made available alongside the archive record. |
| 11 | Open the source link object. |
| 12 | `label` — Human-readable citation label used in the case card. |
| 13 | `url` — Link target, including a page anchor when provided. |
| 14 | Close the source link object. |
| 15 | Open the source link object. |
| 16 | `label` — Human-readable citation label used in the case card. |
| 17 | `url` — Link target, including a page anchor when provided. |
| 18 | Close the source link object. |
| 19 | Close the links list. |
| 20 | Close the document object. |

## [walton-avenue.json](../../../services/research_desk/data/walton-avenue.json)

| Source line | Meaning |
|---:|---|
| 1 | Open the document object. |
| 2 | `docket` — LPC docket number for the archived hearing. |
| 3 | `address` — Street address submitted for this example or shown on the historical card. |
| 4 | `borough` — Borough attached to this property record. |
| 5 | `district` — Historic district recorded for the archived property. |
| 6 | `hearing_date` — Date of the archived hearing. |
| 7 | `proposed` — Scope of the archived work, as summarized for the case card. |
| 8 | `official_action` — Outcome recorded by LPC for this historic application. |
| 9 | `secondary_account` — Separately attributed account of the archived hearing. |
| 10 | `links` — Source links made available alongside the archive record. |
| 11 | Open the source link object. |
| 12 | `label` — Human-readable citation label used in the case card. |
| 13 | `url` — Link target, including a page anchor when provided. |
| 14 | Close the source link object. |
| 15 | Open the source link object. |
| 16 | `label` — Human-readable citation label used in the case card. |
| 17 | `url` — Link target, including a page anchor when provided. |
| 18 | Close the source link object. |
| 19 | Close the links list. |
| 20 | Close the document object. |

## [analyze-request.json](../examples/analyze-request.json)

| Source line | Meaning |
|---:|---|
| 1 | Complete proposal request specifying address, work and operating mode. |

## [m3-historical-request.json](../examples/m3-historical-request.json)

| Source line | Meaning |
|---:|---|
| 1 | Complete proposal request specifying address, work and operating mode. |

## [m3-historical-response.json](../examples/m3-historical-response.json)

| Source line | Meaning |
|---:|---|
| 1 | Complete historical gateway response including the property lookup, classifier output, evidence and report. |

## [m4-evidence-unavailable.example.json](../examples/m4-evidence-unavailable.example.json)

| Source line | Meaning |
|---:|---|
| 1 | Open the document object. |
| 2 | `property` — Property identifier and location returned by the address resolver. |
| 3 | `input_address` — Original user address retained alongside the normalized lookup. |
| 4 | `resolved_address` — Address returned by the resolver for the matched property. |
| 5 | `borough` — Borough attached to this property record. |
| 6 | `block` — Tax block used to identify the property. |
| 7 | `lot` — Tax lot within the block. |
| 8 | `bbl` — Borough, block and lot combined into the parcel lookup key. |
| 9 | `latitude` — North–south coordinate from the resolver. |
| 10 | `longitude` — East–west coordinate from the resolver. |
| 11 | Close the property object. |
| 12 | `lookup` — Details of the property-to-landmarks dataset match. |
| 13 | `method` — Method used to find the landmarks record. |
| 14 | `lpc_match_found` — Whether this example found matching LPC property data. |
| 15 | `matching_record_count` — Number of matching property records reported by the lookup. |
| 16 | `designation_types` — Designation categories returned for the matched property. |
| 17 | Include `HISTORIC_DISTRICT` in the designation_types list. |
| 18 | Close the designation_types list. |
| 19 | `designation_names` — Names of the matched designations or districts. |
| 20 | Include `Charlton-King-Vandam Historic District` in the designation_names list. |
| 21 | Close the designation_names list. |
| 22 | Close the lookup object. |
| 23 | `prediction` — Review-pathway classifier output, or its failure details. |
| 24 | `commission_probability` — Model score for a commission hearing on the zero-to-one scale. The UI renders a percentage. |
| 25 | `predicted_pathway` — Classification returned under the selected decision policy. |
| 26 | `threshold` — Cutoff against which the model’s commission score was compared. |
| 27 | `operating_mode` — Operating-mode label carried in this request or prediction. |
| 28 | `model_status` — Serving status or label from the model response. |
| 29 | Close the prediction object. |
| 30 | `retrieved_evidence` — Rule and permit material returned for the proposal. |
| 31 | `rules` — Rule passages in the string representation of the retrieval result. |
| 32 | `permits` — Historical permit excerpts in the string representation of the retrieval result. |
| 33 | `matches` — Per-collection lists of structured Chroma matches, when available. |
| 34 | `rule` — Structured rule results, which can be empty in a legacy-format example. |
| 35 | `permit` — Structured permit results, which can be empty in a legacy-format example. |
| 36 | Close the matches object. |
| 37 | `index` — Index metadata when the service supplied it. Null means the fixture supplies none. |
| 38 | Close the retrieved_evidence object. |
| 39 | `report` — Report text, or a user-facing explanation of why report generation could not complete. |
| 40 | `component_status` — Individual outcomes so callers can distinguish an available prediction from missing evidence or text. |
| 41 | Record the prediction component outcome as available. |
| 42 | Record the retrieval component outcome as unavailable. |
| 43 | Record the report component outcome as failed. |
| 44 | Close the component_status object. |
| 45 | `warnings` — Machine-readable limitations or degraded-service indicators returned with the response. |
| 46 | Include `RAG_EVIDENCE_UNAVAILABLE` in the warnings list. |
| 47 | Include `REPORT_UNAVAILABLE` in the warnings list. |
| 48 | Close the warnings list. |
| 49 | Close the document object. |

## [m4-generation-failed.example.json](../examples/m4-generation-failed.example.json)

| Source line | Meaning |
|---:|---|
| 1 | Open the document object. |
| 2 | `property` — Property identifier and location returned by the address resolver. |
| 3 | `input_address` — Original user address retained alongside the normalized lookup. |
| 4 | `resolved_address` — Address returned by the resolver for the matched property. |
| 5 | `borough` — Borough attached to this property record. |
| 6 | `block` — Tax block used to identify the property. |
| 7 | `lot` — Tax lot within the block. |
| 8 | `bbl` — Borough, block and lot combined into the parcel lookup key. |
| 9 | `latitude` — North–south coordinate from the resolver. |
| 10 | `longitude` — East–west coordinate from the resolver. |
| 11 | Close the property object. |
| 12 | `lookup` — Details of the property-to-landmarks dataset match. |
| 13 | `method` — Method used to find the landmarks record. |
| 14 | `lpc_match_found` — Whether this example found matching LPC property data. |
| 15 | `matching_record_count` — Number of matching property records reported by the lookup. |
| 16 | `designation_types` — Designation categories returned for the matched property. |
| 17 | Include `HISTORIC_DISTRICT` in the designation_types list. |
| 18 | Close the designation_types list. |
| 19 | `designation_names` — Names of the matched designations or districts. |
| 20 | Include `Charlton-King-Vandam Historic District` in the designation_names list. |
| 21 | Close the designation_names list. |
| 22 | Close the lookup object. |
| 23 | `prediction` — Review-pathway classifier output, or its failure details. |
| 24 | `commission_probability` — Model score for a commission hearing on the zero-to-one scale. The UI renders a percentage. |
| 25 | `predicted_pathway` — Classification returned under the selected decision policy. |
| 26 | `threshold` — Cutoff against which the model’s commission score was compared. |
| 27 | `operating_mode` — Operating-mode label carried in this request or prediction. |
| 28 | `model_status` — Serving status or label from the model response. |
| 29 | Close the prediction object. |
| 30 | `retrieved_evidence` — Rule and permit material returned for the proposal. |
| 31 | `rules` — Rule passages in the string representation of the retrieval result. |
| 32 | `permits` — Historical permit excerpts in the string representation of the retrieval result. |
| 33 | `matches` — Per-collection lists of structured Chroma matches, when available. |
| 34 | `rule` — Structured rule results, which can be empty in a legacy-format example. |
| 35 | `permit` — Structured permit results, which can be empty in a legacy-format example. |
| 36 | Close the matches object. |
| 37 | `index` — Index metadata when the service supplied it. Null means the fixture supplies none. |
| 38 | Close the retrieved_evidence object. |
| 39 | `report` — Report text, or a user-facing explanation of why report generation could not complete. |
| 40 | `component_status` — Individual outcomes so callers can distinguish an available prediction from missing evidence or text. |
| 41 | Record the prediction component outcome as available. |
| 42 | Record the retrieval component outcome as available. |
| 43 | Record the report component outcome as failed. |
| 44 | Close the component_status object. |
| 45 | `warnings` — Machine-readable limitations or degraded-service indicators returned with the response. |
| 46 | Include `REPORT_UNAVAILABLE` in the warnings list. |
| 47 | Close the warnings list. |
| 48 | Close the document object. |

## [m4-prediction-unavailable.example.json](../examples/m4-prediction-unavailable.example.json)

| Source line | Meaning |
|---:|---|
| 1 | Open the document object. |
| 2 | `property` — Property identifier and location returned by the address resolver. |
| 3 | `input_address` — Original user address retained alongside the normalized lookup. |
| 4 | `resolved_address` — Address returned by the resolver for the matched property. |
| 5 | `borough` — Borough attached to this property record. |
| 6 | `block` — Tax block used to identify the property. |
| 7 | `lot` — Tax lot within the block. |
| 8 | `bbl` — Borough, block and lot combined into the parcel lookup key. |
| 9 | `latitude` — North–south coordinate from the resolver. |
| 10 | `longitude` — East–west coordinate from the resolver. |
| 11 | Close the property object. |
| 12 | `lookup` — Details of the property-to-landmarks dataset match. |
| 13 | `method` — Method used to find the landmarks record. |
| 14 | `lpc_match_found` — Whether this example found matching LPC property data. |
| 15 | `matching_record_count` — Number of matching property records reported by the lookup. |
| 16 | `designation_types` — Designation categories returned for the matched property. |
| 17 | Include `HISTORIC_DISTRICT` in the designation_types list. |
| 18 | Close the designation_types list. |
| 19 | `designation_names` — Names of the matched designations or districts. |
| 20 | Include `Charlton-King-Vandam Historic District` in the designation_names list. |
| 21 | Close the designation_names list. |
| 22 | Close the lookup object. |
| 23 | `prediction` — Review-pathway classifier output, or its failure details. |
| 24 | `error` — Reason supplied for a component failure in this example. |
| 25 | `model_status` — Serving status or label from the model response. |
| 26 | Close the prediction object. |
| 27 | `retrieved_evidence` — Rule and permit material returned for the proposal. |
| 28 | `rules` — Rule passages in the string representation of the retrieval result. |
| 29 | `permits` — Historical permit excerpts in the string representation of the retrieval result. |
| 30 | `matches` — Per-collection lists of structured Chroma matches, when available. |
| 31 | `rule` — Structured rule results, which can be empty in a legacy-format example. |
| 32 | `permit` — Structured permit results, which can be empty in a legacy-format example. |
| 33 | Close the matches object. |
| 34 | `index` — Index metadata when the service supplied it. Null means the fixture supplies none. |
| 35 | Close the retrieved_evidence object. |
| 36 | `report` — Report text, or a user-facing explanation of why report generation could not complete. |
| 37 | `component_status` — Individual outcomes so callers can distinguish an available prediction from missing evidence or text. |
| 38 | Record the prediction component outcome as unavailable. |
| 39 | Record the retrieval component outcome as available. |
| 40 | Record the report component outcome as skipped. |
| 41 | Close the component_status object. |
| 42 | `warnings` — Machine-readable limitations or degraded-service indicators returned with the response. |
| 43 | Include `PREDICTION_UNAVAILABLE` in the warnings list. |
| 44 | Include `REPORT_SKIPPED` in the warnings list. |
| 45 | Close the warnings list. |
| 46 | Close the document object. |

## [m4-success-legacy.example.json](../examples/m4-success-legacy.example.json)

| Source line | Meaning |
|---:|---|
| 1 | Open the document object. |
| 2 | `property` — Property identifier and location returned by the address resolver. |
| 3 | `input_address` — Original user address retained alongside the normalized lookup. |
| 4 | `resolved_address` — Address returned by the resolver for the matched property. |
| 5 | `borough` — Borough attached to this property record. |
| 6 | `block` — Tax block used to identify the property. |
| 7 | `lot` — Tax lot within the block. |
| 8 | `bbl` — Borough, block and lot combined into the parcel lookup key. |
| 9 | `latitude` — North–south coordinate from the resolver. |
| 10 | `longitude` — East–west coordinate from the resolver. |
| 11 | Close the property object. |
| 12 | `lookup` — Details of the property-to-landmarks dataset match. |
| 13 | `method` — Method used to find the landmarks record. |
| 14 | `lpc_match_found` — Whether this example found matching LPC property data. |
| 15 | `matching_record_count` — Number of matching property records reported by the lookup. |
| 16 | `designation_types` — Designation categories returned for the matched property. |
| 17 | Include `HISTORIC_DISTRICT` in the designation_types list. |
| 18 | Close the designation_types list. |
| 19 | `designation_names` — Names of the matched designations or districts. |
| 20 | Include `Charlton-King-Vandam Historic District` in the designation_names list. |
| 21 | Close the designation_names list. |
| 22 | Close the lookup object. |
| 23 | `prediction` — Review-pathway classifier output, or its failure details. |
| 24 | `commission_probability` — Model score for a commission hearing on the zero-to-one scale. The UI renders a percentage. |
| 25 | `predicted_pathway` — Classification returned under the selected decision policy. |
| 26 | `threshold` — Cutoff against which the model’s commission score was compared. |
| 27 | `operating_mode` — Operating-mode label carried in this request or prediction. |
| 28 | `model_status` — Serving status or label from the model response. |
| 29 | Close the prediction object. |
| 30 | `retrieved_evidence` — Rule and permit material returned for the proposal. |
| 31 | `rules` — Rule passages in the string representation of the retrieval result. |
| 32 | `permits` — Historical permit excerpts in the string representation of the retrieval result. |
| 33 | `matches` — Per-collection lists of structured Chroma matches, when available. |
| 34 | `rule` — Structured rule results, which can be empty in a legacy-format example. |
| 35 | `permit` — Structured permit results, which can be empty in a legacy-format example. |
| 36 | Close the matches object. |
| 37 | `index` — Index metadata when the service supplied it. Null means the fixture supplies none. |
| 38 | Close the retrieved_evidence object. |
| 39 | `report` — Report text, or a user-facing explanation of why report generation could not complete. |
| 40 | `component_status` — Individual outcomes so callers can distinguish an available prediction from missing evidence or text. |
| 41 | Record the prediction component outcome as available. |
| 42 | Record the retrieval component outcome as available. |
| 43 | Record the report component outcome as generated. |
| 44 | Close the component_status object. |
| 45 | `warnings` — Machine-readable limitations or degraded-service indicators returned with the response. |
| 46 | Close the document object. |

## [uv.lock](../../../services/research_desk/uv.lock)

| Source line | Meaning |
|---:|---|
| 1 | Select version 1 of the uv lock format. |
| 2 | Record lockfile format revision 5. |
| 3 | Record the supported Python range ">=3.12". |
| 4 | Collect the Python conditions represented in this lock. |
| 5 | Use the Python selection condition `python_full_version >= '3.14'` during resolution. |
| 6 | Use the Python selection condition `python_full_version < '3.14'` during resolution. |
| 7 | Finish the resolution markers list. |
| 9 | Begin the resolved record for `annotated-doc`. |
| 10 | Identify this resolved dependency as `annotated-doc`. |
| 11 | Pin `annotated-doc` to "0.0.7". |
| 12 | Resolve `annotated-doc` from the listed Python package index. |
| 13 | Record the source distribution for `annotated-doc`, its URL and its verification hash. |
| 14 | Collect the downloadable wheels for `annotated-doc`. |
| 15 | Allow the wheel `annotated_doc-0.0.7-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 16 | Finish the wheels list for `annotated-doc`. |
| 18 | Begin the resolved record for `annotated-types`. |
| 19 | Identify this resolved dependency as `annotated-types`. |
| 20 | Pin `annotated-types` to "0.8.0". |
| 21 | Resolve `annotated-types` from the listed Python package index. |
| 22 | Record the source distribution for `annotated-types`, its URL and its verification hash. |
| 23 | Collect the downloadable wheels for `annotated-types`. |
| 24 | Allow the wheel `annotated_types-0.8.0-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 25 | Finish the wheels list for `annotated-types`. |
| 27 | Begin the resolved record for `anyio`. |
| 28 | Identify this resolved dependency as `anyio`. |
| 29 | Pin `anyio` to "4.16.0". |
| 30 | Resolve `anyio` from the listed Python package index. |
| 31 | Collect the runtime dependencies of `anyio`. |
| 32 | Include `idna` in `anyio`’s dependencies. |
| 33 | Include `typing-extensions` in `anyio`’s dependencies. Apply the condition on this line when selecting the dependency. |
| 34 | Finish the dependencies list for `anyio`. |
| 35 | Record the source distribution for `anyio`, its URL and its verification hash. |
| 36 | Collect the downloadable wheels for `anyio`. |
| 37 | Allow the wheel `anyio-4.16.0-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 38 | Finish the wheels list for `anyio`. |
| 40 | Begin the resolved record for `certifi`. |
| 41 | Identify this resolved dependency as `certifi`. |
| 42 | Pin `certifi` to "2026.11.20". |
| 43 | Resolve `certifi` from the listed Python package index. |
| 44 | Record the source distribution for `certifi`, its URL and its verification hash. |
| 45 | Collect the downloadable wheels for `certifi`. |
| 46 | Allow the wheel `certifi-2026.11.20-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 47 | Finish the wheels list for `certifi`. |
| 49 | Begin the resolved record for `cffi`. |
| 50 | Identify this resolved dependency as `cffi`. |
| 51 | Pin `cffi` to "2.1.1". |
| 52 | Resolve `cffi` from the listed Python package index. |
| 53 | Collect the runtime dependencies of `cffi`. |
| 54 | Include `pycparser` in `cffi`’s dependencies. Apply the condition on this line when selecting the dependency. |
| 55 | Finish the dependencies list for `cffi`. |
| 56 | Record the source distribution for `cffi`, its URL and its verification hash. |
| 57 | Collect the downloadable wheels for `cffi`. |
| 58 | Allow the wheel `cffi-2.1.1-cp312-cp312-macosx_10_15_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 59 | Allow the wheel `cffi-2.1.1-cp312-cp312-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 60 | Allow the wheel `cffi-2.1.1-cp312-cp312-manylinux1_i686.manylinux2014_i686.manylinux_2_17_i686.manylinux_2_5_i686.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 61 | Allow the wheel `cffi-2.1.1-cp312-cp312-manylinux2014_aarch64.manylinux_2_17_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 62 | Allow the wheel `cffi-2.1.1-cp312-cp312-manylinux2014_ppc64le.manylinux_2_17_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 63 | Allow the wheel `cffi-2.1.1-cp312-cp312-manylinux2014_s390x.manylinux_2_17_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 64 | Allow the wheel `cffi-2.1.1-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 65 | Allow the wheel `cffi-2.1.1-cp312-cp312-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 66 | Allow the wheel `cffi-2.1.1-cp312-cp312-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 67 | Allow the wheel `cffi-2.1.1-cp312-cp312-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 68 | Allow the wheel `cffi-2.1.1-cp312-cp312-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 69 | Allow the wheel `cffi-2.1.1-cp312-cp312-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 70 | Allow the wheel `cffi-2.1.1-cp313-cp313-ios_13_0_arm64_iphoneos.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 71 | Allow the wheel `cffi-2.1.1-cp313-cp313-ios_13_0_arm64_iphonesimulator.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 72 | Allow the wheel `cffi-2.1.1-cp313-cp313-macosx_10_15_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 73 | Allow the wheel `cffi-2.1.1-cp313-cp313-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 74 | Allow the wheel `cffi-2.1.1-cp313-cp313-manylinux1_i686.manylinux2014_i686.manylinux_2_17_i686.manylinux_2_5_i686.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 75 | Allow the wheel `cffi-2.1.1-cp313-cp313-manylinux2014_aarch64.manylinux_2_17_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 76 | Allow the wheel `cffi-2.1.1-cp313-cp313-manylinux2014_ppc64le.manylinux_2_17_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 77 | Allow the wheel `cffi-2.1.1-cp313-cp313-manylinux2014_s390x.manylinux_2_17_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 78 | Allow the wheel `cffi-2.1.1-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 79 | Allow the wheel `cffi-2.1.1-cp313-cp313-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 80 | Allow the wheel `cffi-2.1.1-cp313-cp313-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 81 | Allow the wheel `cffi-2.1.1-cp313-cp313-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 82 | Allow the wheel `cffi-2.1.1-cp313-cp313-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 83 | Allow the wheel `cffi-2.1.1-cp313-cp313-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 84 | Allow the wheel `cffi-2.1.1-cp314-cp314-ios_13_0_arm64_iphoneos.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 85 | Allow the wheel `cffi-2.1.1-cp314-cp314-ios_13_0_arm64_iphonesimulator.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 86 | Allow the wheel `cffi-2.1.1-cp314-cp314-macosx_10_15_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 87 | Allow the wheel `cffi-2.1.1-cp314-cp314-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 88 | Allow the wheel `cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 89 | Allow the wheel `cffi-2.1.1-cp314-cp314-manylinux2014_ppc64le.manylinux_2_17_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 90 | Allow the wheel `cffi-2.1.1-cp314-cp314-manylinux2014_s390x.manylinux_2_17_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 91 | Allow the wheel `cffi-2.1.1-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 92 | Allow the wheel `cffi-2.1.1-cp314-cp314-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 93 | Allow the wheel `cffi-2.1.1-cp314-cp314-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 94 | Allow the wheel `cffi-2.1.1-cp314-cp314-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 95 | Allow the wheel `cffi-2.1.1-cp314-cp314-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 96 | Allow the wheel `cffi-2.1.1-cp314-cp314-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 97 | Allow the wheel `cffi-2.1.1-cp314-cp314t-macosx_10_15_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 98 | Allow the wheel `cffi-2.1.1-cp314-cp314t-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 99 | Allow the wheel `cffi-2.1.1-cp314-cp314t-manylinux2014_aarch64.manylinux_2_17_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 100 | Allow the wheel `cffi-2.1.1-cp314-cp314t-manylinux2014_ppc64le.manylinux_2_17_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 101 | Allow the wheel `cffi-2.1.1-cp314-cp314t-manylinux2014_s390x.manylinux_2_17_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 102 | Allow the wheel `cffi-2.1.1-cp314-cp314t-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 103 | Allow the wheel `cffi-2.1.1-cp314-cp314t-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 104 | Allow the wheel `cffi-2.1.1-cp314-cp314t-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 105 | Allow the wheel `cffi-2.1.1-cp314-cp314t-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 106 | Allow the wheel `cffi-2.1.1-cp314-cp314t-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 107 | Allow the wheel `cffi-2.1.1-cp314-cp314t-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 108 | Allow the wheel `cffi-2.1.1-cp315-cp315-ios_13_0_arm64_iphoneos.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 109 | Allow the wheel `cffi-2.1.1-cp315-cp315-ios_13_0_arm64_iphonesimulator.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 110 | Allow the wheel `cffi-2.1.1-cp315-cp315-macosx_10_15_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 111 | Allow the wheel `cffi-2.1.1-cp315-cp315-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 112 | Allow the wheel `cffi-2.1.1-cp315-cp315-manylinux2014_aarch64.manylinux_2_17_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 113 | Allow the wheel `cffi-2.1.1-cp315-cp315-manylinux2014_ppc64le.manylinux_2_17_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 114 | Allow the wheel `cffi-2.1.1-cp315-cp315-manylinux2014_s390x.manylinux_2_17_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 115 | Allow the wheel `cffi-2.1.1-cp315-cp315-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 116 | Allow the wheel `cffi-2.1.1-cp315-cp315-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 117 | Allow the wheel `cffi-2.1.1-cp315-cp315-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 118 | Allow the wheel `cffi-2.1.1-cp315-cp315-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 119 | Allow the wheel `cffi-2.1.1-cp315-cp315-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 120 | Allow the wheel `cffi-2.1.1-cp315-cp315-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 121 | Allow the wheel `cffi-2.1.1-cp315-cp315t-macosx_10_15_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 122 | Allow the wheel `cffi-2.1.1-cp315-cp315t-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 123 | Allow the wheel `cffi-2.1.1-cp315-cp315t-manylinux2014_aarch64.manylinux_2_17_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 124 | Allow the wheel `cffi-2.1.1-cp315-cp315t-manylinux2014_ppc64le.manylinux_2_17_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 125 | Allow the wheel `cffi-2.1.1-cp315-cp315t-manylinux2014_s390x.manylinux_2_17_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 126 | Allow the wheel `cffi-2.1.1-cp315-cp315t-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 127 | Allow the wheel `cffi-2.1.1-cp315-cp315t-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 128 | Allow the wheel `cffi-2.1.1-cp315-cp315t-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 129 | Allow the wheel `cffi-2.1.1-cp315-cp315t-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 130 | Allow the wheel `cffi-2.1.1-cp315-cp315t-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 131 | Allow the wheel `cffi-2.1.1-cp315-cp315t-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 132 | Finish the wheels list for `cffi`. |
| 134 | Begin the resolved record for `charset-normalizer`. |
| 135 | Identify this resolved dependency as `charset-normalizer`. |
| 136 | Pin `charset-normalizer` to "3.5.3". |
| 137 | Resolve `charset-normalizer` from the listed Python package index. |
| 138 | Record the source distribution for `charset-normalizer`, its URL and its verification hash. |
| 139 | Collect the downloadable wheels for `charset-normalizer`. |
| 140 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-macosx_10_13_universal2.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 141 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 142 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 143 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-manylinux2014_armv7l.manylinux_2_17_armv7l.manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 144 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-manylinux2014_ppc64le.manylinux_2_17_ppc64le.manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 145 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-manylinux2014_s390x.manylinux_2_17_s390x.manylinux_2_28_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 146 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-manylinux_2_31_riscv64.manylinux_2_39_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 147 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 148 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-musllinux_1_2_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 149 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-musllinux_1_2_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 150 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-musllinux_1_2_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 151 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-musllinux_1_2_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 152 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 153 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 154 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 155 | Allow the wheel `charset_normalizer-3.5.3-cp312-cp312-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 156 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-android_24_arm64_v8a.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 157 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-android_24_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 158 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-ios_13_0_arm64_iphoneos.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 159 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-ios_13_0_arm64_iphonesimulator.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 160 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-macosx_10_13_universal2.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 161 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 162 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 163 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-manylinux2014_armv7l.manylinux_2_17_armv7l.manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 164 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-manylinux2014_ppc64le.manylinux_2_17_ppc64le.manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 165 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-manylinux2014_s390x.manylinux_2_17_s390x.manylinux_2_28_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 166 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-manylinux_2_31_riscv64.manylinux_2_39_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 167 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 168 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-musllinux_1_2_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 169 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-musllinux_1_2_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 170 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-musllinux_1_2_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 171 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-musllinux_1_2_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 172 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 173 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-pyemscripten_2025_0_wasm32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 174 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 175 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 176 | Allow the wheel `charset_normalizer-3.5.3-cp313-cp313-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 177 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-android_24_arm64_v8a.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 178 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-android_24_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 179 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-ios_13_0_arm64_iphoneos.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 180 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-ios_13_0_arm64_iphonesimulator.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 181 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-macosx_10_15_universal2.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 182 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 183 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 184 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-manylinux2014_armv7l.manylinux_2_17_armv7l.manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 185 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-manylinux2014_ppc64le.manylinux_2_17_ppc64le.manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 186 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-manylinux2014_s390x.manylinux_2_17_s390x.manylinux_2_28_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 187 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-manylinux_2_31_riscv64.manylinux_2_39_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 188 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 189 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-musllinux_1_2_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 190 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-musllinux_1_2_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 191 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-musllinux_1_2_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 192 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-musllinux_1_2_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 193 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 194 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-pyemscripten_2026_0_wasm32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 195 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 196 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 197 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 198 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-macosx_10_15_universal2.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 199 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 200 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 201 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-manylinux2014_armv7l.manylinux_2_17_armv7l.manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 202 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-manylinux2014_ppc64le.manylinux_2_17_ppc64le.manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 203 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-manylinux2014_s390x.manylinux_2_17_s390x.manylinux_2_28_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 204 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-manylinux_2_31_riscv64.manylinux_2_39_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 205 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 206 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-musllinux_1_2_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 207 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-musllinux_1_2_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 208 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-musllinux_1_2_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 209 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-musllinux_1_2_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 210 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 211 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 212 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 213 | Allow the wheel `charset_normalizer-3.5.3-cp314-cp314t-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 214 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-macosx_10_15_universal2.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 215 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 216 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 217 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-manylinux2014_armv7l.manylinux_2_17_armv7l.manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 218 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-manylinux2014_ppc64le.manylinux_2_17_ppc64le.manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 219 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-manylinux2014_s390x.manylinux_2_17_s390x.manylinux_2_28_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 220 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-manylinux_2_31_riscv64.manylinux_2_39_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 221 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 222 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-musllinux_1_2_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 223 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-musllinux_1_2_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 224 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-musllinux_1_2_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 225 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-musllinux_1_2_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 226 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 227 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 228 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 229 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 230 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-macosx_10_15_universal2.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 231 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 232 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 233 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-manylinux2014_armv7l.manylinux_2_17_armv7l.manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 234 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-manylinux2014_ppc64le.manylinux_2_17_ppc64le.manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 235 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-manylinux2014_s390x.manylinux_2_17_s390x.manylinux_2_28_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 236 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-manylinux_2_31_riscv64.manylinux_2_39_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 237 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 238 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-musllinux_1_2_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 239 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-musllinux_1_2_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 240 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-musllinux_1_2_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 241 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-musllinux_1_2_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 242 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 243 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 244 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 245 | Allow the wheel `charset_normalizer-3.5.3-cp315-cp315t-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 246 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-macosx_10_9_universal2.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 247 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 248 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 249 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-manylinux2014_armv7l.manylinux_2_17_armv7l.manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 250 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-manylinux2014_ppc64le.manylinux_2_17_ppc64le.manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 251 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-manylinux2014_s390x.manylinux_2_17_s390x.manylinux_2_28_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 252 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-manylinux_2_31_riscv64.manylinux_2_39_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 253 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 254 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-musllinux_1_2_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 255 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-musllinux_1_2_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 256 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-musllinux_1_2_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 257 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-musllinux_1_2_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 258 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 259 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 260 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 261 | Allow the wheel `charset_normalizer-3.5.3-cp37-abi3-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 262 | Allow the wheel `charset_normalizer-3.5.3-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 263 | Finish the wheels list for `charset-normalizer`. |
| 265 | Begin the resolved record for `click`. |
| 266 | Identify this resolved dependency as `click`. |
| 267 | Pin `click` to "8.5.1". |
| 268 | Resolve `click` from the listed Python package index. |
| 269 | Record the source distribution for `click`, its URL and its verification hash. |
| 270 | Collect the downloadable wheels for `click`. |
| 271 | Allow the wheel `click-8.5.1-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 272 | Finish the wheels list for `click`. |
| 274 | Begin the resolved record for `cryptography`. |
| 275 | Identify this resolved dependency as `cryptography`. |
| 276 | Pin `cryptography` to "50.0.2". |
| 277 | Resolve `cryptography` from the listed Python package index. |
| 278 | Collect the runtime dependencies of `cryptography`. |
| 279 | Include `cffi` in `cryptography`’s dependencies. Apply the condition on this line when selecting the dependency. |
| 280 | Finish the dependencies list for `cryptography`. |
| 281 | Record the source distribution for `cryptography`, its URL and its verification hash. |
| 282 | Collect the downloadable wheels for `cryptography`. |
| 283 | Allow the wheel `cryptography-50.0.2-cp311-abi3-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 284 | Allow the wheel `cryptography-50.0.2-cp311-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 285 | Allow the wheel `cryptography-50.0.2-cp311-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 286 | Allow the wheel `cryptography-50.0.2-cp311-abi3-manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 287 | Allow the wheel `cryptography-50.0.2-cp311-abi3-manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 288 | Allow the wheel `cryptography-50.0.2-cp311-abi3-manylinux_2_28_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 289 | Allow the wheel `cryptography-50.0.2-cp311-abi3-manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 290 | Allow the wheel `cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 291 | Allow the wheel `cryptography-50.0.2-cp311-abi3-manylinux_2_34_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 292 | Allow the wheel `cryptography-50.0.2-cp311-abi3-manylinux_2_34_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 293 | Allow the wheel `cryptography-50.0.2-cp311-abi3-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 294 | Allow the wheel `cryptography-50.0.2-cp311-abi3-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 295 | Allow the wheel `cryptography-50.0.2-cp311-abi3-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 296 | Allow the wheel `cryptography-50.0.2-cp314-cp314t-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 297 | Allow the wheel `cryptography-50.0.2-cp314-cp314t-manylinux2014_aarch64.manylinux_2_17_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 298 | Allow the wheel `cryptography-50.0.2-cp314-cp314t-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 299 | Allow the wheel `cryptography-50.0.2-cp314-cp314t-manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 300 | Allow the wheel `cryptography-50.0.2-cp314-cp314t-manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 301 | Allow the wheel `cryptography-50.0.2-cp314-cp314t-manylinux_2_28_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 302 | Allow the wheel `cryptography-50.0.2-cp314-cp314t-manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 303 | Allow the wheel `cryptography-50.0.2-cp314-cp314t-manylinux_2_34_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 304 | Allow the wheel `cryptography-50.0.2-cp314-cp314t-manylinux_2_34_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 305 | Allow the wheel `cryptography-50.0.2-cp314-cp314t-manylinux_2_34_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 306 | Allow the wheel `cryptography-50.0.2-cp314-cp314t-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 307 | Allow the wheel `cryptography-50.0.2-cp314-cp314t-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 308 | Allow the wheel `cryptography-50.0.2-cp314-cp314t-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 309 | Allow the wheel `cryptography-50.0.2-cp315-abi3.abi3t-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 310 | Allow the wheel `cryptography-50.0.2-cp315-abi3.abi3t-manylinux2014_aarch64.manylinux_2_17_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 311 | Allow the wheel `cryptography-50.0.2-cp315-abi3.abi3t-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 312 | Allow the wheel `cryptography-50.0.2-cp315-abi3.abi3t-manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 313 | Allow the wheel `cryptography-50.0.2-cp315-abi3.abi3t-manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 314 | Allow the wheel `cryptography-50.0.2-cp315-abi3.abi3t-manylinux_2_28_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 315 | Allow the wheel `cryptography-50.0.2-cp315-abi3.abi3t-manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 316 | Allow the wheel `cryptography-50.0.2-cp315-abi3.abi3t-manylinux_2_34_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 317 | Allow the wheel `cryptography-50.0.2-cp315-abi3.abi3t-manylinux_2_34_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 318 | Allow the wheel `cryptography-50.0.2-cp315-abi3.abi3t-manylinux_2_34_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 319 | Allow the wheel `cryptography-50.0.2-cp315-abi3.abi3t-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 320 | Allow the wheel `cryptography-50.0.2-cp315-abi3.abi3t-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 321 | Allow the wheel `cryptography-50.0.2-cp315-abi3.abi3t-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 322 | Allow the wheel `cryptography-50.0.2-cp39-abi3-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 323 | Allow the wheel `cryptography-50.0.2-cp39-abi3-manylinux2014_aarch64.manylinux_2_17_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 324 | Allow the wheel `cryptography-50.0.2-cp39-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 325 | Allow the wheel `cryptography-50.0.2-cp39-abi3-manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 326 | Allow the wheel `cryptography-50.0.2-cp39-abi3-manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 327 | Allow the wheel `cryptography-50.0.2-cp39-abi3-manylinux_2_28_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 328 | Allow the wheel `cryptography-50.0.2-cp39-abi3-manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 329 | Allow the wheel `cryptography-50.0.2-cp39-abi3-manylinux_2_34_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 330 | Allow the wheel `cryptography-50.0.2-cp39-abi3-manylinux_2_34_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 331 | Allow the wheel `cryptography-50.0.2-cp39-abi3-manylinux_2_34_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 332 | Allow the wheel `cryptography-50.0.2-cp39-abi3-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 333 | Allow the wheel `cryptography-50.0.2-cp39-abi3-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 334 | Allow the wheel `cryptography-50.0.2-cp39-abi3-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 335 | Finish the wheels list for `cryptography`. |
| 337 | Begin the resolved record for `distro`. |
| 338 | Identify this resolved dependency as `distro`. |
| 339 | Pin `distro` to "1.9.0". |
| 340 | Resolve `distro` from the listed Python package index. |
| 341 | Record the source distribution for `distro`, its URL and its verification hash. |
| 342 | Collect the downloadable wheels for `distro`. |
| 343 | Allow the wheel `distro-1.9.0-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 344 | Finish the wheels list for `distro`. |
| 346 | Begin the resolved record for `fastapi`. |
| 347 | Identify this resolved dependency as `fastapi`. |
| 348 | Pin `fastapi` to "0.141.1". |
| 349 | Resolve `fastapi` from the listed Python package index. |
| 350 | Collect the runtime dependencies of `fastapi`. |
| 351 | Include `annotated-doc` in `fastapi`’s dependencies. |
| 352 | Include `pydantic` in `fastapi`’s dependencies. |
| 353 | Include `starlette` in `fastapi`’s dependencies. |
| 354 | Include `typing-extensions` in `fastapi`’s dependencies. |
| 355 | Include `typing-inspection` in `fastapi`’s dependencies. |
| 356 | Finish the dependencies list for `fastapi`. |
| 357 | Record the source distribution for `fastapi`, its URL and its verification hash. |
| 358 | Collect the downloadable wheels for `fastapi`. |
| 359 | Allow the wheel `fastapi-0.141.1-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 360 | Finish the wheels list for `fastapi`. |
| 362 | Begin the resolved record for `google-auth`. |
| 363 | Identify this resolved dependency as `google-auth`. |
| 364 | Pin `google-auth` to "2.63.1". |
| 365 | Resolve `google-auth` from the listed Python package index. |
| 366 | Collect the runtime dependencies of `google-auth`. |
| 367 | Include `cryptography` in `google-auth`’s dependencies. |
| 368 | Include `pyasn1-modules` in `google-auth`’s dependencies. |
| 369 | Finish the dependencies list for `google-auth`. |
| 370 | Record the source distribution for `google-auth`, its URL and its verification hash. |
| 371 | Collect the downloadable wheels for `google-auth`. |
| 372 | Allow the wheel `google_auth-2.63.1-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 373 | Finish the wheels list for `google-auth`. |
| 375 | Open optional-dependencies for `google-auth`. |
| 376 | Collect the dependencies of `google-auth`’s requests extra. |
| 377 | Include `requests` in `google-auth`’s requests. |
| 378 | Finish the requests list for `google-auth`. |
| 380 | Begin the resolved record for `google-genai`. |
| 381 | Identify this resolved dependency as `google-genai`. |
| 382 | Pin `google-genai` to "2.26.0". |
| 383 | Resolve `google-genai` from the listed Python package index. |
| 384 | Collect the runtime dependencies of `google-genai`. |
| 385 | Include `anyio` in `google-genai`’s dependencies. |
| 386 | Include `distro` in `google-genai`’s dependencies. |
| 387 | Include `google-auth` in `google-genai`’s dependencies. |
| 388 | Include `httpx` in `google-genai`’s dependencies. |
| 389 | Include `pydantic` in `google-genai`’s dependencies. |
| 390 | Include `requests` in `google-genai`’s dependencies. |
| 391 | Include `sniffio` in `google-genai`’s dependencies. |
| 392 | Include `tenacity` in `google-genai`’s dependencies. |
| 393 | Include `typing-extensions` in `google-genai`’s dependencies. |
| 394 | Include `websockets` in `google-genai`’s dependencies. |
| 395 | Finish the dependencies list for `google-genai`. |
| 396 | Record the source distribution for `google-genai`, its URL and its verification hash. |
| 397 | Collect the downloadable wheels for `google-genai`. |
| 398 | Allow the wheel `google_genai-2.26.0-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 399 | Finish the wheels list for `google-genai`. |
| 401 | Begin the resolved record for `h11`. |
| 402 | Identify this resolved dependency as `h11`. |
| 403 | Pin `h11` to "0.16.0". |
| 404 | Resolve `h11` from the listed Python package index. |
| 405 | Record the source distribution for `h11`, its URL and its verification hash. |
| 406 | Collect the downloadable wheels for `h11`. |
| 407 | Allow the wheel `h11-0.16.0-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 408 | Finish the wheels list for `h11`. |
| 410 | Begin the resolved record for `httpcore`. |
| 411 | Identify this resolved dependency as `httpcore`. |
| 412 | Pin `httpcore` to "1.0.9". |
| 413 | Resolve `httpcore` from the listed Python package index. |
| 414 | Collect the runtime dependencies of `httpcore`. |
| 415 | Include `certifi` in `httpcore`’s dependencies. |
| 416 | Include `h11` in `httpcore`’s dependencies. |
| 417 | Finish the dependencies list for `httpcore`. |
| 418 | Record the source distribution for `httpcore`, its URL and its verification hash. |
| 419 | Collect the downloadable wheels for `httpcore`. |
| 420 | Allow the wheel `httpcore-1.0.9-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 421 | Finish the wheels list for `httpcore`. |
| 423 | Begin the resolved record for `httpx`. |
| 424 | Identify this resolved dependency as `httpx`. |
| 425 | Pin `httpx` to "0.28.1". |
| 426 | Resolve `httpx` from the listed Python package index. |
| 427 | Collect the runtime dependencies of `httpx`. |
| 428 | Include `anyio` in `httpx`’s dependencies. |
| 429 | Include `certifi` in `httpx`’s dependencies. |
| 430 | Include `httpcore` in `httpx`’s dependencies. |
| 431 | Include `idna` in `httpx`’s dependencies. |
| 432 | Finish the dependencies list for `httpx`. |
| 433 | Record the source distribution for `httpx`, its URL and its verification hash. |
| 434 | Collect the downloadable wheels for `httpx`. |
| 435 | Allow the wheel `httpx-0.28.1-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 436 | Finish the wheels list for `httpx`. |
| 438 | Begin the resolved record for `idna`. |
| 439 | Identify this resolved dependency as `idna`. |
| 440 | Pin `idna` to "3.20". |
| 441 | Resolve `idna` from the listed Python package index. |
| 442 | Record the source distribution for `idna`, its URL and its verification hash. |
| 443 | Collect the downloadable wheels for `idna`. |
| 444 | Allow the wheel `idna-3.20-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 445 | Finish the wheels list for `idna`. |
| 447 | Begin the resolved record for `landmarkers-research-desk`. |
| 448 | Identify this resolved dependency as `landmarkers-research-desk`. |
| 449 | Pin `landmarkers-research-desk` to "0.1.0". |
| 450 | Resolve `landmarkers-research-desk` from the local Desk project. |
| 451 | Collect the runtime dependencies of `landmarkers-research-desk`. |
| 452 | Include `fastapi` in `landmarkers-research-desk`’s dependencies. |
| 453 | Include `httpx` in `landmarkers-research-desk`’s dependencies. |
| 454 | Include `pydantic` in `landmarkers-research-desk`’s dependencies. |
| 455 | Include `uvicorn` in `landmarkers-research-desk`’s dependencies. |
| 456 | Finish the dependencies list for `landmarkers-research-desk`. |
| 458 | Open optional-dependencies for `landmarkers-research-desk`. |
| 459 | Collect the optional packages required for live Gemini calls. |
| 460 | Include `google-genai` in `landmarkers-research-desk`’s live. |
| 461 | Finish the live list for `landmarkers-research-desk`. |
| 463 | Open metadata for `landmarkers-research-desk`. |
| 464 | Collect the version constraints and extras declared by the Research Desk. |
| 465 | Include `fastapi` in `landmarkers-research-desk`’s requires dist. Preserve the declared version constraint. |
| 466 | Include `google-genai` in `landmarkers-research-desk`’s requires dist. Apply the condition on this line when selecting the dependency. Preserve the declared version constraint. |
| 467 | Include `httpx` in `landmarkers-research-desk`’s requires dist. Preserve the declared version constraint. |
| 468 | Include `pydantic` in `landmarkers-research-desk`’s requires dist. Preserve the declared version constraint. |
| 469 | Include `uvicorn` in `landmarkers-research-desk`’s requires dist. Preserve the declared version constraint. |
| 470 | Finish the requires dist list for `landmarkers-research-desk`. |
| 471 | Advertise the optional live dependency set defined by this project. |
| 473 | Begin the resolved record for `pyasn1`. |
| 474 | Identify this resolved dependency as `pyasn1`. |
| 475 | Pin `pyasn1` to "0.6.5". |
| 476 | Resolve `pyasn1` from the listed Python package index. |
| 477 | Record the source distribution for `pyasn1`, its URL and its verification hash. |
| 478 | Collect the downloadable wheels for `pyasn1`. |
| 479 | Allow the wheel `pyasn1-0.6.5-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 480 | Finish the wheels list for `pyasn1`. |
| 482 | Begin the resolved record for `pyasn1-modules`. |
| 483 | Identify this resolved dependency as `pyasn1-modules`. |
| 484 | Pin `pyasn1-modules` to "0.4.2". |
| 485 | Resolve `pyasn1-modules` from the listed Python package index. |
| 486 | Collect the runtime dependencies of `pyasn1-modules`. |
| 487 | Include `pyasn1` in `pyasn1-modules`’s dependencies. |
| 488 | Finish the dependencies list for `pyasn1-modules`. |
| 489 | Record the source distribution for `pyasn1-modules`, its URL and its verification hash. |
| 490 | Collect the downloadable wheels for `pyasn1-modules`. |
| 491 | Allow the wheel `pyasn1_modules-0.4.2-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 492 | Finish the wheels list for `pyasn1-modules`. |
| 494 | Begin the resolved record for `pycparser`. |
| 495 | Identify this resolved dependency as `pycparser`. |
| 496 | Pin `pycparser` to "3.12". |
| 497 | Resolve `pycparser` from the listed Python package index. |
| 498 | Record the source distribution for `pycparser`, its URL and its verification hash. |
| 499 | Collect the downloadable wheels for `pycparser`. |
| 500 | Allow the wheel `pycparser-3.12-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 501 | Finish the wheels list for `pycparser`. |
| 503 | Begin the resolved record for `pydantic`. |
| 504 | Identify this resolved dependency as `pydantic`. |
| 505 | Pin `pydantic` to "2.13.4". |
| 506 | Resolve `pydantic` from the listed Python package index. |
| 507 | Collect the runtime dependencies of `pydantic`. |
| 508 | Include `annotated-types` in `pydantic`’s dependencies. |
| 509 | Include `pydantic-core` in `pydantic`’s dependencies. |
| 510 | Include `typing-extensions` in `pydantic`’s dependencies. |
| 511 | Include `typing-inspection` in `pydantic`’s dependencies. |
| 512 | Finish the dependencies list for `pydantic`. |
| 513 | Record the source distribution for `pydantic`, its URL and its verification hash. |
| 514 | Collect the downloadable wheels for `pydantic`. |
| 515 | Allow the wheel `pydantic-2.13.4-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 516 | Finish the wheels list for `pydantic`. |
| 518 | Begin the resolved record for `pydantic-core`. |
| 519 | Identify this resolved dependency as `pydantic-core`. |
| 520 | Pin `pydantic-core` to "2.46.4". |
| 521 | Resolve `pydantic-core` from the listed Python package index. |
| 522 | Collect the runtime dependencies of `pydantic-core`. |
| 523 | Include `typing-extensions` in `pydantic-core`’s dependencies. |
| 524 | Finish the dependencies list for `pydantic-core`. |
| 525 | Record the source distribution for `pydantic-core`, its URL and its verification hash. |
| 526 | Collect the downloadable wheels for `pydantic-core`. |
| 527 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-macosx_10_12_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 528 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 529 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-manylinux_2_17_aarch64.manylinux2014_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 530 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-manylinux_2_17_armv7l.manylinux2014_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 531 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-manylinux_2_17_ppc64le.manylinux2014_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 532 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-manylinux_2_17_s390x.manylinux2014_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 533 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 534 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-manylinux_2_31_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 535 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-manylinux_2_5_i686.manylinux1_i686.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 536 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-musllinux_1_1_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 537 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-musllinux_1_1_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 538 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-musllinux_1_1_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 539 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 540 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 541 | Allow the wheel `pydantic_core-2.46.4-cp312-cp312-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 542 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-macosx_10_12_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 543 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 544 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-manylinux_2_17_aarch64.manylinux2014_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 545 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-manylinux_2_17_armv7l.manylinux2014_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 546 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-manylinux_2_17_ppc64le.manylinux2014_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 547 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-manylinux_2_17_s390x.manylinux2014_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 548 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-manylinux_2_17_x86_64.manylinux2014_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 549 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-manylinux_2_31_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 550 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-manylinux_2_5_i686.manylinux1_i686.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 551 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-musllinux_1_1_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 552 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-musllinux_1_1_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 553 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-musllinux_1_1_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 554 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 555 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 556 | Allow the wheel `pydantic_core-2.46.4-cp313-cp313-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 557 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-macosx_10_12_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 558 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 559 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 560 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-manylinux_2_17_armv7l.manylinux2014_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 561 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-manylinux_2_17_ppc64le.manylinux2014_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 562 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-manylinux_2_17_s390x.manylinux2014_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 563 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-manylinux_2_17_x86_64.manylinux2014_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 564 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-manylinux_2_31_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 565 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-manylinux_2_5_i686.manylinux1_i686.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 566 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-musllinux_1_1_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 567 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-musllinux_1_1_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 568 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-musllinux_1_1_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 569 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 570 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 571 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 572 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-macosx_10_12_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 573 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 574 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-manylinux_2_17_aarch64.manylinux2014_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 575 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-manylinux_2_17_armv7l.manylinux2014_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 576 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-manylinux_2_17_ppc64le.manylinux2014_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 577 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-manylinux_2_17_s390x.manylinux2014_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 578 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-manylinux_2_17_x86_64.manylinux2014_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 579 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-manylinux_2_31_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 580 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-manylinux_2_5_i686.manylinux1_i686.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 581 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-musllinux_1_1_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 582 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-musllinux_1_1_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 583 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-musllinux_1_1_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 584 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 585 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 586 | Allow the wheel `pydantic_core-2.46.4-cp314-cp314t-win_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 587 | Allow the wheel `pydantic_core-2.46.4-graalpy312-graalpy250_312_native-macosx_10_12_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 588 | Allow the wheel `pydantic_core-2.46.4-graalpy312-graalpy250_312_native-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 589 | Allow the wheel `pydantic_core-2.46.4-graalpy312-graalpy250_312_native-manylinux_2_17_aarch64.manylinux2014_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 590 | Allow the wheel `pydantic_core-2.46.4-graalpy312-graalpy250_312_native-manylinux_2_17_x86_64.manylinux2014_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 591 | Finish the wheels list for `pydantic-core`. |
| 593 | Begin the resolved record for `requests`. |
| 594 | Identify this resolved dependency as `requests`. |
| 595 | Pin `requests` to "2.34.2". |
| 596 | Resolve `requests` from the listed Python package index. |
| 597 | Collect the runtime dependencies of `requests`. |
| 598 | Include `certifi` in `requests`’s dependencies. |
| 599 | Include `charset-normalizer` in `requests`’s dependencies. |
| 600 | Include `idna` in `requests`’s dependencies. |
| 601 | Include `urllib3` in `requests`’s dependencies. |
| 602 | Finish the dependencies list for `requests`. |
| 603 | Record the source distribution for `requests`, its URL and its verification hash. |
| 604 | Collect the downloadable wheels for `requests`. |
| 605 | Allow the wheel `requests-2.34.2-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 606 | Finish the wheels list for `requests`. |
| 608 | Begin the resolved record for `sniffio`. |
| 609 | Identify this resolved dependency as `sniffio`. |
| 610 | Pin `sniffio` to "1.3.1". |
| 611 | Resolve `sniffio` from the listed Python package index. |
| 612 | Record the source distribution for `sniffio`, its URL and its verification hash. |
| 613 | Collect the downloadable wheels for `sniffio`. |
| 614 | Allow the wheel `sniffio-1.3.1-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 615 | Finish the wheels list for `sniffio`. |
| 617 | Begin the resolved record for `starlette`. |
| 618 | Identify this resolved dependency as `starlette`. |
| 619 | Pin `starlette` to "1.10.0". |
| 620 | Resolve `starlette` from the listed Python package index. |
| 621 | Collect the runtime dependencies of `starlette`. |
| 622 | Include `anyio` in `starlette`’s dependencies. |
| 623 | Include `typing-extensions` in `starlette`’s dependencies. Apply the condition on this line when selecting the dependency. |
| 624 | Finish the dependencies list for `starlette`. |
| 625 | Record the source distribution for `starlette`, its URL and its verification hash. |
| 626 | Collect the downloadable wheels for `starlette`. |
| 627 | Allow the wheel `starlette-1.10.0-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 628 | Finish the wheels list for `starlette`. |
| 630 | Begin the resolved record for `tenacity`. |
| 631 | Identify this resolved dependency as `tenacity`. |
| 632 | Pin `tenacity` to "9.1.4". |
| 633 | Resolve `tenacity` from the listed Python package index. |
| 634 | Record the source distribution for `tenacity`, its URL and its verification hash. |
| 635 | Collect the downloadable wheels for `tenacity`. |
| 636 | Allow the wheel `tenacity-9.1.4-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 637 | Finish the wheels list for `tenacity`. |
| 639 | Begin the resolved record for `typing-extensions`. |
| 640 | Identify this resolved dependency as `typing-extensions`. |
| 641 | Pin `typing-extensions` to "4.16.0". |
| 642 | Resolve `typing-extensions` from the listed Python package index. |
| 643 | Record the source distribution for `typing-extensions`, its URL and its verification hash. |
| 644 | Collect the downloadable wheels for `typing-extensions`. |
| 645 | Allow the wheel `typing_extensions-4.16.0-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 646 | Finish the wheels list for `typing-extensions`. |
| 648 | Begin the resolved record for `typing-inspection`. |
| 649 | Identify this resolved dependency as `typing-inspection`. |
| 650 | Pin `typing-inspection` to "0.4.5". |
| 651 | Resolve `typing-inspection` from the listed Python package index. |
| 652 | Collect the runtime dependencies of `typing-inspection`. |
| 653 | Include `typing-extensions` in `typing-inspection`’s dependencies. |
| 654 | Finish the dependencies list for `typing-inspection`. |
| 655 | Record the source distribution for `typing-inspection`, its URL and its verification hash. |
| 656 | Collect the downloadable wheels for `typing-inspection`. |
| 657 | Allow the wheel `typing_inspection-0.4.5-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 658 | Finish the wheels list for `typing-inspection`. |
| 660 | Begin the resolved record for `urllib3`. |
| 661 | Identify this resolved dependency as `urllib3`. |
| 662 | Pin `urllib3` to "2.8.0". |
| 663 | Resolve `urllib3` from the listed Python package index. |
| 664 | Record the source distribution for `urllib3`, its URL and its verification hash. |
| 665 | Collect the downloadable wheels for `urllib3`. |
| 666 | Allow the wheel `urllib3-2.8.0-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 667 | Finish the wheels list for `urllib3`. |
| 669 | Begin the resolved record for `uvicorn`. |
| 670 | Identify this resolved dependency as `uvicorn`. |
| 671 | Pin `uvicorn` to "0.52.1". |
| 672 | Resolve `uvicorn` from the listed Python package index. |
| 673 | Collect the runtime dependencies of `uvicorn`. |
| 674 | Include `click` in `uvicorn`’s dependencies. |
| 675 | Include `h11` in `uvicorn`’s dependencies. |
| 676 | Finish the dependencies list for `uvicorn`. |
| 677 | Record the source distribution for `uvicorn`, its URL and its verification hash. |
| 678 | Collect the downloadable wheels for `uvicorn`. |
| 679 | Allow the wheel `uvicorn-0.52.1-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 680 | Finish the wheels list for `uvicorn`. |
| 682 | Begin the resolved record for `websockets`. |
| 683 | Identify this resolved dependency as `websockets`. |
| 684 | Pin `websockets` to "16.1.1". |
| 685 | Resolve `websockets` from the listed Python package index. |
| 686 | Record the source distribution for `websockets`, its URL and its verification hash. |
| 687 | Collect the downloadable wheels for `websockets`. |
| 688 | Allow the wheel `websockets-16.1.1-cp312-cp312-macosx_10_13_universal2.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 689 | Allow the wheel `websockets-16.1.1-cp312-cp312-macosx_10_13_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 690 | Allow the wheel `websockets-16.1.1-cp312-cp312-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 691 | Allow the wheel `websockets-16.1.1-cp312-cp312-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 692 | Allow the wheel `websockets-16.1.1-cp312-cp312-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 693 | Allow the wheel `websockets-16.1.1-cp312-cp312-manylinux2014_armv7l.manylinux_2_17_armv7l.manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 694 | Allow the wheel `websockets-16.1.1-cp312-cp312-manylinux2014_ppc64le.manylinux_2_17_ppc64le.manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 695 | Allow the wheel `websockets-16.1.1-cp312-cp312-manylinux2014_s390x.manylinux_2_17_s390x.manylinux_2_28_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 696 | Allow the wheel `websockets-16.1.1-cp312-cp312-manylinux_2_31_riscv64.manylinux_2_39_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 697 | Allow the wheel `websockets-16.1.1-cp312-cp312-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 698 | Allow the wheel `websockets-16.1.1-cp312-cp312-musllinux_1_2_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 699 | Allow the wheel `websockets-16.1.1-cp312-cp312-musllinux_1_2_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 700 | Allow the wheel `websockets-16.1.1-cp312-cp312-musllinux_1_2_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 701 | Allow the wheel `websockets-16.1.1-cp312-cp312-musllinux_1_2_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 702 | Allow the wheel `websockets-16.1.1-cp312-cp312-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 703 | Allow the wheel `websockets-16.1.1-cp312-cp312-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 704 | Allow the wheel `websockets-16.1.1-cp312-cp312-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 705 | Allow the wheel `websockets-16.1.1-cp313-cp313-macosx_10_13_universal2.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 706 | Allow the wheel `websockets-16.1.1-cp313-cp313-macosx_10_13_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 707 | Allow the wheel `websockets-16.1.1-cp313-cp313-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 708 | Allow the wheel `websockets-16.1.1-cp313-cp313-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 709 | Allow the wheel `websockets-16.1.1-cp313-cp313-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 710 | Allow the wheel `websockets-16.1.1-cp313-cp313-manylinux2014_armv7l.manylinux_2_17_armv7l.manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 711 | Allow the wheel `websockets-16.1.1-cp313-cp313-manylinux2014_ppc64le.manylinux_2_17_ppc64le.manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 712 | Allow the wheel `websockets-16.1.1-cp313-cp313-manylinux2014_s390x.manylinux_2_17_s390x.manylinux_2_28_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 713 | Allow the wheel `websockets-16.1.1-cp313-cp313-manylinux_2_31_riscv64.manylinux_2_39_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 714 | Allow the wheel `websockets-16.1.1-cp313-cp313-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 715 | Allow the wheel `websockets-16.1.1-cp313-cp313-musllinux_1_2_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 716 | Allow the wheel `websockets-16.1.1-cp313-cp313-musllinux_1_2_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 717 | Allow the wheel `websockets-16.1.1-cp313-cp313-musllinux_1_2_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 718 | Allow the wheel `websockets-16.1.1-cp313-cp313-musllinux_1_2_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 719 | Allow the wheel `websockets-16.1.1-cp313-cp313-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 720 | Allow the wheel `websockets-16.1.1-cp313-cp313-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 721 | Allow the wheel `websockets-16.1.1-cp313-cp313-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 722 | Allow the wheel `websockets-16.1.1-cp314-cp314-macosx_10_15_universal2.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 723 | Allow the wheel `websockets-16.1.1-cp314-cp314-macosx_10_15_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 724 | Allow the wheel `websockets-16.1.1-cp314-cp314-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 725 | Allow the wheel `websockets-16.1.1-cp314-cp314-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 726 | Allow the wheel `websockets-16.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 727 | Allow the wheel `websockets-16.1.1-cp314-cp314-manylinux2014_armv7l.manylinux_2_17_armv7l.manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 728 | Allow the wheel `websockets-16.1.1-cp314-cp314-manylinux2014_ppc64le.manylinux_2_17_ppc64le.manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 729 | Allow the wheel `websockets-16.1.1-cp314-cp314-manylinux2014_s390x.manylinux_2_17_s390x.manylinux_2_28_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 730 | Allow the wheel `websockets-16.1.1-cp314-cp314-manylinux_2_31_riscv64.manylinux_2_39_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 731 | Allow the wheel `websockets-16.1.1-cp314-cp314-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 732 | Allow the wheel `websockets-16.1.1-cp314-cp314-musllinux_1_2_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 733 | Allow the wheel `websockets-16.1.1-cp314-cp314-musllinux_1_2_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 734 | Allow the wheel `websockets-16.1.1-cp314-cp314-musllinux_1_2_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 735 | Allow the wheel `websockets-16.1.1-cp314-cp314-musllinux_1_2_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 736 | Allow the wheel `websockets-16.1.1-cp314-cp314-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 737 | Allow the wheel `websockets-16.1.1-cp314-cp314-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 738 | Allow the wheel `websockets-16.1.1-cp314-cp314-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 739 | Allow the wheel `websockets-16.1.1-cp314-cp314t-macosx_10_15_universal2.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 740 | Allow the wheel `websockets-16.1.1-cp314-cp314t-macosx_10_15_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 741 | Allow the wheel `websockets-16.1.1-cp314-cp314t-macosx_11_0_arm64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 742 | Allow the wheel `websockets-16.1.1-cp314-cp314t-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 743 | Allow the wheel `websockets-16.1.1-cp314-cp314t-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 744 | Allow the wheel `websockets-16.1.1-cp314-cp314t-manylinux2014_armv7l.manylinux_2_17_armv7l.manylinux_2_31_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 745 | Allow the wheel `websockets-16.1.1-cp314-cp314t-manylinux2014_ppc64le.manylinux_2_17_ppc64le.manylinux_2_28_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 746 | Allow the wheel `websockets-16.1.1-cp314-cp314t-manylinux2014_s390x.manylinux_2_17_s390x.manylinux_2_28_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 747 | Allow the wheel `websockets-16.1.1-cp314-cp314t-manylinux_2_31_riscv64.manylinux_2_39_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 748 | Allow the wheel `websockets-16.1.1-cp314-cp314t-musllinux_1_2_aarch64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 749 | Allow the wheel `websockets-16.1.1-cp314-cp314t-musllinux_1_2_armv7l.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 750 | Allow the wheel `websockets-16.1.1-cp314-cp314t-musllinux_1_2_ppc64le.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 751 | Allow the wheel `websockets-16.1.1-cp314-cp314t-musllinux_1_2_riscv64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 752 | Allow the wheel `websockets-16.1.1-cp314-cp314t-musllinux_1_2_s390x.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 753 | Allow the wheel `websockets-16.1.1-cp314-cp314t-musllinux_1_2_x86_64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 754 | Allow the wheel `websockets-16.1.1-cp314-cp314t-win32.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 755 | Allow the wheel `websockets-16.1.1-cp314-cp314t-win_amd64.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 756 | Allow the wheel `websockets-16.1.1-py3-none-any.whl` for its tagged Python and platform combination. The SHA-256 verifies the download. |
| 757 | Finish the wheels list for `websockets`. |
