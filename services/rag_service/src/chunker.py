import csv  # Read CSV records by column name using Python's standard library.
from pathlib import Path  # Represent CSV/PDF and input-directory paths as filesystem objects.
from pypdf import PdfReader  # Extract existing PDF text; this helper does not perform optical character recognition.
from langchain_text_splitters import (
    RecursiveCharacterTextSplitter,
)  # Split extracted text recursively using the separators and character limits configured below.
from src.config import BASE_DIR  # Reuse the service directory when a legacy caller does not supply an input folder.
from src.vector_db import (
    get_chroma_collection,
)  # Reuse the existing Chroma connection and collection helper rather than implement another client.


# Extracts raw text across all pages of a PDF document.
def extract_text_from_pdf(
    pdf_path: Path,
) -> str:  # Define a helper that returns the combined extractable text of one PDF.
    """Extracts raw text across all pages of a PDF document."""  # Document the existing helper; this description is not part of the indexed PDF text.  # noqa: E501
    reader = PdfReader(str(pdf_path))  # Open the PDF from its filesystem path so its pages can be read.
    full_text = []  # Collect each page's extracted text before joining the pages.
    # Process each page from reader.pages.
    for page in reader.pages:  # Visit pages in their original PDF order.
        text = page.extract_text()  # Ask pypdf for text already present on this page.
        # Select this path when text.
        if text:  # Skip a page when extraction returns no text.
            full_text.append(text)  # Keep this page's text without adding a page-number metadata record.
    return "\n".join(
        full_text
    )  # Join page texts with newlines; downstream chunks are not mapped back to individual pages here.


# Splits Title 63 PDF rules using LangChain's RecursiveCharacterTextSplitter and stores them in ChromaDB.
def ingest_title63_rules(pdf_path: Path):  # Define the rules ingestion step using the existing collection helper.
    """Splits Title 63 PDF rules using LangChain's RecursiveCharacterTextSplitter and stores them in ChromaDB."""  # Describe this helper without changing how the PDF is processed.  # noqa: E501
    print(
        f"Ingesting Title 63 PDF from: {pdf_path}"
    )  # Print the selected PDF path so the run log identifies the source being processed.
    raw_text = extract_text_from_pdf(pdf_path)  # Extract the full rules text before splitting it into chunks.

    # Preserve the existing 500-character chunks and 50-character overlap used by this implementation.
    text_splitter = RecursiveCharacterTextSplitter(  # Create the character-based splitter with the existing settings.
        chunk_size=500,  # Target chunks of at most 500 characters with these separators; this is not a token count.
        chunk_overlap=50,  # Allow up to 50 characters of overlap to retain context across adjacent chunks.
        separators=[
            "\n\n",
            "\n",
            ". ",
            " ",
            "",
        ],  # Try paragraph, line, sentence, and space boundaries before falling back to characters.
    )  # Finish constructing the splitter; no database write has happened yet.
    chunks = text_splitter.split_text(
        raw_text
    )  # Turn the extracted rules text into the list of chunks to embed and store.

    collection = (
        get_chroma_collection()
    )  # Open or obtain the collection selected by the existing local/HTTP client configuration.

    documents = []  # Prepare the text list passed to Chroma for embedding and storage.
    metadatas = []  # Prepare metadata aligned by position with each text chunk.
    ids = []  # Prepare record IDs aligned by position with the texts and metadata.

    # Process each (idx, chunk) from enumerate(chunks).
    for idx, chunk in enumerate(chunks):  # Assign each generated chunk its zero-based position.
        documents.append(chunk)  # Add the chunk text to the upcoming Chroma write.
        metadatas.append(
            {"type": "rule", "source": pdf_path.name}
        )  # Tag the record as a rule and record its filename; page/section citations are not added here.
        ids.append(
            f"rule_{idx}"
        )  # Derive an ID from the chunk position; reuse of this ID replaces the corresponding record.

    # Select this path when documents.
    if documents:  # Write only when PDF splitting produced at least one chunk.
        # Upsert replaces matching IDs but does not delete extra old IDs; the new CLI uses a fresh index.
        collection.upsert(
            documents=documents, metadatas=metadatas, ids=ids
        )  # Insert new IDs or update existing IDs; Chroma's configured embedding function processes the texts.
        print(
            f"Successfully ingested {len(chunks)} rule chunks into ChromaDB."
        )  # Report the number of rule chunks submitted by this run.


