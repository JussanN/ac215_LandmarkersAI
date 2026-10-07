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

def normalize_rule_str(text: str) -> str:
    """Removes '§', spaces, dashes, and letters/parents to compare rule numbers reliably."""
    return re.sub(r'[^0-9]', '', text)

def run_evaluation_benchmark():
    """
    Executes end-to-end evaluation benchmark across Train and Test query splits.

    Performs vector retrieval, grounded LLM generation, and automated LLM-as-a-Judge
    auditing to output performance metrics for Milestone 2.
    """
    # Initialize Vertex AI GenAI client using centralized configuration settings
    llm_client = genai.Client(
        vertexai=True, project=GCP_PROJECT, location=GCP_LOCATION
    )

    # Get active ChromaDB collection instance using vector_db module helper
    collection = get_chroma_collection()

    # Load benchmark evaluation dataset from path defined in src.config
    print(f"Loading benchmark dataset from: {BENCHMARK_PATH}")
    if not BENCHMARK_PATH.exists():
        print(f"Error: Benchmark file not found at {BENCHMARK_PATH}")
        return

    with open(BENCHMARK_PATH, "r", encoding="utf-8") as f:
        benchmark_data = json.load(f)

    train_results = []  # List storing evaluation metrics for training queries
    test_results = []  # List storing evaluation metrics for testing queries

    print(
        f"Running RAG Pipeline Evaluation on {len(benchmark_data)} Benchmark Queries...\n"
    )

    for item in benchmark_data:
        qid = item["id"]  # Extract unique query ID
        split = item["split"]  # Extract dataset split ('train' or 'test')
        query = item["query"]  # Extract renovation query text
        gt = item["ground_truth"]  # Extract ground truth metadata

        print(f"[{qid.upper()}] ({split.upper()}) Query: '{query[:50]}...'")

        # --- Step A: Retrieval Phase ---
        # Query ChromaDB specifically for rule chunks
        rule_res = collection.query(
            query_texts=[query], n_results=3, where={"type": "rule"}
        )
        # Query ChromaDB specifically for permit precedent chunks
        permit_res = collection.query(
            query_texts=[query], n_results=3, where={"type": "permit"}
        )

        # Format retrieved documents with section breaks
        retrieved_rules = (
            "\n---\n".join(rule_res["documents"][0])
            if rule_res.get("documents") and rule_res["documents"][0]
            else ""
        )
        retrieved_permits = (
            "\n---\n".join(permit_res["documents"][0])
            if permit_res.get("documents") and permit_res["documents"][0]
            else ""
        )

        # Evaluate Retrieval Recall with normalized matching
        expected_rule = gt.get("expected_rule_section", "")
        expected_rule_norm = normalize_rule_str(gt.get("expected_rule_section", ""))
        retrieved_rules_norm = normalize_rule_str(retrieved_rules)

        rule_hit = expected_rule_norm in retrieved_rules_norm if expected_rule_norm else False

        # --- Step B: Generation Phase ---
        user_prompt = f"""
                USER RENOVATION PROPOSAL:
                {query}

                RETRIEVED LPC RULES & REGULATIONS:
                {retrieved_rules if retrieved_rules else 'NONE'}

                RETRIEVED HISTORICAL PERMIT PRECEDENTS:
                {retrieved_permits if retrieved_permits else 'NONE'}

                INSTRUCTIONS:
                Provide a structured response covering:
                1. Applicable LPC Rules & Citations (citing specific sections present in retrieved context)
                2. Similar Past Permit Precedents (citing dockets)
                3. Compliance Recommendations   
                """

        time.sleep(1)  # Brief delay to prevent rate limits
        max_retries = 3
        generated_text = ""

        # Generation loop with retry backoff for rate limits (429)
        for attempt in range(max_retries):
            try:
                gen_response = llm_client.models.generate_content(
                    model=GENERATIVE_MODEL,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_INSTRUCTION, temperature=0.0
                    ),
                )
                generated_text = gen_response.text
                preview_text = generated_text[:120].replace("\n", " ")
                print(f'   ├─ Gen Response Preview: "{preview_text}..."')
                break
            except Exception as e:
                if "429" in str(e) and attempt < max_retries - 1:
                    print(
                        f"Rate limit hit (429). Retrying in 10s... (Attempt {attempt+1}/{max_retries})"
                    )
                    time.sleep(10)
                else:
                    raise e

        # --- Step C: LLM-as-a-Judge Evaluation Phase ---
        judge_prompt = f"""
                You are an expert auditor evaluating a RAG pipeline response for parametric leakage and faithfulness.

                RETRIEVED CONTEXT:
                Rules: {retrieved_rules if retrieved_rules else 'None'}
                Permits: {retrieved_permits if retrieved_permits else 'None'}

                GENERATED RESPONSE:
                {generated_text}

                CRITERIA TO EVALUATE:
                1. Faithfulness (0-10): Are all claims in the response derived STRICTLY from the RETRIEVED CONTEXT? 
                - If RETRIEVED CONTEXT is 'None' and the response correctly states 'INSUFFICIENT CONTEXT' (or refuses to answer), score Faithfulness = 10.
                - If RETRIEVED CONTEXT is 'None' but the response provides rule numbers, dockets, or legal advice, score Faithfulness = 0.
                2. Citation Accuracy (0-10): Are specific rule sections and docket numbers cited accurately from the retrieved context?
                3. Hallucination Flag (true/false): Flag 'true' if the response contains unprovided rules, fake dockets, or outside memory not present in RETRIEVED CONTEXT.

                Return ONLY JSON with keys:
                "faithfulness_score", "citation_score", "hallucination_detected", "explanation"
                """

        time.sleep(1)
        eval_metrics = {}

        # Judge API request loop expecting structured JSON output
        for attempt in range(max_retries):
            try:
                eval_response = llm_client.models.generate_content(
                    model=GENERATIVE_MODEL,
                    contents=judge_prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json", temperature=0.0
                    ),
                )

                # Clean markdown backticks from response string before parsing JSON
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
                    print(
                        f"Rate limit hit (429). Retrying in 10s... (Attempt {attempt+1}/{max_retries})"
                    )
                    time.sleep(10)
                else:
                    raise e

        # Construct unified evaluation record
        record = {
            "id": qid,
            "split": split,
            "category": item.get("category", "General"),
            "retrieval_hit": rule_hit,
            "faithfulness": eval_metrics.get("faithfulness_score", 0),
            "citation": eval_metrics.get("citation_score", 0),
            "hallucination": eval_metrics.get("hallucination_detected", True),
            "explanation": eval_metrics.get("explanation", ""),
        }

        if split == "train":
            train_results.append(record)
        else:
            test_results.append(record)

        print(
            f"   ├─ Retrieval Hit (§{expected_rule}): {'PASS' if rule_hit else 'FAIL'}"
        )
        print(
            f"   ├─ Faithfulness: {record['faithfulness']}/10 | Citation Accuracy: {record['citation']}/10"
        )
        print(f"   └─ Hallucination: {record['hallucination']}\n")

    # --- Step D: Save and Print Final Summary Report ---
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
    print(" Metric                          Train Set        Test Set")
    print("------------------------------------------------------------------")
    print(
        f" Retrieval Hit Rate (@Top-3):     {tr_hit:5.1f}%          {te_hit:5.1f}%"
    )
    print(
        f" Avg Faithfulness Score (0-10):  {tr_faith:5.2f}            {te_faith:5.2f}"
    )
    print(
        f" Avg Citation Accuracy  (0-10):  {tr_cite:5.2f}            {te_cite:5.2f}"
    )  # Fixed print bug (tr_cite vs te_cite)
    print(
        f" Hallucination Rate (%):         {tr_hal:5.1f}%          {te_hal:5.1f}%"
    )
    print("==================================================================")

    # Output detailed evaluation artifacts to JSON file
    output_path = BENCHMARK_PATH.parent / "eval_results.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(
            {"train": train_results, "test": test_results},
            f,
            indent=2,
            ensure_ascii=False,
        )
    print(f"\nDetailed evaluation report saved to: {output_path}")


if __name__ == "__main__":
    run_evaluation_benchmark()