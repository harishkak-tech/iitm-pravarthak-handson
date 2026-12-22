import test from 'node:test';
import assert from 'node:assert/strict';
import { goldenPreset, goldenSets } from './goldenSets.js';
import { readFileSync } from 'node:fs';

test('golden presets resolve on Linux and Windows and preserve custom paths', () => {
  for (const item of goldenSets) {
    assert.equal(goldenPreset(item.path), item);
    assert.equal(goldenPreset(item.path.replaceAll('/', '\\')), item);
  }
  assert.equal(goldenPreset('/custom/golden_set.jsonl'), undefined);
});

test('policy versions differ only in nine expected answers', () => {
  const [original, revised] = goldenSets.slice(0, 2).map(({ path }) =>
    readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8').trim().split(/\r?\n/).map(JSON.parse));
  assert.equal(original.length, 400);
  assert.equal(revised.length, 400);
  const changed = [];
  original.forEach(({ expected_behavior, ...rest }, index) => {
    const { expected_behavior: updated, ...other } = revised[index];
    assert.deepEqual(other, rest);
    if (expected_behavior !== updated) changed.push(rest.id.replace('POLICY400-', ''));
  });
  assert.deepEqual(changed.sort(), ['EASY-007', 'EASY-012', 'EASY-034', 'EASY-041', 'EASY-063',
    'EASY-068', 'MEDIUM-154', 'MEDIUM-175', 'MEDIUM-199']);
});
import { publicAnswer, request, downloadFailureReport, streamChat } from './api.js';

test('chat streams stages and decodes split JSON and UTF-8', async t => {
  const body = { question: 'Benefit?', history: [] };
  const bytes = new TextEncoder().encode(
    '{"type":"status","stage":"planning"}\n{"type":"status","stage":"searching"}\n' +
    '{"type":"final","answer":{"content":"₹500"}}\n');
  const split = bytes.indexOf(0xe2) + 1;
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(url, '/api/chat/stream');
    assert.deepEqual(JSON.parse(options.body), body);
    return new Response(new ReadableStream({start(controller) {
      controller.enqueue(bytes.slice(0, 5));
      controller.enqueue(bytes.slice(5, split));
      controller.enqueue(bytes.slice(split));
      controller.close();
    }}));
  });
  const stages = [];
  const answer = await streamChat(body, event => stages.push(event.stage));
  assert.deepEqual(stages, ['planning', 'searching']);
  assert.equal(answer.content, '₹500');
});

test('chat rejects error events and incomplete streams', async t => {
  const mock = t.mock.method(globalThis, 'fetch', async () => new Response('{"type":"error","message":"Try again"}\n'));
  await assert.rejects(streamChat({}, () => {}), /Try again/);
  mock.mock.mockImplementation(async () => new Response('{"type":"status","stage":"planning"}\n'));
  await assert.rejects(streamChat({}, () => {}), /incomplete response/);
});

test('report requests retain authentication and return a downloadable blob', async () => {
  const previous = globalThis.fetch;
  const report = new Blob(['# Failed cases'], { type: 'text/markdown' });
  globalThis.fetch = async (path, options) => {
    assert.equal(path, '/api/admin/runs/7/failures/report');
    assert.equal(options.headers.Authorization, 'Bearer test-token');
    return { ok: true, blob: async () => report };
  };
  try {
    assert.equal(await downloadFailureReport(7, 'test-token'), report);
  } finally { globalThis.fetch = previous; }
});

test('public display hides known citations while preserving Markdown links and brackets', () => {
  const answer = { content: 'Supported [source#1]. [note] [website](https://example.com) [Sources: source#1, chunk#2]', sources: ['source#1'], evidence: [{ chunk_id: 'chunk#2' }] };
  assert.equal(publicAnswer(answer), 'Supported. [note] [website](https://example.com)');
  assert.ok(answer.content.includes('[source#1]'));
  assert.equal(publicAnswer({ content: 'Answer [cite#1]', citation_validation: { cited_ids: ['cite#1'] } }), 'Answer');
});

test('request sends questions to the same-origin API and adds authorization only when provided', async () => {
  const previous = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (...args) => { calls.push(args); return { ok: true, json: async () => ({ content: 'Answer' }) }; };
  try {
    assert.deepEqual(await request('/ask_rag', { method: 'POST', body: { question: 'Question' } }), { content: 'Answer' });
    assert.equal(calls[0][0], '/api/ask_rag');
    assert.equal(calls[0][1].headers.Authorization, undefined);
    assert.equal(calls[0][1].body, '{"question":"Question"}');
    await request('/admin/settings', { token: 'test-token' });
    assert.equal(calls[1][1].headers.Authorization, 'Bearer test-token');
  } finally { globalThis.fetch = previous; }
});

test('HTTP errors retain status for expired admin sessions', async () => {
  const previous = globalThis.fetch;
  globalThis.fetch = async () => ({ ok: false, status: 401, json: async () => ({ detail: 'Please sign in.' }) });
  try { await assert.rejects(request('/admin/settings'), err => err.status === 401 && err.message === 'Please sign in.'); }
  finally { globalThis.fetch = previous; }
});

test('export rejects a fallback HTML page or empty report', async () => {
  const previous = globalThis.fetch;
  try {
    for (const blob of [new Blob(['<html>'], { type: 'text/html' }), new Blob([], { type: 'text/markdown' })]) {
      globalThis.fetch = async () => ({ ok: true, blob: async () => blob });
      await assert.rejects(downloadFailureReport(9, 'token'), /Markdown report/);
    }
  } finally { globalThis.fetch = previous; }
});
