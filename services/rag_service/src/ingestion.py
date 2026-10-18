import pandas as pd
from pathlib import Path
from pypdf import PdfReader
from langchain_text_splitters import RecursiveCharacterTextSplitter
import chromadb


def run_ingestion():
    # 1. Initialize Chromadb (creates a local folder called chroma_db)
    chroma_client = chromadb.PersistentClient(path="./chroma_db")
    collection = chroma_client.get_or_create_collection(name="nyc_landmarks")

    documents = []
    metadatas = []
    ids = []

    data_folder_name = "input-datasets"
    data_folder = Path(data_folder_name)

    # 2. Process PDF (Rules)
    pdf_path = Path("../data/datasets/raw/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf")
    if pdf_path.exists():
        print("Extracting text from PDF...")
        reader = PdfReader(pdf_path)
        full_pdf_text = ""
        for idx, page in enumerate(reader.pages):
            text = page.extract_text()
            if text:
                full_pdf_text += f"\n--- Page {idx + 1} ---\n" + text

        # Chunk the PDF text
        splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
        pdf_chunks = splitter.split_text(full_pdf_text)

        for i, chunk in enumerate(pdf_chunks):
            documents.append(chunk)
            metadatas.append({"source": "NYC_Landmarks_Rules.pdf", "type": "rule"})
            ids.append(f"pdf_chunk_{i}")

        print(f"Created {len(pdf_chunks)} chunks from PDF.")

    # --- B. Process CSV (Permit Applications) ---
    csv_path = data_folder / "LPC_Permit_Application_Information_20260924.csv"
    if csv_path.exists():
        print("Processing CSV permits...")
        df = pd.read_csv(csv_path, low_memory=False)

        # For testing, index the first 1,000 rows
        sample_df = df.head(1000)

        for idx, row in sample_df.iterrows():
            row_text = (
                f"Permit Docket {row.get('docket')}: Work type '{row.get('WorkTypes')}' "
                f"at address '{row.get('address')}', {row.get('Borough')}. "
                f"Landmark: {row.get('LMNameType')}. Regulation type: {row.get('regulation_type')}."
            )
            documents.append(row_text)
            metadatas.append({
                "source": "LPC_Permit_CSV",
                "type": "permit",
                "docket": str(row.get('docket')),
                "borough": str(row.get('Borough'))
            })
            ids.append(f"csv_row_{idx}")

        print(f"Indexed {len(sample_df)} sample rows from CSV.")

    # --- C. Batch Insert into ChromaDB ---
    if documents:
        print("Inserting documents into ChromaDB...")
        batch_size = 500
        for i in range(0, len(documents), batch_size):
            collection.add(
                documents=documents[i:i+batch_size],
                metadatas=metadatas[i:i+batch_size],
                ids=ids[i:i+batch_size]
            )
        print(f"Done! Total items in vector store: {collection.count()}")
    else:
        print("⚠️ No documents found to ingest.")


if __name__ == "__main__":
    run_ingestion()
