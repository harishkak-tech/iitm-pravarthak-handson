"""React API authorization, settings concurrency, and API compatibility."""
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api import web_admin
from src.admin_auth import create_admin


@pytest.fixture
def web(tmp_path, monkeypatch):
    path = tmp_path / "web.db"
    monkeypatch.setenv("APP_RESULTS_DB", str(path))
    monkeypatch.setenv("APP_AUTH_DB", str(path))
    monkeypatch.setenv("APP_SETTINGS_DB", str(path))
    create_admin(path, "test-password")
    web_admin._sessions.clear()
    web_admin._attempts.clear()
    with TestClient(app) as client:
        yield client


def sign_in(client):
    response = client.post("/api/admin/login", json={"username": "admin", "password": "test-password"})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["token"]}


@pytest.mark.parametrize("path", ["history", "settings", "jobs", "runs/1", "runs/1/failures/report"])
def test_admin_reads_require_login(web, path):
    assert web.get("/api/admin/" + path).status_code == 401


def test_admin_mutations_require_login(web):
    assert web.put("/api/admin/settings", json={"settings": {}, "expected_revision": 1}).status_code == 401
    assert web.post("/api/admin/jobs", json={"expected_revision": 1}).status_code == 401


def test_failure_report_download(web, monkeypatch):
    headers = sign_in(web)
    calls = []
    monkeypatch.setattr(web_admin, "render_report", lambda db, run_id: (calls.append(run_id) or "# Failed cases\n", 2))
    response = web.get("/api/admin/runs/7/failures/report", headers=headers)
    assert response.status_code == 200
    assert calls == [7]
    assert response.text == "# Failed cases\n"
    assert response.headers["content-type"].startswith("text/markdown")
    assert 'golden_run_7_failures.md' in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "no-store"
    def missing(*args):
        raise ValueError("missing")
    monkeypatch.setattr(web_admin, "render_report", missing)
    assert web.get("/api/admin/runs/999/failures/report", headers=headers).status_code == 404


