import test from 'node:test';
import assert from 'node:assert/strict';
import { retrievalSummary } from './runHistory.js';

const summary = retrieval => retrievalSummary({ settings: { rag: { retrieval } } });

test('run history reports the saved retrieval settings and omits disabled limits', () => {
  assert.deepEqual(summary({
    strategy: 'hybrid', top_k: 10, rrf_k: 20, rerank_enabled: true, rerank_candidate_k: 30,
    query_rewrite_enabled: true, query_rewrite_n: 3, hypothetical_retrieval_enabled: false,
    context_budget_enabled: false, max_context_chars: 5000,
  }), {
    strategy: 'hybrid', topK: 10, rrfK: 20, rerank: 'On · 30 candidates',
    rewrite: 'On · 3 rewrites', hypothetical: 'Off', budget: 'Off',
  });
});

test('missing settings differ from disabled settings and rewriting takes precedence over HyDE', () => {
  assert.ok(Object.values(retrievalSummary({})).every(value => value === '—'));
  assert.equal(summary({ rerank_enabled: false, rerank_candidate_k: 30 }).rerank, 'Off');
  assert.equal(summary({ query_rewrite_enabled: true, hypothetical_retrieval_enabled: true }).hypothetical, 'On · skipped');
  assert.equal(summary({ context_budget_enabled: true, max_context_chars: 5000, max_context_tokens: 800 }).budget,
    '5,000 chars / 800 tokens');
});

test('agentic history shows per-search choices and limits even with fixed M2 defaults', () => {
  const result = retrievalSummary({ settings: {
    golden: { mode: 'agentic' }, agent: { max_top_k: 14, evidence_chars: 26000 },
    rag: { retrieval: { strategy: 'semantic', top_k: 5, rerank_enabled: false } },
  } });
  assert.equal(result.strategy, 'Per search');
  assert.equal(result.topK, 'Up to 14');
  assert.equal(result.rerank, 'Per search');
  assert.equal(result.budget, '26,000 chars');
});

test('agentic HyDE is available per search only when enabled', () => {
  const summary = (enabled, usage) => retrievalSummary({ summary: {kpis: {hyde_usage: usage}}, settings: {
    golden: {mode: 'agentic'},
    rag: {retrieval: {hypothetical_retrieval_enabled: enabled, query_rewrite_enabled: true}},
  } });
  assert.equal(summary(true, {numerator: 1, denominator: 4}).hypothetical, '1 / 4 searches');
  assert.equal(summary(true).hypothetical, 'Enabled \u00b7 usage unknown');
  assert.equal(summary(false).hypothetical, 'Off');
});
