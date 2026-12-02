# Reading the local RAG increment line by line

This guide accompanies the inline comments in the three Python files introduced
or modified by this increment. Read the executable statement first, then its
comment. The comments explain the line's purpose, its input/output, or the reason
for a check. Blank lines separate related steps and perform no operation.

The annotation update preserves the exact parsed Python structure, including
every prompt, docstring, literal, function name, and argument. It adds no new
indexing, training, cloud, or serving behavior. Because comments change source
bytes, a future manifest will record new implementation hashes.

## Files and responsibilities

| File | What to follow while reading |
|---|---|
| `services/rag_service/src/rag_index.py` | The input-validation, fresh-build, and restore-verification commands. |
| `services/rag_service/src/chunker.py` | PDF text splitting, permit narratives, metadata, IDs, and batched upserts. |
| `services/rag_service/src/config.py` | The local persistence path, collection name, and existing generation settings/prompt. |
| `docs/M3_RAG_LOCAL.md` | Commands and the meaning of their arguments. |
| `docs/evidence/milestone3/local-rag-20261031/README.md` | Each evidence file and each recorded field. |

All 330 nonblank code lines outside multiline string literals have inline
comments: 177 in `rag_index.py`, 142 in `chunker.py`, and 11 in `config.py`.
Multiline strings are explained below because inserting comment text inside
them would change the actual string. Physical source line counts are preserved.

## Follow the indexing command

| Function | Explanation |
|---|---|
| `file_hashes` | Reads bytes in bounded blocks and produces the MD5 used by the supplied DVC pointers plus a SHA-256 content identifier. |
| `validate_inputs` | Requires the two exact filenames, checks supplied hashes, validates CSV fields/rows, and confirms the PDF contains extractable text. It returns observed source metadata. |
| `require_local_mode` | Rejects a configured Chroma server so this command cannot accidentally write to a shared remote collection. |
| `collection_counts` | Counts the two supported source types, requires both, and checks that their sum equals the collection total. |
| `build` | Requires a new output directory, validates inputs, selects the local persistence path, reuses the chunker, checks counts, and writes a completed manifest. |
| `verify` | Opens an existing index, checks its manifest/version/counts, and optionally retrieves a result of each source type. |
| `main` | Defines CLI arguments, dispatches the selected command, and returns a nonzero exit status when a command fails. |

### Why the build changes both an environment value and a module setting

The package's existing `src/__init__.py` imports `src.config` before Python runs
the CLI module. Setting `CHROMA_PERSIST_DIR` later does not automatically reload
that module. The builder therefore updates `config.CHROMA_DB_DIR` before importing
the chunker/vector module, then checks the vector module's bound path. This check
prevents an import-order mistake from writing to the default service database.

### What the version checks establish

`--data-version` is a label. For `--source-kind dvc`, the command also requires a
40-character source revision and both expected MD5 values. It verifies the
downloaded bytes against the supplied hashes, but does not contact Git to prove
that the supplied revision contains those pointers. The caller selects the
revision. `source.release_approval` remains `not_asserted`.

### What the counts and query checks establish

Counts confirm that indexing produced the expected number of records. Matching
query IDs before and after restoration confirm the demonstrated retrieval
behavior survived the snapshot. Neither check is a semantic-relevance score or a
measure of generated-answer correctness. The current smoke test is synthetic.

## Multiline strings: exact line explanations

### `rag_index.py`: module docstring

| Source line | Meaning |
|---:|---|
| 1 | Opens the docstring and states that this entry point builds/inspects a local index using the existing chunker. |
| 2 | Separates the short summary from the scope paragraph. |
| 3 | Begins the statement that this entry point does not download data, call Gemini, or upload artifacts. |
| 4 | Completes that statement: serving is unchanged, inputs are staged separately, and archiving happens after process exit. |
| 5 | Closes the docstring. `argparse` also uses this text as the CLI description. |