# Parses LPC permit CSV using batched ChromaDB upserts for high throughput.
def ingest_permit_csv(
    csv_path: Path, max_rows: int = None, batch_size: int = 5000
):  # Define CSV ingestion with an optional row cap and batched database writes.
    # The following notes describe the literal in order and preserve the exact text passed to its reader.
    # Literal line 1. Open the permit-ingestion helper’s parameter documentation.
    # Literal line 2. Describe the use of grouped Chroma writes to keep ingestion efficient.
    # Literal line 4. Introduce the three caller-configurable inputs.
    # Literal line 5. Locate the source CSV containing permit records.
    # Literal line 6. Explain when to cap the number of input rows for smaller evaluations.
    # Literal line 7. Define the size of each group sent to Chroma.
    # Literal line 8. End the parameter descriptions before any file access.
    """
    Parses LPC permit CSV using batched ChromaDB upserts for high throughput.

    Args:
        csv_path: Path to the permit CSV file.
        max_rows: Optional row limit (e.g., 20000) for faster testing/benchmarking.
        batch_size: Number of records to insert per ChromaDB batch payload.
    """
    print(f"Ingesting Permit Cases CSV from: {csv_path}")  # Print the selected CSV path for the run log.
    collection = get_chroma_collection()  # Obtain the same collection used for the rules records.

    documents = []  # Accumulate permit text until the batch is ready to write.
    metadatas = []  # Accumulate the metadata corresponding to those permit texts.
    ids = []  # Accumulate each permit record's ID in the same order.
    total_processed = 0  # Count only records successfully submitted by completed upserts below.

    # Scope resource cleanup to open(csv_path, mode='r', encoding='utf-8-sig', newline='').
    with open(
        csv_path, mode="r", encoding="utf-8-sig", newline=""
    ) as file:  # Read UTF-8 with optional BOM removal and let the csv module handle newline conventions.
        reader = csv.DictReader(file)  # Use the first CSV row as column names for each following record.

        # Process each (idx, row) from enumerate(reader).
        for idx, row in enumerate(
            reader
        ):  # Read one permit at a time and retain its zero-based position for IDs and the row cap.
            # The new CLI permits only positive caps, while this legacy helper also accepts None or zero.
            if (
                max_rows and idx >= max_rows
            ):  # Stop at the supplied positive cap; None or zero remains unlimited for this legacy helper.
                print(  # Begin the progress message explaining why the loop is ending.
                    f"Reached max_rows limit ({max_rows}). "  # Include the configured cap in the message.
                    # Complete the adjacent string literal; Python combines both strings into one message.
                    "Stopping CSV read."
                )  # Emit the completed cap message.
                break  # Exit the CSV loop before indexing a record beyond the requested limit.

            # Only work type, landmark, and borough have the alternate spellings shown below.
            docket = (
                row.get("docket") or "N/A"
            )  # Read the docket identifier, falling back when the value is absent or empty.
            address = row.get("address") or "N/A"  # Read the permit address, using the same missing-value fallback.
            work_types = (  # Resolve the supported spellings of the work-type field in priority order.
                row.get("WorkTypes")  # Prefer the title-case WorkTypes field when it contains a value.
                or row.get("worktypes")  # Otherwise try the lowercase worktypes field used by prepared inputs.
                or "N/A"  # Use N/A when neither supported field has a value.
            )  # Finish selecting the work-type value.
            landmark = (  # Resolve the landmark/district label using the supported field spellings.
                row.get("LMNameType")  # Prefer a populated LMNameType field.
                or row.get("lmnametype")  # Otherwise use a populated lowercase lmnametype field.
                or "N/A"  # Use N/A when no landmark/district label is available.
            )  # Finish selecting the landmark/district value.
            borough = (  # Resolve the borough label without changing its supplied contents.
                row.get("Borough")  # Prefer a populated title-case Borough field.
                or row.get("borough")  # Otherwise try the lowercase borough field.
                or "N/A"  # Use N/A when both borough fields are absent or empty.
            )  # Finish selecting the borough value.
            regulation_type = (
                row.get("regulation_type") or "N/A"
            )  # Read the stored regulation result; this line does not predict a new result.

            # These labels become part of the embedded text; comments outside the literals do not.
            doc_text = (  # Construct one readable text document for this permit before embedding it.
                # Identify the document as a permit precedent and start it on its own line.
                f"LPC PERMIT PRECEDENT RECORD:\n"
                # Include the docket identifier in the text available to retrieval and generation.
                f"Docket Number: {docket}\n"
                f"Address: {address}\n"  # Include the address in the embedded record text.
                f"Work Type: {work_types}\n"  # Include the recorded work type in the embedded text.
                # Include the landmark/district label in the embedded text.
                f"Historic District / Landmark: {landmark}\n"
                f"Borough: {borough}\n"  # Include the borough in the embedded text.
                # Include the recorded regulation result; no new model inference occurs here.
                f"Regulation Result: {regulation_type}\n"
            )  # Finish the text assembled from these adjacent formatted string literals.

            metadata = {  # Create structured fields used to filter or identify this permit after retrieval.
                "type": "permit",  # Distinguish permit records from rule chunks in the shared collection.
                "docket": str(docket),  # Store the docket as a string for consistent metadata representation.
                "address": str(address),  # Store the address separately from the narrative text.
                "district": str(
                    landmark
                ),  # Store the selected landmark label under the existing district metadata key.
                "borough": str(borough),  # Store the borough for filtering or explanation.
                "work_types": str(work_types),  # Store the selected work-type value as metadata.
                "regulation_type": str(regulation_type),  # Store the existing regulation result as metadata.
            }  # Finish this permit's metadata dictionary.

            documents.append(doc_text)  # Append the narrative document to the current batch.
            metadatas.append(metadata)  # Append its matching metadata at the same list position.
            ids.append(
                f"permit_{idx}"
            )  # Assign a positional permit ID; a fresh index prevents stale IDs from earlier inputs remaining.

            # Batch writes limit how many accumulated permit texts are submitted in each upsert.
            if (
                len(documents) >= batch_size
            ):  # Flush the accumulated records once the configured batch size has been reached.
                collection.upsert(  # Begin a Chroma upsert for the complete batch.
                    documents=documents,  # Provide the texts that Chroma will embed and store.
                    metadatas=metadatas,  # Provide each text's corresponding metadata.
                    ids=ids,  # Provide IDs that determine which records are inserted or replaced.
                )  # Complete the batch write before updating the progress counter.

                total_processed += len(
                    documents
                )  # Add the number of records in this completed batch to the running total.
                print(  # Begin a message describing the completed batch.
                    "   ├─ Batch upsert complete. "  # Label this as a full-batch write in the log.
                    # Include the total number of permit records submitted so far.
                    f"Total ingested: {total_processed} rows"
                )  # Print the combined batch-progress message.

                # Reuse memory for the next batch after the completed write.
                documents, metadatas, ids = (
                    [],
                    [],
                    [],
                )  # Release the completed batch lists and start empty lists for the next batch.

        # A final batch can contain fewer records than batch_size.
        if documents:  # Handle records left over when the CSV ends or the row cap is reached.
            collection.upsert(  # Begin the final partial-batch upsert.
                documents=documents,  # Supply the remaining permit texts.
                metadatas=metadatas,  # Supply metadata in the same order as those remaining texts.
                ids=ids,  # Supply the corresponding IDs.
            )  # Finish writing the partial batch.

            total_processed += len(documents)  # Include the final partial batch in the total submitted count.
            print(  # Begin the final-batch progress message.
                "   └─ Final batch upsert complete. "  # Identify the write as the final partial batch.
                f"Total ingested: {total_processed} rows"  # Include the completed total of ingested permit records.
            )  # Print the final-batch message.

    print(  # Begin the overall CSV-ingestion completion message.
        "Successfully finished ingesting "  # Describe the completed ingestion without claiming retrieval quality.
        # Report the total number of permit records submitted to Chroma.
        f"{total_processed} permit records into ChromaDB."
    )  # Print the completed message after all pending batches have been written.


