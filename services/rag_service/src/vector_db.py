import os  # Standard library module for checking server host environment variables
from src.config import CHROMA_DB_DIR, COLLECTION_NAME, DEFAULT_TOP_K  # Import settings from config

def get_chroma_collection(require_existing=None):  # Use strict existing-index loading for serving and retain explicit builder creation behavior.
    """Connects to ChromaDB (HTTP container mode or local persistent file mode) and returns the collection."""
    import chromadb  # Load the database client only when opening a collection.
    required = os.environ.get("RAG_REQUIRE_INDEX") == "1" if require_existing is None else require_existing  # Let the HTTP application require an existing collection explicitly.
    # Check if a standalone ChromaDB container hostname is set in environment variables
    chroma_host = os.getenv("CHROMA_SERVER_HOST", None)  # Set if running option B (containerized ChromaDB)
    
    if chroma_host:  # If running against a separate ChromaDB Docker service
        # Connect via HTTP Client to the specified container host and port
        client = chromadb.HttpClient(  # Initialize HTTP Chroma client
            host=chroma_host,  # Hostname (e.g., 'chromadb')
            port=int(os.getenv("CHROMA_SERVER_PORT", 8000))  # Service port (default 8000)
        )
    else:  # Fallback to local embedded database on disk
        if required and not (CHROMA_DB_DIR / "chroma.sqlite3").is_file():  # Reject a missing local database before Chroma can create an empty directory.
            raise RuntimeError("Restore or select a completed RAG index before starting rag_service")  # Explain the serving prerequisite without triggering another build.
        # Initialize persistent client reading from local directory
        client = chromadb.PersistentClient(path=str(CHROMA_DB_DIR))  # Embedded mode reading CHROMA_DB_DIR
        
    if required:  # Serving must not create a missing collection inside an existing database.
        collection = client.get_collection(name=COLLECTION_NAME)  # Propagate a missing-collection error rather than silently creating one.
        if collection.count() <= 0:  # Require actual indexed records for serving.
            raise RuntimeError("The selected RAG collection is empty")  # Stop before the caller treats an empty database as ready.
        return collection  # Return only the existing, populated collection.
    return client.get_or_create_collection(name=COLLECTION_NAME)  # Preserve collection creation for the explicit indexing workflow.

# NOT USED YET
def retrieve_context(query: str, top_k: int = DEFAULT_TOP_K):  # Performs similarity search for a query
    """Queries ChromaDB for relevant LPC rules and permit precedents based on semantic similarity."""
    collection = get_chroma_collection()  # Get active vector store collection
    
    # Execute vector query against ChromaDB
    results = collection.query(  # Perform similarity search
        query_texts=[query],  # Input user prompt string
        n_results=top_k  # Return top_k most similar document chunks
    )
    
    # Safely extract documents list from results dict, defaulting to empty list if key missing
    documents = results.get("documents", [[]])[0]  # Unpacks outer list for single query
    
    # Safely extract metadatas list from results dict
    metadatas = results.get("metadatas", [[]])[0]  # Unpacks outer metadata list
    
    rules = []  # List to store retrieved rule text chunks
    permits = []  # List to store retrieved permit text chunks
    
    # Iterate through matched documents and their corresponding metadata
    for doc, meta in zip(documents, metadatas):  # Pair each chunk with its metadata dictionary
        # Check metadata type tag, defaulting to 'rule' if missing
        doc_type = meta.get("type", "rule") if meta else "rule"  # Determines rule vs permit
        
        if doc_type == "permit":  # If metadata indicates historical permit record
            permits.append(doc)  # Add document chunk to permits list
        else:  # Otherwise treat document as Title 63 rule text
            rules.append(doc)  # Add document chunk to rules list
            
    # Join lists into single strings separated by double line breaks
    return "\n\n".join(rules), "\n\n".join(permits)  # Returns tuple: (rules_text, permits_text)
