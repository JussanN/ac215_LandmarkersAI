/* Start the demo server before running this real-browser acceptance test. */
'use strict';

const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const base = new URL(process.env.DESK_BASE_URL || 'http://127.0.0.1:18100');
const url = (path) => new URL(path, base).href;
const at = (res, path) => new URL(res.url()).pathname === path;
const TIMEOUT = 12000;

async function analyze(page) {
  const response = page.waitForResponse((res) =>
    at(res, '/api/analyze') && res.request().method() === 'POST');
  await page.locator('#analyze').click();
  const http = await response;
  assert.equal(http.status(), 200, await http.text());
  const result = await http.json();
  assert.ok(result.analysis_id, 'analysis_id missing from analysis response');
  await page.waitForFunction(() => !document.querySelector('#chat-open').disabled);
  return result;
}

async function waitChatReady(frame) {
  await frame.locator('#question:enabled').waitFor();
}

async function checkAnswers(chat, initialResult) {
  await waitChatReady(chat);
  await chat.locator('#mode').selectOption('quick');
  const firstAnswer = chat.waitForResponse((res) => at(res, '/api/chat'));
  await chat.locator('button[data-question]').first().click();
  let http = await firstAnswer;
  assert.equal(http.status(), 200);
  const quick = await http.json();
  assert.equal(quick.analysis_id, initialResult.analysis_id);
  assert.ok(quick.answer);
  assert.ok(quick.turn_id, 'answered turn must return a follow-up handle');
  await chat.locator('.assistant-turn').filter({ hasText: quick.answer }).waitFor();

  await chat.locator('#mode').selectOption('council');
  const question = 'Which sources support this analysis?';
  await chat.locator('#question').fill(question);
  const councilAnswer = chat.waitForResponse((res) => at(res, '/api/chat'));
  await chat.locator('#send').click();
  http = await councilAnswer;
  assert.equal(http.status(), 200);
  assert.equal(http.request().postDataJSON().previous_turn_id, quick.turn_id,
    'the second question must follow the first answer in the same result');
  const council = await http.json();
  assert.equal(council.analysis_id, initialResult.analysis_id);
  assert.equal(council.rounds.length, 4, 'demo must label the four council rounds');
  await chat.locator('.assistant-turn').filter({ hasText: council.answer }).waitFor();
  assert.ok(await chat.locator('.council-round').count() >= 4);
  assert.ok(council.citations.length, 'source question should cite saved evidence');
  for (const citation of council.citations) {
    const source = initialResult.sources.find((x) => x.id === citation.id);
    assert.ok(source && source.text.includes(citation.quote), 'quote must occur in the same analysis');
  }
}

async function checkPrecedentComparison(main, chat, initialResult) {
  const panel = main.locator('#precedents');
  assert.ok(await panel.isVisible());
  assert.equal(await panel.locator('.record-card').count(), initialResult.comparison.cards.length);
  await panel.getByText(initialResult.comparison.summary, { exact: true }).waitFor();

  const response = chat.waitForResponse((res) => at(res, '/api/chat'));
  await chat.getByRole('button', { name: 'Compare precedents' }).click();
  const http = await response;
  const reply = await http.json();
  assert.equal(http.status(), 200);
  assert.equal(reply.analysis_id, initialResult.analysis_id);
  assert.equal(reply.answer_origin, 'precedent_comparison');
  const answer = chat.locator('.assistant-turn').filter({ hasText: reply.answer });
  await answer.getByRole('heading', { name: 'Precedent comparison' }).waitFor();
  for (const source of reply.source_links || []) {
    assert.equal(await answer.getByRole('link', { name: source.label, exact: true }).getAttribute('href'), source.url);
  }
}

