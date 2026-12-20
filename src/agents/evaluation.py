"""Paired M2/M3 policy evaluation. No automatic consent for external actions."""
import asyncio
import hashlib
from time import perf_counter

from src.eval.rag_metrics import execution_failed
from src.eval.golden import load_golden_set
from src.eval.judge import judge_answer, judge_config, judge_context
from src.settings_store import load_settings
from .answer import agent_answer
from .catalogue import ROOT
from .metrics import summarize
from .tools import TOOLS

DEFAULT = ROOT / "docs/goldenset/golden_set_official_policy_400_v2.jsonl"


async def measure(entry, arm, judge, enabled, settings):
    from src.pipeline.pipeline import ask_rag
    from .injection_defence import guard_evidence

    start = perf_counter()
    if arm == "M2":
        result = await ask_rag(entry.question, rag_settings=settings.rag, evidence_guard=guard_evidence)
    else:
        result = await agent_answer(entry.question, settings=settings, enabled=enabled)
    diagnostics = result.agent_diagnostics
    trace = diagnostics.get("execution", [])
    calls = [t for t in trace if t.get("attempts")]
    status = diagnostics.get("status","completed")
    expected = set(entry.source_documents or ([entry.document] if entry.document else []))
    retrieved = {hit["source"] for hit in result.retrieved}
    evidence, answer = result.evidence, result.content
    row = dict(id=entry.id, arm=arm, answer=answer, status=status, sources=result.sources,
               reason=result.reason, elapsed=perf_counter()-start, calls=len(calls),
               ok=sum(t["outcome"]=="ok" for t in calls),
               cost=None if diagnostics.get("cost_incomplete") else result.cost_usd,
               escalated=status=="escalated" if arm=="M3" else None,
               hit=expected <= retrieved if expected and entry.answerability=="answerable" else None,
               trace=trace, planner_usage=diagnostics.get("planner"), diagnostics=diagnostics)
    if execution_failed(diagnostics, result.reason):
        return dict(row, passed=False)
    context = judge_context(evidence, result.citation_validation, judge["citation_grounding_enabled"])
    try:
        rating = await asyncio.wait_for(judge_answer(
            question=entry.question, expected_behavior=entry.expected_behavior,
            source_context=context, candidate_answer=answer, answerability=entry.answerability,
            evaluation_type=entry.evaluation_type, **judge), timeout=90)
    except Exception as exc:
        return dict(row, judge_error=type(exc).__name__)
    row.update(passed=rating.passed, judge=rating.model_dump())
    if not result.abstained and evidence:
        row.update(grounded=rating.groundedness >= 3, hallucinated=rating.groundedness < 3)
    return row


async def compare(path=DEFAULT, limit=5, enabled=None, progress=None):
    settings = load_settings().model_copy(deep=True)
    settings.rag.semantic_cache.enabled = False
    config = judge_config(settings)
    config.pop("tool")
    if settings.use_fake or config["use_fake"]:
        raise ValueError("Live comparison requires live generation and judging.")
    entries = load_golden_set(path)
    if not 1 <= limit <= len(entries):
        raise ValueError("Invalid batch size")
    report = dict(dataset=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  model=settings.rag.generation.model, judge=config["model"],
                  planner="model", rows=[], summary={})
    for index, entry in enumerate(entries[:limit]):
        for arm in (["M2","M3"] if index%2==0 else ["M3","M2"]):
            start = perf_counter()
            try:
                row = await measure(entry, arm, config, TOOLS if enabled is None else enabled, settings)
            except Exception as exc:
                row = dict(id=entry.id, arm=arm, error=type(exc).__name__, elapsed=perf_counter()-start,
                           calls=0, ok=0, passed=False, cost=None)
            report["rows"].append(row)
            if progress:
                progress(len(report["rows"]), limit*2)
    for arm in ("M2","M3"):
        rows = [r for r in report["rows"] if r["arm"] == arm]
        stats = summarize(rows)
        stats["errors"] = sum(bool(r.get("error") or r.get("judge_error") or
                                  r.get("status") in ("escalated","blocked")) for r in rows)
        stats["judged"] = sum("judge" in r for r in rows)
        if arm=="M2":
            stats["tool_success"] = None
        report["summary"][arm] = stats
    return report
