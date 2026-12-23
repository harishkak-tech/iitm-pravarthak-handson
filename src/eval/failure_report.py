"""Read-only Markdown reports for saved golden-run failures."""

from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3


def block(value) -> str:
    """Keep saved model text literal, including embedded Markdown fences."""
    text = "Not recorded" if value is None else str(value)
    fence = "`" * max(3, 1 + max((len(x) for x in re.findall(r"`+", text)), default=0))
    return f"{fence}text\n{text}\n{fence}"


def render_report(db: Path, run_id: int) -> tuple[str, int]:
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as con:
        con.row_factory = sqlite3.Row
        run = con.execute("SELECT * FROM golden_runs WHERE id=?", (run_id,)).fetchone()
        if run is None:
            raise ValueError(f"Golden run {run_id} does not exist in {db}")
        records = con.execute(
            "SELECT * "
            "FROM golden_results WHERE run_id=? ORDER BY id", (run_id,)
        ).fetchall()
    records = [dict(record) for record in records]
    for record in records:
        saved = json.loads(record["result_json"])
        for key in ("question", "answer_text", "pass_fail"):
            record.setdefault(key, saved.get(key))
        record.setdefault("entry_id", saved.get("id"))
    failed = [record for record in records if not record["pass_fail"]]
    settings = json.loads(run["settings_json"])
    rag = settings.get("rag", {})
    judge = json.loads(run["judge_settings_json"])
    summary = json.loads(run["summary_json"])
    lines = [f"# Golden-set failures — run {run_id}", "",
             f"Saved cases: {len(records)} | Passed: {len(records) - len(failed)} | Failed: {len(failed)}", "",
             "This report uses the saved run, not the current golden set or application settings. "
             "Retrieval hit is a document-level signal, not proof that the required passage was supplied. "
             "Judge scores and explanations are recorded observations, not a root-cause diagnosis.", "",
             "## Run configuration", ""]
    config = {k: run[k] for k in ("started_at", "completed_at", "model", "golden_path", "corpus_dir", "entry_limit")}
    # Export diagnostic configuration, not connection URLs, credentials or whole settings blobs.
    config["evaluation_mode"] = settings.get("golden",{}).get("mode","unrecorded")
    if config["evaluation_mode"] == "agentic":
        config["agent_limits"] = settings.get("agent",{})
    config.update(retrieval=rag.get("retrieval", {}), generation=rag.get("generation", {}),
                  judge={k: judge[k] for k in ("model", "use_fake", "citation_grounding_enabled") if k in judge})
    lines += [block(json.dumps(config, ensure_ascii=False, indent=2)), ""]
    if summary.get("total") is not None and summary["total"] != len(records):
        lines += [f"Warning: saved summary total is {summary['total']}, but {len(records)} result rows exist.", ""]
    if not failed:
        lines += ["No failed cases in this run.", ""]
    for number, record in enumerate(failed, 1):
        row = json.loads(record["result_json"])
        lines += [f"## Failure {number}", "", "### Case and diagnostics", ""]
        diagnostics = {"id": record["entry_id"]}
        diagnostics.update({k: row.get(k) for k in (
            "document", "source_documents", "answerability", "evaluation_type", "selected_document",
            "retrieval_hit", "abstained", "answer_reason", "judge_accuracy", "judge_groundedness",
            "judge_format", "judge_overall", "judge_pass", "citation_validation", "cache_hit",
            "agent_diagnostics", "kb_version", "rag_seconds", "judge_seconds", "elapsed_seconds", "cost_usd", "discarded_ids")})
        lines += [block(json.dumps(diagnostics, ensure_ascii=False, indent=2)), ""]
        for title, value in (
            ("Question", record["question"]), ("Expected answer / behaviour", row.get("expected_behavior")),
            ("Actual answer", record["answer_text"]), ("Judge explanation", row.get("judge_reasoning")),
        ):
            lines += [f"### {title}", "", block(value), ""]
        if row.get("raw_answer") and row["raw_answer"] != record["answer_text"]:
            lines += ["### Raw answer before citation processing", "", block(row["raw_answer"]), ""]
        lines += ["### Selected evidence", ""]
        evidence = row.get("evidence") or []
        if evidence:
            for hit in evidence:
                details = {k: hit.get(k) for k in ("chunk_id", "source", "score", "rerank_score")}
                lines += [block(json.dumps(details, ensure_ascii=False)), "", block(hit.get("text")), ""]
        elif row.get("contexts"):
            lines += ["Only context text was recorded; chunk identifiers are unavailable.", ""]
            for context in row["contexts"]:
                lines += [block(context), ""]
        else:
            lines += ["No selected evidence text was recorded. Passage-level retrieval cannot be assessed from this row.", ""]
        selected = {h.get("chunk_id") for h in evidence}
        other = [h for h in (row.get("retrieved") or []) if h.get("chunk_id") not in selected]
        if other:
            lines += ["### Other retrieved candidates", "",
                      "These candidates are not recorded in the selected evidence above; they are not necessarily generation context.", ""]
            for hit in other:
                lines += [block(json.dumps({k: hit.get(k) for k in ("chunk_id", "source", "score", "rerank_score")}, ensure_ascii=False)), "", block(hit.get("text")), ""]
        lines += ["### Reviewer notes", "", "- Cause: pending review", "- Evidence / proposed fix:", ""]
    return "\n".join(lines), len(failed)


