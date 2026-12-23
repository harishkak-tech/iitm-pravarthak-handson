import asyncio
import json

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


def test_chat_stream_recovery_and_final_answer(monkeypatch):
    from src.agents import retrieval, tools

    async def plan(self, payload):
        if payload.get("phase") == "assess":
            return []
        query = "second search" if payload.get("phase") == "replan" else "first search"
        return [dict(tool="policy", confidence=1, args=dict(query=query, strategy="lexical",
                                                          top_k=8, rerank=False))]

    attempts = []
    async def search(args, agent):
        attempts.append(args.query)
        if len(attempts) == 1:
            raise TimeoutError()
        return tools.Result(text="internal tool result", evidence=[
            dict(text="policy text", chunk_id="p1", source="doc")])

    async def generate(question, queries, evidence, settings):
        if len(queries) == 1:
            return dict(content="rejected draft", sources=[], reason="citation_rejected", cost=0, elapsed=0)
        return dict(content="Verified [p1]", sources=["p1"], reason="answered", cost=0, elapsed=0)

    monkeypatch.setattr(PlannerMeter, "__call__", plan)
    monkeypatch.setattr(retrieval, "search", search)
    monkeypatch.setattr(retrieval, "synthesize", generate)
    with TestClient(main.app) as client:
        response = client.post("/api/chat/stream", json={"question": "Training benefits?"})
    assert response.headers["content-type"].startswith("application/x-ndjson")
    assert "rejected draft" not in response.text and "internal tool result" not in response.text
    *updates, final = [json.loads(line) for line in response.iter_lines()]
    assert [event.pop("passages") for event in updates if event["stage"] == "assessing"] == [1, 1]
    assert updates == [{"type": "status", "stage": stage} for stage in (
        "planning", "searching", "retrying", "assessing", "generating",
        "replanning", "searching", "assessing", "generating")]
    assert final["type"] == "final"
    assert final["answer"]["content"] == "Verified [p1]"
    assert "agent_diagnostics" not in final["answer"]


def test_chat_stream_delivers_progress_before_completion_and_cancels(monkeypatch):
    async def check():
        cancelled = asyncio.Event()
        async def slow_chat(q, progress):
            progress("planning")
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()
        monkeypatch.setattr(main, "run_chat", slow_chat)
        stream = main.chat_events(main.ChatQuestion(question="Training benefits?"))
        first = await asyncio.wait_for(anext(stream), 2)
        assert json.loads(first) == {"type": "status", "stage": "planning"}
        await stream.aclose()
        assert cancelled.is_set()
    asyncio.run(check())


def test_chat_stream_handles_errors_without_leaking_details(monkeypatch):
    async def broken(q, progress):
        raise RuntimeError("private provider details")
    with TestClient(main.app) as client:
        blocked = client.post("/chat/stream", json={"question":"https://example.org"})
        assert blocked.json()["type"] == "error"
        monkeypatch.setattr(main, "run_chat", broken)
        response = client.post("/chat/stream", json={"question":"Training benefits?"})
        assert response.json()["type"] == "error"
        assert "private provider details" not in response.text


def test_off_topic_stream_skips_retrieval_even_after_policy_question(monkeypatch):
    from unittest.mock import AsyncMock
    from src.agent_prompts import SCOPE_REPLY

    planner = AsyncMock(return_value='out_of_scope')
    monkeypatch.setattr(PlannerMeter, "__call__", planner)
    with TestClient(main.app) as client:
        for question in ("What's the weather in Chennai?", "Write Python code", "10% of 100"):
            response = client.post("/api/chat/stream", json={
                "question": question, "history": [{"question": "Explain PMEGP", "answer": "Overview"}]})
            progress, final = [json.loads(line) for line in response.iter_lines()]
            assert progress["stage"] == "planning"
            assert final["type"] == "final"
            assert final["answer"]["reason"] == "out_of_scope"
            assert final["answer"]["content"] == SCOPE_REPLY
            assert not final["answer"]["sources"]
    assert planner.await_count == 3
