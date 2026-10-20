import csv  # Standard library module to parse CSV files
from pathlib import Path  # Object-oriented filesystem path manipulation
from pypdf import PdfReader  # PyPDF library to extract raw text from PDF files
from langchain_text_splitters import RecursiveCharacterTextSplitter  # LangChain recursive splitter matching course standards
from src.config import BASE_DIR  # Import base service directory from config.py
from src.vector_db import get_chroma_collection  # Function to access active ChromaDB collection


def extract_text_from_pdf(pdf_path: Path) -> str:
    """Extracts raw text across all pages of a PDF document."""
    reader = PdfReader(str(pdf_path))  # Open PDF file using PyPDF reader
    full_text = []  # Temporary list to store text extracted from each page
    for page in reader.pages:  # Iterate through every page in the PDF document
        text = page.extract_text()  # Extract raw text from the current page
        if text:  # If page contains non-empty text
            full_text.append(text)  # Append page text to list
    return "\n".join(full_text)  # Combine all page texts with line breaks


def ingest_title63_rules(pdf_path: Path):
    """Splits Title 63 PDF rules using LangChain's RecursiveCharacterTextSplitter and stores them in ChromaDB."""
    print(f"Ingesting Title 63 PDF from: {pdf_path}")
    raw_text = extract_text_from_pdf(pdf_path)  # Extract raw string from PDF file
    
    # Recursive splitter configuration matching the tutorial notebooks
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,  # Maximum character size per chunk
        chunk_overlap=50,  # Character overlap between chunks to preserve context at boundaries
        separators=["\n\n", "\n", ". ", " ", ""]  # Hierarchy of text separators
    )
    chunks = text_splitter.split_text(raw_text)  # Generate list of text chunks
    
    collection = get_chroma_collection()  # Retrieve active ChromaDB collection instance
    
    documents = []  # List for chunk text payloads
    metadatas = []  # List for metadata dictionaries
    ids = []  # List for unique document IDs
    
    for idx, chunk in enumerate(chunks):  # Iterate over generated chunks with index
        documents.append(chunk)  # Chunk text content
        metadatas.append({"type": "rule", "source": pdf_path.name})  # Explicit metadata tag as 'rule'
        ids.append(f"rule_{idx}")  # Create unique ID (e.g., rule_0, rule_1)
        
    if documents:
        # Upsert records into ChromaDB to prevent duplicate entries on re-execution
        collection.upsert(documents=documents, metadatas=metadatas, ids=ids)
        print(f"Successfully ingested {len(chunks)} rule chunks into ChromaDB.")


def ingest_permit_csv(csv_path: Path, max_rows: int = None, batch_size: int = 5000):
    """
    Parses LPC permit CSV using batched ChromaDB upserts for high throughput.

    Args:
        csv_path: Path to the permit CSV file.
        max_rows: Optional row limit (e.g., 20000) for faster testing/benchmarking.
        batch_size: Number of records to insert per ChromaDB batch payload.
    """
    print(f"Ingesting Permit Cases CSV from: {csv_path}")
    collection = get_chroma_collection()

    documents = []
    metadatas = []
    ids = []
    total_processed = 0

    with open(csv_path, mode="r", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        for idx, row in enumerate(reader):
            # Optional row cap for fast development/benchmarking.
            if max_rows and idx >= max_rows:
                print(
                    f"Reached max_rows limit ({max_rows}). "
                    "Stopping CSV read."
                )
                break

            # Support both uppercase and lowercase CSV column names.
            docket = row.get("docket") or "N/A"
            address = row.get("address") or "N/A"
            work_types = (
                row.get("WorkTypes")
                or row.get("worktypes")
                or "N/A"
            )
            landmark = (
                row.get("LMNameType")
                or row.get("lmnametype")
                or "N/A"
            )
            borough = (
                row.get("Borough")
                or row.get("borough")
                or "N/A"
            )
            regulation_type = row.get("regulation_type") or "N/A"

            # Format the record into a narrative text block.
            doc_text = (
                f"LPC PERMIT PRECEDENT RECORD:\n"
                f"Docket Number: {docket}\n"
                f"Address: {address}\n"
                f"Work Type: {work_types}\n"
                f"Historic District / Landmark: {landmark}\n"
                f"Borough: {borough}\n"
                f"Regulation Result: {regulation_type}\n"
            )

            metadata = {
                "type": "permit",
                "docket": str(docket),
                "address": str(address),
                "district": str(landmark),
                "borough": str(borough),
                "work_types": str(work_types),
                "regulation_type": str(regulation_type),
            }

            documents.append(doc_text)
            metadatas.append(metadata)
            ids.append(f"permit_{idx}")

            # Batch execution trigger.
            if len(documents) >= batch_size:
                collection.upsert(
                    documents=documents,
                    metadatas=metadatas,
                    ids=ids,
                )

                total_processed += len(documents)
                print(
                    "   ├─ Batch upsert complete. "
                    f"Total ingested: {total_processed} rows"
                )

                # Clear batch buffers.
                documents, metadatas, ids = [], [], []

        # Upsert remaining records.
        if documents:
            collection.upsert(
                documents=documents,
                metadatas=metadatas,
                ids=ids,
            )

            total_processed += len(documents)
            print(
                "   └─ Final batch upsert complete. "
                f"Total ingested: {total_processed} rows"
            )

    print(
        "Successfully finished ingesting "
        f"{total_processed} permit records into ChromaDB."
    )


def run_full_ingestion(data_dir: Path = None):
    """Master execution function orchestrating full ingestion for both PDF rules and CSV permits."""
    if data_dir is None:
        data_dir = BASE_DIR / "input-datasets"  # Default data folder path: services/rag_service/input-datasets
        
    pdf_path = data_dir / "Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf"  # Path to Title 63 PDF

    # Get the latest csv file in the folder. This solves for permits csv file downloaded in different days.
    csv_files = sorted(
    data_dir.glob("*.csv")
    )
    if not csv_files:
        raise FileNotFoundError(
            f"No permit CSV found in {data_dir}"
        )
    csv_path = csv_files[-1]  # Uses the latest date alphabetically
    
    if pdf_path.exists():  # Check if PDF exists on disk
        ingest_title63_rules(pdf_path)
    else:
        print(f"Warning: PDF file not found at {pdf_path}")
        
    if csv_path.exists():  # Check if CSV exists on disk
        ingest_permit_csv(csv_path, max_rows=20000, batch_size=5000)
    else:
        print(f"Warning: CSV file not found at {csv_path}")


if __name__ == "__main__":
    # Allows running chunker.py directly from CLI: python src/chunker.py
    run_full_ingestion()