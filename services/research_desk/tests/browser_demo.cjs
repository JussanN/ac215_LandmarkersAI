/* Start the demo server before running this real-browser acceptance test. */
// Run the Node-based browser suite in strict mode.
'use strict';

// Use strict Node assertions to check API payloads and UI observations.
const assert = require('node:assert/strict');
// Drive an actual Chromium browser through Playwright.
const { chromium } = require('playwright');

// Select the configured running Desk or the local default URL.
const base = new URL(process.env.DESK_BASE_URL || 'http://127.0.0.1:18100');
// Build each target URL relative to the chosen Desk host.
const url = (path) => new URL(path, base).href;
// Match network responses by URL path independently of the port.
const at = (res, path) => new URL(res.url()).pathname === path;
// Limit ordinary Playwright waits to twelve seconds.
const TIMEOUT = 12000;

// Submit the real demo form, capture its server result, and wait for chat to unlock.
async function analyze(page) {
  // Register the analyze response listener before clicking.
  const response = page.waitForResponse((res) =>
    // Require the matching endpoint and POST method to ignore unrelated requests.
    at(res, '/api/analyze') && res.request().method() === 'POST');
  // Submit using the same button as a user.
  await page.locator('#analyze').click();
  // Wait for the captured analyze request to finish.
  const http = await response;
  // Fail with the HTTP response body when analysis does not return 200.
  assert.equal(http.status(), 200, await http.text());
  // Decode the saved snapshot returned for this test proposal.
  const result = await http.json();
  // Require the server-issued result ID used by the chat.
  assert.ok(result.analysis_id, 'analysis_id missing from analysis response');
  // Wait until the main page actually enables its chat button.
  await page.waitForFunction(() => !document.querySelector('#chat-open').disabled);
  // Return this exact result for ID and citation comparisons.
  return result;
// Finish the helper that returns a newly submitted analysis.
}

// Wait until a chat has acquired its session-owned result.
async function waitChatReady(frame) {
  // Use availability of the free-text field as the readiness signal.
  await frame.locator('#question:enabled').waitFor();
// Finish waiting for the linked chat controls to accept input.
}

// Exercise a quick suggested question followed by a free-text council turn.
async function checkAnswers(chat, initialResult) {
  // Ensure the popup has bound to a proposal before sending anything.
  await waitChatReady(chat);
  // Select the single-answer mode.
  await chat.locator('#mode').selectOption('quick');
  // Start listening for the first chat HTTP response.
  const firstAnswer = chat.waitForResponse((res) => at(res, '/api/chat'));
  // Submit the first suggested question.
  await chat.locator('button[data-question]').first().click();
  // Capture its completed request for verification.
  let http = await firstAnswer;
  // Verify a successful HTTP response.
  assert.equal(http.status(), 200);
  // Decode the quick-answer payload.
  const quick = await http.json();
  // Match the reply to this test's initial proposal.
  assert.equal(quick.analysis_id, initialResult.analysis_id);
  // Require a nonempty answer.
  assert.ok(quick.answer);
  // Require a server-issued continuation handle for the next question.
  assert.ok(quick.turn_id, 'answered turn must return a follow-up handle');
  // Wait for the actual answer text inside an assistant card.
  await chat.locator('.assistant-turn').filter({ hasText: quick.answer }).waitFor();

  // Switch the same linked conversation to council mode.
  await chat.locator('#mode').selectOption('council');
  // Use a free-text question that asks for source evidence.
  const question = 'Which sources support this analysis?';
  // Enter it in the chat composer.
  await chat.locator('#question').fill(question);
  // Register the council response listener before submitting.
  const councilAnswer = chat.waitForResponse((res) => at(res, '/api/chat'));
  // Submit the typed question.
  await chat.locator('#send').click();
  // Wait until the council response arrives.
  http = await councilAnswer;
  // Require a successful council HTTP status.
  assert.equal(http.status(), 200);
  // Verify that the second request referenced the quick answer's turn ID.
  assert.equal(http.request().postDataJSON().previous_turn_id, quick.turn_id,
    // Explain a failure to link the follow-up to the same conversation.
    'the second question must follow the first answer in the same result');
  // Read the structured council response.
  const council = await http.json();
  // Confirm the council used the original saved analysis.
  assert.equal(council.analysis_id, initialResult.analysis_id);
  // Require all four scripted review rounds in demo mode.
  assert.equal(council.rounds.length, 4, 'demo must label the four council rounds');
  // Wait for the council's actual answer to appear on screen.
  await chat.locator('.assistant-turn').filter({ hasText: council.answer }).waitFor();
  // Verify at least four round elements were rendered in the browser.
  assert.ok(await chat.locator('.council-round').count() >= 4);
  // Require citations answering the source question.
  assert.ok(council.citations.length, 'source question should cite saved evidence');
  // Check the provenance of each cited quote.
  for (const citation of council.citations) {
    // Locate the citation ID in the initial proposal's saved source list.
    const source = initialResult.sources.find((x) => x.id === citation.id);
    // Require the exact quoted text to occur in that specific source.
    assert.ok(source && source.text.includes(citation.quote), 'quote must occur in the same analysis');
  // Finish verifying that each council citation belongs to the original result.
  }
// Finish the Quick Answer and Research Council acceptance checks.
}

