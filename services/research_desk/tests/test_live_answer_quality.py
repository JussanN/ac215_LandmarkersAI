# Describe the boundary and purpose of this test module for readers and test discovery.
"""Reproduce the two incomplete council answers with a local ASGI app and fake model calls."""

# Expose asynchronous fixture clients with the same context-manager protocol as the real client.
from contextlib import asynccontextmanager

# Duplicate the nested saved response so changes remain local to one test.
from copy import deepcopy

# Encode and decode the JSON exchanged across the service boundary.
import json

# Configure the service through the environment for the duration of each test.
import os

# Provide test discovery, lifecycle hooks and assertions.
import unittest

# Replace provider calls or configuration temporarily and record how the service uses them.
from unittest.mock import AsyncMock, patch

# Send HTTP requests through an in-process ASGI or mock transport.
import httpx

# Exercise the same Research Desk entry points used by the browser.
from services.research_desk import app as desk

# Invoke the production reviewer selection, validation and answer assembly code.
from services.research_desk import council

# Build and store the same immutable analysis snapshots used by the gateway.
from services.research_desk.context import ResultStore


# Let the provider code enter and exit this synthetic asynchronous client normally.
@asynccontextmanager
# Provide a live-mode client context whose requests can be intercepted by each scenario.
async def offline_client():
    # Yield a dummy client because each test replaces the generation operation.
    yield object()


