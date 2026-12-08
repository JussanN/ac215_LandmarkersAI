# Describe the boundary and purpose of this test module for readers and test discovery.
"""Contract checks with no model calls or upstream network access."""

# Duplicate the nested saved response so changes remain local to one test.
from copy import deepcopy

# Use events, timeouts and scheduling points to exercise overlapping requests.
import asyncio

# Provide test discovery, lifecycle hooks and assertions.
import unittest

# Replace provider calls or configuration temporarily and record how the service uses them.
from unittest.mock import AsyncMock, patch

# Send HTTP requests through an in-process ASGI or mock transport.
import httpx

# Exercise the same Research Desk entry points used by the browser.
from services.research_desk import app as desk

# Build and store the same immutable analysis snapshots used by the gateway.
from services.research_desk.context import ResultStore, make_snapshot


# Exercise session ownership, saved results and chat through real FastAPI routes.
class GatewayTests(unittest.IsolatedAsyncioTestCase):
    # Build a browser-like client and a fresh in-memory result store for every async test.
    async def asyncSetUp(self):
        # Route HTTP requests directly to the Desk ASGI application.
        transport = httpx.ASGITransport(app=desk.app)
        # Give the test client a persistent cookie jar and close it during cleanup.
        self.client = await self.enterAsyncContext(httpx.AsyncClient(transport=transport, base_url="http://desk.test"))
        # Select demo mode so saving the fixture requires no cloud access.
        self.enterContext(patch.object(desk, "MODE", "demo"))
        # Isolate stored results and chat turns from other tests.
        self.enterContext(patch.object(desk, "store", ResultStore()))
        # Extract only the two fields accepted by the proposal form.
        self.proposal = {k: desk.SAMPLE["request"][k] for k in ("address", "proposed_work")}

    # Submit the canonical King Street proposal and return its saved snapshot.
    async def saved(self):
        # Send the demo proposal through the same POST route as the browser.
        response = await self.client.post("/api/analyze", json=self.proposal)
        # Expect HTTP 200 (successful handling) for response.
        self.assertEqual(response.status_code, 200, response.text)
        # Decode the successfully saved analysis for subsequent result and chat checks.
        return response.json()

    async def test_tls_terminated_gateway_uses_secure_session_cookie(self):
        # GKE forwards HTTP to the pod after terminating HTTPS at the public Gateway.
        with patch.object(desk, "PUBLIC_HTTPS", True):
            response = await self.client.get("/api/config")
        self.assertEqual(response.status_code, 200)
        self.assertIn(f"{desk.COOKIE}_443=", response.headers["set-cookie"])
        self.assertIn("Secure", response.headers["set-cookie"])

    # Check that the saved sample keeps its score precision and both kinds of evidence.
    async def test_sample_source_precision_and_warning_semantics(self):
        # Inspect configuration and the cookie returned when the browser first contacts the Desk.
        config = await self.client.get("/api/config")
        # Look for "HttpOnly" in config headers.set-cookie.
        self.assertIn("HttpOnly", config.headers["set-cookie"])
        # Compare config.mode with the expected value "demo".
        self.assertEqual(config.json()["mode"], "demo")
        # Save the demo so its public fields can be compared with the captured upstream response.
        result = await self.saved()
        # Compare result.probability with the expected value desk.SAMPLE.response.prediction.commission_probability.
        self.assertEqual(result["probability"], desk.SAMPLE["response"]["prediction"]["commission_probability"])
        # Compare result.threshold with the expected value desk.SAMPLE.response.prediction.threshold.
        self.assertEqual(result["threshold"], desk.SAMPLE["response"]["prediction"]["threshold"])
        # Compare result.pathway with the expected value "STAFF".
        self.assertEqual(result["pathway"], "STAFF")
        # Compare id values from result.sources with the expected value ["R1", "P1", "P2"].
        self.assertEqual([x["id"] for x in result["sources"]], ["R1", "P1", "P2"])
        # Look for "§2-14" in result.sources[0].text.
        self.assertIn("§2-14", result["sources"][0]["text"])
        # Compare result.sources[1].title with the expected value "Permit LPC-22-11943".
        self.assertEqual(result["sources"][1]["title"], "Permit LPC-22-11943")
        # Compare result.component_status.report with the expected value "generated".
        self.assertEqual(result["component_status"]["report"], "generated")

    # Verify that the computed comparison and the chat citation list derive from the same proposal.
    async def test_saved_comparisons_and_chat_share_the_same_evidence(self):
        # Start with a session-owned result from the canonical sample.
        result = await self.saved()
        # Track any attempt to invoke model-backed chat for a local comparison question.
        provider = self.enterContext(patch.object(desk.council, "answer_question", AsyncMock()))
        retrieved = [source["id"] for source in result["sources"] if source["kind"] == "permit"]
        self.assertEqual([card["id"] for card in result["comparison"]["cards"]], retrieved)
        for mode, question in (
            ("quick", "Which permits were retrieved for this proposal?"),
            ("council", "Which precedents support this proposal?"),
        ):
            with self.subTest(mode=mode):
                response = await self.client.post(
                    "/api/chat",
                    json={
                        "analysis_id": result["analysis_id"],
                        "question": question,
                        "mode": mode,
                    },
                )
                self.assertEqual(response.status_code, 200, response.text)
                answer = response.json()
                self.assertEqual(answer["answer_origin"], "precedent_comparison")
                self.assertEqual([item["id"] for item in answer["citations"]], retrieved)
                self.assertEqual(answer["source_links"], [])
                self.assertNotIn("Walton", answer["answer"])
                self.assertTrue(answer["turn_id"])
        # Compare the body returned by GET "/api/results/" + result["analysis_id"] with the expected value result.
        self.assertEqual((await self.client.get("/api/results/" + result["analysis_id"])).json(), result)
        # Verify the provider was never invoked in this path.
        provider.assert_not_awaited()

    async def test_live_door_chat_uses_its_own_result_and_handles_missing_permits(self):
        self.enterContext(patch.object(desk, "MODE", "live"))
        upstream = self.enterContext(patch.object(desk, "fetch_analysis", AsyncMock()))
        provider = self.enterContext(patch.object(desk.council, "answer_question", AsyncMock()))
        work = "Replace the historic main entrance door"
        address = "420 West 45th Street, New York, NY"
        # A real retrieved record can mention the same street as an archived illustration.
        evidence = {
            "rules": "A rule excerpt.",
            "permits": "Docket Number: LIVE-01\nAddress: 249 Church Street\nWork Type: Door repair",
        }
        saved = []
        for scope, status, records in [
            (work + ".", "available", evidence),
            (work + " on the front facade.", "partial", {"rules": "A rule excerpt."}),
            (work + " on the front facade.", "unavailable", evidence),
        ]:
            upstream.return_value = {
                "prediction": {},
                "retrieved_evidence": records,
                "component_status": {"retrieval": status},
            }
            response = await self.client.post("/api/analyze", json={"address": address, "proposed_work": scope})
            self.assertEqual(response.status_code, 200, response.text)
            saved.append(response.json())

        # Revisit the first analysis after submitting the others to catch stale or cross-result cards.
        for result, expected_ids in zip(saved, (["P1"], [], [])):
            self.assertEqual([card["id"] for card in result["comparison"]["cards"]], expected_ids)
            for mode in ("quick", "council"):
                response = await self.client.post(
                    "/api/chat",
                    json={
                        "analysis_id": result["analysis_id"],
                        "question": "Which permits were retrieved for this proposal?",
                        "mode": mode,
                    },
                )
                self.assertEqual(response.status_code, 200, response.text)
                reply = response.json()
                self.assertEqual([citation["id"] for citation in reply["citations"]], expected_ids)
                self.assertEqual(reply["status"], "answered" if expected_ids else "insufficient_context")
                self.assertIn(result["comparison"]["summary"], reply["answer"])
                self.assertEqual("LIVE-01" in reply["answer"], bool(expected_ids))
                self.assertEqual(reply["source_links"], [])
        self.assertIn("No permit excerpts", saved[1]["comparison"]["summary"])
        self.assertIn("unavailable", saved[2]["comparison"]["summary"])
        provider.assert_not_awaited()

    # Load the historical page and data in live mode without a new proposal.
    async def test_archived_example_opens_without_a_live_prediction(self):
        # Enable live routing for this archive-only test.
        self.enterContext(patch.object(desk, "MODE", "live"))
        # Record any unexpected attempt to submit a live prediction.
        upstream = self.enterContext(patch.object(desk, "fetch_analysis", AsyncMock()))
        # Load the HTML view for the historical Walton example.
        page = await self.client.get("/precedent-example")
        # Expect HTTP 200 (successful handling) for page.
        self.assertEqual(page.status_code, 200)
        # Look for "precedent-example.js" in page text.
        self.assertIn("precedent-example.js", page.text)
        # Request the JSON used to populate the historical case.
        response = await self.client.get("/api/examples/walton")
        # Expect HTTP 200 (successful handling) for response.
        self.assertEqual(response.status_code, 200)
        # Inspect the docket data independently of the page template.
        example = response.json()
        # Compare archive example.cards[0].id with the expected value "LPC-19-26494".
        self.assertEqual(example["cards"][0]["id"], "LPC-19-26494")
        # Ensure archive example omits "probability".
        self.assertNotIn("probability", example)
        self.assertEqual(len(example["cards"]), 1)
        gallery = await self.client.get("/api/examples")
        self.assertEqual(gallery.status_code, 200)
        self.assertEqual([card["id"] for card in gallery.json()["cards"]], ["LPC-19-26494", "ARCHIVE-DOOR"])
        self.assertNotIn("probability", gallery.json())
        # Verify the upstream was never invoked in this path.
        upstream.assert_not_awaited()

    # Demo edits cannot reuse sample as new prediction.
    async def test_demo_edits_cannot_reuse_sample_as_new_prediction(self):
        # Change each input in turn so demo mode cannot pass a saved sample off as new work.
        for field in ("address", "proposed_work"):
            # Submit the canonical proposal with just the field under test replaced.
            reply = await self.client.post("/api/analyze", json={**self.proposal, field: "a changed proposal"})
            # Expect HTTP 422 (validation failure) for reply.
            self.assertEqual(reply.status_code, 422)
        # Check that desk.store.records is empty or false.
        self.assertFalse(desk.store.records)

    # Cross session reads and chats fail.
    async def test_cross_session_reads_and_chats_fail(self):
        # Save an analysis under the initiating client's cookie.
        context = await self.saved()
        # Open a second client with a separate cookie jar on the same host.
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=desk.app), base_url="http://desk.test"
        ) as outsider:
            # Try to read the original client's saved proposal.
            result = await outsider.get("/api/results/" + context["analysis_id"])
            # Try to ask a question about the same proposal from the foreign session.
            chat = await outsider.post(
                "/api/chat", json={"analysis_id": context["analysis_id"], "question": "Explain."}
            )
            # Both read and chat should conceal whether another session owns this result.
            self.assertEqual([result.status_code, chat.status_code], [404, 404])
        # Select the cookie for the default HTTP port used by the test client.
        cookie = f"{desk.COOKIE}_80"
        # Preserve the nonce but replace its signature to exercise integrity validation.
        forged = self.client.cookies.get(cookie).split(".")[0] + "." + "0" * 64
        # Remove the valid cookie before testing the tampered value.
        self.client.cookies.clear()
        # Put the tampered value in the client's cookie jar.
        self.client.cookies.set(cookie, forged)
        # Repeat the protected lookup with that invalid signature.
        reply = await self.client.get("/api/results/" + context["analysis_id"])
        # Expect HTTP 404 (an inaccessible result or turn) for reply.
        self.assertEqual(reply.status_code, 404)
        # Ensure reply headers omits "set-cookie".
        self.assertNotIn("set-cookie", reply.headers)

    async def test_restart_discards_old_result_and_allows_new_analysis(self):
        previous = await self.saved()
        with (
            patch.object(desk, "store", ResultStore()),
            patch.object(desk, "SESSION_SECRET", b"new-process-signing-key"),
        ):
            old = await self.client.get("/api/results/" + previous["analysis_id"])
            self.assertEqual(old.status_code, 404)
            self.assertIn("Run the analysis again", old.json()["detail"])
            self.client.cookies.clear()
            current = await self.saved()
            self.assertNotEqual(current["analysis_id"], previous["analysis_id"])
            available = await self.client.get("/api/results/" + current["analysis_id"])
            self.assertEqual(available.status_code, 200)

    # Check the paths that may create a session, then verify the browser can echo its cookie.
    async def test_only_successful_session_bootstrap_sets_cookie(self):
        # Exercise a normal page and an asset before the session is established.
        for path, status in (
            ("/", 200),
            ("/assets/common.js", 200),
            # Include popup navigation and a failed result lookup among the passive requests.
            ("/chat-window", 200),
            ("/api/results/missing", 404),
        ):
            # Issue the request from a client that has yet to bootstrap a session.
            response = await self.client.get(path)
            # Compare HTTP status for response with the expected value status.
            self.assertEqual(response.status_code, status, path)
            # Ensure response headers omits "set-cookie".
            self.assertNotIn("set-cookie", response.headers, path)

        # Submit an empty proposal to trigger validation before any session is established.
        failed = await self.client.post("/api/analyze", json={})
        # Expect HTTP 422 (validation failure) for failed.
        self.assertEqual(failed.status_code, 422)
        # Ensure failed headers omits "set-cookie".
        self.assertNotIn("set-cookie", failed.headers)
        # Request settings once so the client receives its new session cookie.
        first = await self.client.get("/api/config")
        # Check that first response.session_ready is exactly false.
        self.assertIs(first.json()["session_ready"], False)
        # Look for f"{desk.COOKIE}_80=" in first response headers.set-cookie.
        self.assertIn(f"{desk.COOKIE}_80=", first.headers["set-cookie"])
        # Repeat the settings request to verify the same client sends the cookie back.
        confirmed = await self.client.get("/api/config")
        # Check that confirmed.session_ready is exactly true.
        self.assertIs(confirmed.json()["session_ready"], True)
        # Ensure confirmed headers omits "set-cookie".
        self.assertNotIn("set-cookie", confirmed.headers)

    # Exercise the browser case in which two desk instances share a cookie jar.
    # Reproduce a live and a demo Desk sharing a browser across two local ports.
    async def test_two_desks_share_browser_cookie_jar_without_losing_results(self):
        # Use the live UI's normal loopback origin.
        live = "http://127.0.0.1:18100"
        # Point the second instance at the demo port on the same host.
        demo = "http://127.0.0.1:18110"
        # Save the first analysis with a direct POST before any explicit bootstrap.
        first = await self.client.post(live + "/api/analyze", json=self.proposal)
        # Expect HTTP 200 (successful handling) for first response.
        self.assertEqual(first.status_code, 200, first.text)
        # Look for f"{desk.COOKIE}_18100=" in first response headers.set-cookie.
        self.assertIn(f"{desk.COOKIE}_18100=", first.headers["set-cookie"])
        # Remember the live cookie so a later demo handshake cannot replace it unnoticed.
        live_cookie = self.client.cookies.get(f"{desk.COOKIE}_18100")
        # Give the demo instance its own signing key and store, as in two distinct processes.
        with (
            patch.object(desk, "SESSION_SECRET", b"separate-demo-signing-key"),
            patch.object(desk, "store", ResultStore()),
        ):
            # Bootstrap the same client on the demo port.
            bootstrap = await self.client.get(demo + "/api/config")
            # Check that bootstrap.session_ready is exactly false.
            self.assertIs(bootstrap.json()["session_ready"], False)
            # Verify that its new demo cookie can be echoed independently.
            confirmed = await self.client.get(demo + "/api/config")
            # Check that confirmed.session_ready is exactly true.
            self.assertIs(confirmed.json()["session_ready"], True)
            # Save an analysis owned by the separate demo instance.
            second = await self.client.post(demo + "/api/analyze", json=self.proposal)
            # Expect HTTP 200 (successful handling) for second response.
            self.assertEqual(second.status_code, 200, second.text)
            # Fetch the second result from the demo instance's store.
            result = await self.client.get(demo + "/api/results/" + second.json()["analysis_id"])
            # Compare result with the expected value second response.
            self.assertEqual(result.json(), second.json())
        # Compare self.client.cookies.get(f"{desk.COOKIE}_18100") with the expected value live_cookie.
        self.assertEqual(self.client.cookies.get(f"{desk.COOKIE}_18100"), live_cookie)
        # Check that the body returned by GET live + "/api/config".session_ready is exactly true.
        self.assertIs((await self.client.get(live + "/api/config")).json()["session_ready"], True)
        # Reopen the original result after leaving the second instance.
        result = await self.client.get(live + "/api/results/" + first.json()["analysis_id"])
        # Compare result with the expected value first response.
        self.assertEqual(result.json(), first.json())

    # Sessions keep two results addressable and chat gets original.
    async def test_sessions_keep_two_results_addressable_and_chat_gets_original(self):
        # Use the live branch of proposal handling while keeping all upstream data local.
        self.enterContext(patch.object(desk, "MODE", "live"))
        # Return the captured sample response for each submitted proposal.
        upstream = self.enterContext(
            patch.object(desk, "fetch_analysis", AsyncMock(return_value=desk.SAMPLE["response"]))
        )
        # Save one analysis and retain its identifier.
        a = await self.saved()
        # Change the work at the same address and obtain a second result.
        second = await self.client.post("/api/analyze", json={**self.proposal, "proposed_work": "Repair roof"})
        # Decode the second result so both identifiers can be tested independently.
        b = second.json()
        # Require distinct values for first proposal.analysis_id and second proposal.analysis_id.
        self.assertNotEqual(a["analysis_id"], b["analysis_id"])
        # Capture the context the Desk actually passes to the chat provider.
        provider = self.enterContext(
            patch.object(desk.council, "answer_question", AsyncMock(return_value={"answer": "Example"}))
        )
        # Explicitly target the first analysis after the second has been saved.
        ask = {"analysis_id": a["analysis_id"], "question": "Which evidence?", "mode": "quick"}
        # Ask a quick question about that original result.
        reply = await self.client.post("/api/chat", json=ask)
        # Compare reply.analysis_id with the expected value first proposal.analysis_id.
        self.assertEqual(reply.json()["analysis_id"], a["analysis_id"])
        # Unpack the provider arguments to inspect the bound snapshot and review mode.
        bound, question, mode, demo = provider.await_args.args
        # Compare (bound, question, mode, demo) with the expected value ({**a,
        # "history": []}, "Which evidence?", "quick", False).
        self.assertEqual((bound, question, mode, demo), ({**a, "history": []}, "Which evidence?", "quick", False))
        # Compare number of async invocations of upstream with the expected value 2.
        self.assertEqual(upstream.await_count, 2)
        # Expect HTTP 422 (validation failure) for the body returned by POST "/api/chat".
        self.assertEqual((await self.client.post("/api/chat", json={**ask, "probability": 0.99})).status_code, 422)
        # Reject a caller attempting to include its own probability in the chat payload.
        self.assertEqual(
            (await self.client.get("/api/results/" + b["analysis_id"])).json()["proposed_work"], "Repair roof"
        )

    # Followups have three accepted pairs and leave result immutable.
    async def test_followups_have_three_accepted_pairs_and_leave_result_immutable(self):
        # Use one saved proposal throughout the conversation.
        result = await self.saved()
        # Capture exactly which bounded histories reach the model.
        snapshots = []

        # Record the server-provided history seen by each follow-up question.
        # Return controlled statuses for consecutive follow-up questions.
        async def answer(context, question, *args):
            # Keep the effective context passed by the Desk for this turn.
            snapshots.append(context)
            # Echo the question in the answer so each recorded history pair can be identified.
            return {
                "answer": question + " response",
                "status": {
                    # Map three special questions to abstained, failed and partially completed reviews.
                    "unknown": "insufficient_context",
                    "failure": "unavailable",
                    "interrupted": "partial",
                    # Treat the remaining questions as successfully answered turns.
                }.get(question, "answered"),
            }

        # Run all chat requests through this deterministic reviewer.
        self.enterContext(patch.object(desk.council, "answer_question", answer))
        # Start with no previous turn to establish a new conversation.
        previous = None
        # Exercise enough successful and degraded turns to exceed the history limit.
        for question in ("first", "second", "third", "fourth", "unknown", "failure", "interrupted"):
            # Submit the next question as a real HTTP chat request.
            reply = await self.client.post(
                "/api/chat",
                json={
                    # Send the saved result ID and the last accepted conversation turn together.
                    "analysis_id": result["analysis_id"],
                    "question": question,
                    "previous_turn_id": previous,
                    # Retain the server's reply so the returned turn ID can drive the next question.
                },
            )
            # Expect HTTP 200 (successful handling) for reply.
            self.assertEqual(reply.status_code, 200)
            # Read the continuation token issued for this answer.
            next_turn = reply.json()["turn_id"]
            # Inspect the cases that failed to produce a usable completed exchange.
            if question in ("failure", "interrupted"):
                # Expect next_turn to be absent (None).
                self.assertIsNone(next_turn)
            # Handle cases that produced a valid continuation handle.
            else:
                # Require a truthy value for next_turn.
                self.assertTrue(next_turn)
                # Use that accepted turn as the parent for the following question.
                previous = next_turn
        # Inspect the history that reached the provider on the last request.
        self.assertEqual(
            snapshots[-1]["history"],
            [
                # Expect exactly the last three accepted question-answer pairs, including the explicit abstention.
                {"question": q, "answer": q + " response"}
                for q in ("third", "fourth", "unknown")
                # Complete the history comparison before checking the underlying saved proposal.
            ],
        )
        # Compare the body returned by GET "/api/results/" + result["analysis_id"] with the expected value result.
        self.assertEqual((await self.client.get("/api/results/" + result["analysis_id"])).json(), result)

    # Turn ids are scoped to analysis session and capacity.
    async def test_turn_ids_are_scoped_to_analysis_session_and_capacity(self):
        # Limit retained conversation turns to one so eviction can be tested without delay.
        self.enterContext(patch.object(desk, "store", ResultStore(turn_capacity=1)))
        # Save two independent proposals in the same browser session.
        a, b = await self.saved(), await self.saved()

        # Issue a chat request for any supplied client, proposal and optional parent turn.
        async def ask(client, result, turn=None):
            # Ask about a rule from the selected analysis.
            return await client.post(
                "/api/chat",
                json={
                    "analysis_id": result["analysis_id"],
                    "question": "Which rule?",
                    # Include the requested parent turn so the Desk can check its ownership.
                    "previous_turn_id": turn,
                },
            )

        # Obtain the first continuation token from proposal A.
        old = (await ask(self.client, a)).json()["turn_id"]
        # Expect HTTP 404 (an inaccessible result or turn) for ask(self.client, b, old).
        self.assertEqual((await ask(self.client, b, old)).status_code, 404)
        # Switch to another browser session and test whether it can reuse that token.
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=desk.app), base_url="http://desk.test") as other:
            # Create a result owned by the other session to distinguish result ownership from turn ownership.
            foreign = (await other.post("/api/analyze", json=self.proposal)).json()
            # Expect HTTP 404 (an inaccessible result or turn) for ask(other, a, old).
            self.assertEqual((await ask(other, a, old)).status_code, 404)
            # Expect HTTP 404 (an inaccessible result or turn) for ask(other, foreign, old).
            self.assertEqual((await ask(other, foreign, old)).status_code, 404)
        # Advance the original conversation and retain the one remaining valid token.
        keep = (await ask(self.client, a, old)).json()["turn_id"]
        # Require a truthy value for keep.
        self.assertTrue(keep)
        # Expect HTTP 404 (an inaccessible result or turn) for ask(self.client, a, old).
        self.assertEqual((await ask(self.client, a, old)).status_code, 404)
        # Expect HTTP 200 (successful handling) for ask(self.client, a, keep).
        self.assertEqual((await ask(self.client, a, keep)).status_code, 200)

    # Concurrent siblings branch and fresh questions are independent.
    async def test_concurrent_siblings_branch_and_fresh_questions_are_independent(self):
        # Create one saved proposal shared by all branches in the concurrency test.
        result = await self.saved()
        # Collect the history supplied to each question by its label.
        histories = {}

        # Make a reviewer that records only the question ancestry for each request.
        async def answer(context, question, *args):
            # Extract just the earlier question labels from the received context.
            histories[question] = [pair["question"] for pair in context["history"]]
            # Yield control so both sibling requests can overlap.
            await asyncio.sleep(0)
            # Mark this synthetic answer accepted so child turns can follow it.
            return {"answer": question, "status": "answered"}

        # Replace chat generation with the history-recording reviewer.
        self.enterContext(patch.object(desk.council, "answer_question", answer))

        # Send a follow-up and return the handle for its next child.
        async def ask(question, parent=None):
            # Use the shared proposal ID for all branches.
            return (
                await self.client.post(
                    "/api/chat",
                    json={
                        "analysis_id": result["analysis_id"],
                        # Select the parent explicitly and extract the newly created continuation handle.
                        "question": question,
                        "previous_turn_id": parent,
                    },
                )
            ).json()["turn_id"]

        # Create the common parent for two siblings.
        root = await ask("root")
        # Start both sibling requests before awaiting either result.
        left, right = await asyncio.gather(ask("left", root), ask("right", root))
        # In parallel, extend each sibling and start an unrelated root question.
        await asyncio.gather(ask("one", left), ask("two", right), ask("independent"))
        # Verify that both siblings inherit only the common parent.
        self.assertEqual(
            histories,
            {
                "root": [],
                "left": ["root"],
                "right": ["root"],
                # Verify that each descendant inherits its own path and the fresh conversation starts empty.
                "one": ["root", "left"],
                "two": ["root", "right"],
                "independent": [],
            },
        )

    # Expired result rejects pending turn.
    async def test_expired_result_rejects_pending_turn(self):
        # Supply a controllable clock so time can advance during a review.
        now = [0]
        # Use a ten-unit expiry with the controllable clock.
        self.enterContext(patch.object(desk, "store", ResultStore(ttl=10, clock=lambda: now[0])))
        # Save the result while it is still valid.
        result = await self.saved()

        # Pause an in-flight answer so the result can expire before the turn is committed.
        # Simulate a provider finishing only after the stored result has expired.
        async def answer(*args):
            # Move past the configured expiry inside the answer operation.
            now[0] = 11
            # Return an otherwise successful late reply.
            return {"answer": "too late", "status": "answered"}

        # Run the expiration-during-review scenario through this fake provider.
        self.enterContext(patch.object(desk.council, "answer_question", answer))
        # Submit the request while its saved result is still present.
        reply = await self.client.post("/api/chat", json={"analysis_id": result["analysis_id"], "question": "Explain"})
        # Expect HTTP 404 (an inaccessible result or turn) for reply.
        self.assertEqual(reply.status_code, 404)
        # Check that desk.store.records is empty or false.
        self.assertFalse(desk.store.records)

    # Provider error preserves analysis and excludes provider secrets.
    async def test_provider_error_preserves_analysis_and_excludes_provider_secrets(self):
        # Keep the original result for comparison after a provider outage.
        context = await self.saved()
        # Raise an internal provider error containing a synthetic private detail.
        self.enterContext(
            patch.object(desk.council, "answer_question", AsyncMock(side_effect=RuntimeError("private provider text")))
        )
        # Ask a question that routes through the failing provider.
        reply = await self.client.post("/api/chat", json={"analysis_id": context["analysis_id"], "question": "Explain"})
        # Expect HTTP 503 (temporary service failure) for reply.
        self.assertEqual(reply.status_code, 503)
        # Ensure reply text omits "private provider".
        self.assertNotIn("private provider", reply.text)
        # Compare the body returned by GET "/api/results/" + context["analysis_id"] with the expected value context.
        self.assertEqual((await self.client.get("/api/results/" + context["analysis_id"])).json(), context)

    # Live upstream payload and unavailable predictor.
    async def test_live_upstream_payload_and_unavailable_predictor(self):
        # Exercise the live upstream request adapter.
        self.enterContext(patch.object(desk, "MODE", "live"))
        # Collect the exact body and route sent to the upstream service.
        captured = []

        # Return a partial upstream analysis with a rule but no usable classifier result.
        def respond(request):
            # Encode and decode the JSON exchanged across the service boundary.
            import json

            # Record the route and decoded proposal sent by the Desk.
            captured.append((request.url.path, json.loads(request.content)))
            # Return HTTP success with component-level failure information in its JSON.
            return httpx.Response(
                200,
                json={
                    # Report a failed prediction while starting the list of retrieved rule matches.
                    "prediction": {"error": "failed"},
                    "retrieved_evidence": {
                        "matches": {
                            "rule": [
                                # Include an upstream rule identifier, excerpt and source title to preserve.
                                {"id": "rule-123", "document": "One rule", "metadata": {"source": "Title 63"}}
                                # Close the matched-rule list and its evidence containers.
                            ]
                        }
                    },
                    # State the availability of prediction, retrieval and report independently.
                    "component_status": {"prediction": "unavailable", "retrieval": "partial", "report": "skipped"},
                    # Include the upstream warning that explains the missing score to the UI.
                    "warnings": ["PREDICTION_UNAVAILABLE"],
                    # Finish the partial upstream response.
                },
            )

        # Direct the async client's HTTP calls to the controlled responder.
        upstream = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        # Make the gateway use this in-process upstream client.
        self.enterContext(patch.object(desk.httpx, "AsyncClient", return_value=upstream))
        # Save the partial result through the normal proposal endpoint.
        result = await self.saved()
        # Compare captured with the expected value [("/analyze", self.proposal)].
        self.assertEqual(captured, [("/analyze", self.proposal)])
        # Expect result.probability to be absent (None).
        self.assertIsNone(result["probability"])
        # Expect result.pathway to be absent (None).
        self.assertIsNone(result["pathway"])
        # Compare result.sources[0].upstream_id with the expected value "rule-123".
        self.assertEqual(result["sources"][0]["upstream_id"], "rule-123")
        # Compare result.component_status with the expected value {"prediction":
        # "unavailable", "retrieval": "partial", "report": "skipped"}.
        self.assertEqual(
            result["component_status"], {"prediction": "unavailable", "retrieval": "partial", "report": "skipped"}
        )

    # Live error and malformed responses.
    async def test_live_error_and_malformed_responses(self):
        # Select the live error-handling path while using a synthetic upstream server.
        self.enterContext(patch.object(desk, "MODE", "live"))
        # Pair each failure shape with its expected gateway HTTP status.
        for kind, status in [("timeout", 504), ("upstream-error", 502), ("bad-shape", 502), ("bad-json", 502)]:
            # Supply the malformed or failing response for this case.
            def respond(request):
                # Exercise a read deadline exceeded in the upstream client.
                if kind == "timeout":
                    # Raise an HTTP timeout whose internal detail should stay out of the UI.
                    raise httpx.ReadTimeout("private upstream details")
                # Exercise an upstream server failure.
                if kind == "upstream-error":
                    # Supply a 500 with synthetic internal text that the public response should omit.
                    return httpx.Response(500, text="private upstream details")
                # Exercise a 200 response containing invalid JSON bytes.
                if kind == "bad-json":
                    # Return deliberately incomplete JSON so decoding fails.
                    return httpx.Response(200, content=b"incomplete")
                # Return valid JSON of the wrong type to exercise structural validation.
                return httpx.Response(200, json=[])

            # Bind the current failure responder to an async test client.
            upstream = httpx.AsyncClient(transport=httpx.MockTransport(respond))
            # Install that client just for this iteration.
            with patch.object(desk.httpx, "AsyncClient", return_value=upstream):
                # Send an otherwise valid proposal so only the upstream response varies.
                reply = await self.client.post("/api/analyze", json=self.proposal)
            # Compare HTTP status for reply with the expected value status.
            self.assertEqual(reply.status_code, status, kind)
            # Ensure reply text omits "private upstream".
            self.assertNotIn("private upstream", reply.text)
        # Check that desk.store.records is empty or false.
        self.assertFalse(desk.store.records)