// Compare the main page's precedents with the chat's response for the same result.
async function checkPrecedentComparison(main, chat, initialResult) {
  // Locate the main proposal's comparison panel.
  const panel = main.locator('#precedents');
  // Require the panel to be visible.
  assert.ok(await panel.isVisible());
  const cards = initialResult.comparison.cards;
  const permits = initialResult.sources.filter((source) => source.kind === 'permit');
  assert.ok(permits.length, 'the 17 King Street sample should include permit evidence');
  assert.deepEqual(cards.map((card) => card.id), permits.map((source) => source.id));
  assert.deepEqual(await panel.locator('.record-card summary strong').allTextContents(), cards.map((card) => card.title));
  await panel.getByText(initialResult.comparison.summary, { exact: true }).waitFor();

  // Both chat modes should identify precisely the permits shown on the proposal.
  for (const mode of ['quick', 'council']) {
    await chat.locator('#mode').selectOption(mode);
    const response = chat.waitForResponse((res) => at(res, '/api/chat'));
    if (mode === 'quick') {
      await chat.getByRole('button', { name: 'Compare precedents' }).click();
    } else {
      await chat.locator('#question').fill('Which permits were retrieved for this proposal?');
      await chat.locator('#send').click();
    }
    const http = await response;
    assert.equal(http.status(), 200);
    const reply = await http.json();
    assert.equal(reply.analysis_id, initialResult.analysis_id);
    assert.equal(reply.answer_origin, 'precedent_comparison');
    assert.deepEqual(reply.citations.map((source) => source.id), permits.map((source) => source.id));
    assert.doesNotMatch(reply.answer, /711 Walton Avenue|249 Church Street/i);
    const answer = chat.locator('.assistant-turn').filter({ hasText: reply.answer }).last();
    await answer.getByRole('heading', { name: 'Precedent comparison' }).waitFor();
    for (const card of cards) assert.ok((await answer.innerText()).includes(card.title));
  }
// Finish checking consistent precedent information in the proposal and chat.
}

