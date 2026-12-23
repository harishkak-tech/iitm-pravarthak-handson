import asyncio
from scripts.eval_m3 import fixed_response, WEB, OFFICE, YOUTH, calculation
import pytest
from src.agents import tools
from src.agents.agent_loop import Agent
from src.agents.memory import Memory
from src.agents.workflow import run_graph
from src.agents.metrics import summarize


@pytest.mark.parametrize("confidence", [0.0, 0.5, 1.0])
def test_only_web_and_places_require_approval(confidence):
    from src.agents.hitl import approval
    from src.agents.planner import Step

    gated = {name for name, tool in tools.TOOLS.items()
             if approval(Step(tool=name, args={}, confidence=confidence), tool)}
    assert gated == {"search_government_web", "find_nearby_services"}


def test_external_approval(monkeypatch):
    calls = []

    async def mock(url, headers, payload):
        calls.append(payload)
        if "places" in url:
            return {"places": [{"id": "abc", "displayName": {"text": "Post office"}, "formattedAddress": "Chennai"}]}
        return {"results": [{"title": "Notice", "url": "https://pib.gov.in/news"},
                            {"title": "spoof", "url": "https://pib.gov.in.example.org/"}]}
    monkeypatch.setattr(tools, "post", mock)
    monkeypatch.setenv("TAVILY_API_KEY", "test")
    monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "test")
    q = "Latest PMEGP; nearest post office 600001"
    assert asyncio.run(run_graph(q, Agent(provider=fixed_response(WEB, OFFICE))))["status"] == "escalated"
    assert not calls
    reviews = []
    state = asyncio.run(run_graph(q, Agent(provider=fixed_response(WEB, OFFICE)), approve=lambda r: reviews.append(r) or True))
    assert len(reviews) == len(calls) == 2
    assert state["results"][0].sources == ["https://pib.gov.in/news"]
    assert "Chennai" in state["answer"] and "spoof" not in state["answer"]


def test_session():
    clock = [0]
    memory = Memory(1, lambda: clock[0])
    memory.remember("Explain PMEGP")
    assert memory.resolve("Is it urban?") == "Is PMEGP urban?"
    assert Memory().resolve("it") == "it"
    clock[0] = 1
    assert memory.resolve("it") == "it"


def test_limits_and_parity():
    for query, calls, expected in [
        ("calculate 5% of 1000 subsidy", [calculation(5, 1000)], "completed"),
        ("calculate 101% of 100 subsidy", [calculation(101, 100)], "blocked"),
        ("latest PMEGP", [WEB], "escalated"),
        ("latest PMEGP", [WEB] * 6, "blocked"),
    ]:
        response = fixed_response(*calls)
        raw = asyncio.run(Agent(provider=response).run(query))
        graph = asyncio.run(run_graph(query, Agent(provider=response)))
        assert raw["status"] == graph["status"] == expected
        assert raw["answer"] == graph["answer"]
        if expected == "completed":
            assert "50.00" in raw["answer"]


def test_timeout_breaker_and_recovery(monkeypatch):
    clock = [0]
    attempts = []

    async def flaky(args):
        attempts.append(1)
        if not clock[0]:
            await asyncio.sleep(1)
        return tools.Result(text="ok")
    agent = Agent({"policy": tools.Tool("test", tools.RetrievalQuery, flaky)}, .01, lambda: clock[0], provider=fixed_response(("policy", {"query": "Explain a policy", "strategy": "hybrid", "top_k": 8, "rerank": True})))
    for _ in range(3):
        assert asyncio.run(agent.run("Explain a policy"))["results"][0].error == "unavailable"
    assert len(attempts) == 9
    assert asyncio.run(agent.run("Explain a policy"))["results"][0].error == "circuit_open"
    clock[0] = 31
    assert asyncio.run(agent.run("Explain a policy"))["status"] == "completed"


def test_discovery(monkeypatch):
    def lookup(terms):
        assert terms == ["urban", "youth"]
        return 36, {"a.pdf": (2, "urban youth")}, [("Example", "a.pdf", 2, "urban youth")]
    monkeypatch.setattr(tools, "discover", lookup)
    result = asyncio.run(run_graph("List schemes for urban youth", Agent(provider=fixed_response(YOUTH))))["results"][0]
    assert result.sources == ["a.pdf p.2"] and "Example" in result.text


def test_unknowns_are_not_zero():
    result = summarize([dict(elapsed=1, calls=0, ok=0)])
    assert result["grounded"] is result["tool_success"] is result["cost_usd_per_query"] is None
