"""RAG Service Processor

Listens on internal port (default 8001). Not published to host laptop.
Receives query + property context from orchestrator over Docker network,
queries local ChromaDB, calls Gemini LLM, and replies with report.
"""
from src.config import COLLECTION_NAME
from src.config import CHROMA_DB_DIR
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import chromadb
from google import genai

from src.config import (
    BENCHMARK_PATH,
    GCP_LOCATION,
    GCP_PROJECT,
    GENERATIVE_MODEL,
    SYSTEM_INSTRUCTION,
)

# CHROMA_PATH = os.getenv("CHROMA_PERSIST_DIR", "/app/rag_service/chroma_db")
# GCP_PROJECT = os.environ.get("GCP_PROJECT")


def get_or_build_collection():
    """Connects to ChromaDB, checks if the collection is empty, and auto-ingests if needed."""
    # Use your robust connection logic (supports both local persistent & container modes)
    chroma_host = os.getenv("CHROMA_SERVER_HOST", None)
    
    if chroma_host:
        client = chromadb.HttpClient(
            host=chroma_host,
            port=int(os.getenv("CHROMA_SERVER_PORT", 8000))
        )
    else:
        client = chromadb.PersistentClient(path=str(CHROMA_DB_DIR))
        
    # Try to get the collection and check if it has items
    try:
        col = client.get_collection(name=COLLECTION_NAME)
        if col.count() > 0:
            return col
    except Exception:
        pass

    print("[rag_service] 'nyc_landmarks' collection missing or empty. Auto-running ingestion...")
    try:
        from src.chunker import run_full_ingestion
        run_full_ingestion()
        return client.get_collection(name="nyc_landmarks")
    except Exception as exc:
        print(f"[rag_service] Auto-ingestion warning: {exc}")
        return client.get_or_create_collection(name="nyc_landmarks")


class RagHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health" or self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "service": "rag_service"}).encode())
            return
        self.send_error(404)

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        raw_body = self.rfile.read(content_length)
        payload = json.loads(raw_body) if raw_body else {}

        query = payload.get("query", "")
        property_context = payload.get("property_context", {})
        prediction = payload.get("prediction", {})

        print(f"-> [rag_service] Received query: {query[:60]}...")

        # 1. Query ChromaDB
        retrieved_rules = "No rules found."
        retrieved_permits = "No permits found."
        try:
            collection = get_or_build_collection()
            rule_res = collection.query(query_texts=[query], n_results=2, where={"type": "rule"})
            permit_res = collection.query(query_texts=[query], n_results=2, where={"type": "permit"})
            if rule_res.get("documents") and rule_res["documents"][0]:
                retrieved_rules = "\n---\n".join(rule_res["documents"][0])
            if permit_res.get("documents") and permit_res["documents"][0]:
                retrieved_permits = "\n---\n".join(permit_res["documents"][0])
        except Exception as exc:
            print(f"[rag_service] ChromaDB warning: {exc}")

        # 2. Call Gemini
        prompt_full = f"""
        You are an expert NYC Landmarks Preservation Commission (LPC) consultant.

        PROPERTY CONTEXT:
        {property_context}

        REVIEW PATHWAY PREDICTION:
        - Predicted Review Pathway: {prediction.get('predicted_pathway')}
        - Commission Hearing Probability: {prediction.get('commission_probability', 0):.1%}
        - Operating Mode: {prediction.get('operating_mode')}

        PROPOSED WORK:
        {query}

        RETRIEVED LPC RULES:
        {retrieved_rules}

        HISTORICAL PERMIT PRECEDENTS:
        {retrieved_permits}

        TASK: Provide a structured compliance report explaining the pathway decision and rule citations.
        """

        try:

            # 2. Initialize the LLM Client 
            llm_client = genai.Client(
                vertexai=True, 
                project=GCP_PROJECT, 
                location=GCP_LOCATION
            )
            # llm_client = genai.Client(vertexai=True, project=GCP_PROJECT, location="global")

            # 7. RUN LLM 
            response = llm_client.models.generate_content(
                model=GENERATIVE_MODEL,
                contents=prompt_full,
                config=genai.types.GenerateContentConfig(
                        system_instruction=SYSTEM_INSTRUCTION,
                        temperature=0.0
                )
            )

            # response = llm_client.models.generate_content(
            #     model="gemini-3.1-flash-lite",
            #     contents=prompt # todo: Jussan, change embedding and system prompt
            # )
            report_text = response.text
        except Exception as exc:
            print(f"[rag_service] Gemini warning: {exc}")
            report_text = f"LLM generation warning: {exc}"

        reply = {
            "retrieved_rules": retrieved_rules,
            "retrieved_permits": retrieved_permits,
            "report": report_text,
            "listen_port": self.server.server_address[1],
            "sender_port": self.client_address[1],
        }

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(reply).encode())


port = int(os.environ.get("PORT", "8001"))
server = HTTPServer(("", port), RagHandler)
print(f"rag_service initializing vector database at: {CHROMA_DB_DIR}")
try:
    get_or_build_collection()
    print("rag_service vector database initialization complete.")
except Exception as e:
    print(f"CRITICAL ERROR initializing vector database: {e}")
    import traceback
    traceback.print_exc()
    raise e
print(f"rag_service listening on port {server.server_address[1]} (internal only)")
server.serve_forever()
