"""Verify the door proposal against the checked-in classifier vocabulary."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import pandas as pd

from data.normalization.worktypes import work_feature_tokens
from modeling.model_features import ModelFeatureTransformer
from services.orchestrator import app as gateway


ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "artifacts/models/lpc_pathway/prototype-2025-v1/feature_schema.json"
WORK = "Replace the historic main entrance door on the front facade."
COLUMN = "feature_work_tokens"
FRONT = "facade_locations_front_facade"


class FrontFacadeTests(unittest.TestCase):
    def setUp(self):
        fixture = json.loads((ROOT / "model-deploy/request.json").read_text())
        self.inputs = dict(fixture["instances"][0]["model_inputs"])
        self.inputs[COLUMN] = work_feature_tokens(WORK)
        self.schema = json.loads(SCHEMA.read_text())

    def test_normalizer_and_model_agree_on_every_trained_feature_after_projection(self):
        transformer = ModelFeatureTransformer.from_dict(self.schema)
        with self.assertRaisesRegex(ValueError, FRONT):
            transformer.transform_application(self.inputs)
        projected, omitted = gateway.classifier_inputs(self.inputs, str(SCHEMA))
        self.assertTrue(omitted)
        raw = self.inputs[COLUMN].split("; ")
        self.assertEqual(projected[COLUMN].split("; "), [t for t in raw if t != FRONT])
        self.assertIn(FRONT, raw)
        self.assertNotIn("facade_locations_primary_facade", projected[COLUMN])
        pd.testing.assert_frame_equal(
            transformer.transform_frame(pd.DataFrame([self.inputs])),
            transformer.transform_application(projected),
        )

    def test_no_opt_in_and_other_unknown_tokens_pass_through(self):
        self.assertEqual(gateway.classifier_inputs(self.inputs, None), (self.inputs, False))
        for tokens in (FRONT, FRONT + "; unexpected_work", "actions_replace"):
            with self.subTest(tokens=tokens):
                inputs = {**self.inputs, COLUMN: tokens}
                self.assertEqual(gateway.classifier_inputs(inputs, str(SCHEMA)), (inputs, False))

    def test_schema_supporting_front_or_a_different_version_passes_through(self):
        changes = [
            {"work_tokens": [*self.schema["work_tokens"], FRONT]},
            {"model_features": [*self.schema["model_features"], FRONT]},
            {"schema_version": "2.0.0"},
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "schema.json"
            for change in changes:
                with self.subTest(changed=list(change)):
                    path.write_text(json.dumps({**self.schema, **change}))
                    self.assertEqual(gateway.classifier_inputs(self.inputs, str(path)),
                                     (self.inputs, False))

    def test_orchestrator_returns_limitation_and_keeps_original_retrieval_text(self):
        self.enterContext(patch.dict(os.environ, {"LANDMARKERS_CLASSIFIER_SCHEMA": str(SCHEMA)}))
        self.enterContext(patch.object(gateway, "prepare_proposal", return_value={
            "model_inputs": self.inputs, "property": {}, "lookup": {},
        }))
        endpoint = self.enterContext(patch.object(gateway, "get_vertex_endpoint")).return_value
        endpoint.predict.return_value = SimpleNamespace(predictions=[
            {"predicted_pathway": "STAFF", "commission_probability": 0.01, "threshold": 0.03}
        ])
        self.enterContext(patch.object(gateway, "service_headers", return_value={}))
        post = self.enterContext(patch.object(gateway.requests, "post", side_effect=[
            Mock(ok=True, json=Mock(return_value={"normalized_address": "420 WEST 45TH STREET"})),
            Mock(ok=True, json=Mock(return_value={"retrieved_rules": "A rule excerpt",
                "retrieved_permits": "A permit excerpt", "report": "Report text"})),
        ]))
        result = gateway.execute_pipeline("420 West 45th Street, New York, NY", WORK)
        sent = endpoint.predict.call_args.kwargs["instances"][0]
        self.assertNotIn(FRONT, sent[COLUMN])
        self.assertIn(FRONT, self.inputs[COLUMN])
        self.assertEqual(post.call_args.kwargs["json"]["query"], WORK)
        self.assertEqual(result["warnings"], ["FRONT_FACADE_NOT_MODELED"])
        self.assertEqual(result["component_status"], {
            "prediction": "available", "retrieval": "available", "report": "generated",
        })
