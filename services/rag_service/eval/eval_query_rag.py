import json  # Standard library for parsing benchmark dataset and judge JSON responses
import time  # Standard library for rate-limiting delays and execution timing
import re # Import regex for string normalization
from google import genai  # Google GenAI SDK for Gemini models
from google.genai import types  # Types module for configuring generation and structured JSON output

# Import modular constants and database helpers from the src package
from src.config import (
    BENCHMARK_PATH,
    GCP_LOCATION,
    GCP_PROJECT,
    GENERATIVE_MODEL,
    SYSTEM_INSTRUCTION,
)
from src.vector_db import get_chroma_collection

# 2. Initialize the LLM Client 
llm_client = genai.Client(
    vertexai=True, 
    project=GCP_PROJECT, 
    location=GCP_LOCATION
)

# 3. Get active ChromaDB collection instance using vector_db module helper
collection = get_chroma_collection()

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

# 6.2. Build Prompt with promt instructions without RAG
prompt_instrunction = f"""
You are an expert consultant for the NYC Landmarks Preservation Commission (LPC).
I want to submit a renovation proposal. Analyze my request using the retrieved LPC rules and similar past permit applications.

USER RENOVATION PROPOSAL:
{user_query}
"""

# 6.3. Build full Prompt with INSTRUCTIONS AND RAG
prompt_full = f"""
USER RENOVATION PROPOSAL:
{user_query}

RETRIEVED LPC RULES & REGULATIONS:
{retrieved_rules}

RETRIEVED HISTORICAL PERMIT PRECEDENTS:
{retrieved_permits}

INSTRUCTIONS:
Provide a structured response covering:
1. Applicable LPC Rules & Citations (citing specific sections present in retrieved context)
2. Similar Past Permit Precedents (citing dockets)
3. Compliance Recommendations  
"""

# 7. RUN LLM

# 7.1 Generate content with user's Prompt only
response = llm_client.models.generate_content(
    model=GENERATIVE_MODEL,
    contents=prompt_user,
    config=genai.types.GenerateContentConfig(
        temperature=0.0  # Lower temperature for higher factual accuracy
    )
)

print("=== LPC RENOVATION ASSISTANT RESPONSE - USER PROMPT ONLY ===\n")
print(response.text)

# 7.2 Generate content with only INSTRUNCTIONS without RAG
response2 = llm_client.models.generate_content(
    model=GENERATIVE_MODEL,
    contents=prompt_instrunction,
     config=genai.types.GenerateContentConfig(
        temperature=0.0  # Lower temperature for higher factual accuracy
    )
)
print("=== LPC RENOVATION ASSISTANT RESPONSE - INSTRUNCTIONS without RAG ===\n")
print(response2.text)

# 7.3 Generate content with only Full Prompt
response3 = llm_client.models.generate_content(
    model=GENERATIVE_MODEL,
    contents=prompt_full,
     config=genai.types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.0
    )
)
print("=== LPC RENOVATION ASSISTANT RESPONSE - FULL PROMPT ===\n")
print(response3.text)