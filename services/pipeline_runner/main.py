import sys
from pathlib import Path
from google import genai
from google.genai import types

# Fix module resolution for rag_service internal imports
rag_src_path = Path(__file__).resolve().parent.parent / "rag_service"
if str(rag_src_path) not in sys.path:
    sys.path.insert(0, str(rag_src_path))

# 1. Import Pipeline Runner & Model components
from data.preparation.prepare_proposal import prepare_proposal
from modeling.predictor import PathwayPredictor

# 2. Import RAG Service components
from services.rag_service.src.vector_db import get_chroma_collection
from services.rag_service.src.config import GCP_PROJECT, GCP_LOCATION, GENERATIVE_MODEL, SYSTEM_INSTRUCTION

def run_landmarkers_ai_workflow(address: str, proposed_work: str) -> str:
    print(f"=== [LandmarkersAI] Starting End-to-End Workflow ===")
    print(f"Address: {address}")
    print(f"Proposed Work: {proposed_work}\n")

    # --- Step 1: Pipeline Runner & Property Resolution ---
    try:
        proposal = prepare_proposal(address, proposed_work)
        print("-> [SUCCESS] Property resolved and model inputs generated.")
    except Exception as e:
        return f"[ERROR] Address resolution failed: {e}"

    # --- Step 2: Model Inference (CatBoost) ---
    model_path = Path("artifacts/models/lpc_pathway/prototype-2025-v1")
    if not model_path.exists():
        return f"[ERROR] Model bundle not found at {model_path}"
    
    try:
        predictor = PathwayPredictor(model_path)
        prediction = predictor.predict(proposal["model_inputs"], operating_mode="BALANCED")
        print("-> [SUCCESS] CatBoost model inference complete.")
    except Exception as e:
        return f"[ERROR] Model prediction failed: {e}"

    # --- Step 3: RAG Service (Combined Address + Work Retrieval) ---
    try:
        property_info = proposal["property"]
        resolved_address = property_info.get('resolved_address', address)
        borough = property_info.get('borough', 'UNKNOWN')
        
        # Build a rich semantic query string incorporating both full address details and work description
        retrieval_query = (
            f"Location: {resolved_address}, Borough: {borough}. "
            f"Proposed Renovation Work: {proposed_work}"
        )
        print(f"-> Querying ChromaDB with combined context: '{retrieval_query}'")

        collection = get_chroma_collection()  # Connects to ChromaDB[cite: 7]
        
        # Query vector DB using the combined rich context query[cite: 4]
        rule_results = collection.query(query_texts=[retrieval_query], n_results=3, where={"type": "rule"})
        permit_results = collection.query(query_texts=[retrieval_query], n_results=3, where={"type": "permit"})

        retrieved_rules = "\n---\n".join(rule_results.get("documents", [[]])[0]) or "No matching rules found."
        retrieved_permits = "\n---\n".join(permit_results.get("documents", [[]])[0]) or "No matching permits found."
        print("-> [SUCCESS] Retrieved rules and historical permits from ChromaDB.")
    except Exception as e:
        print(f"[WARNING] ChromaDB retrieval encountered an issue: {e}")
        retrieved_rules = "Retrieval unavailable."
        retrieved_permits = "Retrieval unavailable."

    # --- Step 4: Full Prompt Assembly ---
    prompt_full = f"""
PROPERTY METADATA:
- Address: {resolved_address}
- Borough: {borough}
- BBL: {property_info.get('bbl', 'UNKNOWN')}
- Landmark / District Status: {proposal['model_inputs']}

MODEL PREDICTION RESULTS:
- Predicted Review Pathway: {prediction.get('predicted_pathway')}
- Commission Review Probability: {prediction.get('commission_probability'):.4f}
- Operating Mode: {prediction.get('operating_mode')}

USER RENOVATION PROPOSAL:
{proposed_work}

RETRIEVED LPC RULES & REGULATIONS:
{retrieved_rules}

RETRIEVED HISTORICAL PERMIT PRECEDENTS:
{retrieved_permits}

INSTRUCTIONS:
Provide a structured response covering:
1. Applicable LPC Rules & Citations (citing specific sections present in retrieved context)
2. Similar Past Permit Precedents (citing dockets)
3. Model Pathway Insights & Compliance Recommendations  
"""

    # --- Step 5: Gemini LLM Generation ---
    try:
        llm_client = genai.Client(
            vertexai=True, 
            project=GCP_PROJECT, 
            location=GCP_LOCATION
        )

        print(f"-> Sending payload to Gemini model ({GENERATIVE_MODEL})")
        response = llm_client.models.generate_content(
            model=GENERATIVE_MODEL,  # Uses generative model config
            contents=prompt_full,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,  # Enforces strict grounding rules
                temperature=0.0
            )
        )
        return response.text
    except Exception as e:
        return f"[ERROR] LLM generation failed: {e}"

if __name__ == "__main__":
    test_address = "350 5th Ave, New York, NY"
    test_work = "Replace 6 existing windows with double-pane windows, matching historic configuration."
    
    report = run_landmarkers_ai_workflow(test_address, test_work)
    print("\n================ GENERATED REPORT SUMMARY ================\n")
    print(report)