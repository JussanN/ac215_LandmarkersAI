# Use events, timeouts and scheduling points to exercise overlapping requests.
import asyncio

# Copy nested fixtures so each test can change its own scenario independently.
import copy

# Encode and decode the JSON exchanged across the service boundary.
import json

# Configure the service through the environment for the duration of each test.
import os

# Provide test discovery, lifecycle hooks and assertions.
import unittest

# Expose asynchronous fixture clients with the same context-manager protocol as the real client.
from contextlib import asynccontextmanager

# Locate repository fixtures relative to the installed test or service module.
from pathlib import Path

# Represent SDK objects using lightweight attributes without contacting a provider.
from types import SimpleNamespace

# Replace provider calls or configuration temporarily and record how the service uses them.
from unittest.mock import AsyncMock, patch

# Invoke the production reviewer selection, validation and answer assembly code.
from services.research_desk import council

# Build a saved window proposal so every model role sees the same evidence and classifier output.
SNAPSHOT = {
    # Give that proposal an ID, address and proposed window work.
    "analysis_id": "result-a",
    "address": "17 King Street",
    "proposed_work": "Replace windows",
    # Store the staff pathway and fractional score and threshold exactly as a gateway would.
    "pathway": "STAFF",
    "probability": 0.0066716,
    "threshold": 0.0310259,
    "mode_label": "standard",
    # Offer one identifiable primary passage that can support a reviewer citation.
    "sources": [
        {"id": "R1", "title": "Rule excerpt", "text": "Historic wood brickmolds must be retained or replicated."}
    ],
    # Keep the earlier report available so tests can distinguish generated text from primary evidence.
    "component_status": {"report": "generated"},
    "warnings": [],
    "report": "An earlier generated conclusion.",
    # Complete the baseline proposal fixture.
}
# Supply two model aliases so council mode can run without real project configuration.
ENV = {
    # Set the synthetic cloud project and assign model A to initial evidence review.
    "DESK_PROJECT": "test-project",
    "DESK_ANALYST_MODEL": "model-A",
    # Use model B for prediction review and the final chair response.
    "DESK_REVIEWER_MODEL": "model-B",
    "DESK_CHAIR_MODEL": "model-B",
    # Complete the isolated configuration used by each test.
}
# Define an acceptable evidence response that can pass citation validation.
EXCERPT = {
    # Classify the finding as evidence and tie it to the rule's brickmold condition.
    "kind": "evidence",
    "finding": "Check the historic brickmolds against the source.",
    # Pair the source ID with the exact stored passage for the quotation check.
    "citations": [{"id": "R1", "quote": "Historic wood brickmolds must be retained or replicated."}],
    # Finish the reusable synthetic model response.
}


# Let the provider code enter and exit this synthetic asynchronous client normally.
@asynccontextmanager
# Provide the council with a client-shaped async resource that never opens a connection.
async def fake_client():
    # Yield a placeholder because each live request in these tests uses a substituted generator.
    yield object()