# Drive live-mode routes with synthetic provider outcomes and inspect the answer actually delivered.
class LiveChatFallbackTests(unittest.IsolatedAsyncioTestCase):
    # Set up isolated live-mode routes, saved results and model roles for this client.
    async def asyncSetUp(self):
        # Exercise the production live flow, including its fallback handling.
        self.enterContext(patch.object(desk, "MODE", "live"))
        # Give each test a fresh result store and session lifetime.
        self.enterContext(patch.object(desk, "store", ResultStore()))
        # Keep provider setup local while exercising generation and fallback decisions.
        self.enterContext(patch.object(council, "_client", offline_client))
        # Install just the project and model settings required by these tests.
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    # Use a synthetic project ID that cannot be mistaken for the live project.
                    "DESK_PROJECT": "offline-test",
                    # Assign a dedicated model name to the evidence analyst.
                    "DESK_ANALYST_MODEL": "analyst-model",
                    # Use a distinct model name for prediction review to enable council mode.
                    "DESK_REVIEWER_MODEL": "reviewer-model",
                    # Reuse the reviewer model for final synthesis.
                    "DESK_CHAIR_MODEL": "reviewer-model",
                    # Clear inherited settings so local credentials and mode overrides cannot influence the fixture.
                },
                clear=True,
            )
        )
        # Keep one client open across analysis and chat so the session cookie survives.
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(
                # Send requests directly to the FastAPI app under a stable synthetic origin.
                transport=httpx.ASGITransport(app=desk.app),
                base_url="http://desk.test",
                # Tie async client cleanup to the test lifecycle.
            )
        )
        # Copy the saved fixture so degraded outcomes can be injected without polluting later tests.
        self.body = deepcopy(desk.SAMPLE["response"])
        # Feed the fixture through the same upstream-analysis boundary as a live response.
        self.enterContext(patch.object(desk, "fetch_analysis", AsyncMock(return_value=self.body)))
        # Submit the saved address and proposed work as a user would.
        self.proposal = {name: desk.SAMPLE["request"][name] for name in ("address", "proposed_work")}

    # Capture a proposal, ask a particular model question, and return both records for comparison.
    async def ask(self, question, generate, mode="council"):
        # Save a new analysis to the client session before asking about it.
        capture = await self.client.post("/api/analyze", json=self.proposal)
        # Expect HTTP 200 (successful handling) for capture.
        self.assertEqual(capture.status_code, 200)
        # Extract the analysis identifier and original evidence from the response.
        snapshot = capture.json()
        # Drive this answer through the public chat route so status, origin and citations reflect what the user sees.
        # Substitute the failure or successful reviewer supplied by the scenario.
        with patch.object(council, "_generate", side_effect=generate):
            # Send chat through the public API so fallback serialization is also covered.
            chat = await self.client.post(
                "/api/chat",
                json={
                    # Link the question and answer mode to the newly created analysis.
                    "analysis_id": snapshot["analysis_id"],
                    "question": question,
                    "mode": mode,
                    # Finish the JSON body for the browser-style chat request.
                },
            )
        # Expect HTTP 200 (successful handling) for chat.
        self.assertEqual(chat.status_code, 200)
        # Compare the body returned by GET "/api/results/" + snapshot["analysis_id"] with the expected value snapshot.
        self.assertEqual((await self.client.get("/api/results/" + snapshot["analysis_id"])).json(), snapshot)
        # Return the unchanged source context alongside the observable reply.
        return snapshot, chat.json()

    # Validate each surfaced citation against the user's saved analysis.
    def assert_original_quotes(self, snapshot, reply):
        # Index the source text by ID so fabricated IDs and rewritten quotes can be detected separately.
        texts = {s["id"]: s["text"] for s in snapshot["sources"]}
        # Check every citation supplied by either the provider or the fallback.
        for citation in reply["citations"]:
            # Require a truthy value for trimmed citation.quote.
            self.assertTrue(citation["quote"].strip())
            # Look for citation.quote in texts[citation["id"]].
            self.assertIn(citation["quote"], texts[citation["id"]])

    # Source question when neither reviewer returns.
    async def test_source_question_when_neither_reviewer_returns(self):
        # Simulate failure of both reviewers while the user asks for sources.
        snap, reply = await self.ask("Which sources support the analysis?", RuntimeError("offline"))
        # Require the returned review status to be "unavailable".
        self.assertEqual(reply["status"], "unavailable")
        # Identify "saved_analysis" as the origin of the answer displayed to the user.
        self.assertEqual(reply["answer_origin"], "saved_analysis")
        # Check that reply.rounds is empty for this case.
        self.assertEqual(reply["rounds"], [])
        # Index recorded source kinds to check the mix of rule and permit evidence.
        kinds = {source["id"]: source["kind"] for source in snap["sources"]}
        # Compare {kinds[c["id"]] for c in reply["citations"]} with the expected value {"rule", "permit"}.
        self.assertEqual({kinds[c["id"]] for c in reply["citations"]}, {"rule", "permit"})
        # Verify the fallback reproduces authentic passages from the saved case.
        self.assert_original_quotes(snap, reply)
        # Look for "permit" in lowercased reply.answer.
        self.assertIn("permit", reply["answer"].lower())

    # Next steps when only abstaining reviewer returns.
    async def test_next_steps_when_only_abstaining_reviewer_returns(self):
        # Return one abstaining reviewer while the other council roles fail.
        async def generate(client, model, role, context, question, peers):
            # Only the prediction reviewer completes its request in this scenario.
            if role == council.REVIEWER:
                # Represent a reviewer that supplies neither a supported finding nor a citation.
                return {"kind": "insufficient", "finding": "", "citations": []}, model
            # Fail the other roles to force the next-steps fallback.
            raise RuntimeError("offline")

        # Ask for actions on the actual prediction despite the incomplete review.
        snap, reply = await self.ask("Based on the predicted result, what should I do next?", generate)
        # Require the returned review status to be "partial".
        self.assertEqual(reply["status"], "partial")
        # Identify "saved_analysis" as the origin of the answer displayed to the user.
        self.assertEqual(reply["answer_origin"], "saved_analysis")
        # Compare role values from reply.rounds with the expected value [council.REVIEWER].
        self.assertEqual([r["role"] for r in reply["rounds"]], [council.REVIEWER])
        # Match lowercased reply.answer against the expected wording pattern
        # "brickmold|divided lights|muntins|historic finish".
        self.assertRegex(reply["answer"].lower(), r"brickmold|divided lights|muntins|historic finish")
        # Require a truthy value for reply.citations.
        self.assertTrue(reply["citations"])
        # Check that practical fallback suggestions refer to evidence present in the case.
        self.assert_original_quotes(snap, reply)

    # No evidence fallback never cites generated report or model score.
    async def test_no_evidence_fallback_never_cites_generated_report_or_model_score(self):
        # Simulate a report that exists even though retrieval did not return usable evidence.
        self.body["component_status"] = {"retrieval": "unavailable", "report": "generated"}
        # Seed unsupported report prose that must never be promoted into a citation.
        self.body["report"] = "Incorrect unverified excerpt in generated text"
        # Force quick-mode fallback with a request explicitly asking for source support.
        snap, reply = await self.ask("Which sources support the analysis?", RuntimeError("offline"), mode="quick")
        # Check that snapshot.sources is empty for this case.
        self.assertEqual(snap["sources"], [])
        # Require the returned review status to be "unavailable".
        self.assertEqual(reply["status"], "unavailable")
        # Check that reply.citations is empty for this case.
        self.assertEqual(reply["citations"], [])
        # Ensure reply.answer omits "Incorrect unverified excerpt".
        self.assertNotIn("Incorrect unverified excerpt", reply["answer"])
        # Match lowercased reply.answer against the expected wording pattern "no
        # |missing|unavailable|without|could not|does not".
        self.assertRegex(reply["answer"].lower(), r"no |missing|unavailable|without|could not|does not")

    # Completed grounded review keeps the model answer.
    async def test_completed_grounded_review_keeps_the_model_answer(self):
        # Return a complete evidence-grounded model finding with a known quote.
        def generate(client, model, role, context, question, peers):
            # Return a valid finding for a model that did complete.
            # Answer the requested window-rule question using the case-specific condition.
            return {
                "kind": "evidence",
                "finding": "Compare the proposed windows to the historic divided lights.",
                # Cite the actual R1 source passage and identify the responding model.
                "citations": [{"id": "R1", "quote": "historic condition had no divided lights"}],
            }, model

        # Run quick mode with a grounded answer to catch unnecessary fallback replacement.
        snap, reply = await self.ask("Which rule supports this?", generate, mode="quick")
        # Require the returned review status to be "answered".
        self.assertEqual(reply["status"], "answered")
        # Compare reply.answer with the expected value "Compare the proposed windows to the historic divided lights.".
        self.assertEqual(reply["answer"], "Compare the proposed windows to the historic divided lights.")
        # Verify the retained model answer still cites the original source.
        self.assert_original_quotes(snap, reply)

    # Score only final answer to source question is marked insufficient.
    async def test_score_only_final_answer_to_source_question_is_marked_insufficient(self):
        # Simulate every role falling back on classifier information for a source question.
        def only_prediction(client, model, role, context, question, peers):
            # Supply only a prediction finding with no answer or supporting passage.
            return {"kind": "prediction", "finding": "", "citations": []}, model

        # Ask an evidence question that a repeated model score cannot answer.
        snap, reply = await self.ask("Which sources support the analysis?", only_prediction)
        # Compare reply["rounds"][-1].role with the expected value council.CHAIR.
        self.assertEqual(reply["rounds"][-1]["role"], council.CHAIR)
        # Require the returned review status to be "insufficient_context".
        self.assertEqual(reply["status"], "insufficient_context")
        # Identify "saved_analysis" as the origin of the answer displayed to the user.
        self.assertEqual(reply["answer_origin"], "saved_analysis")
        # Require a truthy value for reply.citations.
        self.assertTrue(reply["citations"])
        # Check the final answer's supporting quotes even though the model did not supply evidence.
        self.assert_original_quotes(snap, reply)


