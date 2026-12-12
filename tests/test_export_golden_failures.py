import json
import sqlite3

import pytest

from scripts.export_golden_failures import main, render_report
from src.eval.store import SCHEMA


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "results.db"
    with sqlite3.connect(path) as con:
        con.executescript(SCHEMA)
        for run in (1, 2):
            con.execute("INSERT INTO golden_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (run, "start", "end", "model", "saved.jsonl", "corpus", None,
                         json.dumps({"secret": "DO_NOT_EXPORT", "rag": {}}), "{}", '{"total":2}'))
        for run, name, passed, extra in (
            (1, "failure", 0, {"evidence": [{"chunk_id": "doc#1", "text": "Supported evidence"}],
                                "retrieved": [{"chunk_id": "doc#2", "text": "Discarded candidate"}]}),
            (1, "success", 1, {}), (2, "other-run", 0, {}),
        ):
            row = {"expected_behavior": "Saved expectation", "judge_reasoning": "Review this omission", **extra}
            con.execute("INSERT INTO golden_results (run_id,entry_id,question,answer_text,pass_fail,result_json) VALUES (?,?,?,?,?,?)",
                        (run, name, name + " question", "Answer with ``` fence", passed, json.dumps(row)))
    return path


def test_report_isolates_run_failures_and_preserves_evidence(database):
    original = database.read_bytes()
    report, count = render_report(database, 1)
    assert count == 1
    for text in ("failure question", "Saved expectation", "Supported evidence", "Discarded candidate", "Review this omission", "````text"):
        assert text in report
    for text in ("success question", "other-run question", "DO_NOT_EXPORT"):
        assert text not in report
    assert database.read_bytes() == original


def test_missing_run_and_legacy_evidence(database):
    with pytest.raises(ValueError, match="does not exist"):
        render_report(database, 99)
    report, _ = render_report(database, 2)
    assert "No selected evidence text was recorded" in report


def test_cli_protects_notes_and_reports_empty_failures(database, tmp_path):
    output = tmp_path / "review.md"
    args = ["--run-id", "1", "--db", str(database), "--output", str(output)]
    assert main(args) == 0
    output.write_text("My review notes", encoding="utf-8")
    with pytest.raises(SystemExit):
        main(args)
    assert output.read_text() == "My review notes"
    with sqlite3.connect(database) as con:
        con.execute("UPDATE golden_results SET pass_fail=1 WHERE run_id=1")
    assert main(args + ["--overwrite"]) == 0
    assert "No failed cases" in output.read_text(encoding="utf-8")
