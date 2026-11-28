# Describe the boundary and purpose of this test module for readers and test discovery.
"""Verify the door proposal against the checked-in classifier vocabulary."""

# Encode and decode the JSON exchanged across the service boundary.
import json

# Configure the service through the environment for the duration of each test.
import os

# Locate repository fixtures relative to the installed test or service module.
from pathlib import Path

# Write alternate model schemas in a disposable directory.
from tempfile import TemporaryDirectory

# Represent SDK objects using lightweight attributes without contacting a provider.
from types import SimpleNamespace

# Provide test discovery, lifecycle hooks and assertions.
import unittest

# Replace provider calls or configuration temporarily and record how the service uses them.
from unittest.mock import Mock, patch

# Compare transformed model features by column, value and dtype.
import pandas as pd

# Produce work tokens from the same description used by the application.
from data.normalization.worktypes import work_feature_tokens

# Check the prepared row against the transformer reconstructed from the model schema.
from modeling.model_features import ModelFeatureTransformer

# Test orchestration through the actual service module.
from services.orchestrator import app as gateway


# Resolve repository-relative fixture paths from the test file.
ROOT = Path(__file__).resolve().parents[2]
# Pin the schema from the same prototype classifier family as the verified deployment.
SCHEMA = ROOT / "artifacts/models/lpc_pathway/prototype-2025-v1/feature_schema.json"
# Preserve the complete user-entered description, including its facade location.
WORK = "Replace the historic main entrance door on the front facade."
# Identify the field carrying normalized categorical work tokens.
COLUMN = "feature_work_tokens"
# Name the specific front-facade category missing from this model's vocabulary.
FRONT = "facade_locations_front_facade"


