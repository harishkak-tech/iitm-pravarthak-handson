"""Paired M2/M3 policy evaluation. No automatic consent for external actions."""
import asyncio
import hashlib
from time import perf_counter

from src.eval.golden import load_golden_set
from src.eval.judge import judge_answer, judge_config, judge_context
from src.settings_store import load_settings
from .agent_loop import Agent
from .catalogue import ROOT
from .dynamic import PlannerMeter
from .metrics import summarize
from .tools import TOOLS
from .workflow import run_graph

DEFAULT = ROOT / "docs/goldenset/golden_set_official_policy_400_v2.jsonl"


async def measure(entry, arm, model, judge, enabled):
    meter = PlannerMeter() if model and arm == "M3" else None
    agent = Agent(provider=meter, tools={k:v for k,v in TOOLS.items() if k in enabled})
    start = perf_counter()
    if arm == "M2":
        result = await TOOLS["policy"].call({"query": entry.question})
        outputs, answer = [result], result.text
        status = result.error or "completed"
    else:
        state = await run_graph(entry.question, agent)
        outputs, answer, status = state["results"], state["answer"], state["status"]
    elapsed = perf_counter() - start
    calls = [r for r in outputs if r.error != "denied"]
    costs = [r.cost_usd for r in calls] + ([meter.cost] if meter else [])
    expected = set(entry.source_documents or ([entry.document] if entry.document else []))
    retrieved = {source for r in calls for source in r.retrieved}
    evidence = [hit for r in calls for hit in r.evidence]
    refs = [ref for r in calls for ref in r.sources]
    row = dict(id=entry.id, arm=arm, answer=answer, status=status, sources=refs,
               elapsed=elapsed, calls=len(calls), ok=sum(not r.error for r in calls),
               cost=None if None in costs else sum(costs),
               escalated=status=="escalated" if arm=="M3" else None,
               hit=expected <= retrieved if expected and entry.answerability=="answerable" else None,
               trace=agent.trace, planner_usage=meter.usage if meter else None)
    if not outputs or any(r.error and r.error != "insufficient_evidence" for r in outputs):
        return dict(row, passed=False)
    context = judge_context(evidence, {}, False)
    try:
        rating = await asyncio.wait_for(judge_answer(
            question=entry.question, expected_behavior=entry.expected_behavior,
            source_context=context, candidate_answer=answer, answerability=entry.answerability,
            evaluation_type=entry.evaluation_type, **judge), timeout=90)
    except Exception as exc:
        return dict(row, judge_error=type(exc).__name__)
    row.update(passed=rating.passed, judge=rating.model_dump())
    if not any(r.error for r in outputs) and evidence:
        row.update(grounded=rating.groundedness >= 3, hallucinated=rating.groundedness < 3)
    return row


async def compare(path=DEFAULT, limit=5, model=False, enabled=None, progress=None):
    settings = load_settings()
    config = judge_config(settings)
    config.pop("tool")
    if settings.use_fake or config["use_fake"]:
        raise ValueError("Live comparison requires live generation and judging.")
    entries = load_golden_set(path)
    if not 1 <= limit <= len(entries):
        raise ValueError("Invalid batch size")
    report = dict(dataset=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  model=settings.rag.generation.model, judge=config["model"],
                  planner="model" if model else "rules", rows=[], summary={})
    for index, entry in enumerate(entries[:limit]):
        for arm in (["M2","M3"] if index%2==0 else ["M3","M2"]):
            start = perf_counter()
            try:
                row = await measure(entry, arm, model, config, TOOLS if enabled is None else enabled)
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
