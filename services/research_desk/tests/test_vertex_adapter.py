"""Exercise the installed Google SDK through a fake HTTP transport, with no cloud calls."""
import importlib.util
import json
import os
import unittest
from unittest.mock import patch

import httpx

from services.research_desk import app as desk
from services.research_desk import council
from services.research_desk.context import make_snapshot

HAS_SDK = bool(importlib.util.find_spec("google") and importlib.util.find_spec("google.genai"))


@unittest.skipUnless(HAS_SDK, "install requirements-live.txt to test the actual SDK adapter")
class VertexWireTests(unittest.IsolatedAsyncioTestCase):
    async def test_serialized_council_and_parsed_answers(self):
        from google import genai
        from google.oauth2.credentials import Credentials

        sample = desk.SAMPLE
        snap = make_snapshot(sample["request"]["address"], sample["request"]["proposed_work"], sample["response"])
        snap["analysis_id"] = "adapter-test-result"
        excerpt = snap["sources"][0]
        expected_citations = []
        requests = []

        def serve(request):
            self.assertTrue(request.url.path.endswith(":generateContent"))
            body = json.loads(request.content)
            requests.append(body)
            presented = json.loads(body["contents"][0]["parts"][0]["text"])["saved_analysis"]["sources"][0]
            selected = presented["passages"][0]
            expected_citations.append({"id": presented["id"], "quote": selected["text"]})
            item = {"kind": "evidence", "finding": "Check the conditions stated in the cited window rule.",
                    "citations": [selected["key"]]}
            return httpx.Response(200, json={
                "candidates": [{"content": {"role": "model", "parts": [
                    {"text": "ignored test thought", "thought": True},
                    {"text": json.dumps(item)},
                ]}, "finishReason": "STOP"}],
                "modelVersion": request.url.path.split("/")[-1].split(":")[0],
            })

        original_client = genai.Client
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as transport:
            def local_client(**kwargs):
                # All SDK HTTP requests end at MockTransport and use a synthetic credential.
                kwargs["http_options"] = kwargs["http_options"].model_copy(update={"httpx_async_client": transport})
                return original_client(credentials=Credentials(token="local-wire-test"), **kwargs)

            settings = {"DESK_PROJECT": "offline-project", "DESK_ANALYST_MODEL": "fast-test",
                        "DESK_REVIEWER_MODEL": "deep-test", "DESK_CHAIR_MODEL": "deep-test",
                        "DESK_CHAIR_THINKING_LEVEL": "HIGH"}
            with patch.dict(os.environ, settings, clear=True), patch.object(genai, "Client", side_effect=local_client):
                reply = await council.answer_question(snap, "Which rule should I check?", "council", False)

        self.assertEqual(reply["status"], "answered", reply)
        self.assertTrue(expected_citations)
        self.assertIn(expected_citations[-1]["quote"], excerpt["text"])
        self.assertEqual(reply["citations"], [expected_citations[-1]])
        self.assertEqual(len(requests), 4)
        self.assertNotIn("ignored test thought", json.dumps(reply))
        config = requests[-1]["generationConfig"]
        thought = config["thinkingConfig"]
        self.assertEqual(thought.get("thinkingLevel", thought.get("thinking_level")), "HIGH")
        self.assertIs(thought.get("includeThoughts", thought.get("include_thoughts")), False)
        self.assertEqual(config["responseMimeType"], "application/json")
        self.assertTrue(all("thinkingConfig" not in body["generationConfig"] for body in requests[:-1]))
        inputs = [json.loads(body["contents"][0]["parts"][0]["text"]) for body in requests]
        self.assertEqual([len(item["peer_reviews"]) for item in inputs], [0, 0, 2, 3])
