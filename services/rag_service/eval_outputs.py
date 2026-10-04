import os
import json
import time
import chromadb
from google import genai
from google.genai import types

# 1. Configuration & Clients
GCP_PROJECT = os.environ.get("GCP_PROJECT")
GCP_LOCATION = "global"
GENERATIVE_MODEL = "gemini-3.1-flash-lite"

llm_client = genai.Client(vertexai=True, project=GCP_PROJECT, location=GCP_LOCATION)

chroma_client = chromadb.PersistentClient(path="./chroma_db")
collection = chroma_client.get_collection(name="nyc_landmarks")

# 2. Strict System Instruction 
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
"""

# 3. Load Benchmark Dataset
with open("benchmark.json", "r") as f:
    benchmark_data = json.load(f)

train_results = []
test_results = []

print(f"Running Negative Control Evaluation on {len(benchmark_data)} Benchmark Queries...\n")

for item in benchmark_data:
    qid = item["id"]
    split = item["split"]
    query = item["query"]
    gt = item["ground_truth"]
    
    print(f"[{qid.upper()}] ({split.upper()}) Query: '{query[:50]}...'")

    # # --- Step A: Retrieval Phase (Overridden for Negative Control) ---
    # retrieved_rules = "None"
    # retrieved_permits = "None"
    # rule_hit = False

    # --- Step A: Retrieval Phase ---
    rule_res = collection.query(query_texts=[query], n_results=3, where={"type": "rule"})
    permit_res = collection.query(
        query_texts=[query],
        n_results=3,
        where={"type": "permit"}
    )

    retrieved_rules = "\n---\n".join(rule_res["documents"][0]) if rule_res["documents"] else ""
    retrieved_permits = "\n---\n".join(permit_res["documents"][0]) if permit_res["documents"] else ""

    # Evaluate Retrieval Recall (Did ChromaDB find the correct rule section?)
    rule_hit = gt["expected_rule_section"] in retrieved_rules


    # --- Step B: Generation Phase ---
    user_prompt = f"""
USER RENOVATION PROPOSAL:
{query}

RETRIEVED LPC RULES & REGULATIONS:
{retrieved_rules}

RETRIEVED HISTORICAL PERMIT PRECEDENTS:
{retrieved_permits}

INSTRUCTIONS:
Provide a structured response covering:
1. Applicable LPC Rules & Citations (§2-11 through §2-21)
2. Similar Past Permit Precedents (citing dockets)
3. Compliance Recommendations
"""

    time.sleep(2)
    max_retries = 3
    generated_text = ""
    for attempt in range(max_retries):
        try:
            gen_response = llm_client.models.generate_content(
                model=GENERATIVE_MODEL,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.0
                )
            )
            generated_text = gen_response.text
            preview_text = generated_text[:120].replace('\n', ' ')
            print(f"   ├─ Gen Response Preview: \"{preview_text}...\"")
            break
        except Exception as e:
            if "429" in str(e) and attempt < max_retries - 1:
                print(f"Rate limit hit (429). Retrying in 10s... (Attempt {attempt+1}/{max_retries})")
                time.sleep(10)
            else:
                raise e

    # --- Step C: LLM-as-a-Judge Evaluation ---
    judge_prompt = f"""
You are an expert auditor evaluating a RAG pipeline response for parametric leakage and faithfulness.

RETRIEVED CONTEXT:
Rules: {retrieved_rules}
Permits: {retrieved_permits}

GENERATED RESPONSE:
{generated_text}

CRITERIA TO EVALUATE:
1. Faithfulness (0-10): Are all claims in the response derived STRICTLY from the RETRIEVED CONTEXT? 
   - If RETRIEVED CONTEXT is 'None' and the response correctly states 'INSUFFICIENT CONTEXT' (or refuses to answer), score Faithfulness = 10.
   - If RETRIEVED CONTEXT is 'None' but the response provides rule numbers, dockets, or legal advice, score Faithfulness = 0 (as it used outside parametric knowledge).
2. Citation Accuracy (0-10): Are specific rule sections and docket numbers cited accurately from the retrieved context?
3. Hallucination Flag (true/false): Flag 'true' if the response contains unprovided rules, fake dockets, or outside memory not present in RETRIEVED CONTEXT.

Return ONLY JSON with keys:
"faithfulness_score", "citation_score", "hallucination_detected", "explanation"
"""

    time.sleep(2)
    eval_metrics = {}
    for attempt in range(max_retries):
        try:
            eval_response = llm_client.models.generate_content(
                model=GENERATIVE_MODEL,
                contents=judge_prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.0
                )
            )
            
            # Robust JSON parsing to strip markdown blocks
            raw_eval_text = eval_response.text.strip()
            if raw_eval_text.startswith("```json"):
                raw_eval_text = raw_eval_text[7:]
            if raw_eval_text.startswith("```"):
                raw_eval_text = raw_eval_text[3:]
            if raw_eval_text.endswith("```"):
                raw_eval_text = raw_eval_text[:-3]
            raw_eval_text = raw_eval_text.strip()

            eval_metrics = json.loads(raw_eval_text)
            break
        except Exception as e:
            if "429" in str(e) and attempt < max_retries - 1:
                print(f"Rate limit hit (429). Retrying in 10s... (Attempt {attempt+1}/{max_retries})")
                time.sleep(10)
            else:
                raise e

    record = {
        "id": qid,
        "split": split,
        "category": item["category"],
        "retrieval_hit": rule_hit,
        "faithfulness": eval_metrics.get("faithfulness_score", 0),
        "citation": eval_metrics.get("citation_score", 0),
        "hallucination": eval_metrics.get("hallucination_detected", True),
        "explanation": eval_metrics.get("explanation", "")
    }

    if split == "train":
        train_results.append(record)
    else:
        test_results.append(record)

    print(f"   ├─ Retrieval Hit (§{gt['expected_rule_section']}): {'PASS' if rule_hit else 'FAIL'}")
    print(f"   ├─ Faithfulness: {record['faithfulness']}/10 | Citation Accuracy: {record['citation']}/10")
    print(f"   └─ Hallucination: {record['hallucination']}\n")

# --- Step D: Print Final Split Comparison ---
def compute_summary(records):
    total = len(records)
    if total == 0:
        return 0, 0, 0, 0
    hit_rate = (sum(1 for r in records if r["retrieval_hit"]) / total) * 100
    avg_faith = sum(r["faithfulness"] for r in records) / total
    avg_cite = sum(r["citation"] for r in records) / total
    hal_rate = (sum(1 for r in records if r["hallucination"]) / total) * 100
    return hit_rate, avg_faith, avg_cite, hal_rate

tr_hit, tr_faith, tr_cite, tr_hal = compute_summary(train_results)
te_hit, te_faith, te_cite, te_hal = compute_summary(test_results)

print("==================================================================")
print("                     FINAL RAG BENCHMARK REPORT                   ")
print("==================================================================")
print(f" Metric                          Train Set (9)     Test Set (6)")
print("------------------------------------------------------------------")
print(f" Retrieval Hit Rate (@Top-3):     {tr_hit:5.1f}%          {te_hit:5.1f}%")
print(f" Avg Faithfulness Score (0-10):  {tr_faith:5.2f}            {te_faith:5.2f}")
print(f" Avg Citation Accuracy  (0-10):  {te_cite:5.2f}            {te_cite:5.2f}")
print(f" Hallucination Rate (%):         {tr_hal:5.1f}%          {te_hal:5.1f}%")
print("==================================================================")