# Check how the generation adapter turns offered passage keys into citations.
class LivePassageAdapterTests(unittest.IsolatedAsyncioTestCase):
    # Provider can select only offered passages.
    async def test_provider_can_select_only_offered_passages(self):
        # Represent SDK objects using lightweight attributes without contacting a provider.
        from types import SimpleNamespace

        # Build and store the same immutable analysis snapshots used by the gateway.
        from services.research_desk.context import make_snapshot

        # Build a real saved-analysis context and test the citation-selection protocol against its offered passages.
        # Use the checked-in sample input and response as an authoritative passage source.
        sample = desk.SAMPLE
        # Build the same analysis snapshot the live gateway passes to chat.
        snapshot = make_snapshot(
            sample["request"]["address"],
            sample["request"]["proposed_work"],
            # Include the original response so the adapter has authentic source passages.
            sample["response"],
        )
        # Fix the identifier to tie every subtest to the same synthetic saved result.
        snapshot["analysis_id"] = "adapter-quality-test"
        # Keep the first complete source for post-generation citation checks.
        first_source = snapshot["sources"][0]
        # Compare an offered key, a fabricated key and provider-authored quote text.
        for selection in ("offered", "invented", "generated_quote"):
            # Report violations by citation protocol variant.
            with self.subTest(selection=selection):
                # Collect expected source IDs and original passage text from the serialized prompt.
                expected_citations = []

                # Emulate the generation method invoked by the adapter.
                async def provider(*, model, contents, config):
                    # Read the first source as it was actually sent to the provider.
                    offered = json.loads(contents)["saved_analysis"]["sources"][0]
                    # Choose the first passage the model was allowed to select.
                    passage = offered["passages"][0]
                    # Derive the authoritative expected citation from that source and passage.
                    expected_citations.append({"id": offered["id"], "quote": passage["text"]})
                    # Select the test variant's citation representation.
                    key = {
                        # Give the accepted variant exactly the provided key.
                        "offered": passage["key"],
                        # Supply a key the desk did not offer.
                        "invented": "R999.999",
                        # Pass a raw ID-and-quote object to test rejection of a disallowed wire format.
                        "generated_quote": {"id": offered["id"], "quote": passage["text"]},
                        # Choose the citation shape for the current iteration.
                    }[selection]
                    # Include that citation in a generic evidence finding.
                    raw = {"kind": "evidence", "finding": "Review the cited passage for its scope.", "citations": [key]}
                    # Make the serialized finding a visible model text part.
                    part = SimpleNamespace(text=json.dumps(raw), thought=False)
                    # Mark the synthetic response complete so finish reason cannot explain rejection.
                    candidate = SimpleNamespace(content=SimpleNamespace(parts=[part]), finish_reason="STOP")
                    # Expose the responding model version and its one candidate.
                    return SimpleNamespace(candidates=[candidate], model_version=model)

                # Let the provider code enter and exit this synthetic asynchronous client normally.
                @asynccontextmanager
                # Expose the provider double through the asynchronous client interface.
                async def transport():
                    # Supply the models.generate_content API expected by council.
                    yield SimpleNamespace(models=SimpleNamespace(generate_content=provider))

                # Run each wire-format variation through the adapter and compare its visible answer with the saved text.
                # Install a clean live-mode project and fast analyst model.
                # Direct generation calls to the local asynchronous provider.
                with (
                    patch.dict(os.environ, {"DESK_PROJECT": "test", "DESK_ANALYST_MODEL": "test-fast"}, clear=True),
                    patch.object(council, "_client", transport),
                ):
                    # Invoke the actual passage adapter and answer assembly in quick mode.
                    reply = await council.answer_question(snapshot, "Which source supports this?", "quick", False)

                # Require a truthy value for the citations offered to the provider.
                self.assertTrue(expected_citations, "The generation request must expose fetchable saved passages")
                # Look for the citations offered to the provider[0].quote in first_source.text.
                self.assertIn(expected_citations[0]["quote"], first_source["text"])
                # Require exact citation reconstruction when the provider selects an offered key.
                if selection == "offered":
                    # Require the returned review status to be "answered".
                    self.assertEqual(reply["status"], "answered", reply)
                    # Compare reply.citations with the expected value the citations offered to the provider.
                    self.assertEqual(reply["citations"], expected_citations)
                # Check the withheld response for both unsupported citation representations.
                else:
                    # Require the returned review status to be "unavailable".
                    self.assertEqual(reply["status"], "unavailable", reply)
                    # Check that reply.rounds is empty for this case.
                    self.assertEqual(reply["rounds"], [])
                    # Check that reply.citations is empty for this case.
                    self.assertEqual(reply["citations"], [])