// Simulate an old answer completing after the user edits and re-analyzes the proposal.
async function checkInvalidation(context, main, chat, first) {
  // Simulate a late answer from a previous result while a new analysis is running.
  // Hold the signal functions used to order the request and response deliberately.
  let start, finish, release;
  // Signal when the old question has been intercepted.
  const started = new Promise((resolve) => { start = resolve; });
  // Signal when the delayed response processing finishes.
  const finished = new Promise((resolve) => { finish = resolve; });
  // Keep the old response pending until the test explicitly releases it.
  const gate = new Promise((resolve) => { release = resolve; });
  // Choose a distinctive answer string that must never appear in the new conversation.
  const marker = 'STALE_ANSWER_FROM_OLD_RESULT';
  // Intercept one chat request and delay an old-result response until a later analysis.
  async function holdAnswer(route) {
    // Tell the test the old request is pending.
    start();
    // Make sure completion is signaled even if the browser cancels the old request.
    try {
      // Wait for explicit release from the test.
      await gate;
      // Fulfill the intercepted request with a synthetic chat payload.
      await route.fulfill({ json: {
        // Associate the unmistakable marker with the first analysis.
        analysis_id: first.analysis_id, answer: marker, status: 'answered',
        // Use empty auxiliary fields so no review or citation affects the test.
        citations: [], rounds: [], limitations: [],
      // Finish the mocked response used to test a late answer.
      } });
    // Handle cancellation caused by the proposal edit.
    } catch (error) {
      // Chromium may have already cancelled the request after form edits.
      // Allow known interception-cancellation errors and surface other failures.
      if (!/aborted|cancel|closed|already handled|Invalid InterceptionId/i.test(String(error))) throw error;
    // Signal completion regardless of the browser's cancellation behavior.
    } finally {
      // Release the caller waiting on the delayed handler.
      finish();
    // Finish signalling completion of the intercepted response.
    }
  // Finish the handler that delays the old proposal's chat reply.
  }
  // Route chat traffic in this browser context through the controlled handler.
  await context.route('**/api/chat', holdAnswer);
  // Guarantee cleanup of the interceptor if an assertion fails.
  try {
    // Type an evidence question for the old result.
    await chat.locator('#question').fill('Which sources should I check?');
    // Send it and trigger the delayed handler.
    await chat.locator('#send').click();
    // Wait until the request is definitely in flight.
    await started;
    // Preserve the exact valid demo scope for the later fresh submission.
    const oldWork = await main.locator('#work').inputValue();
    // Edit the proposal while the old answer is pending.
    await main.locator('#work').fill(oldWork + ' (changed)');
    // Require the old chat to disable input immediately.
    await chat.locator('#question:disabled').waitFor();
    // Require stale comparisons to disappear from view.
    assert.ok(await main.locator('#precedents').isHidden());
    // Also require stale comparison data to be removed from the DOM.
    assert.equal(await main.locator('#precedents-content').textContent(), '');
    // Check that old answer cards have been cleared.
    assert.equal(await chat.locator('.assistant-turn').count(), 0);
    // Restore the demo's supported wording while keeping it invalidated until resubmission.
    await main.locator('#work').fill(oldWork); // Demo supports the exact saved proposal.
    // Create a new result through the main form.
    const next = await analyze(main);
    // Verify the new submission has a distinct result ID.
    assert.notEqual(next.analysis_id, first.analysis_id);
    // Wait for the original chat window to bind to the replacement result.
    await waitChatReady(chat);
    // Let the previous question's delayed response complete.
    release();
    // Wait for the interception handler to finish.
    await finished;
    // A fresh round trip gives the late callback a chance to render.
    // Restore the real chat endpoint for the remaining request.
    await context.unroute('**/api/chat', holdAnswer);
    // Listen for a question associated with the fresh result.
    const newTurn = chat.waitForResponse((res) => at(res, '/api/chat'));
    // Send a suggested question from the rebound chat.
    await chat.locator('button[data-question]').first().click();
    // Read the actual POST body sent for the new turn.
    const request = (await newTurn).request().postDataJSON();
    // Require the new result ID in that request.
    assert.equal(request.analysis_id, next.analysis_id);
    // Require a clean conversation without the earlier follow-up handle.
    assert.equal(request.previous_turn_id, undefined, 'a new result must start a new conversation');
    // Wait for a fresh assistant turn to render.
    await chat.locator('.assistant-turn').first().waitFor();
    // Confirm the delayed marker never contaminated the new transcript.
    assert.ok(!(await chat.locator('#messages').innerText()).includes(marker));
    // Return the new receipt for the independent-session access test.
    return next;
  // Release and remove test interception on all exit paths.
  } finally {
    // Resolve any remaining delayed wait.
    release();
    // Unregister the test-only chat route.
    await context.unroute('**/api/chat', holdAnswer);
  // Finish cleanup of the deliberately delayed response.
  }
// Finish checking that changing the proposal invalidates the previous conversation.
}

