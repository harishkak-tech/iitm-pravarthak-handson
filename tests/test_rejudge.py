import json
import sqlite3
from unittest.mock import AsyncMock, Mock

import pytest

from src.eval import jobs
from src.eval.judge import JudgeScore
from src.eval.results_reader import read_history, read_results
from src.eval.store import SCHEMA
from src.settings_store import settings_record, save_settings


@pytest.mark.parametrize("fail, blocked", [(False, False), (True, False), (False, True)])
def test_replace_judgments_atomically(tmp_path, monkeypatch, fail, blocked):
    path = tmp_path / "results.db"
    monkeypatch.setenv("APP_RESULTS_DB", str(path))
    settings = settings_record(path)["settings"]
    settings.golden.golden_path = tmp_path / "missing.jsonl"
    settings.golden.judge_system_prompt = "New rubric"
    settings.golden.judge_citation_rubric = "Check citations"
    settings.evaluation.citation_grounding_enabled = True
    settings.golden.batch_size = 1
    save_settings(settings, expected_revision=1, db_path=path)
    with sqlite3.connect(path) as con:
        con.executescript(SCHEMA)
        con.execute("INSERT INTO golden_runs VALUES (15,'start','end','model','old','source',NULL,?,?,?)",
                    (json.dumps({"rag": {"old": True}}), "{}", json.dumps({"total": 2, "passed": 0})))
        for key in ("a", "b"):
            row = dict(id=key, question="q", expected_behavior="original", answer_text="answer",
                       pass_fail=False, abstained=False, answerability="answerable", evaluation_type="direct",
                       citation_validation={"valid": True, "cited_ids": ["c"]}, elapsed_seconds=2,
                       rag_seconds=4, cost_usd=0.01, evidence=[dict(chunk_id="c", text="saved"),
                                                             dict(chunk_id="d", text="other")])
            if blocked and key == "b":
                row.update(agent_diagnostics={"status": "blocked", "cost_incomplete": True},
                           abstained=True, answerability="unanswerable")
            con.execute("INSERT INTO golden_results VALUES(NULL,15,?,'q','answer',0,?)", (key, json.dumps(row)))
    before = read_results(path, 15)
    score = JudgeScore(accuracy=4, groundedness=4, format=4, overall=4, passed=True, reasoning="Updated")
    judge = AsyncMock(side_effect=[score, RuntimeError("failed") if fail else score])
    monkeypatch.setattr("src.eval.rejudge.judge_answer", judge)
    monkeypatch.setattr(jobs.subprocess, "Popen", Mock(return_value=Mock(pid=123)))
    job = jobs.start_job(db_path=path, artifacts_root=tmp_path, rejudge_id=15)
    assert jobs.execute_job(path, job) == int(fail)
    assert judge.await_count == 2
    assert judge.call_args.kwargs["source_context"] == "[c]\nsaved"
    assert judge.call_args.kwargs["rubric"] == "New rubric\nCheck citations"
    run, = read_history(path)["golden_runs"]
    assert run["id"] == 15 and run["settings"]["rag"] == {"old": True}
    after = read_results(path, 15)
    if fail:
        assert before == after and run["summary"]["passed"] == 0
    else:
        assert run["summary"]["kpis"]["task_success"]["rate"] == (.5 if blocked else 1)
        assert run["summary"]["judge_passed"] == 2
        if blocked:
            assert run["summary"]["kpis"]["correct_abstention"]["rate"] == 0
            assert run["summary"]["kpis"]["mean_generation_cost_usd"] is None
        assert run["summary"]["kpis"]["latency_p50_seconds"] == 4
        assert all(row["judge_reasoning"] == "Updated" for row in after)
        assert [row["evidence"] for row in after] == [row["evidence"] for row in before]
        with sqlite3.connect(path) as con:
            assert con.execute("SELECT sum(pass_fail) FROM golden_results").fetchone()[0] == (1 if blocked else 2)
