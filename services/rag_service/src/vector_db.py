import os  # Standard library module for checking server host environment variables
import chromadb  # ChromaDB client library for vector similarity retrieval
from src.config import CHROMA_DB_DIR, COLLECTION_NAME, DEFAULT_TOP_K  # Import settings from config

def get_chroma_collection():  # Helper function to initialize and connect to ChromaDB
    """Connects to ChromaDB (HTTP container mode or local persistent file mode) and returns the collection."""
    # Check if a standalone ChromaDB container hostname is set in environment variables
    chroma_host = os.getenv("CHROMA_SERVER_HOST", None)  # Set if running option B (containerized ChromaDB)
    
    if chroma_host:  # If running against a separate ChromaDB Docker service
        # Connect via HTTP Client to the specified container host and port
        client = chromadb.HttpClient(  # Initialize HTTP Chroma client
            host=chroma_host,  # Hostname (e.g., 'chromadb')
            port=int(os.getenv("CHROMA_SERVER_PORT", 8000))  # Service port (default 8000)
        )
    else:  # Fallback to local embedded database on disk
        # Initialize persistent client reading from local directory
        client = chromadb.PersistentClient(path=str(CHROMA_DB_DIR))  # Embedded mode reading CHROMA_DB_DIR
        
    # Get existing collection or create it if it doesn't exist yet
    return client.get_or_create_collection(name=COLLECTION_NAME)  # Returns collection object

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