async function checkInvalidation(context, main, chat, first) {
  // Simulate a late answer from a previous result while a new analysis is running.
  let start, finish, release;
  const started = new Promise((resolve) => { start = resolve; });
  const finished = new Promise((resolve) => { finish = resolve; });
  const gate = new Promise((resolve) => { release = resolve; });
  const marker = 'STALE_ANSWER_FROM_OLD_RESULT';
  async function holdAnswer(route) {
    start();
    try {
      await gate;
      await route.fulfill({ json: {
        analysis_id: first.analysis_id, answer: marker, status: 'answered',
        citations: [], rounds: [], limitations: [],
      } });
    } catch (error) {
      // Chromium may have already cancelled the request after form edits.
      if (!/aborted|cancel|closed|already handled|Invalid InterceptionId/i.test(String(error))) throw error;
    } finally {
      finish();
    }
  }
  await context.route('**/api/chat', holdAnswer);
  try {
    await chat.locator('#question').fill('Which sources should I check?');
    await chat.locator('#send').click();
    await started;
    const oldWork = await main.locator('#work').inputValue();
    await main.locator('#work').fill(oldWork + ' (changed)');
    await chat.locator('#question:disabled').waitFor();
    assert.ok(await main.locator('#precedents').isHidden());
    assert.equal(await main.locator('#precedents-content').textContent(), '');
    assert.equal(await chat.locator('.assistant-turn').count(), 0);
    await main.locator('#work').fill(oldWork); // Demo supports the exact saved proposal.
    const next = await analyze(main);
    assert.notEqual(next.analysis_id, first.analysis_id);
    await waitChatReady(chat);
    release();
    await finished;
    // A fresh round trip gives the late callback a chance to render.
    await context.unroute('**/api/chat', holdAnswer);
    const newTurn = chat.waitForResponse((res) => at(res, '/api/chat'));
    await chat.locator('button[data-question]').first().click();
    const request = (await newTurn).request().postDataJSON();
    assert.equal(request.analysis_id, next.analysis_id);
    assert.equal(request.previous_turn_id, undefined, 'a new result must start a new conversation');
    await chat.locator('.assistant-turn').first().waitFor();
    assert.ok(!(await chat.locator('#messages').innerText()).includes(marker));
    return next;
  } finally {
    release();
    await context.unroute('**/api/chat', holdAnswer);
  }
}

async function run() {
  const browser = await chromium.launch({
    headless: true,
    ...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE ?
      { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE } : {}),
  });
  try {
    const context = await browser.newContext();
    context.setDefaultTimeout(TIMEOUT);
    const config = await (await context.request.get(url('/api/config'))).json();
    assert.equal(config.mode, 'demo', 'Run this suite against DESK_MODE=demo');
    const main = await context.newPage();
    await main.goto(url('/'));
    await main.waitForFunction(() => Boolean(document.querySelector('#work').value));
    assert.ok(await main.locator('#chat-open').isDisabled());
    const archiveOpened = main.waitForEvent('popup');
    await main.getByRole('link', { name: /711 Walton/ }).click();
    const archive = await archiveOpened;
    await archive.getByRole('heading', { name: '711 Walton Avenue' }).waitFor();
    await archive.locator('#archive-content .record-card[open] a').first().waitFor();
    assert.match(await archive.locator('#archive-content').innerText(), /approved in part/i);
    await archive.close();
    const first = await analyze(main);
    assert.ok((await main.locator('#pathway').innerText()).trim());
    assert.ok((await main.locator('#score').innerText()).includes('%'));

    const opened = main.waitForEvent('popup');
    await main.locator('#chat-open').click();
    const chat = await opened;
    await chat.waitForURL('**/chat-window*');
    await checkAnswers(chat, first);
    await checkPrecedentComparison(main, chat, first);
    const second = await checkInvalidation(context, main, chat, first);
    const privateContext = await browser.newContext();
    try {
      const forbidden = await privateContext.request.get(url('/api/results/' + second.analysis_id));
      assert.ok([401, 403, 404, 410].includes(forbidden.status()), 'another session could read this result');
    } finally {
      await privateContext.close();
    }

    // The main window gets a deterministic "popup blocked" result on this fresh tab.
    const fallback = await context.newPage();
    await fallback.addInitScript(() => { window.open = () => null; });
    await fallback.goto(url('/'));
    await fallback.waitForFunction(() => Boolean(document.querySelector('#work').value));
    await analyze(fallback);
    await fallback.locator('#chat-open').click();
    await fallback.locator('#chat-drawer').waitFor({ state: 'visible' });
    const embedded = fallback.frameLocator('#chat-frame');
    await waitChatReady(embedded);
    await embedded.locator('button[data-question]').first().click();
    await embedded.locator('.assistant-turn').first().waitFor();
    assert.ok(await chat.locator('#question').isEnabled(), 'second main window unlinked the first');
    console.log('PASS: demo prediction, popup, suggestions, free text, four council roles, quote provenance, stale-reply isolation, session isolation, popup-blocked drawer.');
  } finally {
    await browser.close();
  }
}

const watchdog = setTimeout(() => { console.error('Browser checks timed out'); process.exit(1); }, 90000);
run().catch((error) => { console.error(error); process.exitCode = 1; }).finally(() => clearTimeout(watchdog));
