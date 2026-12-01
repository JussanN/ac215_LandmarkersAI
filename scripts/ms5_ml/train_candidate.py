"""Preprocess a pinned LPC release, train MS4's calibrated classifiers, then evaluate the saved winner."""

import json
import os
from pathlib import Path

import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, recall_score

from modeling.dataset_manifest import sha256_file
from modeling.predictor import PathwayPredictor
from modeling.prepare_datasets import prepare_datasets
from modeling.train_pathway_model import DEFAULT_CONFIG, run_all
from scripts.ms5_ml.gate import decision


def evaluate_bundle(model_dir, test_csv):
    predictor = PathwayPredictor(model_dir)
    frame = pd.read_csv(test_csv, dtype=str, keep_default_na=False)
    counts = {k: int(v) for k, v in frame["review_type"].value_counts().items()}
    if set(counts) != {"COMMISSION", "STAFF"}:
        raise ValueError(f"Test split has invalid or missing labels: {counts}")
    target = frame["review_type"].eq("COMMISSION")
    features = predictor.transformer.transform_frame(frame)
    probability = predictor.calibrator.predict(predictor.model.predict_proba(features)[:, 1])
    threshold = predictor.operating_mode_metadata("BALANCED")["threshold"]
    metrics = {
        "average_precision": float(average_precision_score(target, probability)),
        "commission_recall": float(recall_score(target, probability >= threshold)),
        "brier_score": float(brier_score_loss(target, probability)),
    }
    return decision(metrics, counts)


def main():
    work = Path(os.environ["CANDIDATE_DIR"])
    version = os.environ["RELEASE_ID"]
    sources = json.loads((work / "model-source.json").read_text())
    permits = work / "lpc_permits.csv"
    manifest_path = prepare_datasets(work / "splits", prepared_permits=permits)
    manifest = json.loads(manifest_path.read_text())
    manifest["source"]["prepared_permits"] = {
        **sources["lpc_permits.csv"], "sha256": sha256_file(permits),
    }
    manifest_path.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    config = json.loads(DEFAULT_CONFIG.read_text())
    config["model_version"] = version
    config_path = work / "training-config.json"
    config_path.write_text(json.dumps(config))
    model_dir = run_all(
        config_path, manifest_path, model_directory=work / "model", evaluation_directory=work / "evaluation",
    )
    report = evaluate_bundle(model_dir, manifest_path.parent / manifest["outputs"]["test"]["path"])
    report.update(
        release_id=version, commit=manifest["git_commit"], sources=sources,
        split=manifest["dataset_preparation"]["resolved_config"]["splits"],
        selected_model=json.loads((model_dir / "evaluation_summary.json").read_text())["model"],
        files={p.name: sha256_file(p) for p in sorted(model_dir.iterdir()) if p.is_file()},
    )
    (work / "model-gate.json").write_text(json.dumps(report, allow_nan=False, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("release_id", "passed", "metrics", "failures")}, indent=2))
    if not report["passed"]:
        raise SystemExit("Candidate failed. See model-gate.json for measured values.")


if __name__ == "__main__":
    main()
