import json
import sqlite3
import time
from contextlib import closing

import pymupdf
import pytest
from fastapi.testclient import TestClient

from api import web_admin
from api.main import app
from src.agents import catalogue, metadata_llm

URL = "/api/admin/agent/metadata-review"
AUTH = {"Authorization":"Bearer reviewer"}
TEXT = "Urban Skills Scheme offers Job Training (JT) to youth."


def pdf(path, text):
    with pymupdf.open() as doc:
        doc.new_page().insert_text((50, 60), "Primary scheme: Urban Skills Scheme")
        doc.new_page().insert_text((50, 60), text)
        doc.save(path)


@pytest.fixture
def review_client(tmp_path, monkeypatch):
    db = tmp_path / "catalogue.db"
    monkeypatch.setattr(catalogue, "DB", db)
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setenv("M3_METADATA_MODE", "llm")
    monkeypatch.setattr(web_admin, "_sessions", {"reviewer":time.monotonic()+300})
    pdf(tmp_path / "jobs.pdf", TEXT)
    bad = [{"name":"Job Training","page":2,"level":"component","evidence":"wrong quote"},
           {"name":"Bad","level":"unknown","page":2,"evidence":"unknown"}]
    monkeypatch.setattr(metadata_llm, "request_batch", lambda *a:json.dumps({"items":bad}))
    catalogue.build(tmp_path,db)
    with TestClient(app) as client:
        yield client


def corrected():
    return dict(name="Job Training",page=2,level="component",umbrella="Urban Skills Scheme",
                evidence=TEXT,tags=["youth"],aliases=["JT"])


def queue(client):
    return client.get(URL, headers=AUTH).raise_for_status().json()


def test_review_edit_approve_reject_and_rebuild(review_client,tmp_path):
    c = review_client
    assert c.get(URL).status_code == 401
    assert c.get(URL+"/history").status_code == 401
    rows = queue(c)
    assert len(rows) == 2
    ids = {r["proposal"]["name"]:r["id"] for r in rows}
    path = URL+"/"+ids["Job Training"]
    assert c.get(path).status_code == 401
    assert c.get(path,headers=AUTH).json()["body"] == TEXT
    assert c.get(path+"?page=1",headers=AUTH).json()["body"].startswith("Primary scheme")
    assert c.get(path+"?page=4",headers=AUTH).status_code == 422
    body = dict(action="approve",item=corrected(),note="Checked the PDF")
    assert c.post(path+"/decision",json=body).status_code == 401
    for change in [dict(evidence="Invented Job Training"),dict(parent="Missing"),
                   dict(aliases=["fake"]),dict(page=1),dict(parent="Job Training")]:
        invalid = {**body,"item":{**corrected(),**change}}
        assert c.post(path+"/decision",json=invalid,headers=AUTH).status_code == 422
    assert len(queue(c)) == 2
    c.post(path+"/decision",json=body,headers=AUTH).raise_for_status()
    assert c.post(path+"/decision",json=body,headers=AUTH).status_code == 409
    c.post(URL+"/"+ids["Bad"]+"/decision",json={"action":"reject"},headers=AUTH).raise_for_status()
    assert queue(c) == []
    for _ in range(2):
        assert queue(c) == []
        assert catalogue.hierarchy("Urban Skills Scheme","component",catalogue.DB)[0][0]=="Job Training"
        with closing(sqlite3.connect(catalogue.DB)) as db:
            assert db.execute("SELECT method,review_required FROM scheme_components").fetchone()==("manual",0)
            assert db.execute("SELECT alias FROM scheme_aliases").fetchall()==[("JT",)]
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
        catalogue.build(tmp_path,catalogue.DB)
    history = c.get(URL+"/history",headers=AUTH).json()
    assert [h["action"] for h in history] == ["reject","approve"]
    assert history[1]["note"] == "Checked the PDF"
    assert history[1]["correction"]["evidence"] == TEXT
    assert history[1]["original"]["evidence"] == "wrong quote"
    pdf(tmp_path/"jobs.pdf",TEXT+" New version.")
    catalogue.build(tmp_path,catalogue.DB)
    assert len(queue(c)) == 2
    assert not catalogue.hierarchy("Urban Skills Scheme","component",catalogue.DB)
    assert c.post(path+"/decision",json=body,headers=AUTH).status_code == 409


def test_reextraction_is_draft_only(review_client,monkeypatch):
    c=review_client
    path=URL+"/"+queue(c)[0]["id"]+"/reextract?page=2"
    calls=[]

    def extract(model,payload):
        calls.append(json.loads(payload))
        return json.dumps({"items":[corrected(),{**corrected(),"name":"Invented"}]})

    monkeypatch.setattr(metadata_llm,"request_batch",extract)
    assert c.post(path).status_code==401
    assert not calls
    result=c.post(path,headers=AUTH).raise_for_status().json()
    assert [r["name"] for r in result]==["Job Training"]
    assert calls[0]["pages"]==[{"page":2,"text":TEXT}]
    assert len(queue(c))==2
    assert not catalogue.hierarchy("Urban Skills Scheme","component",catalogue.DB)
    assert c.get(URL+"/history",headers=AUTH).json()==[]
