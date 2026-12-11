'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');
const { JSDOM } = require('jsdom');

const root = path.resolve(__dirname, '..');
const tick = () => new Promise(resolve => setImmediate(resolve));
const response = (data, status = 200) => ({ ok: status < 400, status, json: async () => data });

function page(name, fetcher, host) {
  const dom = new JSDOM(fs.readFileSync(path.join(root, 'ui', name + '.html'), 'utf8'), {
    url: 'https://desk.test/', runScripts: 'outside-only',
  });
  const { window } = dom;
  window.fetch = fetcher;
  window.AbortSignal.timeout = () => new window.AbortController().signal;
  if (host) Object.defineProperty(window, 'opener', { value: host });
  for (const file of ['common.js', 'precedents.js', name === 'chat' ? 'chat.js' : 'main.js']) {
    const filename = path.join(root, 'ui', file);
    vm.runInContext(fs.readFileSync(filename, 'utf8'), dom.getInternalVMContext(), { filename });
  }
  return dom;
}

const config = { session_ready: true, mode: 'demo', council_available: true,
  default_address: '17 King Street', default_work: 'Replace windows' };
const snapshot = { analysis_id: 'result-1', address: '17 King Street', proposed_work: 'Replace windows',
  pathway: 'STAFF', probability: 0.01, threshold: 0.03, warnings: ['FRONT_FACADE_NOT_MODELED'],
  component_status: { prediction: 'available' }, report: '### Review\n**Window** replacement',
  sources: [{ id: 'P1', title: 'Permit', text: 'Window evidence', kind: 'permit' }],
  comparison: { summary: 'A similar permit', cards: [{ id: 'P1', title: 'Permit', category: 'Matched permit',
    proposed: 'Replace windows', outcome: 'Staff review', links: [{ label: 'Original', url: 'https://example.org/permit' }] }] } };

test('proposal submission renders a result, evidence, and linked chat controls', async () => {
  const calls = [];
  const dom = page('index', async (url, options) => {
    calls.push({ url, options });
    return response(url === '/api/config' ? config : snapshot);
  });
  const { document, Event } = dom.window;
  await tick();
  assert.equal(document.getElementById('analyze').disabled, false);
  document.getElementById('proposal-form').dispatchEvent(new Event('submit', { cancelable: true }));
  await tick();
  assert.equal(JSON.parse(calls.at(-1).options.body).proposed_work, 'Replace windows');
  assert.equal(document.getElementById('pathway').textContent, 'Staff review');
  assert.match(document.getElementById('warnings').textContent, /front-facade detail/);
  assert.match(document.getElementById('report').textContent, /Window replacement/);
  assert.match(document.getElementById('precedents-content').textContent, /A similar permit/);
  assert.equal(document.getElementById('chat-open').disabled, false);
  assert.equal(document.documentElement.dataset.analysisId, 'result-1');
  document.getElementById('work').value = 'Repair doors';
  document.getElementById('work').dispatchEvent(new Event('input'));
  assert.equal(document.getElementById('result-body').hidden, true);
  assert.equal(document.getElementById('chat-open').disabled, true);
  dom.window.close();
});

test('proposal errors keep invalid fields editable and do not show stale results', async () => {
  const dom = page('index', async url => response(url === '/api/config' ? config :
    { detail: { field: 'address', message: 'Address not found' } }, url === '/api/config' ? 200 : 422));
  const { document, Event } = dom.window;
  await tick();
  document.getElementById('address').value = '   ';
  document.getElementById('proposal-form').dispatchEvent(new Event('submit', { cancelable: true }));
  assert.match(document.getElementById('address-error').textContent, /street address/);
  document.getElementById('address').value = 'Unknown address';
  document.getElementById('proposal-form').dispatchEvent(new Event('submit', { cancelable: true }));
  await tick();
  assert.equal(document.getElementById('address-error').textContent, 'Address not found');
  assert.equal(document.getElementById('result-body').hidden, true);
  assert.equal(document.getElementById('analyze').disabled, false);
  dom.window.close();
});

test('chat links to one result, submits a follow-up, and displays an API failure', async () => {
  const posted = [];
  const host = { closed: false, document: { documentElement: { dataset: { analysisId: 'result-1' } } },
    postMessage: message => posted.push(message) };
  let fail = false;
  const calls = [];
  const dom = page('chat', async (url, options) => {
    calls.push({ url, options });
    if (url === '/api/config') return response(config);
    if (url === '/api/results/result-1') return response(snapshot);
    if (fail) return response({ detail: 'Temporarily unavailable' }, 503);
    return response({ analysis_id: 'result-1', answer: 'The permit supports this proposal.',
      status: 'answered', turn_id: 'turn-1', citations: [{ id: 'P1', quote: 'Window evidence' }],
      rounds: [], limitations: [] });
  }, host);
  const { window } = dom;
  const { document, MessageEvent, Event } = window;
  assert.equal(posted[0].type, 'desk:ready');
  window.dispatchEvent(new MessageEvent('message', { origin: window.location.origin, source: host,
    data: { type: 'desk:context', analysisId: 'result-1', revision: 1, history: [] } }));
  await tick();
  assert.equal(document.getElementById('send').disabled, false);
  document.getElementById('question').value = 'What evidence?';
  document.getElementById('chat-form').dispatchEvent(new Event('submit', { cancelable: true }));
  await tick();
  assert.match(document.getElementById('messages').textContent, /permit supports/);
  assert.equal(posted.at(-1).previousTurnId, 'turn-1');
  fail = true;
  document.getElementById('question').value = 'Can I retry?';
  document.getElementById('chat-form').dispatchEvent(new Event('submit', { cancelable: true }));
  await tick();
  assert.match(document.getElementById('chat-status').textContent, /Temporarily unavailable/);
  assert.equal(document.getElementById('question').value, 'Can I retry?');
  assert.equal(JSON.parse(calls.at(-1).options.body).previous_turn_id, 'turn-1');
  dom.window.close();
});
