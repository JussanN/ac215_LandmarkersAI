"""Build/verify local indexes; run retrieves a DVC release and optionally publishes it.

The run and publish commands delegate cloud orchestration to rag_cloud.py.
The existing local subcommands remain available for focused checks.
"""

import argparse  # Parse the validate-inputs, build, and verify command-line arguments.
import csv  # Read permit records by column name without loading the whole CSV into memory.
import hashlib  # Calculate content hashes for source matching and reproducibility records.
import json  # Read and write the manifests and machine-readable command results.
import os  # Read the Chroma host setting and select the local persistence path.
from pathlib import Path  # Construct and resolve filesystem paths consistently across local and container runs.
import re  # Check the required hexadecimal shapes of supplied hashes and Git revision labels.
import sys  # Send failures to stderr so success JSON can remain on stdout.
from datetime import datetime, timezone  # Record the build time explicitly in UTC rather than the laptop's local timezone.

CSV_NAME = "lpc_permits.csv"  # Require one known permit filename instead of choosing an arbitrary CSV.
PDF_NAME = "Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf"  # Keep the PDF basename expected by the existing chunker.
MANIFEST_NAME = "manifest.json"  # Store the build description beside the Chroma persistence directory.


def file_hashes(path):  # Return both hashes from a single pass over a file's bytes.
    digests = {name: hashlib.new(name) for name in ("md5", "sha256")}  # MD5 matches existing DVC pointers; SHA-256 provides an additional content identifier.
    with path.open("rb") as stream:  # Hash binary bytes so newline or text-decoding changes cannot alter what is checked.
        for block in iter(lambda: stream.read(1024 * 1024), b""):  # Read one MiB at a time, stopping at EOF, to keep memory use bounded.
            for digest in digests.values():  # Feed the same block to both digest algorithms.
                digest.update(block)  # Accumulate this block's bytes into the selected digest.
    return {name: digest.hexdigest() for name, digest in digests.items()}  # Return printable hexadecimal values for comparison and JSON recording.


def validate_inputs(input_dir, expected_permits_md5=None, expected_rules_md5=None):  # Validate the two staged sources and return their observed metadata.
    """Check staged inputs without importing Chroma or downloading an embedding model."""  # Document that this validation stage does not need the embedding runtime.
    from pypdf import PdfReader  # Import only the PDF reader here; source validation does not require Chroma.

    paths = {"permits": input_dir / CSV_NAME, "rules": input_dir / PDF_NAME}  # Resolve each required basename within the caller's staging directory.
    sources = {}  # Collect observed file facts for the later index manifest.
    for kind, expected in (("permits", expected_permits_md5), ("rules", expected_rules_md5)):  # Apply the same existence and optional hash checks to both source types.
        path = paths[kind]  # Select the path for the source currently being checked.
        if not path.is_file() or path.stat().st_size == 0:  # Reject absent paths, directories, and zero-byte files before indexing begins.
            raise ValueError(f"Required nonempty input is missing: {path}")  # Include the failing path so the caller can fix the staged input.
        record = {"file": path.name, "bytes": path.stat().st_size, **file_hashes(path)}  # Record the basename, actual byte size, and both content hashes.
        if expected is not None:  # Compare against a release pointer only when the caller supplied an expected hash.
            if not re.fullmatch(r"[0-9a-fA-F]{32}", expected):  # Require the complete 32-character MD5 representation; accept either letter case.
                raise ValueError(f"Expected {kind} MD5 must contain 32 hexadecimal characters")  # Reject a malformed expected hash before treating it as a source identity.
            if record["md5"] != expected.lower():  # Compare the downloaded bytes' MD5 with the caller's normalized expected value.
                raise ValueError(f"{kind} MD5 does not match the selected source pointer")  # Stop on a content mismatch instead of indexing a mislabeled source release.
        sources[kind] = record  # Keep the checked metadata under permits or rules for the manifest.

    # Match exactly the header spellings understood by the existing chunker.
    required = [("docket",), ("address",), ("WorkTypes", "worktypes"),  # List the docket, address, and work-type header spellings the chunker consumes.
                ("LMNameType", "lmnametype"), ("Borough", "borough"), ("regulation_type",)]  # Also require landmark, borough, and regulation-result headers with supported aliases.
    with paths["permits"].open(encoding="utf-8-sig", newline="") as stream:  # Accept a UTF-8 BOM and let the CSV parser handle line endings consistently.
        reader = csv.DictReader(stream)  # Associate each row's values with the column names from the header.
        fields = reader.fieldnames or []  # Treat a missing header as an empty list so required-column checks can explain it.
        missing = ["/".join(names) for names in required if not set(names).intersection(fields)]  # Report each required field group for which no supported spelling is present.
        if missing or len(fields) != len(set(fields)):  # Reject missing required columns and ambiguous duplicate column names.
            raise ValueError(f"Invalid CSV headers; required fields missing: {missing}; duplicates are not allowed")  # Explain the header contract rather than allowing silent N/A substitutions.
        row_count = 0  # Initialize the count so a header-only file is recognized as empty.
        for row_count, row in enumerate(reader, 1):  # Read every record to validate structure and obtain the actual source row count.
            if None in row or any(value is None for value in row.values()):  # DictReader uses None for extra columns or missing values caused by short rows.
                raise ValueError(f"CSV row {row_count + 1} has the wrong number of fields")  # Report the offending CSV record number with the header included in the count.
        if row_count == 0:  # Require at least one permit record, not merely a valid header.
            raise ValueError("The permits CSV has headers but no records")  # Stop before an empty permits source can produce an incomplete index.
        sources["permits"]["rows"] = row_count  # Record all source rows; the build's separate cap determines how many are indexed.

    with paths["rules"].open("rb") as stream:  # Open the PDF as bytes to inspect its signature before parsing it.
        if stream.read(5) != b"%PDF-":  # Require the standard PDF signature at the beginning of this expected source file.
            raise ValueError("The rules input does not have a PDF header")  # Reject a mislabeled file, such as an HTML download saved with a .pdf extension.
    reader = PdfReader(str(paths["rules"]))  # Parse the PDF so its pages and text can be checked.
    text_characters = sum(len((page.extract_text() or "").strip()) for page in reader.pages)  # Count extracted, trimmed text across pages; scanned-only pages may yield no text.
    if not text_characters:  # Reject a document that would provide no textual rule chunks.
        raise ValueError("The rules PDF contains no extractable text")  # Explain that this pipeline requires text extraction; it does not perform OCR.
    sources["rules"].update(pages=len(reader.pages), text_characters=text_characters)  # Record page count and observed extractable-text length as source diagnostics.
    return sources  # Return only after both input files pass the structural and optional hash checks.


