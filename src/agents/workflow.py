"""Single-agent plan, execute, observe and synthesize graph."""
from time import monotonic
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command

from .agent_loop import Agent, State
from .hitl import gate


def workflow(agent):
    graph = StateGraph(State)
    graph.add_node("input_guard_and_plan", agent.prepare)
    graph.add_node("replan", agent.replan)
    graph.add_node("review", agent.review)
    graph.add_node("approval_gate", gate)
    graph.add_node("execute", agent.execute)
    graph.add_node("assess_evidence", agent.assess)
    graph.add_node("synthesize", agent.synthesize)
    graph.add_node("output_guard", agent.finish)
    graph.add_edge(START, "input_guard_and_plan")

    def route(state):
        return "review" if state["status"] == "running" else "output_guard"

    graph.add_conditional_edges("input_guard_and_plan", route)
    graph.add_conditional_edges("replan", route)
    graph.add_edge("review", "approval_gate")
    graph.add_edge("approval_gate", "execute")
    def after_tool(state):
        if state["status"]=="completed" and "policy" in agent.tools and any(
                s.tool in ("policy","discover_schemes") for s in state["steps"]):
            return "assess_evidence"
        return route(state)

    def after_assessment(state):
        if state["status"] == "replan":
            return "replan"
        if state["status"]=="completed" and any(s.tool=="policy" for s in state["steps"]):
            return "synthesize"
        return route(state)

    graph.add_conditional_edges("execute", after_tool)
    graph.add_conditional_edges("assess_evidence", after_assessment)
    graph.add_conditional_edges("synthesize", lambda state:
                                "replan" if state["status"] == "replan" else "output_guard")
    graph.add_edge("output_guard", END)
    serde = JsonPlusSerializer(allowed_msgpack_modules=[
        ("src.agents.planner", "Step"), ("src.agents.tools", "Result")])
    return graph.compile(checkpointer=InMemorySaver(serde=serde))


async def run_graph(question, agent=None, approve=lambda request: False, emit=lambda event: None):
    # Isolate checkpoints per turn. No client-controlled thread IDs or replay API.
    agent = agent or Agent()
    graph = workflow(agent)
    config = {"configurable": {"thread_id": uuid4().hex}, "recursion_limit": 100}
    payload = {"question": question}
    for _ in range(agent.limits.max_calls+1):
        pending = None
        async for update in graph.astream(payload, config, stream_mode="updates"):
            if "__interrupt__" in update:
                pending = update["__interrupt__"][0].value
            if "input_guard_and_plan" in update:
                emit({"planner": update["input_guard_and_plan"].get("planner", "blocked"), "plan": [s.tool for s in update["input_guard_and_plan"]["steps"]]})
            if "replan" in update:
                emit({"planner": "replan", "status": update["replan"]["status"]})
            if "assess_evidence" in update:
                assessment = update["assess_evidence"]
                if assessment.get("assessments"):
                    emit(assessment["assessments"][-1])
            if "execute" in update:
                item = update["execute"]["results"][-1]
                emit({"step": len(update["execute"]["results"]), "outcome": item.error or "ok"})
        if pending is None:
            return agent.record((await graph.aget_state(config)).values)
        waiting = monotonic()
        payload = Command(resume=approve(pending) is True)
        agent.deadline += monotonic() - waiting
    raise RuntimeError("Approval limit exceeded")
