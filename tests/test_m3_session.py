import asyncio

from src.agents.agent_loop import Agent
from src.agents.session import Session, context_payload, fields
from src.agents.workflow import run_graph


def test_session_boundaries(tmp_path):
    now = [0]
    def create(user="a", sid="one"):
        return Session(user, sid, tmp_path/"test.db", ttl=10, clock=lambda: now[0])
    session = create()
    for n in range(12):
        session.save(f"question {n}", "x"*700, {"scheme": "PMEGP"})
    summary, history = create().read()
    assert len(history) == 10 and len(context_payload(summary, history)["history"]) == 2
    assert create("b").read() == create(sid="two").read() == ({}, [])
    session.save("My Aadhaar", "private", {})
    assert create().read() == (summary, history)
    now[0] = 10
    assert session.read() == ({}, [])
    session.save("Test", "ok", summary)
    session.clear()
    assert session.read() == ({}, [])


def test_correction_and_scheme_switch():
    state = fields("PMEGP for urban women entrepreneurs", {})
    state = fields("Calculate 15% of 1000000", state)
    assert state["percent"] == "15"
    state = fields("What if I move to a rural area?", state)
    assert state["geography"] == "rural" and state["amount"] == "1000000"
    assert "percent" not in state
    assert fields("Explain PMKVY", state) == {"scheme": "PMKVY"}


def test_graph_and_raw_share_context(tmp_path):
    s = Session("a", path=tmp_path/"test.db")
    async def model(payload):
        summary = payload["summary"]
        return [{"tool": "calculate_benefit", "args": {"amount": summary["amount"],
                 "percent": summary["percent"]}, "confidence": 1}]
    agent = Agent(session=s, provider=model)
    asyncio.run(agent.run("My project cost is 10 lakh"))
    assert asyncio.run(run_graph("Calculate my subsidy", agent))["status"] == "clarify"
    asyncio.run(run_graph("Rate is 15%", agent))
    assert "150000.00" in asyncio.run(agent.run("Calculate my subsidy"))["answer"]
    assert asyncio.run(agent.run("My Aadhaar is 123456789012"))["status"] == "blocked"
    assert len(s.read()[1]) == 4


def test_planner_cannot_override_amount_or_approval():
    async def bad(payload):
        return [{"tool": "calculate_benefit", "args": {"amount": "900", "percent": "10"}, "confidence": 1}]
    state = asyncio.run(run_graph("10% of 100 subsidy", Agent(provider=bad)))
    assert state["status"] == "blocked" and not state["results"]

    async def external(payload):
        return [{"tool": "search_government_web", "args": {"query": "PMEGP notices"}, "confidence": 1}]
    state = asyncio.run(run_graph("Latest PMEGP", Agent(provider=external)))
    assert state["planner"] == "model" and state["results"][0].error == "denied"


def test_followup_uses_structured_context(tmp_path, monkeypatch):
    from src.agents import retrieval, tools

    async def search(args, agent):
        assert args.query == "Is PMEGP available in urban areas?"
        return tools.Result(text="Overview", evidence=[
            dict(text="Urban areas are covered.", chunk_id="p1", source="doc")])

    async def synthesize(*args):
        return dict(content="Urban areas are covered.", sources=["p1"], reason="answered", cost=0, elapsed=0)

    monkeypatch.setattr(retrieval, "search", search)
    monkeypatch.setattr(retrieval, "synthesize", synthesize)
    s = Session("a", path=tmp_path/"test.db")
    s.save("Explain PMEGP", "Overview", {"scheme": "PMEGP"})
    seen = []
    async def model(payload):
        seen.append(payload)
        if payload.get("phase") == "assess":
            return []
        return [{"tool": "policy", "args": {"query": "Is PMEGP available in urban areas?", "strategy": "hybrid", "top_k": 8, "rerank": True}, "confidence": .4}]
    state = asyncio.run(Agent(session=s, provider=model).run("Is it available in urban areas?"))
    assert seen[0]["summary"]["geography"] == "urban"
    assert seen[0]["history"][0][0] == "Explain PMEGP"
    assert state["status"] == "completed"
    assert state["results"][0].error is None
    assert len(s.read()[1]) == 2
