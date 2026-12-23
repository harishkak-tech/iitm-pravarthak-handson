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
    monkeypatch.setattr(eval_m3, "CASES", [("10% of 100 subsidy", "completed", None, "10.00", [calculation(10, 100)])])
    assert client.post(url+"/evaluate").status_code == 401
    assert client.post(url+"/evaluate", headers=A).json()["summary"]["task_success"] == 1
    assert not client.get(url,headers=A).json()["runs"]


def test_disable_and_expire(client):
    sid=str(uuid4())
    assert ask(client,sid,"latest PMEGP",enabled=[])["status"]=="blocked"
    client.responses.extend([fixed_response(calculation(5, 100)), fixed_response(WEB)])
    assert ask(client,sid,"5% of 100 subsidy",memory=False)["status"]=="completed"
    assert not client.get(url,headers=A).json()["conversations"]
    token=ask(client,sid,"latest PMEGP")["pending"]["ticket"]
    next(iter(web_agent.turns.values())).expires=0
    assert client.post(url+"/review/"+token,headers=A,json={"approve":True}).status_code==409


def test_model_controls_routing_even_for_legacy_client(client, monkeypatch):
    from src.agents import retrieval
    seen, searches = [], []

    async def search(args, agent):
        searches.append(args.query)
        return tools.Result(text="No passages found.")

    monkeypatch.setattr(retrieval, "search", search)

    async def choose(self, payload):
        seen.append(payload)
        if payload.get("phase") == "assess":
            return []
        return [{"tool": "policy", "args": {"query": "Explain subsidy limits", "strategy": "hybrid", "top_k": 8, "rerank": True},
                 "confidence": 0.4}]

    monkeypatch.setattr(web_agent.PlannerMeter, "__call__", choose)
    result = ask(client, str(uuid4()), "10% of 100 subsidy", model=False, enabled=["policy"])
    assert seen[0]["enabled_tools"] == ["policy"]
    assert result["status"] == "completed" and result["plan"] == ["policy", "policy"]
    assert any(p.get("phase") == "replan" for p in seen)
    assert searches == ["Explain subsidy limits", "10% of 100 subsidy"]


def test_planner_outage_never_runs_keyword_route(client, monkeypatch):
    async def unavailable(self, payload):
        raise TimeoutError("private provider error")

    monkeypatch.setattr(web_agent.PlannerMeter, "__call__", unavailable)
    result = ask(client, str(uuid4()), "10% of 100 subsidy")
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
        assert ask(client, sid, "5% of 100 subsidy")["status"] == "completed"
        assert seen[-1]["history"] == []
        assert seen[-1]["summary"] == {"amount": "100", "percent": "5"}
    assert len(client.get(url+"/sessions/"+new, headers=A).json()["messages"]) == 1


def test_individual_extraction(client, monkeypatch, tmp_path):
    import sqlite3
    from contextlib import closing
    from src.pipeline.pipeline import RagAnswer

    path = url + "/extraction"
    db = tmp_path / "test.db"
    monkeypatch.setattr(web_agent.catalogue, "DB", db)
    assert client.post(path, json={"scheme":"ABC"}).status_code == 401
    assert client.post(path+"/retrieve", json={"query":"ABC"}).status_code == 401
    assert client.post(path, headers=A, json={"scheme":"ABC"}).status_code == 409
    with closing(sqlite3.connect(db)) as conn:
        conn.executescript("""
            CREATE TABLE scheme_metadata(name,umbrella,parent,source,page,level);
            INSERT INTO scheme_metadata VALUES('ABC','ABC',NULL,'file.pdf',2,'primary');
            CREATE TABLE pages(source,page,body);
            INSERT INTO pages VALUES('file.pdf',2,'ABC mentions XYZ');
        """)
    def check(term):
        return client.post(path, headers=A, json={"scheme":term}).raise_for_status().json()
    assert check("abc")["records"][0]["level"] == "primary"
    assert check("XYZ")["records"] == []
    assert check("XYZ")["pages"][0]["page"] == 2
    assert check("%")["pages"] == []

    async def fake(query):
        return RagAnswer(question=query,content="No answer",abstained=True,
                         retrieved=[{"source":"file.pdf","text":"ABC mentions XYZ"}])
    monkeypatch.setattr(tools, "policy_diagnostics", fake)
    result = client.post(path+"/retrieve",headers=A,json={"query":"Explain XYZ"}).raise_for_status().json()
    assert result["abstained"] and result["retrieved"][0]["source"] == "file.pdf"
    assert not client.get(url,headers=A).json()["runs"]


