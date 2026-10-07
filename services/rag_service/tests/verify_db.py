import chromadb

# 1. Connect to the local ChromaDB database
chroma_client = chromadb.PersistentClient(path="./chroma_db")

# 2. Get the collection
try:
    collection = chroma_client.get_collection(name="nyc_landmarks")
    total_count = collection.count()
    print(f"\n Collection 'nyc_landmarks' loaded successfully!")
    print(f"Total items indexed: {total_count}")

    # 3. Inspect a sample PDF chunk
    pdf_samples = collection.get(where={"type": "rule"}, limit=1)
    if pdf_samples["documents"]:
        print("\n--- SAMPLE PDF CHUNK ---")
        print(f"ID: {pdf_samples['ids'][0]}")
        print(f"Metadata: {pdf_samples['metadatas'][0]}")
        print(f"Content:\n{pdf_samples['documents'][0][:250]}...")

    # 4. Inspect a sample CSV permit row
    csv_samples = collection.get(where={"type": "permit"}, limit=1)
    if csv_samples["documents"]:
        print("\n--- SAMPLE CSV PERMIT ITEM ---")
        print(f"ID: {csv_samples['ids'][0]}")
        print(f"Metadata: {csv_samples['metadatas'][0]}")
        print(f"Content:\n{csv_samples['documents'][0]}")

    # 5. Perform a quick vector search test
    print("\n Running a test similarity search for 'skylight'...")
    search_results = collection.query(
        query_texts=["skylight installation"],
        n_results=2
    )
    print("Found top matching document:")
    print(f"• {search_results['documents'][0][0][:200]}...")

except Exception as e:
    print(f" Error loading collection: {e}")