"""Export a saved run's failures as Markdown using only the Python standard library."""

from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3

ROOT = Path(__file__).resolve().parents[1]


import sys

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.eval.failure_report import render_report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", type=int, required=True, help="Saved golden_runs ID")
    parser.add_argument("--db", type=Path,
                        default=Path(os.getenv("APP_RESULTS_DB", str(ROOT / "results.db"))),
                        help="SQLite results database (default: APP_RESULTS_DB or repository results.db)")
    parser.add_argument("--output", type=Path, help="Markdown output (default: docs/reports/golden_run_ID_failures.md)")
    parser.add_argument("--overwrite", action="store_true", help="Replace an existing report, including reviewer notes")
    args = parser.parse_args(argv)
    if args.run_id < 1:
        parser.error("--run-id must be positive")
    output = args.output or ROOT / "docs/reports" / f"golden_run_{args.run_id}_failures.md"
    if output.resolve() == args.db.resolve():
        parser.error("Output must not be the database file")
    try:
        report, count = render_report(args.db, args.run_id)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w" if args.overwrite else "x", encoding="utf-8", newline="\n") as stream:
            stream.write(report)
    except FileExistsError:
        parser.error("Report already exists. Choose another --output or use --overwrite.")
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.error(str(exc))
    print(f"Exported {count} failed cases from run {args.run_id} to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