def test_ordered_trace_and_logs(client, caplog):
    import json
    sid = str(uuid4())
    client.responses.append(fixed_response(calculation(5, 100), calculation(5, 100)))
    result = ask(client, sid, "5% of 100 subsidy")
    path = url+"/traces/"+result["trace_id"]
    assert client.get(path).status_code == 401
    assert client.get(path,headers=B).status_code == 404
    events = client.get(path,headers=A).json()
    timings = [e for e in events if e["stage"] == "Processing time"]
    assert [e["name"] for e in timings] == ["Planning", "calculate_benefit", "calculate_benefit", "Output checks"]
    assert [e["step"] for e in timings if "step" in e] == [1, 2]
    assert all(e["elapsed_ms"] >= 0 for e in timings)
    assert result["timings"][1]["parts"] == timings[1]["parts"]
    pairs = [e for e in events if e["stage"].startswith("TOOL_")]
    assert [e["order"] for e in pairs] == [1,1,2,2]
    assert pairs[0]["parameters"] == {"amount":"[withheld]", "percent":5}
    assert "5.00" in pairs[1]["response"]
    rows = [json.loads(r.getMessage().split(" ",1)[1]) for r in caplog.records
            if r.getMessage().startswith(("TOOL_CALL ", "TOOL_RESPONSE "))]
    assert all(r["trace_id"] == result["trace_id"] for r in rows)
    assert [r["order"] for r in rows] == [1,1,2,2]


def test_public_multi_search_trace(client, monkeypatch):
    from src.pipeline.pipeline import RagAnswer
    schemes = ["PMKVY", "PMAY-U", "NULM", "PM Vishwakarma"]
    client.responses.append(fixed_response(*[("policy",{"query":"Explain "+s, "strategy": "hybrid", "top_k": 8, "rerank": True}) for s in schemes]))

    from src.agents import retrieval
    client.responses.append(fixed_response())
    async def search(args,agent):
        if "NULM" in args.query:
            return tools.Result(text="0 passages")
        return tools.Result(text="1 passage",evidence=[dict(source="s",chunk_id=args.query,text=args.query)])
    async def synthesize(question,queries,evidence,settings):
        assert len(evidence)==3 and len(queries)==4
        return dict(content="PM Vishwakarma supported, NULM missing.",sources=["s"],
                    reason="partial",validation={},cost=0,elapsed=0)
    monkeypatch.setattr(retrieval,"search",search)
    monkeypatch.setattr(retrieval,"synthesize",synthesize)
    response=client.post("/api/chat",json={"question":"More details about these schemes?",
        "history":[{"question":"Which schemes?", "answer":", ".join(schemes)}]}).raise_for_status().json()
    assert response["reason"] == "partial" and "PM Vishwakarma" in response["content"]
    row=client.get(url+"/traces",headers=A).json()[0]
    events=client.get(url+"/traces/"+row["id"],headers=A).json()
    assert [e["parameters"]["query"] for e in events if e["stage"]=="TOOL_CALL"] == ["Explain "+s for s in schemes]
    assert len([e for e in events if e["stage"]=="TOOL_RESPONSE"]) == 4


def test_trace_failure_and_redaction(client, caplog):
    import asyncio
    from src import retrieval_trace as audit

    async def fail():
        raise TimeoutError("private error details")

    with audit.capture("Public chat", "email me at person@example.org") as trace:
        with pytest.raises(TimeoutError):
            asyncio.run(audit.invoke("policy", {"query":"token abc123"}, fail))
        audit.passages("who qualifies", [{"chunk_id":"abc", "source":"x", "text":"example"}],
                       [{"chunk_id":"abc"}], "hybrid", "local")
    events = client.get(url+"/traces/"+trace["id"], headers=A).json()
    assert events[0]["parameters"]["query"] == "[withheld]"
    assert events[1]["error"] == "TimeoutError"
    assert events[2]["hits"][0]["kept"]
    assert "private error details" not in caplog.text and "abc123" not in caplog.text
    assert client.get(url+"/traces", headers=A).json()[0]["question"] == "[withheld]"


def test_scope_rejection_has_no_plan_or_saved_turn(client):
    sid = str(uuid4())
    async def reject(payload):
        return "out_of_scope"

    client.responses.append(reject)
    result = ask(client, sid, "Tell me a joke")
    assert result["planner"] == "model" and result["plan"] == []
    assert result["trace"] == [] and not result["sources"]
    assert "eligibility" in result["answer"]
    assert client.get(url+"/sessions/"+sid, headers=A).json() == {"context": {}, "messages": []}