### `chunker.py`: permit-ingestion docstring

| Source line | Meaning |
|---:|---|
| 51 | Opens the function's explanatory docstring. |
| 52 | Describes CSV ingestion as batched Chroma upserts. |
| 53 | Separates the summary from the argument descriptions. |
| 54 | Introduces the argument list. |
| 55 | Defines `csv_path` as the source CSV location. |
| 56 | Describes `max_rows` as an optional cap; 20,000 is an example in this original docstring. |
| 57 | Defines `batch_size` as the number of records in one database upsert. |
| 58 | Closes the docstring. The explanatory comment after the quotes is outside the string. |

The direct `run_full_ingestion()` caller keeps its default cap of 20,000 permits.
The new CLI supplies its own cap, defaulting to 50. The sample contains only two
rows, so its recorded permit count is two.

### `config.py`: existing `SYSTEM_INSTRUCTION` prompt

| Source line | Meaning |
|---:|---|
| 30 | Opens the multiline string assigned to `SYSTEM_INSTRUCTION`. |
| 31 | Defines the assistant's LPC-rules and historical-permit subject area. |
| 32 | Restricts answers to supplied text chunks. |
| 33 | Instructs the model to avoid external knowledge and assumptions. |
| 34 | Separates the introduction from the answer instructions. |
| 35 | Introduces the answer procedure. |
| 36 | Asks the model to read the provided rule and permit chunks. |
| 37 | Asks it to identify context relevant to the user's question. |
| 38 | Instructs it to ground the answer in that context. |
| 39 | Supplies the exact insufficient-context response prefix and sentence. |
| 40 | Requests a professional tone. |
| 41 | Requests citations to supplied rule sections and dockets. This is a prompt instruction, not a programmatic citation validator. |
| 42 | Separates the procedure from reminders. |
| 43 | Introduces the reminder paragraph. |
| 44 | Repeats the LPC subject area and limits knowledge to the supplied context. |
| 45 | Prohibits invented docket numbers, rules, and unsupported sources. |
| 46 | Requests concise answers with sufficient explanation. |
| 47 | Closes the unchanged prompt. The explanatory comment after the quotes is not part of the prompt. |

This prompt is used by the existing answer-generation service. The local indexing
and restore-verification commands do not invoke Gemini synthesis.

## Documents and machine-readable files

Markdown documentation uses visible prose, tables, and annotated command examples.
Explanations should be readable in GitHub rather than hidden in HTML comments.
The small JSON evidence files remain exactly as generated; their companion README
explains their fields. Adding `#` or `//` comments would make these files invalid
JSON. Replacing original hashes would also change the historical evidence.

Raw CSV/PDF inputs, Chroma persistence files, and the snapshot archive remain in
the existing data/artifact locations. Their byte identities and roles are
documented in the small evidence files. They are not added by this annotation
patch. The original dependency lock is also unchanged.

## What Liam has demonstrated

The supplied terminal output records the successful push of commit `8f504c4` on
`feature/liam-m3-rag-local-20261031`. It also records a successful Docker synthetic
build/restore test and successful retrieval/validation of the real Stage 1 inputs.
The portable evidence folder keeps those two activities distinct.

The downloaded permits contain 88,428 rows, and the rules PDF has 242 pages.
Their hashes match the selected Stage 1 pointers. The uploaded index still
contains the synthetic one-rule/two-permit fixture; it is not an index of all
downloaded real records.

## How to review this annotation commit

1. Read the command guide to understand the three CLI operations.
2. Follow the inline comments in `rag_index.py` from `main` to the selected command.
3. Read the reused PDF/CSV ingestion logic in `chunker.py`.
4. Use the prompt/docstring tables above for the strings kept unchanged.
5. Read the evidence README beside the original JSON records.
6. Check that the update's validation reports exact Python AST equality.

A new annotation commit preserves the previously published commit and its
evidence. It does not require amending or force-pushing the existing history.
