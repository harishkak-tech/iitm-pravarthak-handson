"""LangGraph implementation of the same single-agent policy as the raw loop."""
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
    graph.add_node("review", agent.review)
    graph.add_node("approval_gate", gate)
    graph.add_node("execute", agent.execute)
    graph.add_node("output_guard", agent.finish)
    graph.add_edge(START, "input_guard_and_plan")

    def route(state):
        return "review" if state["status"] == "running" else "output_guard"

    graph.add_conditional_edges("input_guard_and_plan", route)
    graph.add_edge("review", "approval_gate")
    graph.add_edge("approval_gate", "execute")
    graph.add_conditional_edges("execute", route)
    graph.add_edge("output_guard", END)
    serde = JsonPlusSerializer(allowed_msgpack_modules=[
        ("src.agents.planner", "Step"), ("src.agents.tools", "Result")])
    return graph.compile(checkpointer=InMemorySaver(serde=serde))


async def run_graph(question, agent=None, approve=lambda request: False, emit=lambda event: None):
    # Isolate checkpoints per turn. No client-controlled thread IDs or replay API.
    agent = agent or Agent()
    graph = workflow(agent)
    config = {"configurable": {"thread_id": uuid4().hex}, "recursion_limit": 30}
    payload = {"question": question}
    for _ in range(6):
        pending = None
        async for update in graph.astream(payload, config, stream_mode="updates"):
            if "__interrupt__" in update:
                pending = update["__interrupt__"][0].value
            if "input_guard_and_plan" in update:
                emit({"planner": update["input_guard_and_plan"].get("planner", "blocked"), "plan": [s.tool for s in update["input_guard_and_plan"]["steps"]]})
            if "execute" in update:
                item = update["execute"]["results"][-1]
                emit({"step": len(update["execute"]["results"]), "outcome": item.error or "ok"})
        if pending is None:
            return agent.record((await graph.aget_state(config)).values)
        payload = Command(resume=approve(pending) is True)
    raise RuntimeError("Approval limit exceeded")
