import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from api import web_admin, web_agent
from api.main import app
from src.agents import tools


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(web_agent.session, "DB", tmp_path / "chat.db")
    monkeypatch.setattr(web_agent, "turns", {})
    monkeypatch.setattr(web_admin, "_sessions", {"alice":time.monotonic()+100,"bob":time.monotonic()+100})
    with TestClient(app) as c:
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
    monkeypatch.setattr(eval_m3, "CASES", [("10% of 100", "completed", None, "10.00")])
    assert client.post(url+"/evaluate").status_code == 401
    assert client.post(url+"/evaluate", headers=A).json()["summary"]["task_success"] == 1
    assert not client.get(url,headers=A).json()["runs"]


def test_disable_and_expire(client):
    sid=str(uuid4())
    assert ask(client,sid,"latest PMEGP",enabled=[])["status"]=="blocked"
    assert ask(client,sid,"5% of 100",memory=False)["status"]=="completed"
    assert not client.get(url,headers=A).json()["conversations"]
    token=ask(client,sid,"latest PMEGP")["pending"]["ticket"]
    next(iter(web_agent.turns.values())).expires=0
    assert client.post(url+"/review/"+token,headers=A,json={"approve":True}).status_code==409
