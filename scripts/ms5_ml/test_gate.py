import unittest

from scripts.ms5_ml.gate import decision


class ReleaseGateTest(unittest.TestCase):
    def setUp(self):
        self.metrics = {"average_precision": 0.30, "commission_recall": 0.55, "brier_score": 0.025}
        self.counts = {"COMMISSION": 20, "STAFF": 100}

    def test_accepts_boundary(self):
        self.assertTrue(decision(self.metrics, self.counts)["passed"])

    def test_rejects_each_threshold_and_invalid_inputs(self):
        for name, bad in [
            ("average_precision", 0.299),
            ("commission_recall", 0.549),
            ("brier_score", 0.026),
            ("average_precision", None),
            ("average_precision", float("nan")),
            ("commission_recall", float("inf")),
            ("commission_recall", 1.01),
            ("brier_score", -0.5),
            ("brier_score", False),
        ]:
            with self.subTest(name=name, bad=bad):
                self.assertFalse(decision({**self.metrics, name: bad}, self.counts)["passed"])

    def test_rejects_missing_metrics_and_small_holdouts(self):
        self.assertFalse(decision({}, self.counts)["passed"])
        for label in self.counts:
            self.assertFalse(decision(self.metrics, {**self.counts, label: 1})["passed"])
