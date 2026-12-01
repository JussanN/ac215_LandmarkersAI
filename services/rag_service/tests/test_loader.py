from pathlib import Path
import pandas as pd
from pypdf import PdfReader

data_folder_name = "input-datasets"
data_folder = Path(data_folder_name)

for file_path in data_folder.iterdir():
    print(f"\n--- Processing: {file_path.name} ---")

    # 1. Process PDF directly with pypdf
    if file_path.suffix.lower() == ".pdf":
        reader = PdfReader(file_path)
        print(f"Loaded {len(reader.pages)} page(s) from PDF.")
        if reader.pages:
            first_page_text = reader.pages[0].extract_text()
            print(f"Sample text from Page 1:\n{first_page_text[:200]}...")

    # 2. Process CSV with pandas
    elif file_path.suffix.lower() == ".csv":
        df = pd.read_csv(file_path)
        print(f"Loaded CSV with {len(df)} row(s) and columns: {list(df.columns)}")
        if not df.empty:
            first_row_text = ", ".join([f"{col}: {val}" for col, val in df.iloc[0].items()])
            print(f"Sample text from Row 1:\n{first_row_text}")