# Verify the narrow compatibility adjustment between normalized proposals and the deployed model schema.
class FrontFacadeTests(unittest.TestCase):
    # Rebuild the original deployment fixture and inject the real normalized door proposal for each test.
    def setUp(self):
        # Load a valid Vertex request with the rest of its trained fields populated.
        fixture = json.loads((ROOT / "model-deploy/request.json").read_text())
        # Copy its first prepared row so tests can change just the work description feature.
        self.inputs = dict(fixture["instances"][0]["model_inputs"])
        # Generate work tokens through the application's production normalizer.
        self.inputs[COLUMN] = work_feature_tokens(WORK)
        # Load the schema that defines the model's trained columns and vocabulary.
        self.schema = json.loads(SCHEMA.read_text())

    # Normalizer and model agree on every trained feature after projection.
    def test_normalizer_and_model_agree_on_every_trained_feature_after_projection(self):
        # Recreate the deployed transformation from the pinned schema.
        transformer = ModelFeatureTransformer.from_dict(self.schema)
        # Require rejection of the original categorical value to name the unsupported token.
        with self.assertRaisesRegex(ValueError, FRONT):
            # Validate the raw prepared row using the strict single-application transform.
            transformer.transform_application(self.inputs)
        # Project only the unsupported inference token and compare the complete trained feature vectors.
        # Run the gateway's opt-in schema compatibility projection.
        projected, omitted = gateway.classifier_inputs(self.inputs, str(SCHEMA))
        # Require a truthy value for omitted.
        self.assertTrue(omitted)
        # Split the original semicolon-delimited work feature for token-level checks.
        raw = self.inputs[COLUMN].split("; ")
        # Compare projected[COLUMN].split("; ") with the expected value [t for t in raw if t != FRONT].
        self.assertEqual(projected[COLUMN].split("; "), [t for t in raw if t != FRONT])
        # Look for FRONT in raw.
        self.assertIn(FRONT, raw)
        # Ensure projected[COLUMN] omits "facade_locations_primary_facade".
        self.assertNotIn("facade_locations_primary_facade", projected[COLUMN])
        # Compare every resulting feature column, value and dtype.
        pd.testing.assert_frame_equal(
            # Transform the unprojected fixture via the training frame path to obtain the reference.
            transformer.transform_frame(pd.DataFrame([self.inputs])),
            # Transform the compatibility-adjusted row via the inference path.
            transformer.transform_application(projected),
            # Finish the frame-equivalence check across the two paths.
        )

    # No opt in and other unknown tokens pass through.
    def test_no_opt_in_and_other_unknown_tokens_pass_through(self):
        # Compare gateway.classifier_inputs(self.inputs, None) with the expected value (self.inputs, False).
        self.assertEqual(gateway.classifier_inputs(self.inputs, None), (self.inputs, False))
        # Exercise an isolated facade value, an extra unknown and an ordinary known token.
        for tokens in (FRONT, FRONT + "; unexpected_work", "actions_replace"):
            # Report which combination of raw tokens exercises each branch.
            with self.subTest(tokens=tokens):
                # Copy the valid row and alter just the normalized token field.
                inputs = {**self.inputs, COLUMN: tokens}
                # Compare gateway.classifier_inputs(inputs, str(SCHEMA)) with the expected value (inputs, False).
                self.assertEqual(gateway.classifier_inputs(inputs, str(SCHEMA)), (inputs, False))

    # Schema supporting front or a different version passes through.
    def test_schema_supporting_front_or_a_different_version_passes_through(self):
        # Build separate schema changes that should disable the narrow compatibility exception.
        changes = [
            # Simulate a future schema that recognizes the facade in its vocabulary.
            {"work_tokens": [*self.schema["work_tokens"], FRONT]},
            # Also simulate a model exposing the facade as a trained feature.
            {"model_features": [*self.schema["model_features"], FRONT]},
            # Represent an incompatible schema version even if its field names are familiar.
            {"schema_version": "2.0.0"},
            # Finish the list of independent schema variants.
        ]
        # Keep the alternate schema files local to this test.
        with TemporaryDirectory() as directory:
            # Give each iteration a real schema file for the gateway to read.
            path = Path(directory) / "schema.json"
            # Evaluate each possible schema change against the same raw features.
            for change in changes:
                # Label each result with the schema fields changed in that iteration.
                with self.subTest(changed=list(change)):
                    # Persist the modified schema without mutating the original fixture.
                    path.write_text(json.dumps({**self.schema, **change}))
                    # Call the compatibility helper with that variant and compare its complete return value.
                    self.assertEqual(
                        gateway.classifier_inputs(self.inputs, str(path)),
                        # Expect the untouched row and no omitted-detail warning.
                        (self.inputs, False),
                    )

    # Orchestrator returns limitation and keeps original retrieval text.
    def test_orchestrator_returns_limitation_and_keeps_original_retrieval_text(self):
        # Enable the narrow compatibility adjustment using the checked-in fixture schema.
        self.enterContext(patch.dict(os.environ, {"LANDMARKERS_CLASSIFIER_SCHEMA": str(SCHEMA)}))
        # Isolate prepared features so this test can observe both outgoing service payloads.
        self.enterContext(
            patch.object(
                gateway,
                "prepare_proposal",
                return_value={
                    # Return the same model inputs exercised by the transformation tests.
                    "model_inputs": self.inputs,
                    "property": {},
                    "lookup": {},
                    # Finish installing the fixture for the duration of the test.
                },
            )
        )
        # Capture classifier and retrieval traffic to verify how the same original proposal is represented for each.
        # Intercept the deployed endpoint handle and record the predict arguments.
        endpoint = self.enterContext(patch.object(gateway, "get_vertex_endpoint")).return_value
        # Build a normal Vertex prediction result with one instance.
        endpoint.predict.return_value = SimpleNamespace(
            predictions=[
                # Supply a valid STAFF result whose score falls below the decision threshold.
                {"predicted_pathway": "STAFF", "commission_probability": 0.01, "threshold": 0.03}
                # Complete the predicted instance list returned by the fake endpoint.
            ]
        )
        # Avoid generating real service credentials for local fixture responses.
        self.enterContext(patch.object(gateway, "service_headers", return_value={}))
        # Record the outgoing resolver and RAG requests while serving responses in order.
        post = self.enterContext(
            patch.object(
                gateway.requests,
                "post",
                side_effect=[
                    # Simulate successful normalized addressing for the door case.
                    Mock(
                        status_code=200,
                        json=Mock(
                            return_value={
                                "input_address": "420 West 45th Street, New York, NY",
                                "normalized_address": "420 WEST 45TH STREET",
                                "status": "resolved",
                            }
                        ),
                    ),
                    # Supply the rule returned by retrieval alongside a successful HTTP response.
                    Mock(
                        ok=True,
                        json=Mock(
                            return_value={
                                "retrieved_rules": "A rule excerpt",
                                # Include a historical permit and a report to exercise a complete analysis.
                                "retrieved_permits": "A permit excerpt",
                                "report": "Report text",
                            }
                        ),
                    ),
                    # Complete the two ordered responses supplied to the orchestrator.
                ],
            )
        )
        # Run the full orchestrator entry point with the unshortened facade proposal.
        result = gateway.execute_pipeline("420 West 45th Street, New York, NY", WORK)
        # Inspect the projected row actually sent to the deployed classifier.
        sent = endpoint.predict.call_args.kwargs["instances"][0]
        # Ensure sent[COLUMN] omits FRONT.
        self.assertNotIn(FRONT, sent[COLUMN])
        # Look for FRONT in self.inputs[COLUMN].
        self.assertIn(FRONT, self.inputs[COLUMN])
        # Compare recorded service call.call_args.kwargs.json.query with the expected value WORK.
        self.assertEqual(post.call_args.kwargs["json"]["query"], WORK)
        # Compare result.warnings with the expected value ["FRONT_FACADE_NOT_MODELED"].
        self.assertEqual(result["warnings"], ["FRONT_FACADE_NOT_MODELED"])
        # Check component availability independently of the facade warning.
        self.assertEqual(
            result["component_status"],
            {
                # Require a score, returned evidence and a generated report in this fixture.
                "prediction": "available",
                "retrieval": "available",
                "report": "generated",
                # Finish the comparison across all three pipeline components.
            },
        )
