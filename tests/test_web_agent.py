import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from api import web_admin, web_agent
from api.main import app
from src.agents import tools
from scripts.eval_m3 import WEB, OFFICE, fixed_response, calculation


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(web_agent.session, "DB", tmp_path / "chat.db")
    monkeypatch.setattr(web_agent, "turns", {})
    monkeypatch.setattr(web_admin, "_sessions", {"alice":time.monotonic()+100,"bob":time.monotonic()+100})
    responses = []

    async def fake_model(self, payload):
        if not responses:
            pytest.fail("Unexpected model request")
        return await responses.pop(0)(payload)
    monkeypatch.setattr(web_agent.PlannerMeter, "__call__", fake_model)
    with TestClient(app) as c:
        c.responses = responses
        yield c


A = {"Authorization":"Bearer alice"}
B = {"Authorization":"Bearer bob"}
url = "/api/admin/agent"


def ask(client, sid, question, **kwargs):
    return client.post(url+"/ask",headers=A,json={"conversation":sid,"question":question,**kwargs}).raise_for_status().json()


def test_history_metrics_and_access(client):
    sid = str(uuid4())
    assert client.get(url).status_code == 401
    ask(client,sid,"My project cost is 10 lakh")
    ask(client,sid,"Rate is 10%")
    client.responses.append(fixed_response(calculation(10, 1000000)))
    result = ask(client,sid,"Calculate my subsidy")
    assert "100000.00" in result["answer"]
    path = url+"/sessions/"+sid
    assert len(client.get(path,headers=A).json()["messages"]) == 3
    assert not client.get(path,headers=B).json()["messages"]
    run = url+"/runs/"+result["id"]
    assert client.put(run,headers=B,json={"passed":True}).status_code == 404
    assert client.put(run,headers=A,json={"passed":True}).status_code == 200
    assert client.get(url,headers=A).json()["metrics"]["task_success"] == 1
    assert client.get(url,headers=B).json()["metrics"]["tasks"] == 0
    client.delete(path,headers=A)
    assert not client.get(path,headers=A).json()["messages"]


def test_one_time_approval(client,monkeypatch):
    calls = []
    async def fake(*args):
        calls.append(args)
        return {"results":[{"title":"Test","url":"https://pib.gov.in/test"}]}
    monkeypatch.setattr(tools,"post",fake)
    monkeypatch.setenv("TAVILY_API_KEY","mock")
    sid=str(uuid4())
    client.responses.append(fixed_response(WEB, OFFICE))
    result=ask(client,sid,"latest PMEGP; nearest post office 600001")
    assert result["status"]=="pending" and not calls
    path=url+"/review/"+result["pending"]["ticket"]
    assert client.post(path,headers=B,json={"approve":True}).status_code == 409
    assert client.post(path,headers=A,json={"approve":"yes"}).status_code == 422
    second=client.post(path,headers=A,json={"approve":True}).json()
    assert len(calls)==1 and second["pending"]["request"]["tool"]=="find_nearby_services"
    assert client.post(path,headers=A,json={"approve":True}).status_code==409
    denied=client.post(url+"/review/"+second["pending"]["ticket"],headers=A,json={"approve":False})
    assert denied.json()["status"]=="escalated" and len(calls)==1


def test_evaluation_is_separate(client, monkeypatch):
    from scripts import eval_m3
    monkeypatch.setattr(eval_m3, "CASES", [("10% of 100", "completed", None, "10.00", [calculation(10, 100)])])
    assert client.post(url+"/evaluate").status_code == 401
    assert client.post(url+"/evaluate", headers=A).json()["summary"]["task_success"] == 1
    assert not client.get(url,headers=A).json()["runs"]


def test_disable_and_expire(client):
    sid=str(uuid4())
    assert ask(client,sid,"latest PMEGP",enabled=[])["status"]=="blocked"
    client.responses.extend([fixed_response(calculation(5, 100)), fixed_response(WEB)])
    assert ask(client,sid,"5% of 100",memory=False)["status"]=="completed"
    assert not client.get(url,headers=A).json()["conversations"]
    token=ask(client,sid,"latest PMEGP")["pending"]["ticket"]
    next(iter(web_agent.turns.values())).expires=0
    assert client.post(url+"/review/"+token,headers=A,json={"approve":True}).status_code==409


def test_model_controls_routing_even_for_legacy_client(client, monkeypatch):
    seen = []

    async def choose(self, payload):
        seen.append(payload)
        return [{"tool": "policy", "args": {"query": "Explain subsidy limits"},
                 "confidence": 0.4}]

    monkeypatch.setattr(web_agent.PlannerMeter, "__call__", choose)
    result = ask(client, str(uuid4()), "10% of 100", model=False, enabled=["policy"])
    assert seen[0]["enabled_tools"] == ["policy"]
    assert result["status"] == "pending" and result["plan"] == ["policy"]


def test_planner_outage_never_runs_keyword_route(client, monkeypatch):
    async def unavailable(self, payload):
        raise TimeoutError("private provider error")

    monkeypatch.setattr(web_agent.PlannerMeter, "__call__", unavailable)
    result = ask(client, str(uuid4()), "10% of 100")
    assert result["status"] == "blocked" and result["plan"] == []
    assert "Planner unavailable" in result["answer"]
    assert "private" not in result["answer"]


def test_new_chat_and_clear_isolate_planner_context(client):
    old, new = str(uuid4()), str(uuid4())
    ask(client, old, "My project cost is 10 lakh")
    ask(client, old, "Rate is 15%")
    seen = []

    async def capture(payload):
        seen.append(dict(payload, summary=payload["summary"].copy()))
        return await fixed_response(calculation(5, 100))(payload)

    for sid in (new, old):
        if sid == old:
            assert client.get(url+"/sessions/"+old, headers=A).json()["messages"]
            client.delete(url+"/sessions/"+old, headers=A).raise_for_status()
            assert client.get(url+"/sessions/"+old, headers=A).json() == {"context": {}, "messages": []}
        client.responses.append(capture)
        assert ask(client, sid, "5% of 100")["status"] == "completed"
        assert seen[-1]["history"] == []
        assert seen[-1]["summary"] == {"amount": "100", "percent": "5"}
    assert len(client.get(url+"/sessions/"+new, headers=A).json()["messages"]) == 1
