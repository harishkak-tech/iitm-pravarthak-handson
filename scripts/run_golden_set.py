"""Run the local golden-set evaluation against the corpus.

Examples:
    python scripts/run_golden_set.py
    python scripts/run_golden_set.py --limit 10

By default the live tool-calling judge is used. Set ``JUDGE_USE_FAKE=1`` to
run the deterministic local judge instead. The live judge requires
``OPENAI_API_KEY``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime, timezone
import os
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.eval.golden import (
    evaluate_golden_set,
    load_corpus_documents,
    load_golden_set,
    write_eval_artifacts,
)
from src.pipeline.settings import Settings
from src.settings_store import load_settings
from src.eval.judge import judge_config
from src.eval.store import save_golden_run
from src.eval.rag_metrics import check_thresholds, compute_kpis, score_rows


DEFAULT_GOLDEN = ROOT / "docs" / "goldenset" / "golden_set.jsonl"
DEFAULT_CORPUS = ROOT / Settings().rag.corpus.directory
DEFAULT_ROWS_OUT = ROOT / "docs" / "runs" / "golden_eval_results.jsonl"
DEFAULT_SUMMARY_OUT = ROOT / "docs" / "runs" / "golden_eval_summary.json"
DEFAULT_DB = ROOT / Settings().results_db


async def _run(
    *,
    golden_path: Path,
    corpus_dir: Path,
    limit: int | None,
    rows_out: Path,
    summary_out: Path,
    db_path: Path = DEFAULT_DB,
    metrics_mode: str | None = None,
    thresholds_path: Path | None = None,
    settings: Settings | None = None,
    progress_callback=None,
) -> int:
    started_at = datetime.now(timezone.utc).isoformat()
    settings = (settings or load_settings()).model_copy(deep=True)
    if settings.golden.mode == "agentic" and settings.use_fake:
        raise ValueError("M3 golden runs require live model settings. Use scripts/eval_m3.py for offline probes.")
    metrics_mode = metrics_mode if metrics_mode is not None else settings.evaluation.metrics_mode
    settings.evaluation.metrics_mode = metrics_mode
    settings.rag.corpus.directory = corpus_dir.resolve()
    settings.golden.golden_path = golden_path.resolve()
    settings.golden.question_limit = limit
    settings.results_db = db_path.resolve()
    golden_entries = load_golden_set(golden_path)
    corpus_docs = load_corpus_documents(corpus_dir)

    from src.pipeline.pipeline import ask_rag

    judge_settings = judge_config(settings)

    async def answer_fn(question: str):
        if settings.golden.mode == "agentic":
            from src.agents.answer import agent_answer
            from src import retrieval_trace as audit
            with audit.capture("Golden M3", question, "golden") as trace:
                answer = await agent_answer(question, settings=settings)
                trace["status"] = answer.reason
                return answer
        return await ask_rag(question, rag_settings=settings.rag)

    async def batch_answer_fn(questions: list[str]):
        if settings.golden.mode == "agentic":
            limit_tasks = asyncio.Semaphore(settings.golden.concurrency)
            async def one(text):
                async with limit_tasks:
                    return await answer_fn(text)
            return await asyncio.gather(*(one(q) for q in questions))
        return await ask_rag(questions, rag_settings=settings.rag, concurrency=settings.golden.concurrency)

    rows, summary = await evaluate_golden_set(
        golden_entries,
        corpus_docs,
        answer_fn,
        max_entries=limit,
        batch_answer_fn=batch_answer_fn,
        batch_size=settings.golden.batch_size,
        judge_options={key: judge_settings[key] for key in ("model", "use_fake", "rubric")},
        progress_callback=progress_callback,
        citation_grounding_enabled=settings.evaluation.citation_grounding_enabled,
        judge_log_path=rows_out.parent / "judge_logs" / f"golden_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')}.jsonl",
    )

    eval_rows = [row.model_dump() for row in rows]
    summary.kpis = compute_kpis(eval_rows) if settings.evaluation.kpis_enabled else {}
    if metrics_mode != "off":
        summary.rag_metrics = await asyncio.to_thread(score_rows, eval_rows, metrics_mode)
        for row in rows:
            row.metric_scores = summary.rag_metrics["per_row"].get(row.id, {})
    threshold_failures = []
    if thresholds_path and settings.evaluation.thresholds_enabled:
        thresholds = json.loads(thresholds_path.read_text(encoding="utf-8"))
        report = {**summary.kpis, **summary.rag_metrics.get("aggregates", {})}
        threshold_failures = check_thresholds(report, thresholds)
        summary.kpis["threshold_failures"] = threshold_failures
    run_id = save_golden_run(
        db_path, rows, summary, settings=settings, judge_settings=judge_settings,
        started_at=started_at, completed_at=datetime.now(timezone.utc).isoformat(),
        golden_path=golden_path.resolve(), corpus_dir=corpus_dir.resolve(), limit=limit,
    )
    write_eval_artifacts(rows, summary, rows_path=rows_out, summary_path=summary_out)

    print(f"Loaded {len(golden_entries)} golden entries from {golden_path}")
    print(f"Loaded {len(corpus_docs)} corpus documents from {corpus_dir}")
    print(f"Evaluated {summary.total} entries in {summary.total_elapsed_seconds:.2f}s")
    print(f"Total retrieval time (including reranking): {summary.total_retrieval_seconds:.2f}s")
    print(f"Total LLM answer time: {summary.total_generation_seconds:.2f}s")
    print(f"Total judge processing time: {summary.total_judge_seconds:.2f}s")
    print(f"Retrieval hit rate (answerable): {summary.retrieval_hit_rate:.2%}")
    print(f"Abstention rate:    {summary.abstention_rate:.2%}")
    print(f"Pass rate (all):              {summary.pass_rate:.2%}")
    print(f"Pass rate (answerable):       {summary.answerable_pass_rate:.2%}")
    print(f"Pass rate (unanswerable):     {summary.unanswerable_pass_rate:.2%}")
    print(f"Judge avg accuracy:  {summary.judge_accuracy_avg:.2f}")
    print(f"Judge avg grounded:  {summary.judge_groundedness_avg:.2f}")
    print(f"Judge avg format:    {summary.judge_format_avg:.2f}")
    print(f"Judge avg overall:   {summary.judge_overall_avg:.2f}")
    print(f"Judge pass rate:     {summary.judge_pass_rate:.2%}")
    print(f"Judge trace:         {summary.judge_log_path}")
    label = "Known cost only" if any(r.agent_diagnostics.get("cost_incomplete") for r in rows) else "Total cost"
    print(f"{label}:         ${summary.total_cost_usd:.6f}")
    print(f"Wrote rows to:      {rows_out}")
    print(f"Wrote summary to:   {summary_out}")
    print(f"Saved database run: {run_id} in {db_path}")
    print("KPIs:", json.dumps(summary.kpis, indent=2))
    if summary.rag_metrics:
        print("RAG metrics:", json.dumps({k: v for k, v in summary.rag_metrics.items() if k != "per_row"}, indent=2))
    if threshold_failures:
        raise SystemExit("Evaluation thresholds failed: " + ", ".join(threshold_failures))

    failed = [row for row in rows if not row.pass_fail]
    if failed:
        print()
        print("First failures:")
        for row in failed[:5]:
            print(f"  {row.id} | expected={row.answerability} | selected={row.selected_document}")
    return run_id


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--golden-path", type=Path, default=None)
    parser.add_argument("--corpus-dir", type=Path, default=None)
    parser.add_argument("--rows-out", type=Path, default=DEFAULT_ROWS_OUT)
    parser.add_argument("--summary-out", type=Path, default=DEFAULT_SUMMARY_OUT)
    parser.add_argument("--mode", choices=["standard","agentic"], help="Override the saved golden evaluation mode")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--db-path", type=Path, default=None)
    parser.add_argument("--metrics", choices=["off", "offline-proxy", "live"], default=None)
    parser.add_argument("--thresholds", type=Path, help="JSON metric -> {min/max: threshold}; fails after saving evidence")
    args = parser.parse_args()
    settings = load_settings()
    if args.mode:
        settings.golden.mode = args.mode

    asyncio.run(
        _run(
            golden_path=args.golden_path or ROOT / settings.golden.golden_path,
            corpus_dir=args.corpus_dir or ROOT / settings.rag.corpus.directory,
            limit=args.limit if args.limit is not None else settings.golden.question_limit,
            rows_out=args.rows_out,
            summary_out=args.summary_out,
            db_path=args.db_path or ROOT / settings.results_db,
            metrics_mode=args.metrics,
            thresholds_path=args.thresholds,
            settings=settings,
        )
    )


if __name__ == "__main__":
    main()
