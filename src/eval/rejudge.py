"""Replace judge results atomically, without executing the RAG pipeline."""
import asyncio
from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
from time import perf_counter

from .judge import judge_answer, judge_config, judge_context
from .rag_metrics import compute_kpis, outcome


async def rejudge(path, run_id, settings, progress):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as con:
        con.execute("BEGIN")
        run = con.execute("SELECT settings_json, summary_json FROM golden_runs WHERE id=?", (run_id,)).fetchone()
        if not run:
            raise ValueError("Saved run not found.")
        original, summary = map(json.loads, run)
        records = con.execute("SELECT entry_id, result_json FROM golden_results WHERE run_id=? ORDER BY id",
                              (run_id,)).fetchall()
    rows = [json.loads(payload) for _, payload in records]
    total = len(rows)
    if not total or total != summary["total"]:
        raise ValueError("Incomplete saved run. No scores were changed.")
    config = judge_config(settings)
    for (key, _), row in zip(records, rows):
        if (key != row["id"] or not isinstance(row.get("evidence"), list)
                or (not row["evidence"] and (row.get("contexts") or outcome(row) == "answered"))
                or any(not h.get("chunk_id") or not h.get("text") for h in row["evidence"])):
            raise ValueError(f"Missing saved evidence for {key}. No scores were changed.")

    async def score(row):
        enabled = config["citation_grounding_enabled"]
        judge_start = perf_counter()
        result = await judge_answer(
            question=row["question"], expected_behavior=row["expected_behavior"],
            candidate_answer=row["answer_text"], answerability=row["answerability"],
            evaluation_type=row["evaluation_type"], citation_grounding_enabled=enabled,
            source_context=judge_context(row["evidence"], row.get("citation_validation", {}), enabled),
            model=config["model"], use_fake=config["use_fake"], rubric=config["rubric"],
        )
        row["judge_seconds"] = perf_counter() - judge_start
        completed = outcome(row) != "failed"
        row.update(pass_fail=result.passed and completed, judge_pass=result.passed, judge_accuracy=result.accuracy,
                   judge_groundedness=result.groundedness, judge_format=result.format,
                   judge_overall=result.overall, judge_reasoning=result.reasoning)

    progress(0, total)
    batch = settings.golden.batch_size
    started = perf_counter()
    for offset in range(0, total, batch):
        await asyncio.gather(*(score(row) for row in rows[offset:offset + batch]))
        progress(min(offset + batch, total), total)

    passed = sum(row["pass_fail"] for row in rows)
    judge_passed = sum(row["judge_pass"] for row in rows)
    abstentions = sum(outcome(row) == "abstained" for row in rows)
    summary.update(abstentions=abstentions, abstention_rate=abstentions / total)
    summary.update(passed=passed, pass_rate=passed / total, judge_passed=judge_passed,
                   judge_pass_rate=judge_passed / total, total_judge_seconds=perf_counter() - started,
                   judge_log_path="", kpis=compute_kpis(rows))
    for kind in ("answerable", "unanswerable"):
        group = [row for row in rows if row["answerability"] == kind]
        count = sum(row["pass_fail"] for row in group)
        summary[kind + "_passed"] = count
        summary[kind + "_pass_rate"] = count / max(1, len(group))
    for field in ("accuracy", "groundedness", "overall", "format"):
        summary[f"judge_{field}_avg"] = sum(row[f"judge_{field}"] for row in rows) / total
    for section, keys in (("golden", ("judge_system_prompt", "judge_citation_rubric")),
                          ("evaluation", ("judge_model", "judge_use_fake", "citation_grounding_enabled"))):
        for key in keys:
            original.setdefault(section, {})[key] = getattr(getattr(settings, section), key)
    config["rejudged_at"] = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(path, timeout=30)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        current = con.execute("SELECT settings_json, summary_json FROM golden_runs WHERE id=?", (run_id,)).fetchone()
        if current != run:
            raise ValueError("Run changed during evaluation. Reload and try again.")
        updated = con.executemany(
            "UPDATE golden_results SET pass_fail=?, result_json=? WHERE run_id=? AND entry_id=? AND result_json=?",
            [(int(row["pass_fail"]), json.dumps(row), run_id, key, previous)
             for (key, previous), row in zip(records, rows)])
        if updated.rowcount != total:
            raise ValueError("Saved results changed during evaluation. Reload and try again.")
        con.execute("UPDATE golden_runs SET settings_json=?, judge_settings_json=?, summary_json=? WHERE id=?",
                    (json.dumps(original), json.dumps(config), json.dumps(summary), run_id))
