# Backend functions with missed lines


## data/csv_io.py

- `write_csv` missed lines 24, 27, 28, 38, 39, 40, 41, 44
- `read_csv` missed lines 49, 50, 51, 52, 53

## data/normalization/identifiers.py

- `normalize_borough` missed lines 49
- `normalize_digits` missed lines 60

## data/normalization/worktypes/configuration.py

- `load_configuration` missed lines 16

## data/normalization/worktypes/features.py

- `to_prediction_features` missed lines 23, 56, 57, 58, 59

## data/normalization/worktypes/formatting.py

- `normalize_text` missed lines 9

## data/normalization/worktypes/mapper.py

- `map_phrase` missed lines 24, 25, 26, 35, 36, 37, 40

## data/normalization/worktypes/modifiers.py

- `extract_modifiers` missed lines 18, 25

## data/normalization/worktypes/normalizer.py

- `normalize_worktypes` missed lines 18

## data/normalization/worktypes/parser.py

- `parse_worktypes` missed lines 16, 20, 21, 22, 23, 24, 27, 28, 29, 32, 33, 34, 35, 36, 37, 38, 39

## data/preparation/prepare_proposal.py

- `prepare_proposal` missed lines 58, 64

## data/query/buildings.py

- `get_buildings_by_borough_and_block` missed lines 14, 15

## data/query/csv_store.py

- `load_permits` missed lines 26, 27, 29, 30, 31
- `load_buildings` missed lines 36, 37, 38, 39, 40
- `load_prepared_buildings` missed lines 61

## model-deploy/model_server.py

- `download_model` missed lines 39
- `load_predictor` missed lines 59
- `module scope` missed lines 137

## modeling/calibration.py

- `ProbabilityCalibrator.fit` missed lines 54, 55, 56, 58
- `ProbabilityCalibrator.predict` missed lines 66, 71
- `expected_calibration_error` missed lines 80, 81, 82, 83, 84, 89, 94
- `probability_metrics` missed lines 103, 104, 105
- `cross_validated_calibration` missed lines 121, 122, 123, 124, 125, 126, 127, 132, 133
- `select_calibration` missed lines 138, 139, 140, 143, 144, 145
- `threshold_for_recall` missed lines 186
- `threshold_table` missed lines 198, 199

## modeling/model_features.py

- `ModelFeatureTransformer.from_training_data` missed lines 62
- `ModelFeatureTransformer.transform_frame` missed lines 84
- `ModelFeatureTransformer.transform_application` missed lines 104, 115, 117, 122
- `project_front_facade` missed lines 165

## modeling/predictor.py

- `PathwayPredictor.__init__` missed lines 29, 50, 52, 55, 59, 64
- `PathwayPredictor.operating_mode_metadata` missed lines 70

## services/orchestrator/app.py

- `get_vertex_endpoint` missed lines 106, 108, 111, 113, 115
- `rag_component_status` missed lines 259
- `execute_pipeline` missed lines 402, 458

## services/property_resolver/app.py

- `root` missed lines 14

## services/property_resolver/geosearch.py

- `_input_parts` missed lines 72
- `_property` missed lines 92, 97, 100, 102, 106, 111, 126, 127
- `_parse_search` missed lines 137, 142, 145, 147, 149, 152, 158
- `resolve_address` missed lines 168, 169, 176, 177, 181

## services/rag_service/src/agent.py

- `module scope` missed lines 1, 4, 10, 13, 16, 19, 21, 24, 25, 27, 28, 31, 49, 55

## services/rag_service/src/app.py

- `generate_report` missed lines 114
- `RagHandler.do_GET` missed lines 131, 132
- `RagHandler.do_POST` missed lines 150, 151, 156
- `main` missed lines 363, 364, 365, 368, 369
- `module scope` missed lines 374

## services/rag_service/src/chroma_http_check.py

