from pathlib import Path
from data.preparation.prepare_proposal import prepare_proposal
from modeling.predictor import PathwayPredictor

def test_query(address: str, proposed_work: str):
    print(f"--- [LandmarkersAI] Pipeline Test ---")
    print(f"Address: {address}")
    print(f"Proposed Work: {proposed_work}\n")

    # 1. Prepare proposal and normalize features
    try:
        proposal = prepare_proposal(address, proposed_work)
        print("-> [SUCCESS] Proposal prepared and features normalized:")
        print(proposal["model_inputs"])
    except Exception as e:
        print(f"[ERROR] During proposal preparation: {e}")
        return

    # 2. Locate model bundle path
    model_path = Path("artifacts/models/lpc_pathway/prototype-2025-v1")
    if not model_path.exists():
        print(f"[ERROR] Model bundle not found at {model_path}")
        return

    # 3. Initialize predictor and evaluate
    predictor = PathwayPredictor(model_path)
    result = predictor.predict(proposal["model_inputs"], operating_mode="BALANCED")
    
    print("\n--- Model Prediction Results ---")
    print(result["commission_probability"])
    print(result["predicted_pathway"])
    print(result["operating_mode_definition"])
    print(result["model_version"])
    print(result["model_status"])
if __name__ == "__main__":
    sample_address = "350 5th Ave, New York, NY"
    sample_work = "Replace 6 existing windows with double-pane windows, matching historic configuration."
    test_query(sample_address, sample_work)