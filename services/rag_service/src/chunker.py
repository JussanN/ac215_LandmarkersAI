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
            # Optional row cap for fast development/benchmarking
            if max_rows and idx >= max_rows:
                print(f"Reached max_rows limit ({max_rows}). Stopping CSV read.")
                break

            # Format record into narrative text block
            doc_text = (
                f"LPC PERMIT PRECEDENT RECORD:\n"
                f"Docket Number: {row.get('DocketNumber', 'N/A')}\n"
                f"Work Type: {row.get('WorkTypes', 'N/A')}\n"
                f"Historic District / Landmark: {row.get('LMNameType', 'N/A')}\n"
                f"Borough: {row.get('Borough', 'N/A')}\n"
                f"Regulation Result: {row.get('regulation_type', 'N/A')}\n"
                f"Description: {row.get('Description', 'N/A')}"
            )

            metadata = {
                "type": "permit",
                "docket": str(row.get("DocketNumber", "")),
                "district": str(row.get("LMNameType", "")),
                "borough": str(row.get("Borough", "")),
                "regulation_type": str(row.get("regulation_type", ""))
            }

            documents.append(doc_text)
            metadatas.append(metadata)
            ids.append(f"permit_{idx}")

            # Batch execution trigger
            if len(documents) >= batch_size:
                collection.upsert(
                    documents=documents,
                    metadatas=metadatas,
                    ids=ids
                )
                total_processed += len(documents)
                print(f"   ├─ Batch upsert complete. Total ingested: {total_processed} rows")
                # Clear batch buffer
                documents, metadatas, ids = [], [], []

        # Upsert remaining buffer elements
        if documents:
            collection.upsert(
                documents=documents,
                metadatas=metadatas,
                ids=ids
            )
            total_processed += len(documents)
            print(f"   └─ Final batch upsert complete. Total ingested: {total_processed} rows")

    print(f"Successfully finished ingesting {total_processed} permit records into ChromaDB.")


def run_full_ingestion(data_dir: Path = None):
    """Master execution function orchestrating full ingestion for both PDF rules and CSV permits."""
    if data_dir is None:
        data_dir = BASE_DIR / "input-datasets"  # Default data folder path: services/rag_service/input-datasets
        
    pdf_path = data_dir / "Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf"  # Path to Title 63 PDF
    csv_path = data_dir / "LPC_Permit_Application_Information_20260924.csv"  # Path to Permit Cases CSV
    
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