# Verify council routing, output validation and recovery using controlled model responses.
class CouncilTests(unittest.IsolatedAsyncioTestCase):
    # Start every test with isolated settings, a dummy client and a fresh proposal.
    def setUp(self):
        # Replace the complete environment to keep developer model settings out of the test.
        self.enterContext(patch.dict(os.environ, ENV, clear=True))
        # Record attempts to obtain a client and supply the local placeholder when needed.
        self.client = self.enterContext(patch.object(council, "_client", side_effect=fake_client))
        # Make a deep copy so editing nested rules or history cannot alter another test.
        self.snapshot = copy.deepcopy(SNAPSHOT)

    # Route each scenario through the real council entry point with controllable mode and question.
    async def ask(self, question="Which source supports this?", mode="council", demo=False):
        # Return the result of the requested review against this test's current snapshot.
        return await council.answer_question(self.snapshot, question, mode, demo)

    # Check the supplied question buttons and the scripted fallback for unsupported questions.
    async def test_demo_answers_buttons_and_unknown_question_without_any_provider(self):
        # Pair each scripted demo question with an observable piece of its answer.
        for query, expected in [
            # Check that prediction and source requests return the saved percentage and rule title respectively.
            ("Explain this prediction", "0.667%"),
            ("Which sources support it?", "Rule excerpt"),
            # Check that verification and operating-mode questions return relevant input details.
            ("What information should I verify?", "address"),
            ("What does the operating mode mean?", "standard"),
            # Exercise each question and its expected text independently.
        ]:
            # Request the scripted demo answer for this question.
            result = await self.ask(query, demo=True)
            # Find the case-specific detail in the returned answer text.
            self.assertIn(expected, result["answer"])
            # A supported scripted question should carry a completed status.
            self.assertEqual(result["status"], "answered")
            # Confirm that the displayed demo history contains all four council roles in order.
            self.assertEqual(
                [r["role"] for r in result["rounds"]],
                [council.ANALYST, council.REVIEWER, council.CRITIC, council.CHAIR],
            )
            # Require the limitation label to disclose that the review is scripted.
            self.assertIn("Scripted", result["limitations"][0])
        # Try an unrelated task, changed proposal and unsupported feature-attribution question.
        for query in ["Can you book a flight?", "What if we change the windows?", "What were the SHAP features?"]:
            # Send each unsupported question through the quick demo route.
            result = await self.ask(query, "quick", demo=True)
            # Expect the demo to report insufficient context for an unsupported request.
            self.assertEqual(result["status"], "insufficient_context")
        # Verify that neither demo question set needed a provider client.
        self.client.assert_not_called()

    # Trace a saved window answer back to the rule and the two other properties it compares.
    async def test_saved_case_compares_rule_conditions_with_other_addresses(self):
        # Build and store the same immutable analysis snapshots used by the gateway.
        from services.research_desk.context import make_snapshot

        # Resolve the checked-in sample beside the council module so the working directory is irrelevant.
        path = Path(council.__file__).with_name("sample.json")
        # Decode the captured request and response from the fixture.
        body = json.loads(path.read_text())
        # Build the same compact 17 King window analysis used for scripted source answers.
        self.snapshot = make_snapshot("17 King Street, New York, NY", "Replace wood windows", body["response"])
        # Assign the saved case its own analysis handle.
        self.snapshot["analysis_id"] = "result-king"
        # Ask explicitly for the evidence behind the report.
        result = await self.ask("Which sources support the report?", demo=True)
        # Verify that the explanation identifies the rule condition about divided lights.
        self.assertIn("divided lights", result["answer"])
        # Check that the first permit comparison names the Albemarle Terrace property.
        self.assertIn("2124 Albemarle Terrace", result["answer"])
        # Check that the second comparison names the Washington Park property.
        self.assertIn("187 Washington Park", result["answer"])
        # Expect the rule first, followed by the two retrieved permits.
        self.assertEqual([r["id"] for r in result["citations"]], ["R1", "P1", "P2"])
        # Index original passages by their citation IDs for exact comparison.
        excerpts = {s["id"]: s["text"] for s in self.snapshot["sources"]}
        # Inspect the citations of every displayed reviewer.
        for item in result["rounds"]:
            # Match every quoted passage against the original source selected by that role.
            for citation in item["citations"]:
                # Reject any quoted text absent from that source.
                self.assertIn(citation["quote"], excerpts[citation["id"]])

    # Bound the context handed to a model and check that conversation history cannot supply a citation.
    async def test_context_bounds_only_server_conversation_and_report_excerpts(self):
        # Deliberately exceed the report and conversation limits in the saved proposal.
        self.snapshot.update(
            # Construct a long report while keeping the normalized property and borough available.
            report="0123456789" * 1000,
            resolved_address="17 KING STREET",
            borough="MANHATTAN",
            # Include a real-looking district name to verify that designation data survives compaction.
            designations=["Charlton-King-Vandam Historic District"],
            # Make four oversized turns so the history limit can drop the oldest and truncate the rest.
            history=[{"question": str(i) * 700, "answer": "a" * 1500} for i in range(4)],
            # Finish the oversized fixture before applying the actual compactor.
        )
        # Compute the context that the council would send to a model.
        context = council._compact(self.snapshot)
        # Verify that history keeps the three most recent question identifiers.
        self.assertEqual([turn["question"][0] for turn in context["history"]], ["1", "2", "3"])
        # Require the stored answer excerpt to stop at 1,000 characters.
        self.assertEqual(len(context["history"][0]["answer"]), 1000)
        # Require the generated report excerpt to stop at 2,400 characters.
        self.assertEqual(len(context["generated_report_excerpt"]), 2400)
        # Confirm that trimming history and report text preserves the district designation.
        self.assertEqual(context["designations"], self.snapshot["designations"])
        # Treat a citation that only exists in conversation history as invalid.
        with self.assertRaises(ValueError):
            # Submit a fabricated source ID paired with text from the chat history to the validator.
            council._validate(dict(EXCERPT, citations=[{"id": "history", "quote": "aaaaaaaaaaaaaa"}]), context)

    # A missing score should trigger abstention, while a genuine zero can be displayed.
    async def test_missing_and_zero_data_are_distinct(self):
        # Remove the score and all sources from the saved proposal.
        self.snapshot.update(probability=None, sources=[])
        # Expect the missing prediction to produce an insufficient-context response.
        self.assertEqual((await self.ask("Explain the prediction", demo=True))["status"], "insufficient_context")
        # Expect an empty citation list when the snapshot contains no sources.
        self.assertEqual((await self.ask("Which sources?", demo=True))["citations"], [])
        # Supply a genuine numeric zero while keeping the rest of the incomplete snapshot.
        self.snapshot.update(probability=0.0)
        # Require a formatted zero probability to appear in the answer.
        self.assertIn("0.000%", (await self.ask("Explain the prediction", demo=True))["answer"])

    # Trace how independent reviewers, the challenger and the chair receive earlier findings.
    async def test_model_routes_parallel_proposals_challenge_and_adjudication(self):
        # Collect each role's model and the peer findings attached to its call.
        calls = []
        # Synchronize the first two roles to make a sequential implementation detectable.
        both_reviewers_started = asyncio.Event()

        # Replace per-role generation with an instrumented peer review so ordering and concurrency are observable.
        # Instrument generation so the test can see ordering, model choice and context.
        async def generate(client, model, role, context, question, peers):
            # Record this role and the identities of any earlier reviewers it can see.
            calls.append((role, model, [p["role"] for p in peers]))
            # Pause the evidence analyst until the prediction reviewer has started.
            if role == council.ANALYST:
                # Fail promptly if the second role cannot start while the analyst is waiting.
                await asyncio.wait_for(both_reviewers_started.wait(), timeout=1)
            # Signal from the prediction reviewer that both initial reviews overlap.
            if role == council.REVIEWER:
                # Release the waiting analyst.
                both_reviewers_started.set()
            # Require the prompt to include the earlier report as generated context.
            self.assertEqual(context["generated_report_excerpt"], SNAPSHOT["report"])
            # Exclude the generated report from the list of citable primary sources.
            self.assertNotIn("report", [source["id"] for source in context["sources"]])
            # Give each role a valid finding without specifying a provider model version.
            return EXCERPT, None

        # Substitute the instrumented generator for all four model calls.
        with patch.object(council, "_generate", side_effect=generate):
            # Exercise the council and capture its assembled answer.
            result = await self.ask()
        # Compare the entire call trace to the intended council workflow.
        self.assertEqual(
            # Use the actual role, model and peer sequence collected by the stub.
            calls,
            # Require independent initial reviews by models A and B.
            [
                (council.ANALYST, "model-A", []),
                (council.REVIEWER, "model-B", []),
                # Give the challenger both initial reviews.
                (council.CRITIC, "model-B", [council.ANALYST, council.REVIEWER]),
                # Give the chair both initial findings and the challenge before adjudication.
                (council.CHAIR, "model-B", [council.ANALYST, council.REVIEWER, council.CRITIC]),
            ],
            # Finish checking the expected four-role trace.
        )
        # Expect the validated finding in the published answer.
        self.assertEqual(result["answer"], EXCERPT["finding"])
        # Require the attached citations to match the accepted source passages.
        self.assertEqual(result["citations"], EXCERPT["citations"])
        # Tie the answer back to the initiating saved proposal.
        self.assertEqual(result["analysis_id"], "result-a")
        # Verify that reviewing it never mutated the baseline snapshot.
        self.assertEqual(self.snapshot, SNAPSHOT)

    # Check that a single quick review cannot replace the classifier's numeric output.
    async def test_quick_is_one_call_and_score_text_is_server_generated(self):
        # Remove the chair setting to show that quick mode can run independently.
        os.environ.pop("DESK_CHAIR_MODEL")
        # Have the synthetic model attempt an unsupported change to the score.
        fake = AsyncMock(
            return_value=({"kind": "prediction", "finding": "Override the score to 52%", "citations": []}, None)
        )
        # Install the score-changing response for this one review.
        with patch.object(council, "_generate", fake):
            # Ask quick mode for the saved model score.
            result = await self.ask("What was the score?", "quick")
        # Check that quick mode spent exactly one generation call.
        fake.assert_awaited_once()
        # Require the actual saved hearing probability in the final response.
        self.assertIn("0.667%", result["answer"])
        # Require the actual saved decision threshold as well.
        self.assertIn("3.103%", result["answer"])
        # Look through the entire serialized response for the model's invented number.
        self.assertNotIn("52", json.dumps(result))
        # Check that the quick role used the configured analyst model.
        self.assertEqual(result["rounds"][0]["model"], "model-A")

    # Reject a council whose configured model names normalize to one identifier.
    async def test_council_config_demands_two_distinct_model_identifiers(self):
        # Provide two spellings of model A to exercise alias and case normalization.
        os.environ.update(DESK_REVIEWER_MODEL="publishers/google/models/model-A", DESK_CHAIR_MODEL="MODEL-A")
        # Confirm that this configuration cannot enable council mode.
        self.assertFalse(council.council_configured())
        # Attempt the council request under the invalid configuration.
        result = await self.ask()
        # Report unavailability to the caller.
        self.assertEqual(result["status"], "unavailable")
        # Ensure invalid configuration prevents any provider connection.
        self.client.assert_not_called()

    # Downgrade the review when supposedly different aliases resolve to one reported model version.
    async def test_distinct_aliases_that_resolve_to_one_provider_version_are_marked_partial(self):
        # Give every role the same underlying version along with a valid result.
        with patch.object(council, "_generate", AsyncMock(return_value=(EXCERPT, "same-model-version"))):
            # Run the council using the identical reported versions.
            reply = await self.ask()
        # Label the answer partial because model diversity was lost.
        self.assertEqual(reply["status"], "partial")
        # Preserve the matching model version in the record for each round.
        self.assertTrue(all(r["model_version"] == "same-model-version" for r in reply["rounds"]))
        # Explain the underlying-version limitation in the returned review.
        self.assertIn("same underlying", reply["limitations"][-1])

    # Exercise several ways a model could return an unsupported or malformed finding.
    async def test_unknown_ids_blank_or_mismatched_quotes_and_numeric_rewrites_are_withheld(self):
        # Collect the invalid response fixtures for the validation loop.
        invalid = [
            # Reuse a real quotation under an invented permit ID.
            dict(EXCERPT, citations=[{"id": "P999", "quote": EXCERPT["citations"][0]["quote"]}]),
            # Cite an existing rule with an empty quotation.
            dict(EXCERPT, citations=[{"id": "R1", "quote": ""}]),
            # Attribute an invented approval statement to the real rule.
            dict(EXCERPT, citations=[{"id": "R1", "quote": "This exact address already has city approval."}]),
            # Attempt to overwrite the saved classifier result with an invented percentage.
            dict(EXCERPT, finding="My revised probability is 77%."),
            # Return an evidence claim without its required supporting passage.
            dict(EXCERPT, citations=[]),
            # Supply an invalid citation structure and an unexpected property.
            {"kind": "evidence", "finding": "Invented", "citations": {}, "hidden": True},
            # Finish the set of malformed results.
        ]
        # Run each invalid output through the normal quick-answer validator.
        for output in invalid:
            # Isolate failures by fixture and have the synthetic generator return that output.
            with (
                self.subTest(output=output),
                patch.object(council, "_generate", AsyncMock(return_value=(output, None))),
            ):
                # Request a quick review so rejection can be checked for a single round.
                result = await self.ask(mode="quick")
                # Suppress invalid rounds and citations and disclose that the answer is unavailable.
                self.assertEqual((result["status"], result["rounds"], result["citations"]), ("unavailable", [], []))
                # Ensure the fabricated percentage never appears anywhere in the result.
                self.assertNotIn("77%", json.dumps(result))

    # Preserve the two valid first-round reviews when the challenger cannot finish.
    async def test_failed_challenge_never_progresses_to_chair(self):
        # Fail one council stage deliberately and track whether later, more expensive stages are still called.
        # Supply reviews normally until the challenger is invoked.
        async def generate(client, model, role, context, question, peers):
            # Identify the challenger call in the synthetic provider.
            if role == council.CRITIC:
                # Raise an internal provider error specifically on that round.
                raise RuntimeError("private provider response")
            # Fail the test if the chair is contacted after the challenge fails.
            self.assertNotEqual(role, council.CHAIR)
            # Return valid evidence from either independent reviewer.
            return EXCERPT, None

        # Route the council through the generator that fails on the challenger.
        with patch.object(council, "_generate", side_effect=generate):
            # Capture the partially completed council result.
            result = await self.ask()
        # Expect the completed earlier work to be labeled partial.
        self.assertEqual(result["status"], "partial")
        # Identify the role responsible for the incomplete review.
        self.assertIn("Challenger", result["limitations"][0])
        # Return only the two roles with validated findings.
        self.assertEqual([r["role"] for r in result["rounds"]], [council.ANALYST, council.REVIEWER])
        # Ensure private provider detail is absent from the serialized output.
        self.assertNotIn("private provider response", json.dumps(result))
        # Verify the original proposal survived the failed review intact.
        self.assertEqual(self.snapshot, SNAPSHOT)

    # Exercise chair-only thinking configuration and filtering of marked thought parts.
    async def test_thinking_level_only_sent_on_chair_and_thought_parts_discarded(self):
        # Request a high thinking setting for the chair.
        os.environ["DESK_CHAIR_THINKING_LEVEL"] = "HIGH"
        # Inspect the configuration for each role that may run before or outside adjudication.
        for role in (council.ANALYST, council.REVIEWER, council.CRITIC, council.QUICK):
            # Omit the chair's reasoning configuration from each of these calls.
            self.assertNotIn("thinking_config", council._generation_config(role))
        # Construct the public prediction-shaped payload to recover from the SDK response.
        raw = {"kind": "prediction", "finding": "", "citations": []}
        # Mix a thought-marked part with the deliverable JSON part in one candidate.
        parts = [SimpleNamespace(thought=True, text="internal"), SimpleNamespace(thought=False, text=json.dumps(raw))]
        # Make a synthetic transport with the same nested async method as the SDK.
        transport = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=AsyncMock(
                    return_value=SimpleNamespace(
                        # Place both parts inside the candidate content to exercise response parsing.
                        candidates=[SimpleNamespace(content=SimpleNamespace(parts=parts))],
                        # Finish building the transport returning the mixed candidate.
                    )
                )
            )
        )
        # Run the real generation adapter for a chair call.
        actual = await council._generate(transport, "chair-id", council.CHAIR, {}, "why?", [])
        # Accept only the public JSON payload and the absent model version.
        self.assertEqual(actual, (raw, None))
        # Inspect the actual configuration the adapter passed to the provider.
        config = transport.models.generate_content.await_args.kwargs["config"]
        # Require HIGH for the chair while disabling inclusion of thought parts.
        self.assertEqual(config["thinking_config"], {"thinking_level": "HIGH", "include_thoughts": False})
        # Check the chair's output-token budget.
        self.assertEqual(config["max_output_tokens"], 4096)
        # Remove the configured thinking setting.
        del os.environ["DESK_CHAIR_THINKING_LEVEL"]
        # Verify that an unset chair level leaves thinking configuration unspecified.
        self.assertNotIn("thinking_config", council._generation_config(council.CHAIR))
        # Replace the level with an unsupported spelling.
        os.environ["DESK_CHAIR_THINKING_LEVEL"] = "typo"
        # Return an unavailable council for invalid configuration.
        self.assertEqual((await self.ask())["status"], "unavailable")

    # Verify a stalled generation times out and releases the service for a later question.
    async def test_slow_provider_timeout_and_next_question_recovers(self):
        # Make provider latency exceed the deadline, then check that later questions can still enter.
        # Simulate a provider that cannot complete within the configured question deadline.
        async def delayed(*args):
            # Delay the synthetic response beyond the test timeout.
            await asyncio.sleep(5)
            # Specify the valid finding the slow model would have returned if allowed to finish.
            return EXCERPT, None

        # Give the whole review a short deadline and route it to the delayed provider.
        with patch.object(council, "_generate", side_effect=delayed), patch.object(council, "QUESTION_SECONDS", 0.01):
            # Require unavailability when the deadline passes.
            self.assertEqual((await self.ask())["status"], "unavailable")
        # Supply an immediately successful provider for the next question.
        with patch.object(council, "_generate", AsyncMock(return_value=(EXCERPT, None))):
            # Verify that a new quick review can complete after the prior timeout.
            self.assertEqual((await self.ask(mode="quick"))["status"], "answered")

    # Deny a review before contacting a provider when every local review slot is occupied.
    async def test_local_admission_limit_does_not_spend_another_call(self):
        # Substitute an observable admission semaphore.
        fake_slots = self.enterContext(patch.object(council, "SLOTS"))
        # Make every attempt to acquire a slot fail.
        fake_slots.acquire.return_value = False
        # Attempt a review while capacity is exhausted.
        result = await self.ask()
        # Return an unavailable result at the admission boundary.
        self.assertEqual(result["status"], "unavailable")
        # Explain the local slot shortage in the visible answer.
        self.assertIn("slots", result["answer"])
        # Ensure no provider client was opened for the rejected work.
        self.client.assert_not_called()
        # Never release a slot that the request failed to acquire.
        fake_slots.release.assert_not_called()
