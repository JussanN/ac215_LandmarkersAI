import os
import chromadb
from google import genai

# 1. Configuration variables
GCP_PROJECT = os.environ.get("GCP_PROJECT")
GCP_LOCATION = "global"
GENERATIVE_MODEL = "gemini-3.1-flash-lite"

# 2. Initialize the LLM Client 
llm_client = genai.Client(
    vertexai=True, 
    project=GCP_PROJECT, 
    location=GCP_LOCATION
)

# 3. Connect to local ChromaDB
chroma_client = chromadb.PersistentClient(path="./chroma_db")
collection = chroma_client.get_collection(name="nyc_landmarks")

# 4. Define user query
user_query = "I want to install new windows and alter the rear facade on an individual landmark in Brooklyn."

print(f"\n Searching vector database for: '{user_query}'...\n")

# 5. Retrieve top matching context
rule_results = collection.query(query_texts=[user_query], n_results=3, where={"type": "rule"})
permit_results = collection.query(query_texts=[user_query], n_results=3, where={"type": "permit"})

retrieved_rules = "\n---\n".join(rule_results["documents"][0])
retrieved_permits = "\n---\n".join(permit_results["documents"][0])

# 6. PROMPTS

# 6.1. Build Prompt with user Prompt only
prompt_user = f"""
{user_query}
"""

# 6.2. Build Prompt with INSTRUCTIONS without RAG
prompt_instrunction = f"""
You are an expert consultant for the NYC Landmarks Preservation Commission (LPC).
A user wants to submit a renovation proposal. Analyze their request using the retrieved LPC rules and similar past permit applications.

USER RENOVATION PROPOSAL:
{user_query}

INSTRUCTIONS:
Provide a structured response containing:
1. **Applicable LPC Rules & Citations**: Summarize relevant regulations and cite specific sections or page references.
2. **Similar Precedents**: List similar permit applications found (docket numbers, work types, borough).
3. **Preservation Advice**: Key compliance recommendations.
"""

# 6.3. Build full Prompt with INSTRUCTIONS AND RAG
prompt_full = f"""
You are an expert consultant for the NYC Landmarks Preservation Commission (LPC).
A user wants to submit a renovation proposal. Analyze their request using the retrieved LPC rules and similar past permit applications.

USER RENOVATION PROPOSAL:
{user_query}

RELEVANT LPC RULES & CITATIONS:
{retrieved_rules}

SIMILAR PAST PERMIT APPLICATIONS:
{retrieved_permits}

INSTRUCTIONS:
Provide a structured response containing:
1. **Applicable LPC Rules & Citations**: Summarize relevant regulations and cite specific sections or page references.
2. **Similar Precedents**: List similar permit applications found (docket numbers, work types, borough).
3. **Preservation Advice**: Key compliance recommendations.
"""

# 7. RUN LLM

# 7.1 Generate content with user's Prompt only
response = llm_client.models.generate_content(
    model=GENERATIVE_MODEL,
    contents=prompt_user,
    config=types.GenerateContentConfig(
        temperature=0.2  # Lower temperature for higher factual accuracy
    )
)

print("=== LPC RENOVATION ASSISTANT RESPONSE - USER PROMPT ONLY ===\n")
print(response.text)

# 7.2 Generate content with only INSTRUNCTIONS without RAG
response2 = llm_client.models.generate_content(
    model=GENERATIVE_MODEL,
    contents=prompt_instrunction,
     config=types.GenerateContentConfig(
        temperature=0.2  # Lower temperature for higher factual accuracy
    )
)
print("=== LPC RENOVATION ASSISTANT RESPONSE - INSTRUNCTIONS without RAG ===\n")
print(response2.text)

# 7.3 Generate content with only Full Prompt
response3 = llm_client.models.generate_content(
    model=GENERATIVE_MODEL,
    contents=prompt_full,
     config=types.GenerateContentConfig(
        temperature=0.2  # Lower temperature for higher factual accuracy
    )
)
print("=== LPC RENOVATION ASSISTANT RESPONSE - FULL PROMPT ===\n")
print(response3.text)