// Exercise input feedback in Chromium without sending any invalid proposal to a live provider.
async function checkProposalErrors(main) {
  const address = main.locator('#address');
  const work = main.locator('#work');
  const submit = main.locator('#analyze');
  const sampleAddress = await address.inputValue();
  const sampleWork = await work.inputValue();
  const endpoint = '**/api/analyze';
  let requests = 0;
  let reply;
  await main.route(endpoint, async route => {
    requests++;
    await route.fulfill(reply);
  });
  try {
    // A prior demo result exists. Clearing both fields must unlink it and block the request.
    await address.fill('');
    await work.fill('   ');
    await submit.click();
    for (const id of ['address', 'work']) {
      assert.equal(await main.locator('#' + id).getAttribute('aria-invalid'), 'true');
      assert.equal(await main.locator('#' + id).getAttribute('aria-describedby'), id + '-error');
      assert.ok(await main.locator('#' + id + '-error').isVisible());
    }
    assert.equal(await main.evaluate(() => document.activeElement.id), 'address');
    await address.fill(sampleAddress);
    await address.press('Enter');
    assert.equal(await main.evaluate(() => document.activeElement.id), 'work');
    assert.ok(await main.locator('#address-error').isHidden());
    await work.fill(sampleWork);
    await address.fill('   ');
    await submit.click();
    assert.equal(await main.evaluate(() => document.activeElement.id), 'address');
    assert.ok(await main.locator('#work-error').isHidden());
    assert.ok(await main.locator('#chat-open').isDisabled());
    assert.ok(await main.locator('#result-body').isHidden());
    assert.ok(await main.locator('#details').isHidden());
    assert.ok(await main.locator('#precedents').isHidden());
    assert.equal(requests, 0, 'blank submissions issued an API call');

    // Distinguish a correctable address error from an outage and keep the typed proposal.
    const noMatch = {code: 'address_not_found', field: 'address', message: 'We could not find that NYC address.'};
    reply = {status: 422, json: {detail: noMatch}};
    await address.fill('987654 Missing Street, Bronx');
    await work.fill(sampleWork);
    await submit.click();
    await main.locator('#address-error').filter({hasText: noMatch.message}).waitFor();
    assert.equal(await main.evaluate(() => document.activeElement.id), 'address');
    assert.equal(await address.inputValue(), '987654 Missing Street, Bronx');
    assert.equal(await work.inputValue(), sampleWork);

    const unavailable = {code: 'address_lookup_unavailable', message: 'Address lookup is temporarily unavailable. Please try again.'};
    reply = {status: 503, json: {detail: unavailable}};
    await address.fill(sampleAddress);
    await submit.click();
    await main.locator('#analysis-state').filter({hasText: unavailable.message}).waitFor();
    assert.ok(await main.locator('#address-error').isHidden());
    assert.equal(await address.getAttribute('aria-invalid'), null);
    assert.equal(await address.inputValue(), sampleAddress);
    assert.equal(await work.inputValue(), sampleWork);
    assert.ok(await submit.isEnabled());
    assert.equal(requests, 2);
  } finally {
    await main.unroute(endpoint);
  }
}