def test_login_logout_and_expiration(web):
    assert web.post("/api/admin/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    headers = sign_in(web)
    assert web.get("/api/admin/history", headers=headers).json() == {"golden_runs": [], "runs": []}
    assert web.post("/api/admin/logout", headers=headers).status_code == 200
    assert web.get("/api/admin/settings", headers=headers).status_code == 401
    headers = sign_in(web)
    web_admin._sessions[headers["Authorization"].removeprefix("Bearer ")] = 0
    assert web.get("/api/admin/settings", headers=headers).status_code == 401


def test_settings_save_rejects_stale_and_invalid_edits(web):
    headers = sign_in(web)
    record = web.get("/api/admin/settings", headers=headers).json()
    assert "$defs" in record["schema"]
    value = {"settings": record["settings"], "expected_revision": record["revision"]}
    response = web.put("/api/admin/settings", json=value, headers=headers)
    assert response.status_code == 200
    assert response.json()["revision"] == record["revision"] + 1
    assert web.put("/api/admin/settings", json=value, headers=headers).status_code == 409
    value["expected_revision"] += 1
    value["settings"]["rag"]["retrieval"]["top_k"] = -1
    assert web.put("/api/admin/settings", json=value, headers=headers).status_code == 422


def test_job_launch_uses_saved_revision(web, monkeypatch):
    headers = sign_in(web)
    called = []
    monkeypatch.setattr(web_admin, "start_job", lambda **kwargs: called.append(kwargs) or "job-id")
    response = web.post("/api/admin/jobs", json={"expected_revision": 7}, headers=headers)
    assert response.json() == {"id": "job-id"}
    assert called == [{"expected_revision": 7}]


def test_recurring_failure_preview_and_snapshot(web, tmp_path, monkeypatch):
    import json
    import sqlite3
    from unittest.mock import Mock
    from src.eval import jobs
    from src.eval.store import SCHEMA
    from src.settings_store import settings_record, save_settings

    headers = sign_in(web)
    path = web_admin.results_database()
    golden = tmp_path / "cases.jsonl"
    entries = [dict(id=key, question=key, expected_behavior="yes", answerability="answerable",
                    evaluation_type="retrieval") for key in ("z", "a", "passed", "missing", "changed")]
    golden.write_text("".join(json.dumps(row) + "\n" for row in entries), encoding="utf-8")
    settings = settings_record()["settings"]
    settings.golden.golden_path = golden
    settings.rag.corpus.directory = tmp_path
    settings.golden.question_limit = 1
    save_settings(settings, expected_revision=1)
    with sqlite3.connect(path) as con:
        con.executescript(SCHEMA)
        for run in (9, 10):
            con.execute("INSERT INTO golden_runs VALUES (?, '', '', '', '', '', NULL, '{}','{}','{}')", (run,))
            for row in entries:
                key = row["id"]
                if key == "missing" and run == 9:
                    continue
                expected = "old" if key == "changed" else "yes"
                con.execute("INSERT INTO golden_results VALUES (NULL, ?, ?, ?, '', ?, ?)",
                            (run, key, key, int(key == "passed" and run == 10),
                             json.dumps({"expected_behavior": expected})))
    url = "/api/admin/jobs/recurring"
    body = {"expected_revision": 2, "run_ids": [10, 9]}
    assert web.post(url + "/preview", json=body).status_code == 401
    def preview(**kwargs):
        return web.post(url + "/preview", json={**body, **kwargs}, headers=headers)
    assert preview(run_ids=[9, 9]).status_code == 400
    assert preview(expected_revision=1).status_code == 409
    data = preview().json()
    assert (data["count"], data["matched"], data["excluded"]) == (1, 2, 1)
    assert data["questions"] == [{"id": "z", "question": "z"}]
    monkeypatch.setattr(jobs.subprocess, "Popen", Mock(return_value=Mock(pid=123)))
    monkeypatch.setattr(web_admin, "start_job", lambda **kw: jobs.start_job(artifacts_root=tmp_path, **kw))
    body["fingerprint"] = "0" * 64
    assert web.post(url, json=body, headers=headers).status_code == 409
    body["fingerprint"] = data["fingerprint"]
    job_id = web.post(url, json=body, headers=headers).json()["id"]
    snapshot = tmp_path / job_id / "recurring-9-10.jsonl"
    assert json.loads(snapshot.read_text()) == entries[0]
    assert settings_record()["settings"].golden.golden_path == golden
    assert json.loads(jobs.get_job(path, job_id)["settings_json"])["golden"]["golden_path"] == str(snapshot)


def test_login_attempts_are_limited(web):
    for _ in range(5):
        assert web.post("/api/admin/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    assert web.post("/api/admin/login", json={"username": "admin", "password": "wrong"}).status_code == 429


def test_public_react_route_keeps_answer_contract(web, monkeypatch):
    from api import main
    from src.pipeline.pipeline import RagAnswer
    answer = RagAnswer(question="My question", content="Supported answer.", sources=["source#1"], cost_usd=0, retries=0)
    mock = AsyncMock(return_value=answer)
    monkeypatch.setattr(main, "_ask_rag", mock)
    response = web.post("/api/ask_rag", json={"question": " My question "})
    assert response.status_code == 200
    assert response.json()["content"] == "Supported answer."
    assert response.json()["sources"] == ["source#1"]
    mock.assert_awaited_once_with("My question")
    assert web.get("/api/health").json() == {"status": "ok"}
    assert web.post("/api/ask_rag", json={"question": "  "}).status_code == 422


def test_admin_prompts_preserve_legacy_generation_and_restore_defaults(web):
    headers = sign_in(web)
    url = "/api/admin/settings"
    record = web.get(url, headers=headers).json()
    cfg = record["settings"]
    fields = record["schema"]["$defs"]["AgentSettings"]["properties"]
    keys = ["planner_system_prompt", "assessment_system_prompt", "hyde_system_prompt"]
    for key in keys:
        del cfg["agent"][key]
    cfg["rag"]["generation"]["system_prompt"] = "Existing generation"
    body = dict(settings=cfg, expected_revision=record["revision"])
    assert web.put(url, json=body, headers=headers).status_code == 200
    saved = web.get(url, headers=headers).json()
    cfg = saved["settings"]
    assert cfg["rag"]["generation"]["system_prompt"] == "Existing generation"
    for key in keys:
        assert cfg["agent"][key] == fields[key]["default"]
        cfg["agent"][key] = "Custom " + key
    body = dict(settings=cfg, expected_revision=saved["revision"])
    assert web.put(url, json=body, headers=headers).status_code == 200
    saved = web.get(url, headers=headers).json()
    assert saved["settings"]["agent"] == cfg["agent"]
    body["expected_revision"] = saved["revision"]
    cfg["agent"]["planner_system_prompt"] = "   "
    assert web.put(url, json=body, headers=headers).status_code == 422
    cfg["agent"]["planner_system_prompt"] = fields["planner_system_prompt"]["default"]
    assert web.put(url, json=body, headers=headers).status_code == 200
    assert web.get(url, headers=headers).json()["settings"]["agent"] == cfg["agent"]
