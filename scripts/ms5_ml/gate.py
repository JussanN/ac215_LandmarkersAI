"""Release policy for the packaged classifier on its chronological test split."""

import math


BOUNDS = {
    "average_precision": ("min", 0.30),
    "commission_recall": ("min", 0.55),
    "brier_score": ("max", 0.025),
}
MIN_COUNTS = {"COMMISSION": 20, "STAFF": 100}


def decision(metrics: dict, label_counts: dict) -> dict:
    """Make missing, non-finite, out-of-range or underpowered results ineligible."""
    failures = []
    for label, minimum in MIN_COUNTS.items():
        count = label_counts.get(label)
        if type(count) is not int or count < minimum:
            failures.append(f"{label} count must be at least {minimum}")
    for name, (direction, cutoff) in BOUNDS.items():
        value = metrics.get(name)
        if type(value) not in (float, int) or not math.isfinite(value) or not 0 <= value <= 1:
            failures.append(f"{name} must be a finite value between zero and one")
        elif (direction == "min" and value < cutoff) or (direction == "max" and value > cutoff):
            failures.append(f"{name}={value:.6f} failed {direction} {cutoff}")
    clean_metrics = {
        name: value if type(value) in (float, int) and math.isfinite(value) else None
        for name, value in metrics.items()
    }
    return {
        "passed": not failures,
        "failures": failures,
        "metrics": clean_metrics,
        "bounds": BOUNDS,
        "label_counts": label_counts,
        "minimum_label_counts": MIN_COUNTS,
    }
