const missing = '—';

function toggle(enabled, count, unit) {
  if (enabled == null) return missing;
  if (!enabled) return 'Off';
  return count == null ? 'On' : `On · ${count} ${unit}`;
}

export function retrievalSummary(run) {
  const r = run.settings?.rag?.retrieval ?? {};
  if (run.settings?.golden?.mode === 'agentic') {
    const agent = run.settings.agent ?? {};
    const usage = run.summary?.kpis?.hyde_usage;
    const hypothetical = usage
      ? usage.numerator + ' / ' + usage.denominator + ' searches'
      : r.hypothetical_retrieval_enabled ? 'Enabled \u00b7 usage unknown' : toggle(r.hypothetical_retrieval_enabled);
    return {
      strategy: 'Per search',
      topK: agent.max_top_k == null ? 'Per search' : 'Up to ' + agent.max_top_k,
      rrfK: r.rrf_k ?? missing,
      rerank: 'Per search',
      rewrite: 'Agent',
      hypothetical,
      budget: agent.evidence_chars == null ? missing : agent.evidence_chars.toLocaleString('en-US') + ' chars',
    };
  }
  const limits = [];
  if (r.max_context_chars != null) limits.push(`${r.max_context_chars.toLocaleString('en-US')} chars`);
  if (r.max_context_tokens != null) limits.push(`${r.max_context_tokens.toLocaleString('en-US')} tokens`);
  return {
    strategy: r.strategy ?? missing,
    topK: r.top_k ?? missing,
    rrfK: r.rrf_k ?? missing,
    rerank: toggle(r.rerank_enabled, r.rerank_candidate_k, 'candidates'),
    rewrite: toggle(r.query_rewrite_enabled, r.query_rewrite_n, r.query_rewrite_n === 1 ? 'rewrite' : 'rewrites'),
    hypothetical: r.hypothetical_retrieval_enabled && r.query_rewrite_enabled
      ? 'On · skipped' : toggle(r.hypothetical_retrieval_enabled),
    budget: r.context_budget_enabled && limits.length ? limits.join(' / ') : toggle(r.context_budget_enabled),
  };
}