- `type_count` missed lines 34
- `verify_http` missed lines 68, 72, 104, 137, 143
- `main` missed lines 196, 198, 201, 211, 214, 215, 216
- `module scope` missed lines 220

## services/rag_service/src/chroma_server.py

- `read_object` missed lines 28, 31
- `validate_prepared` missed lines 40
- `server_command` missed lines 154
- `main` missed lines 170, 171, 174, 177, 182, 185, 188, 189, 192, 193, 196, 199, 200, 201, 202, 208
- `module scope` missed lines 214

## services/rag_service/src/chunker.py

- `extract_text_from_pdf` missed lines 18, 19, 21, 22, 24, 25, 26
- `run_full_ingestion` missed lines 248, 249, 251, 256, 260, 261, 264, 269, 270, 272, 277, 278, 282
- `module scope` missed lines 290

## services/rag_service/src/rag_cloud.py

- `safe_name` missed lines 32
- `gcs_location` missed lines 45
- `download_inputs` missed lines 62, 71, 94, 105, 108, 111, 115, 116, 119, 122, 126, 129, 131, 134, 137
- `verify_index` missed lines 142, 152, 156, 157, 158
- `upload_file` missed lines 232
- `publish` missed lines 271, 276, 279, 282, 285, 286, 289, 292, 301, 302, 303, 306, 310, 313, 316, 322, 325
- `run_workflow` missed lines 443, 447, 448, 452, 453, 456, 459, 460, 463, 467, 470, 471, 474, 496, 499, 500, 503, 504, 508, 511, 514, 517, 520, 523, 524, 527, 530, 533, 536, 551, 552

## services/rag_service/src/rag_index.py

- `validate_inputs` missed lines 75, 89, 125, 137, 142, 155, 164
- `require_local_mode` missed lines 179
- `build` missed lines 215, 220, 229, 236, 247, 252, 260, 263, 264, 266, 269, 270, 273, 276, 280, 283, 286, 289, 291, 294, 297, 300, 306, 338, 341
- `verify` missed lines 348, 349, 350, 354, 357, 361, 364, 367, 370, 373, 376, 379, 383, 384, 387, 393, 395, 396, 398, 402, 409, 412, 415, 418
- `main` missed lines 502, 503, 506, 507, 508, 510, 513, 514, 519, 523, 528
- `module scope` missed lines 540

## services/rag_service/src/rag_restore.py

- `positive_integer` missed lines 18
- `restore_snapshot` missed lines 35, 37, 56, 67, 77, 133
- `main` missed lines 157, 158, 159, 160, 161, 164, 165, 168
- `module scope` missed lines 175

## services/rag_service/src/vector_db.py

- `_http_selection` missed lines 36, 43, 48, 51, 58, 83, 84, 88, 95
- `retrieve_context` missed lines 186, 187, 190, 191, 192, 193, 194, 197, 198

## services/research_desk/app.py

- `module scope` missed lines 63

## services/research_desk/context.py

- `usable_excerpt` missed lines 59, 63
- `make_snapshot` missed lines 202

## services/research_desk/council.py

- `_mode` missed lines 224
- `_demo` missed lines 412
- `_passages` missed lines 546
- `_generate` missed lines 603, 613, 617, 625, 631, 633, 642
- `_validate` missed lines 671, 675, 686
- `_diagnostic` missed lines 747, 761, 769
- `_live` missed lines 867
- `answer_question` missed lines 893

## services/research_desk/grounded_fallback.py

- `_intent` missed lines 52, 67, 69, 71, 73, 75
- `_snippet` missed lines 101, 117, 119, 121, 123, 126, 131, 133, 135, 137
- `_snippet.relevance` missed lines 128
- `_cited_peer` missed lines 145, 158
- `apply_fallback` missed lines 227, 246, 248, 252, 279, 283, 285, 287, 292, 294, 296, 298, 313, 317, 323, 403, 405, 407, 409, 413

## services/research_desk/precedents.py

- `comparison_reply` missed lines 353