# Exercise snapshot integrity, expiration and normalization directly at the storage boundary.
class ContextTests(unittest.TestCase):
    # Expiry capacity and snapshot immutability.
    def test_expiry_capacity_and_snapshot_immutability(self):
        # Start a test clock at a stable instant.
        now = [100]
        # Allow only two results and set a fixed lifetime to exercise both eviction mechanisms.
        store = ResultStore(2, 30, clock=lambda: now[0])
        # Save a mutable value owned by the first session.
        first = store.save("A", {"value": [1]})
        # Mutate the returned copy to test that stored snapshot data is isolated.
        first["value"].append(2)
        # Compare store.load("A", first["analysis_id"]).value with the expected value [1].
        self.assertEqual(store.load("A", first["analysis_id"])["value"], [1])
        # Fill the second storage slot with a different owner.
        second = store.save("B", {})
        # Exceed capacity with a third result so the oldest can be evicted.
        store.save("C", {})
        # Expect store.load("A", first["analysis_id"]) to be absent (None).
        self.assertIsNone(store.load("A", first["analysis_id"]))
        # Advance exactly to the second result's expiry.
        now[0] = 130
        # Expect store.load("B", second["analysis_id"]) to be absent (None).
        self.assertIsNone(store.load("B", second["analysis_id"]))

    # Zero probability is valid and fallback zero threshold is unknown.
    def test_zero_probability_is_valid_and_fallback_zero_threshold_is_unknown(self):
        # Clone the stored response before modifying its classifier values.
        raw = deepcopy(desk.SAMPLE["response"])
        # Set both the probability and threshold to zero to exercise their distinct meanings.
        raw["prediction"].update(commission_probability=0, threshold=0)
        # Normalize the response as a new snapshot.
        result = make_snapshot("sample", "sample", raw)
        # Compare result.probability with the expected value 0.
        self.assertEqual(result["probability"], 0)
        # Expect result.threshold to be absent (None).
        self.assertIsNone(result["threshold"])
        # Require a truthy value for result.warnings.
        self.assertTrue(result["warnings"])
        # Exercise invalid probability types, non-finite numbers and an out-of-range score.
        for invalid in (True, "0", float("nan"), 2):
            # Put the next invalid score into the synthetic upstream response.
            raw["prediction"]["commission_probability"] = invalid
            # Rebuild the snapshot so its guarded pathway and probability can be inspected.
            result = make_snapshot("sample", "sample", raw)
            # Expect result.pathway to be absent (None).
            self.assertIsNone(result["pathway"])
            # Expect result.probability to be absent (None).
            self.assertIsNone(result["probability"])

    # Unavailable evidence and generation do not create citations.
    def test_unavailable_evidence_and_generation_do_not_create_citations(self):
        # Normalize a response containing failure messages in place of usable content.
        result = make_snapshot(
            "address",
            "work",
            {
                # Give the parser familiar no-evidence markers in both RAG fields.
                "prediction": {},
                "retrieved_evidence": {"rules": "N/A", "permits": "No permits found."},
                # Mark retrieval and generation failed despite the presence of a textual status message.
                "report": "RAG service offline.",
                "component_status": {"retrieval": "unavailable", "report": "failed"},
                # Finish the failure fixture and capture the resulting snapshot.
            },
        )
        # Check that result.sources is empty for this case.
        self.assertEqual(result["sources"], [])
        # Expect result.report to be absent (None).
        self.assertIsNone(result["report"])


# Support running this module directly as well as through unittest discovery.
if __name__ == "__main__":
    # Discover the test methods in this module and report any contract failures.
    unittest.main()