def require_local_mode():  # Guard the local-only scope of this indexing and verification increment.
    if os.environ.get("CHROMA_SERVER_HOST"):  # Treat a nonempty remote host setting as an incompatible mode for this command.
        raise ValueError("Unset CHROMA_SERVER_HOST: this command only operates on an isolated local index")  # Fail before a build could accidentally target a shared Chroma server.


def collection_counts(collection):  # Check that a collection contains the two expected record types.
    counts = {kind: len(collection.get(where={"type": kind}, include=[])["ids"])  # Count IDs for each type without also fetching the stored document payloads.
              for kind in ("rule", "permit")}  # Check rule chunks and permit records separately so one source cannot hide the other's absence.
    counts["total"] = collection.count()  # Obtain the complete collection count for a cross-check against the two type counts.
    if not counts["rule"] or not counts["permit"]:  # Require at least one indexed entry from each source type.
        raise ValueError("Index must contain both rule chunks and permit records")  # Reject an index that silently omitted either the PDF or permits.
    if counts["total"] != counts["rule"] + counts["permit"]:  # Detect records whose metadata has an unexpected or missing type.
        raise ValueError("Index contains unexpected record types")  # Keep the manifest counts consistent with the collection's intended contents.
    return counts  # Return the observed counts to the builder or restoration checker.


