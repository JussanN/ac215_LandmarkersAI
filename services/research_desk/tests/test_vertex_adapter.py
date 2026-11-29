# Describe the boundary and purpose of this test module for readers and test discovery.
"""Exercise the installed Google SDK through a fake HTTP transport, with no cloud calls."""

# Determine whether the optional Google SDK was installed before running its wire test.
import importlib.util

# Encode and decode the JSON exchanged across the service boundary.
import json

# Configure the service through the environment for the duration of each test.
import os

# Provide test discovery, lifecycle hooks and assertions.
import unittest

# Replace provider calls or configuration temporarily and record how the service uses them.
from unittest.mock import patch

# Send HTTP requests through an in-process ASGI or mock transport.
import httpx

# Exercise the same Research Desk entry points used by the browser.
from services.research_desk import app as desk

# Invoke the production reviewer selection, validation and answer assembly code.
from services.research_desk import council

# Build and store the same immutable analysis snapshots used by the gateway.
from services.research_desk.context import make_snapshot

# Detect both the Google namespace and the optional Gemini client before running SDK-specific checks.
HAS_SDK = bool(importlib.util.find_spec("google") and importlib.util.find_spec("google.genai"))


# Skip the HTTP wire test in installations that omit the optional live dependencies.
@unittest.skipUnless(HAS_SDK, "install the Research Desk live extra to test the SDK adapter")
# Run the installed SDK end to end against an HTTP stub to inspect the outgoing council requests.
class VertexWireTests(unittest.IsolatedAsyncioTestCase):
    # Serialized council and parsed answers.
    async def test_serialized_council_and_parsed_answers(self):
        # Use the installed Gemini SDK to serialize and parse realistic HTTP requests.
        from google import genai

        # Supply a synthetic credential to the local SDK transport.
        from google.oauth2.credentials import Credentials

        # Use the checked-in proposal as deterministic analysis context.
        sample = desk.SAMPLE
        # Normalize the saved request and response exactly as the desk does before chat.
        snap = make_snapshot(sample["request"]["address"], sample["request"]["proposed_work"], sample["response"])
        # Give the saved analysis a stable identifier for outgoing SDK requests.
        snap["analysis_id"] = "adapter-test-result"
        # Retain the original source excerpt for citation checks.
        excerpt = snap["sources"][0]
        # Collect only the source quotes actually offered to the simulated provider.
        expected_citations = []
        # Record outbound JSON in order so the chair request can be examined separately.
        requests = []

        # Implement an in-process HTTP peer for the real SDK serializer and parser.
        def serve(request):
            # Require a truthy value for request.url.path.endswith(":generateContent").
            self.assertTrue(request.url.path.endswith(":generateContent"))
            # Decode the SDK's HTTP body rather than relying on Python client arguments.
            body = json.loads(request.content)
            # Retain the exact request payload for subsequent protocol assertions.
            requests.append(body)
            # Have the fake HTTP provider choose from the evidence actually serialized by the SDK.
            # Inspect the saved source passages as the model would receive them.
            presented = json.loads(body["contents"][0]["parts"][0]["text"])["saved_analysis"]["sources"][0]
            # Select one real passage key from the offered list.
            selected = presented["passages"][0]
            # Record its source ID and exact quote as the expected reconstructed citation.
            expected_citations.append({"id": presented["id"], "quote": selected["text"]})
            # Make a claim about the window rule with a valid evidence finding.
            item = {
                "kind": "evidence",
                "finding": "Check the conditions stated in the cited window rule.",
                # Reference only the offered passage key in the model output.
                "citations": [selected["key"]],
            }
            # Return HTTP success in the provider's wire format.
            return httpx.Response(
                200,
                json={
                    # Construct the model candidate and its ordered text parts.
                    "candidates": [
                        {
                            "content": {
                                "role": "model",
                                "parts": [
                                    # Include a marked thought to verify it is omitted from visible output.
                                    {"text": "ignored test thought", "thought": True},
                                    # Put the validated finding in the visible answer part.
                                    {"text": json.dumps(item)},
                                    # Mark the candidate complete with a normal stop reason.
                                ],
                            },
                            "finishReason": "STOP",
                        }
                    ],
                    # Echo the requested model name so tests can detect collapse onto one provider model.
                    "modelVersion": request.url.path.split("/")[-1].split(":")[0],
                    # Complete the synthetic provider response.
                },
            )

        # Keep the real SDK constructor so its serialization remains under test.
        original_client = genai.Client
        # Route actual SDK HTTP traffic through the local handler.
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as transport:
            # Override just the credentials and HTTP transport used by this test.
            def local_client(**kwargs):
                # All SDK HTTP requests end at MockTransport and use a synthetic credential.
                # Copy the existing model HTTP options and substitute the mock async client.
                kwargs["http_options"] = kwargs["http_options"].model_copy(update={"httpx_async_client": transport})
                # Construct the genuine SDK client with an offline credential.
                return original_client(credentials=Credentials(token="local-wire-test"), **kwargs)

            # Exercise distinct model roles over this transport, then inspect the chair options and prompts.
            # Point the evidence analyst at the lightweight synthetic model.
            settings = {
                "DESK_PROJECT": "offline-project",
                "DESK_ANALYST_MODEL": "fast-test",
                # Give the reviewer and chair a different model identifier.
                "DESK_REVIEWER_MODEL": "deep-test",
                "DESK_CHAIR_MODEL": "deep-test",
                # Request high thinking effort explicitly for the chair.
                "DESK_CHAIR_THINKING_LEVEL": "HIGH",
            }
            # Isolate model settings from the host and intercept construction of provider clients.
            with patch.dict(os.environ, settings, clear=True), patch.object(genai, "Client", side_effect=local_client):
                # Run a live-mode council review against the simulated HTTP provider.
                reply = await council.answer_question(snap, "Which rule should I check?", "council", False)

        # Require the returned review status to be "answered".
        self.assertEqual(reply["status"], "answered", reply)
        # Require a truthy value for the citations offered to the provider.
        self.assertTrue(expected_citations)
        # Look for expected_citations[-1].quote in excerpt.text.
        self.assertIn(expected_citations[-1]["quote"], excerpt["text"])
        # Compare reply.citations with the expected value [expected_citations[-1]].
        self.assertEqual(reply["citations"], [expected_citations[-1]])
        # Compare length of requests with the expected value 4.
        self.assertEqual(len(requests), 4)
        # Ensure serialized reply omits "ignored test thought".
        self.assertNotIn("ignored test thought", json.dumps(reply))
        # Inspect the generation options on the final chair request.
        config = requests[-1]["generationConfig"]
        # Read the wire-level thinking configuration serialized by the SDK.
        thought = config["thinkingConfig"]
        # Compare thought.get("thinkingLevel", thought.get("thinking_level")) with the expected value "HIGH".
        self.assertEqual(thought.get("thinkingLevel", thought.get("thinking_level")), "HIGH")
        # Check that thought.get("includeThoughts", thought.get("include_thoughts")) is exactly false.
        self.assertIs(thought.get("includeThoughts", thought.get("include_thoughts")), False)
        # Compare config.responseMimeType with the expected value "application/json".
        self.assertEqual(config["responseMimeType"], "application/json")
        # Require a truthy value for all(("thinkingConfig" not in body["generationConfig"] for body in requests[:-1])).
        self.assertTrue(all("thinkingConfig" not in body["generationConfig"] for body in requests[:-1]))
        # Decode each role's prompt to inspect the context shared across council stages.
        inputs = [json.loads(body["contents"][0]["parts"][0]["text"]) for body in requests]
        # Compare [len(item["peer_reviews"]) for item in inputs] with the expected value [0, 0, 2, 3].
        self.assertEqual([len(item["peer_reviews"]) for item in inputs], [0, 0, 2, 3])
