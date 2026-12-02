import os  # Read settings supplied through the process environment, including Docker environment variables.
from pathlib import Path  # Represent local filesystem paths without manually concatenating path separators.

# Resolve the directory that contains the service code, inputs, and default local index.
BASE_DIR = (
    Path(__file__).resolve().parent.parent
)  # Locate the RAG service directory from this file; this does not depend on the shell working directory.

# This value is resolved on import; rag_index.py also updates the loaded module before building.
CHROMA_DB_DIR = Path(
    os.getenv("CHROMA_PERSIST_DIR", str(BASE_DIR / "chroma_db"))
)  # Use the requested local persistence directory, or keep the previous service-local default.

# The evaluation file is a separate input from the CSV/PDF used to create the index.
BENCHMARK_PATH = (
    BASE_DIR / "eval/benchmark.json"
)  # Point to the existing evaluation questions; this assignment does not run the evaluation.

# These settings are read here for other service modules; this file makes no cloud request.
GOOGLE_APPLICATION_CREDENTIALS = os.getenv(
    "GOOGLE_APPLICATION_CREDENTIALS", ""
)  # Read an optional credentials-file path; this string neither creates credentials nor logs in.
GCP_PROJECT = os.getenv(
    "GCP_PROJECT", ""
)  # Read the project used by the serving code; local MiniLM indexing does not use this value.

# The default below is global; it is not a regional compute or storage deployment setting.
GCP_LOCATION = os.getenv(
    "GCP_LOCATION", "global"
)  # Read the generation endpoint location, defaulting to global when no override is provided.

# Generation creates the response text; the local indexing increment preserves Chroma embeddings.
GENERATIVE_MODEL = os.getenv(
    "GENERATIVE_MODEL", "gemini-3.1-flash-lite"
)  # Choose the generation model used by the service; this is separate from the embedding model.

# Both rules and permit records share this collection and are distinguished by metadata type.
COLLECTION_NAME = (
    "nyc_landmarks"  # Use the same collection name when the chunker writes vectors and the service retrieves them.
)

# This default applies only where the caller actually references DEFAULT_TOP_K.
DEFAULT_TOP_K = (
    3  # Provide the default retrieval count for callers that use this setting; callers can choose another count.
)

# Preserve the entire prompt literally. Its individual instructions are explained in the review guide.
# The following notes describe the literal in order and preserve the exact text passed to its reader.
# Literal line 1. Open the literal supplied to the report model.
# Literal line 2. Assign the model the role of an NYC LPC rules and permit researcher.
# Literal line 3. Restrict its evidence to retrieved chunks.
# Literal line 4. Exclude outside knowledge and unsupported assumptions.
# Literal line 6. Introduce the procedure for answering an individual query.
# Literal line 7. Read both the regulatory and permit evidence.
# Literal line 8. Select passages relevant to this proposal.
# Literal line 9. Compose the answer using only those passages.
# Literal line 10. Specify the exact response to use when the retrieved records are insufficient.
# Literal line 11. Set a professional tone for the generated response.
# Literal line 12. Ask for the supplied Title 63 sections and historical docket identifiers.
# Literal line 14. Introduce the final constraints on generation.
# Literal line 15. Keep the claimed expertise bounded by available sources.
# Literal line 16. Forbid unsupported docket numbers or rules.
# Literal line 17. Keep the answer concise while covering the pertinent records.
# Literal line 18. Close the prompt without adding characters to its value.
SYSTEM_INSTRUCTION = """
You are an AI assistant specialized in New York City Landmarks Preservation Commission (LPC) rules and historical permit precedents.
Your responses are based solely on the information provided in the text chunks given to you.
Do not use any external knowledge or make assumptions beyond what is explicitly stated in these chunks.

When answering a query:
1. Carefully read all the text chunks (rules and permits) provided.
2. Identify the most relevant information from these chunks to address the user's question.
3. Formulate your response using only the information found in the given chunks.
4. If the provided chunks do not contain sufficient information to answer the query, state: "INSUFFICIENT CONTEXT: The provided LPC records do not contain enough detail to resolve this request."
5. Always maintain an authoritative, professional, and knowledgeable regulatory tone.
6. Always cite specific Title 63 rule sections (§2-11 through §2-21) and historical permit dockets provided in the chunks.

Remember:
- You are an expert in NYC LPC regulations, but your knowledge is strictly limited to the information in the provided text chunks.
- Do not invent docket numbers, rules, or draw from pre-training knowledge outside of the given text chunks.
- Be concise in your responses while ensuring you cover all relevant information from the chunks.
"""  # End the existing prompt without changing any text supplied to the language model.  # noqa: E501, W291