def build(args):  # Build one fresh local index from explicitly selected input files.
    require_local_mode()  # Reject remote-server configuration before any source or index work.
    if args.max_permits <= 0:  # Require a positive row cap; zero must not accidentally mean an unlimited build.
        raise ValueError("--max-permits must be positive; use an explicit limit for this increment")  # Ask the caller to choose a deliberate corpus size for this increment.
    if not args.data_version.strip():  # Reject an empty or whitespace-only data-version label.
        raise ValueError("--data-version cannot be blank")  # A manifest must carry a usable label even for a synthetic local run.
    if args.source_kind == "dvc":  # Require additional caller-provided lineage fields when the source is labeled DVC.
        if not re.fullmatch(r"[0-9a-fA-F]{40}", args.source_revision or ""):  # Validate the revision's shape only; this command does not resolve it in Git.
            raise ValueError("DVC provenance requires a 40-character source Git revision")  # Require a full revision label rather than an ambiguous short SHA or moving branch name.
        if not args.expected_permits_md5 or not args.expected_rules_md5:  # Require a pointer hash for each input before accepting the DVC source label.
            raise ValueError("DVC provenance requires both expected source MD5 values")  # Do not let a DVC label bypass the actual byte checks performed below.
    input_dir, output_dir = args.input_dir.resolve(), args.output_dir.resolve()  # Normalize both paths before comparing them or opening the inputs.
    if input_dir == output_dir or input_dir in output_dir.parents:  # Keep generated index files outside the staged source directory.
        raise ValueError("Choose an output directory outside the input directory")  # Prevent input and output data from being mixed in one source tree.
    if output_dir.exists():  # Require a new destination so previous records cannot remain in a reused index.
        raise ValueError(f"Output already exists; choose a fresh directory: {output_dir}")  # Preserve existing output; the caller should select another directory for a new build.
    sources = validate_inputs(input_dir, args.expected_permits_md5, args.expected_rules_md5)  # Check both sources and supplied hashes before creating any output directory.

    # src/__init__.py imports config before this CLI starts, so update it explicitly.
    os.environ["CHROMA_PERSIST_DIR"] = str(output_dir / "chroma")  # Set the requested location for any later code that reads this environment setting.
    import chromadb  # Load the local vector-database implementation only for the build stage.
    from src import config  # Access the already-imported config module rather than assuming the environment reloads it.

    config.CHROMA_DB_DIR = output_dir / "chroma"  # Update the cached setting because src/__init__.py imported config before this CLI ran.
    from src.chunker import run_full_ingestion  # Import the existing chunker after selecting its persistence directory.
    from src import vector_db  # Inspect the vector module that the chunker uses to connect to Chroma.

    if vector_db.CHROMA_DB_DIR.resolve() != config.CHROMA_DB_DIR:  # Check that import ordering did not leave the vector module bound to another database.
        raise ValueError("Chroma was imported with another path; run this CLI in a fresh process")  # Stop before ingestion if a cached import would send writes to the wrong directory.

    output_dir.mkdir(parents=True, exist_ok=False)  # Create the destination exclusively; a concurrent or prior build must not be overwritten.
    run_full_ingestion(data_dir=input_dir, csv_name=CSV_NAME, max_rows=args.max_permits)  # Reuse the existing ingestion code with the exact CSV name and explicit permit cap.
    collection = chromadb.PersistentClient(path=str(output_dir / "chroma")).get_collection(config.COLLECTION_NAME)  # Open the collection that ingestion created in the chosen local persistence directory.
    counts = collection_counts(collection)  # Require both source types and obtain their actual indexed counts.
    if counts["permit"] != min(sources["permits"]["rows"], args.max_permits):  # Ensure the permit count equals the available rows limited by the requested cap.
        raise ValueError("Indexed permit count differs from the selected row limit")  # Do not mark a build complete if permit ingestion silently stopped early.
    example = collection.get(limit=1, include=["embeddings"])["embeddings"]  # Read one stored embedding so the manifest records the actual vector dimension.
    implementation = {name: file_hashes(Path(__file__).with_name(name))["sha256"]  # Hash the exact implementation bytes; even comment changes produce new source hashes.
                      for name in ("rag_index.py", "chunker.py", "config.py")}  # Record the builder, reused chunker, and persistence configuration that produced this build.
    manifest = {  # Assemble the reproducibility record only after ingestion and count checks succeed.
        "format_version": 1, "status": "complete",  # Identify the manifest schema and mark this successfully checked build complete.
        "created_utc": datetime.now(timezone.utc).isoformat(),  # Record a timezone-aware ISO timestamp for this particular build.
        "data_version": args.data_version,  # Keep the caller's explicit data label, without treating the label as team approval.
        "source": {"kind": args.source_kind, "revision": args.source_revision,  # Record the caller's source classification and optional selected revision label.
                   "release_approval": "not_asserted", "inputs": sources},  # State that approval is not asserted, and attach the observed input metadata.
        "implementation_sha256": implementation,  # Connect the artifact to the exact source-file bytes used by this run.
        "chroma_version": chromadb.__version__, "collection": config.COLLECTION_NAME,  # Record the database version and collection name needed by the restore checker.
        "embedding": {"function": "Chroma default", "model": "all-MiniLM-L6-v2",  # Describe the existing locked Chroma default embedding function and model.
                      "dimension": len(example[0])},  # Use the stored vector's measured length instead of assuming its dimension.
        "indexing": {"chunk_size": 500, "chunk_overlap": 50, "max_permits": args.max_permits},  # Record the current chunker's character settings and this run's permit-row cap.
        "counts": counts,  # Include measured rule, permit, and total counts for later restoration checks.
    }  # Finish the complete manifest object; no GCS upload is performed here.
    (output_dir / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")  # Write readable UTF-8 JSON beside chroma/ only after the build passed validation.
    print(json.dumps({"status": "built", "index_dir": str(output_dir), "manifest": manifest}, indent=2))  # Print the artifact location and manifest for terminal logs; archive after this process exits.


def verify(args):  # Inspect an existing local index or a freshly restored snapshot.
    require_local_mode()  # Keep verification on the local database rather than a configured shared server.
    index_dir = args.index_dir.resolve()  # Resolve the directory containing the manifest and chroma/ subdirectory.
    manifest = json.loads((index_dir / MANIFEST_NAME).read_text(encoding="utf-8"))  # Read the saved manifest; a missing or malformed manifest fails this command.
    if manifest.get("format_version") != 1 or manifest.get("status") != "complete":  # Accept only the completed manifest format this verifier understands.
        raise ValueError("Expected a completed format-version-1 index manifest")  # Reject unfinished builds or another schema rather than guessing their interpretation.
    if not (index_dir / "chroma" / "chroma.sqlite3").is_file():  # Check for the existing persistence database before constructing a client.
        raise ValueError("The existing Chroma database is missing")  # Avoid treating a newly created empty directory as a valid restored artifact.
    import chromadb  # Load Chroma only after the basic saved-artifact checks pass.

    if manifest["chroma_version"] != chromadb.__version__:  # Require the same Chroma version as the producer for this small restore contract.
        raise ValueError("Use the same Chroma version that built this snapshot")  # Ask for the matching environment instead of silently attempting a version migration.
    collection = chromadb.PersistentClient(path=str(index_dir / "chroma")).get_collection(manifest["collection"])  # Load the named existing collection; get_collection does not create a missing one.
    counts = collection_counts(collection)  # Recompute counts from the restored database rather than trusting the manifest alone.
    if counts != manifest["counts"]:  # Compare all expected source counts with the producer's saved observations.
        raise ValueError(f"Collection counts do not match the manifest: {counts}")  # Report inconsistent counts as a verification failure.
    result = {"status": "verified", "data_version": manifest["data_version"], "counts": counts}  # Prepare a small machine-readable summary for logs and before/after comparisons.
    if args.query:  # Run retrieval only when a query was requested on the command line.
        # Check both source types; this is a restore smoke test, not a quality score.
        result["query"] = args.query  # Preserve the query text so the evidence shows what was actually asked.
        result["retrieved_ids"] = {}  # Store returned IDs separately for rules and permits.
        for kind in ("rule", "permit"):  # Exercise retrieval for each source type, rather than only the most common type.
            answer = collection.query(query_texts=[args.query], where={"type": kind},  # Embed the query and search within the selected source-type metadata filter.
                                      n_results=1, include=["documents"])  # Request one document for this persistence smoke test, not a relevance benchmark.
            if not answer["ids"][0] or not answer["documents"][0][0].strip():  # Require a returned ID and nonblank document text for the selected source type.
                raise ValueError(f"Query returned no nonempty {kind} result")  # Reject an empty retrieval result instead of reporting successful restoration.
            result["retrieved_ids"][kind] = answer["ids"][0]  # Record the returned IDs so original and restored results can be compared externally.
    print(json.dumps(result, indent=2))  # Print the verification JSON; the calling script compares results across snapshots.


def main():  # Define the CLI interface and dispatch one requested operation.
    parser = argparse.ArgumentParser(description=__doc__)  # Use the module docstring as the command's help description.
    commands = parser.add_subparsers(dest="command", required=True)  # Require an explicit local or cloud operation; Compose supplies run for normal indexing.
    check = commands.add_parser("validate-inputs", help="Validate inputs without loading an embedding model")  # Expose structural/hash validation as a separate lightweight command.
    create = commands.add_parser("build", help="Build a fresh local Chroma index")  # Expose fresh index construction as an explicit operation.
    for command in (check, create):  # Give validation and build the same input-path and optional expected-hash arguments.
        command.add_argument("--input-dir", type=Path, required=True)  # Convert the required staging-directory argument into a Path object.
        command.add_argument("--expected-permits-md5")  # Accept the expected permits MD5 from the selected release's pointer.
        command.add_argument("--expected-rules-md5")  # Accept the expected PDF MD5 from the selected release's pointer.
    create.add_argument("--output-dir", type=Path, required=True)  # Require the caller to choose a fresh destination for the build.
    create.add_argument("--data-version", required=True, help="An explicit local label; not an approval claim")  # Require a data label while explicitly distinguishing that label from approval.
    create.add_argument("--source-kind", choices=("fixture", "local", "dvc"), default="local")  # Distinguish synthetic fixtures, local inputs, and caller-identified DVC sources.
    create.add_argument("--source-revision", help="Git revision containing the selected input pointers")  # Accept the source-pointer revision as metadata; this CLI does not fetch that revision.
    create.add_argument("--max-permits", type=int, default=50)  # Default to a small 50-permit build unless the caller deliberately changes the cap.
    inspect = commands.add_parser("verify", help="Check an existing or restored index")  # Expose verification for both original and restored local artifacts.
    inspect.add_argument("--index-dir", type=Path, required=True)  # Require the directory containing the saved manifest and database.
    inspect.add_argument("--query", help="Also run one retrieval for each source type")  # Allow a retrieval smoke query in addition to database/count verification.
    commands.add_parser("run", help="Retrieve selected DVC inputs, build, verify, and optionally upload")  # Preserve one normal Compose command for the complete RAG workflow.
    publish = commands.add_parser("publish", help="Upload a completed run without rebuilding its embeddings")  # Allow a permissions fix or laptop restart to resume publication cheaply.
    publish.add_argument("--run-id", help="An earlier local run; defaults to the currently selected successful run")  # Keep retries tied to a concrete completed artifact.
    remote = commands.add_parser("verify-upload", help="Download and restore a published snapshot once for handoff evidence")  # Verify the actual shared artifact after the first successful upload.
    remote.add_argument("--run-id", help="An earlier local run; defaults to the currently selected successful run")  # Select the same completed run whose upload receipt should be checked.
    args = parser.parse_args()  # Parse and validate CLI syntax before dispatching the selected operation.
    try:  # Convert operational failures into a clear message and nonzero exit status.
        if args.command == "validate-inputs":  # Choose the input-only validation branch without building an index.
            inputs = validate_inputs(args.input_dir.resolve(), args.expected_permits_md5, args.expected_rules_md5)  # Validate the resolved staging path and any supplied expected source hashes.
            print(json.dumps({"status": "valid", "inputs": inputs}, indent=2))  # Print observed source facts so a caller can retain them as validation evidence.
        elif args.command == "build":  # Choose index construction only for the explicit build subcommand.
            build(args)  # Run the fresh-index workflow with the parsed arguments.
        elif args.command == "verify":  # Preserve the existing local verification operation.
            verify(args)  # Check the existing or restored artifact using the requested options.
        elif args.command == "run":  # Select the normal workflow invoked by the rag-index Compose service.
            require_local_mode()  # Keep this snapshot workflow on embedded Chroma rather than a shared database server.
            from src.rag_cloud import run_workflow  # Load DVC/GCS orchestration only when this workflow is selected.
            run_workflow()  # Download, build, snapshot, restore-check, and optionally publish using Compose settings.
        elif args.command == "publish":  # Select upload-only recovery after a completed local build.
            from src.rag_cloud import publish, selected_run  # Reuse a completed artifact without re-running ingestion or embeddings.
            publish(selected_run(Path(os.environ.get("RAG_WORK_DIR", "/work")), args.run_id))  # Upload the selected retained run with create-only GCS writes.
        else:  # The remaining argparse-supported command is verify-upload.
            from src.rag_cloud import selected_run, verify_publication  # Load the shared-artifact verification path only when explicitly requested.
            verify_publication(selected_run(Path(os.environ.get("RAG_WORK_DIR", "/work")), args.run_id))  # Download and verify the exact snapshot recorded by the selected run.
    except Exception as exc:  # Handle file, parsing, validation, and database failures through one CLI error path.
        print(f"ERROR: {exc}", file=sys.stderr)  # Write the failure to stderr so stdout success JSON is not mistaken for a pass.
        raise SystemExit(1) from exc  # Return exit code 1 while preserving the original exception as the cause.


if __name__ == "__main__":  # Run the CLI when executed as a module or script, not when imported as a library.
    main()  # Parse arguments and execute the selected command.
