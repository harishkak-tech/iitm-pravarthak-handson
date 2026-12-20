from fastapi.testclient import TestClient
from api import main
from src.agents.dynamic import PlannerMeter


def test_chat_resolves_followup_and_restricts_tools(monkeypatch):
    queries = []
    planned = []
    assessments = []

    from src.agents import retrieval, tools
    async def retrieve(args, agent):
        queries.append(args.query)
        return tools.Result(text="1 passage", evidence=[dict(text="Overview",chunk_id="p1",source="doc")])

    async def synthesize(*args):
        return dict(content="Overview",sources=["p1"],reason="answered",validation={},cost=0,elapsed=0)

    monkeypatch.setattr(retrieval,"search",retrieve)
    monkeypatch.setattr(retrieval,"synthesize",synthesize)

    async def plan(self, payload):
        if payload.get("phase")=="assess":
            assessments.append(payload)
            return []
        planned.append(payload)
        if not payload["history"]:
            return [{"tool":"policy","args":{"query":payload["question"], "strategy": "hybrid", "top_k": 8, "rerank": True},"confidence":1}]
        return [{"tool": "policy", "args": {"query": "Who can apply for PMEGP?", "strategy": "hybrid", "top_k": 8, "rerank": True}, "confidence": 1}]

    monkeypatch.setattr(PlannerMeter, "__call__", plan)
    monkeypatch.setattr(main, "_ask_rag", lambda *args: (_ for _ in ()).throw(AssertionError("M2 called")))
    with TestClient(main.app) as client:
        first = client.post("/api/chat", json={"question": "Explain PMEGP"}).raise_for_status().json()
        assert planned[0]["history"] == []
        body = {"question": "Who can apply?", "history": [
            {"question": first["question"], "answer": first["content"]}]}
        second = client.post("/chat", json=body).raise_for_status().json()
        assert second["question"] == "Who can apply?"
        assert planned[1]["history"] == [["Explain PMEGP", "Overview"]]
        assert assessments[1]["history"] == planned[1]["history"]
        assert planned[0]["enabled_tools"] == ["policy"]
        assert queries == ["Explain PMEGP", "Who can apply for PMEGP?"]

        async def invalid(self, payload):
            return [{"tool": "discover_schemes", "args": {"terms": ["youth"]}, "confidence": 1}]

        monkeypatch.setattr(PlannerMeter, "__call__", invalid)
        assert client.post("/api/chat", json=body).status_code == 503
        assert len(queries) == 2