// Run the full demo browser flow, from initial analysis through popup fallback and session isolation.
async function run() {
  // Launch Chromium with configurable executable selection.
  const browser = await chromium.launch({
    // Use headless mode for unattended testing.
    headless: true,
    // Use an external Chromium build when the environment supplies one.
    ...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE ?
      // Otherwise retain the browser path resolved by Playwright.
      { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE } : {}),
  // Launch Chromium with the selected executable and test options.
  });
  // Guarantee browser cleanup when any later assertion fails.
  try {
    // Create a fresh browser cookie jar for the primary user.
    const context = await browser.newContext();
    // Apply the per-action timeout to pages in this browser context.
    context.setDefaultTimeout(TIMEOUT);
    // Read the running Desk's configuration through the same user context.
    const config = await (await context.request.get(url('/api/config'))).json();
    // Refuse to run a scripted demo acceptance suite against a live Desk.
    assert.equal(config.mode, 'demo', 'Run this suite against DESK_MODE=demo');
    // Open the main proposal page in that context.
    const main = await context.newPage();
    // Navigate to the application's root.
    await main.goto(url('/'));
    // Wait until sample defaults have populated the scope field.
    await main.waitForFunction(() => Boolean(document.querySelector('#work').value));
    // Require chat to remain disabled before there is a saved result.
    assert.ok(await main.locator('#chat-open').isDisabled());
    // Prepare to observe the historical case opening in a new window.
    const archiveOpened = main.waitForEvent('popup');
    // The curated archive is accessible before a proposal is analyzed.
    await main.getByRole('link', { name: 'Historical examples' }).click();
    const archive = await archiveOpened;
    await archive.getByRole('heading', { name: 'Historical examples' }).waitFor();
    const historical = archive.locator('#archive-content .record-card');
    await historical.nth(1).waitFor();
    assert.equal(await historical.count(), 2);
    for (const [address, expected] of [['711 Walton Avenue', /approved in part/i], ['249 Church Street', /canopy/i]]) {
      const card = historical.filter({ hasText: address });
      if (!(await card.evaluate((element) => element.open))) await card.locator('summary').click();
      assert.match(await card.innerText(), expected);
      assert.ok(await card.locator('a[href^="https://www.nyc.gov/"]').count() >= 1);
    }
    await archive.close();
    // Confirm invalid inputs unlink a saved result and that a retry succeeds after recovery.
    await analyze(main);
    await checkProposalErrors(main);
    // Analyze the corrected proposal and retain its receipt.
    const first = await analyze(main);
    // Require a visible nonempty pathway label.
    assert.ok((await main.locator('#pathway').innerText()).trim());
    // Check that the returned hearing score appears as a percentage.
    assert.ok((await main.locator('#score').innerText()).includes('%'));

    // Listen for the proposal's separate chat window.
    const opened = main.waitForEvent('popup');
    // Open chat from the active main-page result.
    await main.locator('#chat-open').click();
    // Capture that popup for subsequent questions.
    const chat = await opened;
    // Check the popup navigated to the Desk chat route.
    await chat.waitForURL('**/chat-window*');
    // Run the suggested and free-text answer checks.
    await checkAnswers(chat, first);
    // Check consistency between main-page precedents and the linked chat reply.
    await checkPrecedentComparison(main, chat, first);
    // Test stale-reply isolation and retain the updated analysis receipt.
    const second = await checkInvalidation(context, main, chat, first);
    // Create an independent session to test cross-user access boundaries.
    const privateContext = await browser.newContext();
    // Ensure the independent context is closed even if isolation fails.
    try {
      // Try to retrieve the second result using a different browser session.
      const forbidden = await privateContext.request.get(url('/api/results/' + second.analysis_id));
      // Accept only statuses that deny access to that result.
      assert.ok([401, 403, 404, 410].includes(forbidden.status()), 'another session could read this result');
    // Clean up the independent session.
    } finally {
      // Dispose of the test-only second browser context.
      await privateContext.close();
    // Finish releasing the private session used to check result isolation.
    }

    // The main window gets a deterministic "popup blocked" result on this fresh tab.
    // Open another main-page tab in the primary user's session.
    const fallback = await context.newPage();
    // Make popup creation return null to emulate the browser blocking it.
    await fallback.addInitScript(() => { window.open = () => null; });
    // Load the application with this blocked-popup behavior.
    await fallback.goto(url('/'));
    // Wait for the sample form to initialize.
    await fallback.waitForFunction(() => Boolean(document.querySelector('#work').value));
    // Create the tab's own distinct saved result.
    await analyze(fallback);
    // Ask for chat while the popup is deliberately blocked.
    await fallback.locator('#chat-open').click();
    // Require the in-page drawer to appear as the fallback.
    await fallback.locator('#chat-drawer').waitFor({ state: 'visible' });
    // Access that drawer's embedded chat document.
    const embedded = fallback.frameLocator('#chat-frame');
    // Wait for it to bind to this tab's result.
    await waitChatReady(embedded);
    // Send one suggestion through the embedded chat.
    await embedded.locator('button[data-question]').first().click();
    // Check that the drawer renders its answer.
    await embedded.locator('.assistant-turn').first().waitFor();
    // Verify the first proposal keeps an independent usable chat.
    assert.ok(await chat.locator('#question').isEnabled(), 'second main window unlinked the first');
    // Print the covered behaviors after all browser checks pass.
    console.log('PASS: field validation, address lookup errors and recovery, historical examples, demo prediction, matching retrieved permits in both chat modes, popup, drawer, council rounds, citation provenance, stale replies and session isolation.');
  // Clean up Chromium regardless of the suite outcome.
  } finally {
    // Close the browser and its remaining test pages.
    await browser.close();
  // Finish releasing Chromium even if an assertion failed.
  }
// Finish the end-to-end browser acceptance run.
}

// Exit with failure if the entire acceptance run exceeds ninety seconds.
const watchdog = setTimeout(() => { console.error('Browser checks timed out'); process.exit(1); }, 90000);
// Surface test errors through the process exit status and release the watchdog on completion.
run().catch((error) => { console.error(error); process.exitCode = 1; }).finally(() => clearTimeout(watchdog));
