"""Adapt a fresh graph turn to the public and golden-set answer contracts."""
from time import perf_counter
from src import retrieval_trace as audit
from src.agent_prompts import SCOPE_REPLY
from .agent_loop import Agent, answer_sources
from .tools import TOOLS
from .workflow import run_graph


class ChatHistory:
    """The browser owns the public transcript. It cannot supply trusted evidence."""
    def __init__(self, history):
        self.history = [pair for pair in history if pair[1] != SCOPE_REPLY]

    def read(self):
        return {}, self.history

    def save(self, *args):
        pass


async def agent_answer(question, *, settings=None, history=None, public=False, enabled=None, progress=None):
    from src.pipeline.pipeline import RagAnswer
    started = perf_counter()
    allowed = {"policy"} if public else (TOOLS if enabled is None else enabled)
    tools = {name: tool for name, tool in TOOLS.items() if name in allowed}
    agent = Agent(settings=settings, tools=tools, session=ChatHistory(history) if history else None,
                  progress=progress)
    state = await run_graph(question, agent)
    final = state.get("final", {})
    calls = state["results"]
    hits = {h["chunk_id"]: h for result in calls for h in result.hits}
    generations = [t for t in agent.trace if t["tool"] == "synthesis"]
    costs = [agent.provider.cost] + [t["cost_usd"] for t in generations] + [r.cost_usd for r in calls]
    reason = final.get("reason", state["status"])
    audit.event("Turn outcome", status=state["status"], reason=reason, rounds=state.get("rounds", 0),
                planner=agent.provider.usage, cost_incomplete=None in costs)
    selected = {h["chunk_id"] for h in final.get("evidence", [])}
    diagnostics = {
        "status": state["status"],
        "rounds": state.get("rounds", 0),
        "steps": [{"tool": s.tool, "args": audit.arguments(s.args)} for s in state["steps"]],
        "assessments": state.get("assessments", []),
        "execution": agent.trace,
        "timings": agent.timings,
        "planner": agent.provider.usage,
        "planning": agent.planning,
        "cost_incomplete": None in costs,
    }
    return RagAnswer(
        question=question,
        content=state["answer"],
        agent_diagnostics=diagnostics,
        sources=answer_sources(state),
        retrieved=list(hits.values()),
        evidence=final.get("evidence", []),
        discarded_ids=[key for key in hits if key not in selected],
        citation_validation=final.get("validation", {}),
        reason=reason,
        abstained=state["status"] != "completed" or bool(final and reason != "answered"),
        retries=sum(max(0, t.get("attempts", 0) - 1) for t in agent.trace)
                + sum(a["retries"] for a in state.get("assessments", [])),
        cost_usd=sum(c for c in costs if c is not None),
        retrieval_seconds=sum(t["elapsed"] for t in agent.trace if t["tool"] == "policy"),
        generation_seconds=sum(t["elapsed"] for t in generations),
        rag_seconds=perf_counter() - started,
        kb_version=agent.snapshot[1] if agent.snapshot else "",
        stage_intervals={f"{stage}:{i}": (start, end)
                         for i, (stage, start, end) in enumerate(agent.intervals)},
    )