# Master execution function orchestrating full ingestion for both PDF rules and CSV permits.
def run_full_ingestion(  # Define the existing combined PDF-and-CSV ingestion entry point.
    data_dir: Path = None,
    *,
    # Accept an optional input folder and an explicitly named CSV; later arguments are keyword-only.
    csv_name: str = None,
    max_rows: int = 20000,
    batch_size: int = 5000,  # Keep the legacy 20,000-row cap and 5,000-row batches; the new CLI supplies its own cap.
):  # Finish the function signature without changing the existing call interface defaults.
    """Master execution function orchestrating full ingestion for both PDF rules and CSV permits."""  # Document that this helper invokes both ingestion steps.  # noqa: E501
    # Select this path when data_dir is None.
    if data_dir is None:  # Use the legacy bundled input folder only when the caller did not supply one.
        data_dir = BASE_DIR / "input-datasets"  # Resolve that default input folder relative to the service directory.

    pdf_path = (
        data_dir / "Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf"
    )  # Require this established PDF basename when looking inside the selected input directory.

    # An explicit filename removes ambiguity; the fallback remains for older callers.
    csv_files = (
        [data_dir / csv_name] if csv_name else sorted(data_dir.glob("*.csv"))
    )  # Select the named CSV when provided; otherwise retain the alphabetically sorted legacy search.
    # Detect the case reported as “No permit CSV found in”.
    if not csv_files:  # Detect an empty legacy CSV search before trying to choose a file.
        raise FileNotFoundError(  # Raise an explicit error when that search found no candidate CSV.
            f"No permit CSV found in {data_dir}"  # Identify the input directory in the error message.
        )  # Complete the error construction and stop this function.
    csv_path = csv_files[
        -1
    ]  # Choose the explicit CSV or the alphabetically last match; this does not inspect file dates.

    # Select this path when pdf_path.exists().
    if pdf_path.exists():  # Check PDF presence before the legacy helper attempts to read it.
        ingest_title63_rules(pdf_path)  # Create rule chunks and write them to the collection.
    else:  # Retain the legacy missing-PDF branch; the new CLI rejects missing inputs beforehand.
        print(
            f"Warning: PDF file not found at {pdf_path}"
        )  # Log the missing PDF instead of raising in this older entry point.

    # Select this path when csv_path.exists().
    if csv_path.exists():  # Check that the selected CSV exists before trying to read it.
        ingest_permit_csv(
            csv_path, max_rows=max_rows, batch_size=batch_size
        )  # Pass the requested row cap and batch size to the existing permit-ingestion helper.
    else:  # Retain the legacy missing-CSV warning branch for an explicit nonexistent path.
        print(
            f"Warning: CSV file not found at {csv_path}"
        )  # Report the missing CSV path; the new CLI validates it before reaching this helper.


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":  # Run the default ingestion only when this module is executed as a program.
    # This preserves the existing direct-run behavior; the separate CLI validates inputs first.
    run_full_ingestion()  # Invoke the legacy default inputs and limits for direct chunker execution.
