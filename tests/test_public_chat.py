from fastapi.testclient import TestClient
from api import main
from src.agents.dynamic import PlannerMeter


def test_chat_resolves_followup_and_restricts_tools(monkeypatch):
    queries = []
    planned = []

    async def retrieve(question):
        queries.append(question)
        return main.SingleAnswer(question=question, content="Overview", cost_usd=0, retries=0)

    async def plan(self, payload):
        planned.append(payload)
        return [{"tool": "policy", "args": {"query": "Who can apply for PMEGP?"}, "confidence": 1}]

    monkeypatch.setattr(PlannerMeter, "__call__", plan)
    monkeypatch.setattr(main, "_ask_rag", retrieve)
    with TestClient(main.app) as client:
        first = client.post("/api/chat", json={"question": "Explain PMEGP"}).raise_for_status().json()
        assert not planned
        body = {"question": "Who can apply?", "history": [
            {"question": first["question"], "answer": first["content"]}]}
        second = client.post("/chat", json=body).raise_for_status().json()
        assert second["question"] == "Who can apply?"
        assert planned[0]["history"] == [["Explain PMEGP", "Overview"]]
        assert planned[0]["enabled_tools"] == ["policy"]
        assert queries == ["Explain PMEGP", "Who can apply for PMEGP?"]

        async def invalid(self, payload):
            return [{"tool": "discover_schemes", "args": {"terms": ["youth"]}, "confidence": 1}]

        monkeypatch.setattr(PlannerMeter, "__call__", invalid)
        assert client.post("/api/chat", json=body).status_code == 503
        assert len(queries) == 2
